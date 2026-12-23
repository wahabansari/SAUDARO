"""Module 5 test helpers: a stand-in PDF renderer (WeasyPrint needs Pango, which not every machine has)."""

from collections.abc import Iterator

import pytest

from saudaro_api import invoice_pdf


class FakeRenderer:
    """Returns a tiny PDF that carries the HTML, so tests can check what went into the document."""

    def __init__(self) -> None:
        self.pages: list[str] = []
        self.fail = False

    async def render(self, html: str) -> bytes:
        if self.fail:
            raise invoice_pdf.pdf_failed("test")
        self.pages.append(html)
        return b"%PDF-1.4\n% fake\n" + html.encode()[:2000]


@pytest.fixture
def renderer() -> Iterator[FakeRenderer]:
    fake = FakeRenderer()
    invoice_pdf.set_renderer(fake)
    yield fake
    invoice_pdf.set_renderer(None)
