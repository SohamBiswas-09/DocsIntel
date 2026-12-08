"""Document-specific extractor for Invoice documents."""

import re

from app.ml.extraction.base import BaseExtractor
from app.ml.extraction.layout_utils import (
    compute_heuristic_confidence,
    find_source_provenance,
    find_value_right_of_label,
)
from app.ml.extraction.parsers import detect_currency, parse_amount, parse_date
from app.ml.extraction.types import ExtractedFieldItem, ExtractionInput, ExtractionOutput


class InvoiceExtractor(BaseExtractor):
    """Hybrid regex + layout-aware extractor for invoices."""

    document_type = "invoice"
    extractor_version = "v1.0"

    def _extract_labeled_line(self, text: str, pattern: str) -> tuple[str, str] | None:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if not match:
            return None
        val = match.group(1).strip().rstrip("|").strip()
        if not val:
            return None
        return val, match.group(0).strip()

    def extract(self, doc: ExtractionInput) -> ExtractionOutput:
        text = doc.full_text
        pages = doc.pages
        fields: list[ExtractedFieldItem] = []

        # 1. vendor_name (explicit label or top non-header line)
        vendor_match = self._extract_labeled_line(
            text, r"(?:vendor|from|supplier|company)\s*[:\-]\s*([^\n|]+)"
        )
        if vendor_match:
            val, snippet = vendor_match
            prov = find_source_provenance(val, pages, fallback_snippet=snippet)
            fields.append(
                ExtractedFieldItem(
                    field_name="vendor_name",
                    value=val,
                    normalized_value=val,
                    confidence=compute_heuristic_confidence(
                        ocr_confidence=prov.ocr_confidence, match_strength=0.92, has_anchor=True
                    ),
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )
        else:
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            for ln in lines[:3]:
                if not re.search(r"^(?:tax\s+)?invoice$|^billing|^statement", ln, re.IGNORECASE):
                    prov = find_source_provenance(ln, pages, fallback_snippet=ln)
                    fields.append(
                        ExtractedFieldItem(
                            field_name="vendor_name",
                            value=ln,
                            normalized_value=ln,
                            confidence=compute_heuristic_confidence(
                                ocr_confidence=prov.ocr_confidence,
                                match_strength=0.72,
                                has_anchor=False,
                            ),
                            source_text=prov.source_text,
                            source_bbox=prov.source_bbox,
                            source_page=prov.source_page,
                        )
                    )
                    break

        # 2. invoice_number (regex or spatial right-of-label)
        inv_match = self._extract_labeled_line(
            text,
            r"(?:invoice\s*(?:no\.?|number|#)|ref\s*no\.?)\s*[:#\-]?\s*([A-Z0-9][A-Z0-9\-/]{2,})",
        )
        if inv_match:
            val, snippet = inv_match
            prov = find_source_provenance(val, pages, fallback_snippet=snippet)
            fields.append(
                ExtractedFieldItem(
                    field_name="invoice_number",
                    value=val,
                    normalized_value=val.upper(),
                    confidence=compute_heuristic_confidence(
                        ocr_confidence=prov.ocr_confidence, match_strength=0.96, has_anchor=True
                    ),
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )
        else:
            spatial = find_value_right_of_label(r"invoice\s*(?:no|number|#)", pages)
            if spatial:
                val, prov = spatial
                fields.append(
                    ExtractedFieldItem(
                        field_name="invoice_number",
                        value=val,
                        normalized_value=val.upper(),
                        confidence=compute_heuristic_confidence(
                            ocr_confidence=prov.ocr_confidence,
                            match_strength=0.88,
                            has_anchor=True,
                        ),
                        source_text=prov.source_text,
                        source_bbox=prov.source_bbox,
                        source_page=prov.source_page,
                    )
                )

        # 3. invoice_date & due_date
        for field_name, pattern in (
            ("invoice_date", r"(?:invoice\s*date|issued(?:\s*date)?)\s*[:\-]\s*([^\n|]+)"),
            ("due_date", r"(?:due\s*date|payment\s*due)\s*[:\-]\s*([^\n|]+)"),
        ):
            found = self._extract_labeled_line(text, pattern)
            if found:
                raw_date, snippet = found
                iso_date = parse_date(raw_date)
                prov = find_source_provenance(raw_date, pages, fallback_snippet=snippet)
                fields.append(
                    ExtractedFieldItem(
                        field_name=field_name,
                        value=iso_date or raw_date,
                        normalized_value=iso_date,
                        confidence=compute_heuristic_confidence(
                            ocr_confidence=prov.ocr_confidence,
                            match_strength=0.94 if iso_date else 0.65,
                            has_anchor=True,
                        ),
                        source_text=prov.source_text,
                        source_bbox=prov.source_bbox,
                        source_page=prov.source_page,
                    )
                )

        # 4. Amounts: subtotal, tax_amount, total_amount
        amount_specs = (
            ("subtotal", r"\b(?:net\s*)?sub[\s\-]?total\s*[:\-]?\s*([^\n|]+)"),
            (
                "tax_amount",
                r"\b(?:gst\s*|vat\s*|sales\s*)?tax(?:\s*amount)?(?:\s*\([^)]+\))?\s*[:\-]\s*([^\n|]+)",
            ),
            (
                "total_amount",
                r"(?<!sub)(?<!sub-)(?<!sub )\b(?:grand\s*total|total\s*amount(?:\s*due)?"
                r"|balance\s*payable|amount\s*due)\s*[:\-]?\s*([^\n|]+)",
            ),
        )
        for field_name, pattern in amount_specs:
            for match in re.finditer(pattern, text, re.IGNORECASE | re.MULTILINE):
                raw_amt = match.group(1).strip().rstrip("|").strip()
                parsed = parse_amount(raw_amt)
                if parsed is not None:
                    prov = find_source_provenance(
                        raw_amt, pages, fallback_snippet=match.group(0).strip()
                    )
                    fields.append(
                        ExtractedFieldItem(
                            field_name=field_name,
                            value=parsed,
                            normalized_value=f"{parsed:.2f}",
                            confidence=compute_heuristic_confidence(
                                ocr_confidence=prov.ocr_confidence,
                                match_strength=0.95,
                                has_anchor=True,
                            ),
                            source_text=prov.source_text,
                            source_bbox=prov.source_bbox,
                            source_page=prov.source_page,
                        )
                    )
                    break

        # 5. currency
        currency = detect_currency(text)
        if currency:
            prov = find_source_provenance(currency, pages, fallback_snippet=currency)
            fields.append(
                ExtractedFieldItem(
                    field_name="currency",
                    value=currency,
                    normalized_value=currency,
                    confidence=compute_heuristic_confidence(
                        ocr_confidence=prov.ocr_confidence, match_strength=0.92, has_anchor=True
                    ),
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )

        # 6. Optional fields: customer_name, customer_address, payment_terms
        optional_specs = (
            ("customer_name", r"(?:bill\s*to|customer(?:\s*name)?|client)\s*[:\-]\s*([^\n|]+)"),
            (
                "customer_address",
                r"(?:customer\s*address|billing\s*address|address)\s*[:\-]\s*([^\n|]+)",
            ),
            ("payment_terms", r"(?:payment\s*terms|terms)\s*[:\-]\s*([^\n|]+)"),
        )
        for field_name, pattern in optional_specs:
            found = self._extract_labeled_line(text, pattern)
            if found:
                val, snippet = found
                prov = find_source_provenance(val, pages, fallback_snippet=snippet)
                fields.append(
                    ExtractedFieldItem(
                        field_name=field_name,
                        value=val,
                        normalized_value=val,
                        confidence=compute_heuristic_confidence(
                            ocr_confidence=prov.ocr_confidence, match_strength=0.88, has_anchor=True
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
