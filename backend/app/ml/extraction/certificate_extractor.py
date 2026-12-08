"""Document-specific extractor for Academic Certificate documents."""

import re

from app.ml.extraction.base import BaseExtractor
from app.ml.extraction.layout_utils import compute_heuristic_confidence, find_source_provenance
from app.ml.extraction.parsers import parse_date
from app.ml.extraction.types import ExtractedFieldItem, ExtractionInput, ExtractionOutput


class CertificateExtractor(BaseExtractor):
    """Hybrid pattern + phrase extractor for academic certificates and transcripts."""

    document_type = "certificate"
    extractor_version = "v1.0"

    def extract(self, doc: ExtractionInput) -> ExtractionOutput:
        text = doc.full_text
        pages = doc.pages
        fields: list[ExtractedFieldItem] = []

        # 1. candidate_name
        cand_match = re.search(
            r"(?:candidate\s*name\s*[:\-]\s*|this\s+is\s+to\s+certify\s+that\s+)([^\n|]+)",
            text,
            re.IGNORECASE,
        )
        if cand_match:
            val = cand_match.group(1).strip().rstrip(".")
            prov = find_source_provenance(val, pages, fallback_snippet=cand_match.group(0))
            fields.append(
                ExtractedFieldItem(
                    field_name="candidate_name",
                    value=val,
                    normalized_value=val,
                    confidence=compute_heuristic_confidence(
                        ocr_confidence=prov.ocr_confidence, match_strength=0.93, has_anchor=True
                    ),
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )

        # 2. institution
        inst_match = re.search(
            r"(?:institution|university|college)\s*[:\-]\s*([^\n|]+)", text, re.IGNORECASE
        )
        if not inst_match:
            inst_match = re.search(
                r"^([^\n]*(?:University|Institute|College|Academy)[^\n]*)$",
                text,
                re.IGNORECASE | re.MULTILINE,
            )
        if inst_match:
            val = inst_match.group(1).strip()
            prov = find_source_provenance(val, pages, fallback_snippet=inst_match.group(0))
            fields.append(
                ExtractedFieldItem(
                    field_name="institution",
                    value=val,
                    normalized_value=val,
                    confidence=compute_heuristic_confidence(
                        ocr_confidence=prov.ocr_confidence, match_strength=0.90, has_anchor=True
                    ),
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )

        # 3. degree
        deg_match = re.search(
            r"(?:degree(?:\s*of)?|program\s*awarded)\s*[:\-]?\s*\n?\s*([^\n|]+)",
            text,
            re.IGNORECASE,
        )
        if deg_match:
            val = deg_match.group(1).strip()
            prov = find_source_provenance(val, pages, fallback_snippet=deg_match.group(0))
            fields.append(
                ExtractedFieldItem(
                    field_name="degree",
                    value=val,
                    normalized_value=val,
                    confidence=compute_heuristic_confidence(
                        ocr_confidence=prov.ocr_confidence, match_strength=0.91, has_anchor=True
                    ),
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )

        # 4. certificate_type
        type_match = re.search(
            r"^(.*(?:certificate|transcript|degree\s+award).*)$",
            text,
            re.IGNORECASE | re.MULTILINE,
        )
        if type_match:
            val = type_match.group(1).strip()
            prov = find_source_provenance(val, pages, fallback_snippet=val)
            fields.append(
                ExtractedFieldItem(
                    field_name="certificate_type",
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

        # 5. registration_number
        reg_match = re.search(
            r"(?:registration\s*(?:no\.?|number)|enrollment\s*id)\s*[:#\-]?\s*([A-Z0-9][A-Z0-9\-/]{2,})",
            text,
            re.IGNORECASE,
        )
        if reg_match:
            val = reg_match.group(1).strip()
            prov = find_source_provenance(val, pages, fallback_snippet=reg_match.group(0))
            fields.append(
                ExtractedFieldItem(
                    field_name="registration_number",
                    value=val,
                    normalized_value=val.upper(),
                    confidence=compute_heuristic_confidence(
                        ocr_confidence=prov.ocr_confidence, match_strength=0.95, has_anchor=True
                    ),
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )

        # 6. grade
        grade_match = re.search(
            r"(?:result\s*/\s*grade|grade|standing|cgpa)\s*[:\-]\s*([^\n|]+)",
            text,
            re.IGNORECASE,
        )
        if grade_match:
            val = grade_match.group(1).strip()
            prov = find_source_provenance(val, pages, fallback_snippet=grade_match.group(0))
            fields.append(
                ExtractedFieldItem(
                    field_name="grade",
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

        # 7. issue_date
        date_match = re.search(
            r"(?:date\s*of\s*issue|issue\s*date|issued\s*on)\s*[:\-]\s*([^\n|]+)",
            text,
            re.IGNORECASE,
        )
        if date_match:
            raw_date = date_match.group(1).strip()
            iso_date = parse_date(raw_date)
            prov = find_source_provenance(raw_date, pages, fallback_snippet=date_match.group(0))
            fields.append(
                ExtractedFieldItem(
                    field_name="issue_date",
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

        return ExtractionOutput(
            document_type=self.document_type,
            extractor_version=self.extractor_version,
            fields=fields,
        )
