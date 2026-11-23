"""Printable GST tax invoice / credit note (HTML; browsers can save as PDF)."""
from __future__ import annotations

from html import escape

from app.models import Invoice


def _r(paise: int | None) -> str:
    return f"₹{(paise or 0) / 100:,.2f}"


def render_invoice(inv: Invoice) -> str:
    t, s, b = inv.totals, inv.seller, inv.buyer
    title = "Credit Note" if inv.kind == "credit_note" else "Tax Invoice"
    lines = "".join(
        f"<tr><td>{escape(str(ln['description']))}</td><td>{escape(str(ln.get('sac') or ''))}</td><td>{ln.get('qty', 1)}</td>"
        f"<td>{_r(ln.get('unit_price_paise'))}</td><td>{ln.get('gst_rate_pct')}%</td></tr>" for ln in inv.lines)
    tax_rows = ""
    if t.get("igst_paise"):
        tax_rows += f"<tr><th>IGST</th><td>{_r(t['igst_paise'])}</td></tr>"
    else:
        tax_rows += f"<tr><th>CGST</th><td>{_r(t.get('cgst_paise'))}</td></tr><tr><th>SGST</th><td>{_r(t.get('sgst_paise'))}</td></tr>"
    gst_note = "" if s.get("gstin") else "<p class='warn'>Seller GSTIN not configured — set COMPANY_GSTIN before issuing tax invoices.</p>"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title} {escape(inv.number)}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{{font:14px/1.5 system-ui,sans-serif;color:#111;max-width:820px;margin:24px auto;padding:0 16px}}h1{{font-size:20px}}
table{{width:100%;border-collapse:collapse;margin:12px 0}}td,th{{border:1px solid #ddd;padding:6px 8px;text-align:left}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}.warn{{color:#9a3412}}.tot th{{width:60%}}@media print{{button{{display:none}}}}</style></head>
<body><button onclick="print()">Print / Save as PDF</button><h1>{title}</h1>
<p><b>No.</b> {escape(inv.number)} &nbsp; <b>Date</b> {inv.issued_at:%d %b %Y} &nbsp; <b>Order</b> {escape(str(t.get('order', '')))}</p>{gst_note}
<div class="grid"><div><b>Seller</b><br>{escape(str(s.get('name') or ''))}<br>GSTIN: {escape(str(s.get('gstin') or '—'))}<br>State code: {escape(str(s.get('state_code') or '—'))}</div>
<div><b>Billed to</b><br>{escape(str(b.get('name') or ''))}<br>{escape(str(b.get('email') or ''))} {escape(str(b.get('phone') or ''))}<br>
GSTIN: {escape(str(b.get('gstin') or '—'))}<br>Place of supply: {escape(str(b.get('place_of_supply') or '—'))}</div></div>
<table><tr><th>Description</th><th>SAC</th><th>Qty</th><th>Unit price</th><th>GST</th></tr>{lines}</table>
<table class="tot"><tr><th>Subtotal</th><td>{_r(t.get('subtotal_paise'))}</td></tr><tr><th>Discount</th><td>-{_r(t.get('discount_paise'))}</td></tr>
<tr><th>Credits applied</th><td>-{_r(t.get('credits_applied_paise'))}</td></tr><tr><th>Taxable value</th><td>{_r(t.get('taxable_paise'))}</td></tr>{tax_rows}
<tr><th>Total</th><td><b>{_r(t.get('total_paise'))}</b></td></tr></table>
<p>This is a computer-generated document.</p></body></html>"""
