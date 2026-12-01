"""PDF upload for the admin handler using its Bearer-authenticated Ragger client."""

import httpx


async def upload_pdf(http: httpx.AsyncClient, filename: str, pdf: bytes) -> httpx.Response:
    """Return the upstream response, including 403. Transport timeouts propagate."""
    return await http.post(
        "/v1/documents",
        data={"target": "group:simplybot"},
        files={"files[]": (filename, pdf, "application/pdf")},
        timeout=60.0,
        follow_redirects=False,
    )
