"""Invoice PDF: a sandboxed Jinja2 template, an in-memory QR code and WeasyPrint in a separate process
(docs/backend-module5.md sections 5.2 and 8). Only the snapshot and the company's own re-encoded images go in."""

import asyncio
import base64
import re
import sys
from typing import Any, Protocol

import segno
from jinja2 import select_autoescape
from jinja2.sandbox import SandboxedEnvironment

from saudaro_api.errors import AppError
from saudaro_api.logging import get_logger

log = get_logger(__name__)

RENDER_TIMEOUT_SECONDS = 20
_HEX = re.compile(r"#[0-9a-fA-F]{6}")
DEFAULT_ACCENT = "#1f4fd8"

_BASE_CSS = """
@page { size: A4; margin: 16mm 14mm 18mm 14mm; @bottom-center { content: "{{ footer }}  ·  page " counter(page) " of " counter(pages); font-size: 8pt; color: #666; } }
body { font-family: "Inter", "Noto Sans", sans-serif; font-size: 9.5pt; color: #1b1f24; margin: 0; }
h1 { font-size: 20pt; margin: 0 0 2mm 0; color: {{ accent }}; letter-spacing: .5pt; text-transform: uppercase; }
.meta td { padding: 0 6mm 1mm 0; vertical-align: top; } .meta .k { color: #666; }
.parties { width: 100%; margin: 6mm 0; border-collapse: collapse; } .parties td { width: 50%; vertical-align: top; padding-right: 6mm; }
.label { font-size: 7.5pt; text-transform: uppercase; color: #666; letter-spacing: .6pt; margin-bottom: 1mm; }
table.items { width: 100%; border-collapse: collapse; margin-top: 4mm; }
table.items th { text-align: left; background: {{ accent }}; color: #fff; padding: 2mm; font-size: 8.5pt; }
table.items td { padding: 2mm; border-bottom: .3pt solid #c9ced6; vertical-align: top; }
.r { text-align: right; } .totals { width: 62mm; margin: 4mm 0 0 auto; border-collapse: collapse; }
.totals td { padding: 1mm 2mm; } .totals .grand td { font-weight: bold; border-top: .8pt solid #1b1f24; font-size: 11pt; }
.words { margin-top: 3mm; font-style: italic; } .box { margin-top: 5mm; padding: 3mm; border: .4pt solid #c9ced6; }
.small { font-size: 8pt; color: #555; } img.logo { max-height: 16mm; max-width: 50mm; } img.sig { max-height: 14mm; }
.void { color: #b42318; font-weight: bold; border: 1pt solid #b42318; padding: 1mm 3mm; display: inline-block; }
"""

_VARIANT_CSS = {
    "classic": "h1 { border-bottom: 1pt solid {{ accent }}; padding-bottom: 2mm; }",
    "modern": "body { font-size: 9pt; } h1 { font-size: 24pt; font-weight: 300; } table.items th { border-radius: 1mm; }",
    "minimal": "h1 { color: #1b1f24; font-size: 16pt; } table.items th { background: #fff; color: #1b1f24; border-bottom: 1pt solid #1b1f24; }",
}

_BODY = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{{ title }}</title><style>{{ css|safe }}</style></head><body>
<table style="width:100%"><tr><td>{% if logo %}<img class="logo" src="{{ logo }}" alt="">{% else %}<strong>{{ s.seller.name }}</strong>{% endif %}</td>
<td class="r"><h1>{{ title }}</h1>{% if s.status_label %}<div class="void">{{ s.status_label }}</div>{% endif %}</td></tr></table>
<table class="meta"><tr><td class="k">No.</td><td><strong>{{ s.number }}</strong></td><td class="k">Date</td><td>{{ s.issue_date }}</td>
{% if s.valid_until %}<td class="k">Valid until</td><td>{{ s.valid_until }}</td>{% endif %}
{% if s.due_date %}<td class="k">Due</td><td>{{ s.due_date }}</td>{% endif %}</tr>
<tr>{% if s.order_number %}<td class="k">Order</td><td>{{ s.order_number }}</td>{% endif %}
{% if s.parent_number %}<td class="k">Against</td><td>{{ s.parent_number }}</td>{% endif %}
{% if s.incoterm %}<td class="k">Incoterm</td><td>{{ s.incoterm }} {{ s.incoterm_place or "" }}</td>{% endif %}
{% if s.payment_terms %}<td class="k">Payment</td><td>{{ s.payment_terms }}</td>{% endif %}</tr></table>
<table class="parties"><tr><td><div class="label">From</div><strong>{{ s.seller.name }}</strong><br>{{ s.seller.address }}<br>{{ s.seller.country }}
{% if s.seller.tax_no %}<br><span class="small">Tax no. {{ s.seller.tax_no }}</span>{% endif %}</td>
<td><div class="label">Bill to</div><strong>{{ s.buyer.name }}</strong><br>{{ s.buyer.address }}
{% if s.buyer.tax_no %}<br><span class="small">Tax no. {{ s.buyer.tax_no }}</span>{% endif %}</td></tr></table>
{% if s.credit_reason %}<div class="box"><div class="label">Reason for this credit note</div>{{ s.credit_reason }}</div>{% endif %}
<table class="items"><thead><tr><th>#</th><th>Description</th><th>HS code</th><th class="r">Qty</th><th>Unit</th><th class="r">Unit price</th><th class="r">Amount</th></tr></thead><tbody>
{% for i in s["items"] %}<tr><td>{{ i.position }}</td><td>{{ i.description }}</td><td>{{ i.hs_code or "" }}</td><td class="r">{{ i.quantity }}</td><td>{{ i.unit }}</td>
<td class="r">{{ i.unit_price }}</td><td class="r">{{ i.amount }}</td></tr>{% endfor %}</tbody></table>
<table class="totals"><tr><td>Subtotal</td><td class="r">{{ s.subtotal }}</td></tr>
{% if s.freight_shown %}<tr><td>Freight</td><td class="r">{{ s.freight }}</td></tr>{% endif %}
{% if s.insurance_shown %}<tr><td>Insurance</td><td class="r">{{ s.insurance }}</td></tr>{% endif %}
{% if s.discount_shown %}<tr><td>Discount</td><td class="r">-{{ s.discount }}</td></tr>{% endif %}
<tr class="grand"><td>Total {{ s.currency }}</td><td class="r">{{ s.total }}</td></tr></table>
<div class="words">{{ s.total_words }}</div>
{% if s.bank %}<div class="box"><div class="label">Pay to (confirm these details with the seller before you pay)</div>
{{ s.bank.holder }} · {{ s.bank.bank }}<br>Account {{ s.bank.account_masked }} · SWIFT {{ s.bank.swift }}</div>{% endif %}
{% if s.message_text %}<div class="box">{{ s.message_text }}</div>{% endif %}
{% if s.terms_text %}<div class="box small"><div class="label">Terms</div>{{ s.terms_text }}</div>{% endif %}
<table style="width:100%;margin-top:8mm"><tr><td class="small">
{% if qr %}<img src="{{ qr }}" alt="" style="width:22mm"><br>Verify this document:<br>{{ s.verify_url }}{% endif %}</td>
<td class="r">{% if signature %}<img class="sig" src="{{ signature }}" alt=""><br>{% endif %}{% if stamp %}<img class="sig" src="{{ stamp }}" alt=""><br>{% endif %}
{% if s.signatory_name %}{{ s.signatory_name }}{% if s.signatory_title %}<br><span class="small">{{ s.signatory_title }}</span>{% endif %}{% endif %}</td></tr></table>
<p class="small">{{ s.legal_notice }}{% if s.powered_by %} Issued with SAUDARO. SAUDARO does not hold or move payments.{% endif %}</p>
</body></html>"""

_env = SandboxedEnvironment(autoescape=select_autoescape(default=True, default_for_string=True))
_TITLES = {"proforma": "Proforma invoice", "commercial": "Commercial invoice", "credit_note": "Credit note"}


class Renderer(Protocol):
    async def render(self, html: str) -> bytes: ...


class WeasyRenderer:
    """WeasyPrint in a child process with a 20 second limit: a stuck or hostile page cannot hang the API."""

    async def render(self, html: str) -> bytes:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-I", "-m", "saudaro_api.pdf_worker",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )  # fmt: skip
        try:
            out, err = await asyncio.wait_for(proc.communicate(html.encode()), RENDER_TIMEOUT_SECONDS)
        except TimeoutError:
            proc.kill()
            raise pdf_failed("timeout") from None
        if proc.returncode != 0 or not out.startswith(b"%PDF"):
            log.warning("pdf_worker_failed", code=proc.returncode, err=err[-300:].decode(errors="replace"))
            raise pdf_failed("worker")
        return out


RENDERER: Renderer | None = None


def set_renderer(renderer: Renderer | None) -> None:
    """Tests (and machines with no Pango) swap the renderer; production keeps the default."""
    global RENDERER
    RENDERER = renderer


def pdf_failed(why: str) -> AppError:
    return AppError("PDF_FAILED", "The PDF could not be created. Nothing was sent. Please try again.", 503,
                    extra={"reason": why})  # fmt: skip


def data_uri(data: bytes | None, mime: str = "image/png") -> str | None:
    return None if not data else f"data:{mime};base64,{base64.b64encode(data).decode()}"


def qr_uri(url: str) -> str:
    return str(segno.make(url, error="m").svg_data_uri(scale=4, border=1))


def render_html(snapshot: dict[str, Any], *, assets: dict[str, bytes | None]) -> str:
    template = str(snapshot.get("template") or "classic")
    accent = str(snapshot.get("accent_color") or DEFAULT_ACCENT)
    if not _HEX.fullmatch(accent):
        accent = DEFAULT_ACCENT
    footer = str(snapshot.get("footer_text") or snapshot["seller"]["name"])
    css = _env.from_string(_BASE_CSS + _VARIANT_CSS.get(template, "")).render(accent=accent, footer=footer)
    qr = qr_uri(snapshot["verify_url"]) if snapshot.get("show_qr") and snapshot.get("verify_url") else None
    return _env.from_string(_BODY).render(
        s=snapshot, css=css, title=_TITLES[snapshot["doc_type"]], qr=qr,
        logo=data_uri(assets.get("logo")),
        signature=data_uri(assets.get("signature")) if snapshot.get("show_signature") else None,
        stamp=data_uri(assets.get("stamp")),
    )  # fmt: skip


async def render_pdf(snapshot: dict[str, Any], *, assets: dict[str, bytes | None]) -> bytes:
    renderer = RENDERER or WeasyRenderer()
    return await renderer.render(render_html(snapshot, assets=assets))
