"""Resource client for WFRMLS API."""

from datetime import date, datetime
from typing import Any, Dict, List, Optional, Union

from .base_client import BaseClient, TimeoutType


class ResourceClient(BaseClient):
    """Client for HTTP queries on the Resource resource.

    Returns service JSON without schema normalization. Metadata, fields,
    relationships, and permissions are determined by the configured service.
    """

    def __init__(
        self,
        bearer_token: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: Optional[TimeoutType] = None,
    ) -> None:
        """Initialize the Resource resource client and validate credentials.

        Args:
            bearer_token: Token string, or WFRMLS_BEARER_TOKEN when omitted.
            base_url: Service URL; defaults to the UtahRealEstate.com OData URL.
            timeout: Request timeout in seconds or ``(connect, read)`` tuple.
                Defaults to ``DEFAULT_TIMEOUT`` ``(5, 30)``.

        Raises:
            AuthenticationError: If no token is supplied or found in the environment.
        """
        super().__init__(bearer_token=bearer_token, base_url=base_url, timeout=timeout)

    def get_resources(
        self,
        top: Optional[int] = None,
        skip: Optional[int] = None,
        filter_query: Optional[str] = None,
        select: Optional[Union[List[str], str]] = None,
        orderby: Optional[str] = None,
        expand: Optional[Union[List[str], str]] = None,
        count: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Request one page from the Resource collection.

        Args:
            top: Optional record limit; values above 200 are capped at 200.
            skip: Optional number of records to skip.
            filter_query: OData filter expression, forwarded without schema validation.
            select: Field names as a list or comma-separated string.
            orderby: OData ordering expression.
            expand: Relationship names as a list or comma-separated string.
            count: Send $count=true or $count=false; None omits the option.

        Returns:
            Response dictionary unchanged. Collection responses normally contain
            a value list and may contain OData context, count, and continuation data.
            This method does not follow continuation links or retry requests.

        Raises:
            WFRMLSError: HTTP or network errors, through the BaseClient subclasses.

        Example:
            Set WFRMLS_BEARER_TOKEN before constructing the resource client::

                from wfrmls import WFRMLSClient

                client = WFRMLSClient()
                response = client.resource.get_resources(top=10)
                for record in response.get("value", []):
                    print(record)
        """
        params: Dict[str, Any] = {}

        if top is not None:
            # Enforce 200 record limit as per API specification
            params["$top"] = min(top, 200)
        if skip is not None:
            params["$skip"] = skip
        if filter_query is not None:
            params["$filter"] = filter_query
        if orderby is not None:
            params["$orderby"] = orderby
        if count is not None:
            params["$count"] = "true" if count else "false"

        if select is not None:
            if isinstance(select, list):
                params["$select"] = ",".join(select)
            else:
                params["$select"] = select

        if expand is not None:
            if isinstance(expand, list):
                params["$expand"] = ",".join(expand)
            else:
                params["$expand"] = expand

        return self.get("Resource", params=params)

    def get_resource(self, resource_key: str) -> Dict[str, Any]:
        """Request one Resource record by key.

        Requests Resource('<key>') without collection query options. Keys are
        interpolated directly; escape apostrophes as doubled quotes when needed.

        Args:
            resource_key: Record key string.

        Returns:
            The record's response dictionary unchanged, not a collection or None.

        Raises:
            NotFoundError: If the service reports HTTP 404.
            WFRMLSError: If the HTTP request or network operation fails.
        """
        return self.get(f"Resource('{resource_key}')")

    def get_resource_by_name(self, resource_name: str, **kwargs: Any) -> Dict[str, Any]:
        """Request resources filtered by ResourceName.

        Returns the collection response rather than one record. An empty value
        list is not converted into NotFoundError. An extra filter_query is appended
        with and; escape apostrophes in names as doubled quotes.

        Args:
            resource_name: ResourceName string to match.
            **kwargs: get_resources collection options, including an extra filter.

        Returns:
            Collection response dictionary unchanged, normally containing a value list.

        Raises:
            WFRMLSError: If the HTTP request or network operation fails.
        """
        resource_filter = f"ResourceName eq '{resource_name}'"

        # If additional filter_query provided, combine them
        existing_filter = kwargs.get("filter_query")
        if existing_filter:
            kwargs["filter_query"] = f"{resource_filter} and {existing_filter}"
        else:
            kwargs["filter_query"] = resource_filter

        return self.get_resources(**kwargs)

    def get_standard_resources(self, **kwargs: Any) -> Dict[str, Any]:
        """Request resources where StandardName is not null.

        An extra filter_query is appended with and. A non-null name does not
        verify standards compliance, request permissions, or client accessor support.

        Args:
            **kwargs: get_resources collection options, including an extra filter.

        Returns:
            Collection response dictionary unchanged, normally containing a value list.

        Raises:
            WFRMLSError: If the HTTP request or network operation fails.
        """
        # Filter for resources that have a StandardName (RESO standard resources)
        standard_filter = "StandardName ne null"

        # If additional filter_query provided, combine them
        existing_filter = kwargs.get("filter_query")
        if existing_filter:
            kwargs["filter_query"] = f"{standard_filter} and {existing_filter}"
        else:
            kwargs["filter_query"] = standard_filter

        return self.get_resources(**kwargs)

    def get_resources_with_fields(self, **kwargs: Any) -> Dict[str, Any]:
        """Request resource records with expand set to Fields.

        The service defines field metadata and relationship availability.
        Do not pass expand in kwargs; duplicate keywords raise TypeError.

        Args:
            **kwargs: Other get_resources collection options.

        Returns:
            Collection response dictionary unchanged, normally containing a value list.

        Raises:
            WFRMLSError: If the HTTP request or network operation fails.
        """
        return self.get_resources(expand="Fields", **kwargs)

    def get_modified_resources(
        self, since: Union[str, date, datetime], **kwargs: Any
    ) -> Dict[str, Any]:
        """Request records with a ModificationTimestamp after the cutoff.

        Builds ModificationTimestamp gt '<timestamp>'. Strings pass through unchanged.
        A date becomes YYYY-MM-DDT00:00:00Z; datetime serialization appends Z to
        isoformat(), so aware datetimes can include both an offset and Z. Prefer
        an explicit UTC string such as 2026-01-01T00:00:00Z. The service determines
        accepted temporal literal syntax; use the collection method's filter_query
        for a different expression. Do not also pass filter_query here; duplicate
        keywords raise TypeError.

        Args:
            since: ISO UTC string, date, or datetime.
            **kwargs: Other get_resources collection options.

        Returns:
            Collection response dictionary unchanged, normally containing a value list.

        Raises:
            WFRMLSError: If the HTTP request or network operation fails.
        """
        if isinstance(since, datetime):
            since_str = since.isoformat() + "Z"
        elif isinstance(since, date):
            since_str = since.isoformat() + "T00:00:00Z"
        else:
            since_str = since

        filter_query = f"ModificationTimestamp gt '{since_str}'"
        return self.get_resources(filter_query=filter_query, **kwargs)
