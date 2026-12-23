"""Runs in its own process: HTML on stdin, PDF on stdout. The only addresses it may load are data: URIs, so a
template (or a company name) can never make this server fetch a file or a web page."""

import sys


def main() -> None:
    from weasyprint import HTML
    from weasyprint.urls import default_url_fetcher

    def fetch(url: str, *args: object, **kwargs: object) -> object:
        if url.startswith("data:"):
            return default_url_fetcher(url)
        raise ValueError("external resources are not allowed")

    html = sys.stdin.buffer.read().decode("utf-8")
    pdf = HTML(string=html, base_url=None, url_fetcher=fetch).write_pdf()
    sys.stdout.buffer.write(pdf or b"")


if __name__ == "__main__":
    main()
