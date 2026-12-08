"""Tests for base client."""

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import responses
from requests.exceptions import ConnectionError, Timeout

from wfrmls.base_client import DEFAULT_TIMEOUT, BaseClient
from wfrmls.exceptions import (
    AuthenticationError,
    NetworkError,
    NotFoundError,
    RateLimitError,
    ServerError,
    ValidationError,
    WFRMLSError,
)


class TestBaseClientInit:
    """Test BaseClient initialization."""

    def test_init_with_bearer_token(self) -> None:
        """Test initialization with provided bearer token."""
        client = BaseClient(bearer_token="test_token")
        assert client.bearer_token == "test_token"
        assert client.base_url == "https://resoapi.utahrealestate.com/reso/odata"
        assert client.timeout == DEFAULT_TIMEOUT
        assert client.timeout is not None

    def test_init_with_custom_timeout(self) -> None:
        """Test initialization with custom timeout values."""
        client_scalar = BaseClient(bearer_token="test_token", timeout=12.5)
        assert client_scalar.timeout == 12.5

        client_tuple = BaseClient(bearer_token="test_token", timeout=(2, 10))
        assert client_tuple.timeout == (2, 10)

    def test_import_does_not_load_dotenv_file(self, tmp_path: Path) -> None:
        """Importing wfrmls must not read .env files into os.environ."""
        dotenv_file = tmp_path / ".env"
        dotenv_file.write_text(
            "WFRMLS_DOTENV_SENTINEL=should-not-load\n"
            "WFRMLS_BEARER_TOKEN=placeholder-from-dotenv\n",
            encoding="utf-8",
        )

        repo_root = str(Path(__file__).resolve().parent.parent)
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("WFRMLS_DOTENV_SENTINEL", "WFRMLS_BEARER_TOKEN")
        }
        existing_pythonpath = clean_env.get("PYTHONPATH")
        clean_env["PYTHONPATH"] = (
            f"{repo_root}{os.pathsep}{existing_pythonpath}"
            if existing_pythonpath
            else repo_root
        )

        script = (
            "import os, wfrmls, wfrmls.base_client\n"
            "assert 'WFRMLS_DOTENV_SENTINEL' not in os.environ, "
            "'sentinel was loaded from .env'\n"
            "assert 'WFRMLS_BEARER_TOKEN' not in os.environ, "
            "'token was loaded from .env'\n"
            "try:\n"
            "    wfrmls.base_client.BaseClient()\n"
            "except wfrmls.AuthenticationError:\n"
            "    pass\n"
            "else:\n"
            "    raise AssertionError('Expected AuthenticationError without env token')\n"
        )

        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=str(tmp_path),
            env=clean_env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert (
            result.returncode == 0
        ), f"Subprocess failed:\nstdout={result.stdout}\nstderr={result.stderr}"

    def test_init_with_custom_base_url(self) -> None:
        """Test initialization with custom base URL."""
        client = BaseClient(
            bearer_token="test_token", base_url="https://custom.api.com"
        )
        assert client.base_url == "https://custom.api.com"

    def test_init_with_env_token(self) -> None:
        """Test initialization loading token from environment."""
        import os

        # Save original value
        original_token = os.environ.get("WFRMLS_BEARER_TOKEN")

        try:
            # Set environment variable
            os.environ["WFRMLS_BEARER_TOKEN"] = "env_test_token"
            client = BaseClient()
            assert client.bearer_token == "env_test_token"
        finally:
            # Restore original value
            if original_token is not None:
                os.environ["WFRMLS_BEARER_TOKEN"] = original_token
            elif "WFRMLS_BEARER_TOKEN" in os.environ:
                del os.environ["WFRMLS_BEARER_TOKEN"]

    def test_init_no_token_raises_error(self) -> None:
        """Test initialization without token raises AuthenticationError."""
        import os

        # Save original value
        original_token = os.environ.get("WFRMLS_BEARER_TOKEN")

        try:
            # Remove environment variable
            if "WFRMLS_BEARER_TOKEN" in os.environ:
                del os.environ["WFRMLS_BEARER_TOKEN"]

            with pytest.raises(AuthenticationError, match="Bearer token is required"):
                BaseClient()
        finally:
            # Restore original value
            if original_token is not None:
                os.environ["WFRMLS_BEARER_TOKEN"] = original_token


class TestBaseClient:
    """Test BaseClient HTTP methods."""

    def setup_method(self) -> None:
        """Set up test client."""
        self.client = BaseClient(bearer_token="test_bearer_token")

    @responses.activate
    def test_get_success(self) -> None:
        """Test successful GET request."""
        mock_response = {"test": "data"}

        responses.add(
            responses.GET,
            "https://resoapi.utahrealestate.com/reso/odata/TestEndpoint",
            json=mock_response,
            status=200,
        )

        result = self.client.get("TestEndpoint")
        assert result == mock_response
        assert len(responses.calls) == 1

        # Verify headers
        request = responses.calls[0].request
        assert request.headers["Authorization"] == "Bearer test_bearer_token"
        assert request.headers["Accept"] == "application/json"

    @responses.activate
    def test_get_with_params(self) -> None:
        """Test GET request with parameters."""
        mock_response = {"test": "data"}

        responses.add(
            responses.GET,
            "https://resoapi.utahrealestate.com/reso/odata/TestEndpoint",
            json=mock_response,
            status=200,
        )

        params = {"$top": 10, "$filter": "Status eq 'Active'"}
        result = self.client.get("TestEndpoint", params=params)
        assert result == mock_response

        # Verify URL parameters
        request = responses.calls[0].request
        assert request.url is not None
        assert "%24top=10" in request.url
        assert (
            "Status+eq+%27Active%27" in request.url
            or "Status eq 'Active'" in request.url
        )

    @responses.activate
    def test_validation_error_400(self) -> None:
        """Test 400 Bad Request raises ValidationError."""
        responses.add(
            responses.GET,
            "https://resoapi.utahrealestate.com/reso/odata/TestEndpoint",
            json={"error": {"message": "Invalid request"}},
            status=400,
        )

        with pytest.raises(ValidationError, match="Bad request: Invalid request"):
            self.client.get("TestEndpoint")

    @responses.activate
    def test_authentication_error_401(self) -> None:
        """Test 401 Unauthorized raises AuthenticationError."""
        responses.add(
            responses.GET,
            "https://resoapi.utahrealestate.com/reso/odata/TestEndpoint",
            json={"error": {"message": "Invalid credentials"}},
            status=401,
        )

        with pytest.raises(
            AuthenticationError, match="Authentication failed: Invalid credentials"
        ):
            self.client.get("TestEndpoint")

    @responses.activate
    def test_not_found_error_404(self) -> None:
        """Test 404 Not Found raises NotFoundError."""
        responses.add(
            responses.GET,
            "https://resoapi.utahrealestate.com/reso/odata/TestEndpoint",
            json={"error": {"message": "Resource not found"}},
            status=404,
        )

        with pytest.raises(
            NotFoundError, match="Resource not found: Resource not found"
        ):
            self.client.get("TestEndpoint")

    @responses.activate
    def test_rate_limit_error_429(self) -> None:
        """Test 429 Too Many Requests raises RateLimitError."""
        responses.add(
            responses.GET,
            "https://resoapi.utahrealestate.com/reso/odata/TestEndpoint",
            json={"error": {"message": "Rate limit exceeded"}},
            status=429,
        )

        with pytest.raises(
            RateLimitError, match="Rate limit exceeded: Rate limit exceeded"
        ):
            self.client.get("TestEndpoint")

    @responses.activate
    def test_server_error_500(self) -> None:
        """Test 500 Internal Server Error raises ServerError."""
        responses.add(
            responses.GET,
            "https://resoapi.utahrealestate.com/reso/odata/TestEndpoint",
            json={"error": {"message": "Internal server error"}},
            status=500,
        )

        with pytest.raises(ServerError, match="Server error: Internal server error"):
            self.client.get("TestEndpoint")

    @responses.activate
    def test_server_error_503(self) -> None:
        """Test 503 Service Unavailable raises ServerError."""
        responses.add(
            responses.GET,
            "https://resoapi.utahrealestate.com/reso/odata/TestEndpoint",
            json={"error": {"message": "Service unavailable"}},
            status=503,
        )

        with pytest.raises(ServerError, match="Server error: Service unavailable"):
            self.client.get("TestEndpoint")

    @responses.activate
    def test_no_content_204(self) -> None:
        """Test 204 No Content returns empty dict."""
        responses.add(
            responses.GET,
            "https://resoapi.utahrealestate.com/reso/odata/TestEndpoint",
            status=204,
        )

        result = self.client.get("TestEndpoint")
        assert result == {}

    @responses.activate
    def test_invalid_json_response(self) -> None:
        """Test response with invalid JSON."""
        responses.add(
            responses.GET,
            "https://resoapi.utahrealestate.com/reso/odata/TestEndpoint",
            body="Invalid JSON",
            status=200,
            content_type="text/plain",
        )

        result = self.client.get("TestEndpoint")
        assert result == {"message": "Invalid JSON"}

    @responses.activate
    def test_network_error_connection(self) -> None:
        """Test connection error raises NetworkError."""
        responses.add(
            responses.GET,
            "https://resoapi.utahrealestate.com/reso/odata/TestEndpoint",
            body=ConnectionError("Connection failed"),
        )

        with pytest.raises(NetworkError, match="Network error: Connection failed"):
            self.client.get("TestEndpoint")

    @responses.activate
    def test_network_error_timeout(self) -> None:
        """Test timeout error raises NetworkError."""
        responses.add(
            responses.GET,
            "https://resoapi.utahrealestate.com/reso/odata/TestEndpoint",
            body=Timeout("Request timed out"),
        )

        with pytest.raises(NetworkError, match="Network error: Request timed out"):
            self.client.get("TestEndpoint")

    @responses.activate
    def test_unknown_error_status(self) -> None:
        """Test unknown error status raises WFRMLSError."""
        responses.add(
            responses.GET,
            "https://resoapi.utahrealestate.com/reso/odata/TestEndpoint",
            json={"error": {"message": "Unknown error"}},
            status=418,  # I'm a teapot
        )

        with pytest.raises(WFRMLSError, match="Unexpected error"):
            self.client.get("TestEndpoint")

    def test_session_headers(self) -> None:
        """Test that session headers are set correctly."""
        assert (
            self.client.session.headers["Authorization"] == "Bearer test_bearer_token"
        )
        assert self.client.session.headers["Content-Type"] == "application/json"
        assert self.client.session.headers["Accept"] == "application/json"

    def test_custom_base_url_session(self) -> None:
        """Test session with custom base URL."""
        client = BaseClient(bearer_token="test", base_url="https://custom.api.com/api")
        assert client.base_url == "https://custom.api.com/api"
        assert client.session.headers["Authorization"] == "Bearer test"

    def test_request_passes_default_timeout(self) -> None:
        """Shared HTTP requests pass non-None DEFAULT_TIMEOUT to session.request."""
        mock_resp = Mock()
        mock_resp.status_code = 200
        mock_resp.content = b'{"value": []}'
        mock_resp.json.return_value = {"value": []}

        with patch.object(
            self.client.session, "request", return_value=mock_resp
        ) as mock_request:
            result = self.client.get("Property", params={"$top": 5})

        assert result == {"value": []}
        mock_request.assert_called_once()
        _, kwargs = mock_request.call_args
        assert kwargs["timeout"] == DEFAULT_TIMEOUT
        assert kwargs["timeout"] is not None

    def test_request_respects_custom_constructor_timeout(self) -> None:
        """Shared HTTP requests pass the client's custom constructor timeout."""
        client = BaseClient(bearer_token="test_bearer_token", timeout=(3, 15))
        mock_resp = Mock()
        mock_resp.status_code = 200
        mock_resp.content = b'{"value": []}'
        mock_resp.json.return_value = {"value": []}

        with patch.object(
            client.session, "request", return_value=mock_resp
        ) as mock_request:
            client.get("Property")

        mock_request.assert_called_once()
        _, kwargs = mock_request.call_args
        assert kwargs["timeout"] == (3, 15)

    def test_request_respects_per_request_timeout_override(self) -> None:
        """Per-request timeout overrides the client default."""
        mock_resp = Mock()
        mock_resp.status_code = 200
        mock_resp.content = b'{"value": []}'
        mock_resp.json.return_value = {"value": []}

        with patch.object(
            self.client.session, "request", return_value=mock_resp
        ) as mock_request:
            self.client.get("Property", timeout=7.5)

        mock_request.assert_called_once()
        _, kwargs = mock_request.call_args
        assert kwargs["timeout"] == 7.5
