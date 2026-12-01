import asyncio
from email import policy
from email.parser import BytesParser
from typing import Literal

import httpx
import pytest
from bot_core.ragger_upload import upload_pdf


@pytest.mark.parametrize("outcome", [202, 403, "timeout"])
def test_scoped_pdf_upload(outcome: int | Literal["timeout"]) -> None:
    requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.method == "POST"
        assert request.url == "https://ragger.test/v1/documents"
        assert request.headers["Authorization"] == "Bearer synthetic"
        mime = BytesParser(policy=policy.default).parsebytes(
            b"Content-Type: "
            + request.headers["content-type"].encode()
            + b"\r\n\r\n"
            + request.content
        )
        parts = {p.get_param("name", header="content-disposition"): p for p in mime.iter_parts()}
        assert parts["target"].get_content() == "group:simplybot"
        pdf = parts["files[]"]
        assert pdf.get_filename() == "demo.pdf"
        assert pdf.get_content_type() == "application/pdf"
        assert pdf.get_payload(decode=True) == b"%PDF-demo"
        if outcome == "timeout":
            raise httpx.ReadTimeout("timeout", request=request)
        return httpx.Response(outcome)

    async def run() -> None:
        async with httpx.AsyncClient(
            base_url="https://ragger.test",
            headers={"Authorization": "Bearer synthetic"},
            transport=httpx.MockTransport(handle),
        ) as http:
            if outcome == "timeout":
                with pytest.raises(httpx.TimeoutException):
                    await upload_pdf(http, "demo.pdf", b"%PDF-demo")
            else:
                assert (await upload_pdf(http, "demo.pdf", b"%PDF-demo")).status_code == outcome

    asyncio.run(run())
    assert len(requests) == 1
