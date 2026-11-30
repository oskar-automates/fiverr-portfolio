"""Small made-up documents in every supported format, built fresh for each test."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from docbot.config import load_config
from docbot.llm import Completion

RETURNS_MD = """# Returns policy

## Return window

You can return any unused item within 30 days of delivery. Items must be in the original packaging.

## Refund timing

Refunds go back to the original payment method within 5 business days after the parcel reaches our warehouse.
"""

SHIPPING_HTML = """<html><head><title>Shipping</title></head><body>
<h1>Shipping guide</h1>
<h2>Delivery times</h2>
<p>Standard delivery takes 3 to 5 business days. Express delivery takes 1 business day.</p>
<h2>Shipping costs</h2>
<p>Standard delivery is free on orders over 60 EUR. Below that it costs 4.90 EUR.</p>
</body></html>
"""


def make_pdf(path: Path):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(60, 780, "Warranty terms")
    c.setFont("Helvetica-Bold", 14)
    c.drawString(60, 740, "Warranty length")
    c.setFont("Helvetica", 11)
    c.drawString(60, 720, "Garden furniture has a warranty of 2 years from the date of purchase.")
    c.drawString(60, 705, "Electric tools have a warranty of 3 years if registered online.")
    c.showPage()
    c.setFont("Helvetica-Bold", 14)
    c.drawString(60, 780, "How to make a claim")
    c.setFont("Helvetica", 11)
    c.drawString(60, 760, "Send a photo of the fault and the order number to the warranty desk.")
    c.drawString(60, 745, "We reply to every warranty claim within 7 days.")
    c.save()


def make_docx(path: Path):
    from docx import Document

    d = Document()
    d.add_heading("Payment options", 0)
    d.add_heading("Accepted cards", 1)
    d.add_paragraph("We accept Visa, Mastercard and PayPal. Gift cards can be combined with any card.")
    d.add_heading("Invoices", 1)
    d.add_paragraph("A VAT invoice is sent by e-mail together with the order confirmation.")
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text = "Method"
    t.cell(0, 1).text = "Fee"
    t.cell(1, 0).text = "Bank transfer"
    t.cell(1, 1).text = "No fee"
    d.save(str(path))


@pytest.fixture
def docs(tmp_path: Path) -> Path:
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "returns.md").write_text(RETURNS_MD, encoding="utf-8")
    (folder / "shipping.html").write_text(SHIPPING_HTML, encoding="utf-8")
    make_pdf(folder / "warranty.pdf")
    make_docx(folder / "payments.docx")
    return folder


@pytest.fixture
def cfg(tmp_path: Path, docs: Path) -> dict:
    data = {
        "bot_name": "Test bot",
        "company": "Example Shop",
        "docs_dir": "docs",
        "index_dir": "output/index",
        "handoff": {"label": "Contact us", "url": "https://example.com/contact",
                    "topics": [r"\blawyer\b", r"\bsue\b"]},
        "limits": {"per_ip_per_hour": 3, "per_day": 5, "max_question_chars": 200},
        "suggestions": ["How long is the warranty?"],
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return load_config(path)


class FakeLLM:
    """Stands in for Claude: returns canned replies and records what it was sent."""

    def __init__(self, replies=None, stop_reason="end_turn", model="claude-opus-5-5"):
        self.replies = list(replies or [])
        self.stop_reason = stop_reason
        self.model = model
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str, max_tokens: int = 4000) -> Completion:
        self.calls.append((system, user))
        text = self.replies.pop(0) if self.replies else "NO_ANSWER"
        return Completion(text, self.stop_reason, input_tokens=1000, output_tokens=100, model=self.model)


@pytest.fixture
def fake_llm():
    return FakeLLM
