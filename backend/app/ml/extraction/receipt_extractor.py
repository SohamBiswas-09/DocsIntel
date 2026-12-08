"""Document-specific extractor for Receipt documents (including multi-item line parsing)."""

import re
from typing import Any

from app.ml.extraction.base import BaseExtractor
from app.ml.extraction.layout_utils import compute_heuristic_confidence, find_source_provenance
from app.ml.extraction.parsers import detect_currency, parse_amount, parse_date
from app.ml.extraction.types import ExtractedFieldItem, ExtractionInput, ExtractionOutput

_ITEM_LINE_RE = re.compile(
    r"^(?P<name>[A-Za-z][A-Za-z0-9 &\-/]{1,45}?)\s+"
    r"(?:(?:x|qty\s*[:\-]?)\s*(?P<qty>\d+)\s+)?"
    r"(?:[$€£₹]|INR|USD|Rs\.?)?\s*(?P<price>[0-9]+(?:\.[0-9]{1,2})?)\s*$",
    re.IGNORECASE,
)

_SKIP_ITEM_WORDS = re.compile(
    r"\b(?:subtotal|sub-total|tax|vat|gst|total|grand\s*total|change|cash|visa|upi|paid|balance)\b",
    re.IGNORECASE,
)


class ReceiptExtractor(BaseExtractor):
    """Hybrid regex + line-item parser for retail/POS receipts."""

    document_type = "receipt"
    extractor_version = "v1.0"

    def _extract_items(self, text: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line or _SKIP_ITEM_WORDS.search(line):
                continue
            match = _ITEM_LINE_RE.match(line)
            if not match:
                continue
            name = match.group("name").strip(" -")
            qty = int(match.group("qty")) if match.group("qty") else 1
            price = round(float(match.group("price")), 2)
            items.append({"name": name, "quantity": qty, "price": price})
        return items

    def extract(self, doc: ExtractionInput) -> ExtractionOutput:
        text = doc.full_text
        pages = doc.pages
        fields: list[ExtractedFieldItem] = []

        # 1. merchant_name (explicit label or first header line)
        merchant_match = re.search(r"(?:merchant|store)\s*[:\-]\s*([^\n|]+)", text, re.IGNORECASE)
        if merchant_match:
            val = merchant_match.group(1).strip()
            prov = find_source_provenance(val, pages, fallback_snippet=merchant_match.group(0))
            conf = compute_heuristic_confidence(
                ocr_confidence=prov.ocr_confidence, match_strength=0.92, has_anchor=True
            )
        else:
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            val = lines[0] if lines else ""
            if val.lower().startswith("pos till slip - "):
                val = val[len("pos till slip - ") :].strip()
            prov = find_source_provenance(val, pages, fallback_snippet=val)
            conf = compute_heuristic_confidence(
                ocr_confidence=prov.ocr_confidence, match_strength=0.76, has_anchor=False
            )
        if val:
            fields.append(
                ExtractedFieldItem(
                    field_name="merchant_name",
                    value=val,
                    normalized_value=val,
                    confidence=conf,
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )

        # 2. receipt_number
        rcpt_match = re.search(
            r"(?:receipt\s*(?:no\.?|number|#)|txn\s*id)\s*[:#\-]?\s*([A-Z0-9][A-Z0-9\-]{2,})",
            text,
            re.IGNORECASE,
        )
        if rcpt_match:
            val = rcpt_match.group(1).strip()
            prov = find_source_provenance(val, pages, fallback_snippet=rcpt_match.group(0))
            fields.append(
                ExtractedFieldItem(
                    field_name="receipt_number",
                    value=val,
                    normalized_value=val.upper(),
                    confidence=compute_heuristic_confidence(
                        ocr_confidence=prov.ocr_confidence, match_strength=0.94, has_anchor=True
                    ),
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )

        # 3. transaction_date
        date_match = re.search(
            r"(?:transaction\s*date|date)\s*[:\-]\s*([^\n|]+)", text, re.IGNORECASE
        )
        if date_match:
            raw_date = date_match.group(1).strip()
            iso_date = parse_date(raw_date)
            prov = find_source_provenance(raw_date, pages, fallback_snippet=date_match.group(0))
            fields.append(
                ExtractedFieldItem(
                    field_name="transaction_date",
                    value=iso_date or raw_date,
                    normalized_value=iso_date,
                    confidence=compute_heuristic_confidence(
                        ocr_confidence=prov.ocr_confidence,
                        match_strength=0.93 if iso_date else 0.65,
                        has_anchor=True,
                    ),
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )

        # 4. Line items
        items = self._extract_items(text)
        if items:
            first_item = items[0]["name"]
            prov = find_source_provenance(first_item, pages, fallback_snippet=first_item)
            fields.append(
                ExtractedFieldItem(
                    field_name="items",
                    value=items,
                    normalized_value=f"{len(items)} items",
                    confidence=compute_heuristic_confidence(
                        ocr_confidence=prov.ocr_confidence, match_strength=0.86, has_anchor=False
                    ),
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )

        # 5. subtotal, tax, total_amount
        for field_name, pattern in (
            ("subtotal", r"\bsub[\s\-]?total\s*[:\-]?\s*([^\n|]+)"),
            ("tax", r"\b(?:vat|gst|tax)\s*[:\-]?\s*([^\n|]+)"),
            (
                "total_amount",
                r"(?<!sub)(?<!sub-)(?<!sub )\b(?:grand\s*total|total\s*paid|total)\b"
                r"\s*[:\-]?\s*([^\n|]+)",
            ),
        ):
            for match in re.finditer(pattern, text, re.IGNORECASE):
                raw_amt = match.group(1).strip()
                parsed = parse_amount(raw_amt)
                if parsed is not None:
                    prov = find_source_provenance(raw_amt, pages, fallback_snippet=match.group(0))
                    fields.append(
                        ExtractedFieldItem(
                            field_name=field_name,
                            value=parsed,
                            normalized_value=f"{parsed:.2f}",
                            confidence=compute_heuristic_confidence(
                                ocr_confidence=prov.ocr_confidence,
                                match_strength=0.94,
                                has_anchor=True,
                            ),
                            source_text=prov.source_text,
                            source_bbox=prov.source_bbox,
                            source_page=prov.source_page,
                        )
                    )
                    break

        # 6. currency
        currency = detect_currency(text)
        if currency:
            prov = find_source_provenance(currency, pages, fallback_snippet=currency)
            fields.append(
                ExtractedFieldItem(
                    field_name="currency",
                    value=currency,
                    normalized_value=currency,
                    confidence=compute_heuristic_confidence(
                        ocr_confidence=prov.ocr_confidence, match_strength=0.90, has_anchor=True
                    ),
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )

        # 7. payment_method
        pay_match = re.search(
            r"(?:payment\s*method|paid\s*(?:via|by)|tendered\s*via)\s*[:\-]?\s*([^\n.|]+)",
            text,
            re.IGNORECASE,
        )
        if pay_match:
            val = pay_match.group(1).strip()
            prov = find_source_provenance(val, pages, fallback_snippet=pay_match.group(0))
            fields.append(
                ExtractedFieldItem(
                    field_name="payment_method",
                    value=val,
                    normalized_value=val.upper(),
                    confidence=compute_heuristic_confidence(
                        ocr_confidence=prov.ocr_confidence, match_strength=0.90, has_anchor=True
                    ),
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )

        return ExtractionOutput(
            document_type=self.document_type,
            extractor_version=self.extractor_version,
            fields=fields,
        )
