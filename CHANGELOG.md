# Changelog

All notable changes to this project will be documented in this file.

## [2.0.0] - 2026-12-08

### Breaking Changes

- **BREAKING**: Dropped EOL Python 3.8 and 3.9 support; minimum supported Python version is now Python 3.10 (`requires-python = ">=3.10"`).
- **BREAKING**: Removed module-level `load_dotenv()` from `wfrmls.base_client` and dropped the `python-dotenv` runtime dependency. Importing `wfrmls` no longer reads local `.env` files or mutates `os.environ`. Callers must pass `bearer_token` explicitly or populate `WFRMLS_BEARER_TOKEN` in the process environment before initializing a service client.
- **BREAKING**: `PropertyClient.get_all_properties_paginated()` now propagates API and transport exceptions (`AuthenticationError`, `RateLimitError`, `ServerError`, `NetworkError`, and other `WFRMLSError` subclasses) instead of catching `Exception` and silently returning truncated partial results.

### Security & Reliability

- Added a default HTTP timeout (`DEFAULT_TIMEOUT = (5, 30)`, 5 s connect and 30 s read) to `BaseClient` shared requests and `WFRMLSClient.get_metadata()`, preventing indefinite hangs on stalled connections.
- Added an optional `timeout` constructor parameter (seconds or `(connect, read)` tuple) to `WFRMLSClient`, `BaseClient`, and all resource client subclasses, plus an optional per-request `timeout` override on `BaseClient._request()` and `BaseClient.get()`.

### Unreleased `master` Changes Included in 2.0.0

Changes accumulated on `master` since `v1.3.10` are now formally released under `2.0.0`:

- Aligned docstrings, `README.md`, and MkDocs documentation across all package modules and added automated documentation validation (`scripts/check_docs.py`).
- Added full-history Gitleaks secret scanning workflow (`.github/workflows/secrets-check.yml`, `.gitleaks.toml`) and rule verification (`scripts/check_secret_rules.py`).
- Updated example script (`get_property.py`) to read credentials from the environment and isolated unit test initialization from ambient credentials.
- Updated CI workflows, Codecov OIDC authentication, `pip-audit` dependency auditing, and documentation build dependencies.
