"""OCR layout helpers, source provenance matching, and heuristic confidence scoring."""

import re
from dataclasses import dataclass

from app.ml.extraction.types import PageOCRData


@dataclass(frozen=True)
class SourceMatch:
    """Matched OCR source text, bounding box, page number, and token confidence."""

    source_text: str | None
    source_bbox: list[float] | None
    source_page: int | None
    ocr_confidence: float


def find_source_provenance(
    needle: str | None,
    pages: list[PageOCRData],
    *,
    fallback_snippet: str | None = None,
) -> SourceMatch:
    """Locate the OCR token whose text contains the extracted value for explainability."""
    search_terms = [
        str(term).strip().lower()
        for term in (needle, fallback_snippet)
        if term is not None and str(term).strip()
    ]
    if not search_terms or not pages:
        return SourceMatch(
            source_text=fallback_snippet or needle,
            source_bbox=None,
            source_page=1 if pages else None,
            ocr_confidence=0.85,
        )

    for page in pages:
        for token in page.tokens:
            tok_text = str(token.get("text", "")).strip()
            tok_lower = tok_text.lower()
            for term in search_terms:
                if term in tok_lower or (len(tok_lower) >= 4 and tok_lower in term):
                    bbox = token.get("bbox")
                    conf = float(token.get("confidence", 0.85))
                    return SourceMatch(
                        source_text=tok_text,
                        source_bbox=[float(v) for v in bbox] if isinstance(bbox, list) else None,
                        source_page=page.page_number,
                        ocr_confidence=conf,
                    )

    return SourceMatch(
        source_text=fallback_snippet or needle,
        source_bbox=None,
        source_page=pages[0].page_number,
        ocr_confidence=0.80,
    )


def find_value_right_of_label(
    label_regex: str,
    pages: list[PageOCRData],
    *,
    y_tolerance: float = 18.0,
) -> tuple[str, SourceMatch] | None:
    """Layout-aware lookup: locate a token immediately to the right of a label bbox."""
    pattern = re.compile(label_regex, re.IGNORECASE)
    for page in pages:
        tokens = page.tokens
        for idx, tok in enumerate(tokens):
            tok_text = str(tok.get("text", "")).strip()
            bbox = tok.get("bbox")
            if not bbox or len(bbox) != 4 or not pattern.search(tok_text):
                continue

            # If label and value are inside the same OCR token (e.g. "Invoice No: INV-1042")
            if ":" in tok_text:
                after_colon = tok_text.split(":", 1)[1].strip()
                if after_colon:
                    return after_colon, SourceMatch(
                        source_text=tok_text,
                        source_bbox=[float(v) for v in bbox],
                        source_page=page.page_number,
                        ocr_confidence=float(tok.get("confidence", 0.85)),
                    )

            # Otherwise look for nearest token to the right on the same horizontal band
            label_y_center = (float(bbox[1]) + float(bbox[3])) / 2.0
            label_x_right = float(bbox[2])
            best_candidate: tuple[float, dict] | None = None

            for other_idx, other in enumerate(tokens):
                if other_idx == idx:
                    continue
                obbox = other.get("bbox")
                if not obbox or len(obbox) != 4:
                    continue
                other_y_center = (float(obbox[1]) + float(obbox[3])) / 2.0
                other_x_left = float(obbox[0])
                if abs(other_y_center - label_y_center) <= y_tolerance and other_x_left >= (
                    label_x_right - 10.0
                ):
                    dist = other_x_left - label_x_right
                    if best_candidate is None or dist < best_candidate[0]:
                        best_candidate = (dist, other)

            if best_candidate is not None:
                cand_tok = best_candidate[1]
                cand_text = str(cand_tok.get("text", "")).strip()
                if cand_text:
                    return cand_text, SourceMatch(
                        source_text=f"{tok_text} {cand_text}",
                        source_bbox=[float(v) for v in cand_tok["bbox"]],
                        source_page=page.page_number,
                        ocr_confidence=float(cand_tok.get("confidence", 0.85)),
                    )
    return None


def compute_heuristic_confidence(
    *,
    ocr_confidence: float,
    match_strength: float,
    has_anchor: bool = True,
) -> float:
    """Compute a transparent heuristic confidence score in [0.0, 1.0].

    Explicitly NOT a calibrated probability: combines OCR token confidence (50%),
    extraction pattern strength (35%), and contextual anchor presence (15%).
    """
    ocr_clamped = max(0.0, min(1.0, ocr_confidence))
    match_clamped = max(0.0, min(1.0, match_strength))
    anchor_bonus = 1.0 if has_anchor else 0.45
    score = (0.50 * ocr_clamped) + (0.35 * match_clamped) + (0.15 * anchor_bonus)
    return round(max(0.0, min(1.0, score)), 4)
