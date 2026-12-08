"""Document-specific extractor for Resume / CV documents."""

import re
from typing import Any

from app.ml.extraction.base import BaseExtractor
from app.ml.extraction.layout_utils import compute_heuristic_confidence, find_source_provenance
from app.ml.extraction.parsers import extract_email, extract_phone
from app.ml.extraction.types import ExtractedFieldItem, ExtractionInput, ExtractionOutput

_SECTION_HEADERS = (
    "SUMMARY",
    "OBJECTIVE",
    "EDUCATION",
    "ACADEMIC BACKGROUND",
    "SKILLS",
    "TECHNICAL STACK",
    "EXPERIENCE",
    "WORK HISTORY",
    "PROJECTS",
    "KEY PROJECTS",
    "CERTIFICATIONS",
)


def _extract_section_lines(text: str, headers: tuple[str, ...]) -> list[str]:
    """Extract lines under matching resume section headers until the next section header."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    header_set = {h.upper() for h in _SECTION_HEADERS}
    target_set = {h.upper() for h in headers}

    collected: list[str] = []
    in_section = False
    for line in lines:
        upper_clean = line.rstrip(":").upper()
        # Handle inline header like "Technical Stack: Python, FastAPI"
        matched_inline = False
        for target in target_set:
            if upper_clean.startswith(f"{target}:"):
                after = line.split(":", 1)[1].strip()
                if after:
                    collected.append(after)
                in_section = True
                matched_inline = True
                break
        if matched_inline:
            continue

        if upper_clean in target_set:
            in_section = True
            continue
        if in_section and upper_clean in header_set:
            break
        if in_section:
            collected.append(line.lstrip("-•* ").strip())
    return collected


class ResumeExtractor(BaseExtractor):
    """Section-aware + regex extractor for resumes and CVs."""

    document_type = "resume"
    extractor_version = "v1.0"

    def _parse_education(self, lines: list[str]) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        for line in lines:
            year_match = re.search(r"\b(19\d{2}|20\d{2})\b", line)
            year = int(year_match.group(1)) if year_match else None
            parts = [p.strip() for p in re.split(r",|\|", line) if p.strip()]
            degree = parts[0] if parts else line
            institution = parts[1] if len(parts) > 1 else ""
            if year_match and institution:
                institution = re.sub(r"\(?\b(?:19|20)\d{2}\b\)?", "", institution).strip(" -")
            entries.append({"degree": degree, "institution": institution, "year": year})
        return entries

    def extract(self, doc: ExtractionInput) -> ExtractionOutput:
        text = doc.full_text
        pages = doc.pages
        fields: list[ExtractedFieldItem] = []

        # 1. name (first non-empty line, stripping "CURRICULUM VITAE -" prefix)
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        if lines:
            first = re.sub(r"^(?:curriculum\s+vitae|resume)\s*[:\-]\s*", "", lines[0], flags=re.I)
            name = first.strip()
            if name and "@" not in name:
                prov = find_source_provenance(name, pages, fallback_snippet=lines[0])
                fields.append(
                    ExtractedFieldItem(
                        field_name="name",
                        value=name,
                        normalized_value=name,
                        confidence=compute_heuristic_confidence(
                            ocr_confidence=prov.ocr_confidence,
                            match_strength=0.82,
                            has_anchor=False,
                        ),
                        source_text=prov.source_text,
                        source_bbox=prov.source_bbox,
                        source_page=prov.source_page,
                    )
                )

        # 2. email
        email = extract_email(text)
        if email:
            prov = find_source_provenance(email, pages, fallback_snippet=email)
            fields.append(
                ExtractedFieldItem(
                    field_name="email",
                    value=email,
                    normalized_value=email.lower(),
                    confidence=compute_heuristic_confidence(
                        ocr_confidence=prov.ocr_confidence, match_strength=0.98, has_anchor=True
                    ),
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )

        # 3. phone
        phone = extract_phone(text)
        if phone:
            prov = find_source_provenance(phone, pages, fallback_snippet=phone)
            fields.append(
                ExtractedFieldItem(
                    field_name="phone",
                    value=phone,
                    normalized_value=re.sub(r"[^\d+]", "", phone),
                    confidence=compute_heuristic_confidence(
                        ocr_confidence=prov.ocr_confidence, match_strength=0.94, has_anchor=True
                    ),
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )

        # 4. location
        loc_match = re.search(r"(?:location|city|address)\s*[:\-]\s*([^\n|]+)", text, re.IGNORECASE)
        if loc_match:
            loc = loc_match.group(1).strip()
            prov = find_source_provenance(loc, pages, fallback_snippet=loc_match.group(0))
            fields.append(
                ExtractedFieldItem(
                    field_name="location",
                    value=loc,
                    normalized_value=loc,
                    confidence=compute_heuristic_confidence(
                        ocr_confidence=prov.ocr_confidence, match_strength=0.90, has_anchor=True
                    ),
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )

        # 5. education
        edu_lines = _extract_section_lines(text, ("EDUCATION", "ACADEMIC BACKGROUND"))
        if edu_lines:
            edu_entries = self._parse_education(edu_lines)
            prov = find_source_provenance(edu_lines[0], pages, fallback_snippet=edu_lines[0])
            fields.append(
                ExtractedFieldItem(
                    field_name="education",
                    value=edu_entries,
                    normalized_value=f"{len(edu_entries)} entries",
                    confidence=compute_heuristic_confidence(
                        ocr_confidence=prov.ocr_confidence, match_strength=0.88, has_anchor=True
                    ),
                    source_text=prov.source_text,
                    source_bbox=prov.source_bbox,
                    source_page=prov.source_page,
                )
            )

        # 6. skills
        skill_lines = _extract_section_lines(text, ("SKILLS", "TECHNICAL STACK"))
        if skill_lines:
            skills = [s.strip() for ln in skill_lines for s in re.split(r"[,;|/]", ln) if s.strip()]
            if skills:
                prov = find_source_provenance(skills[0], pages, fallback_snippet=skill_lines[0])
                fields.append(
                    ExtractedFieldItem(
                        field_name="skills",
                        value=skills,
                        normalized_value=", ".join(skills),
                        confidence=compute_heuristic_confidence(
                            ocr_confidence=prov.ocr_confidence, match_strength=0.92, has_anchor=True
                        ),
                        source_text=prov.source_text,
                        source_bbox=prov.source_bbox,
                        source_page=prov.source_page,
                    )
                )

        # 7. experience, projects, certifications
        for field_name, headers in (
            ("experience", ("EXPERIENCE", "WORK HISTORY")),
            ("projects", ("PROJECTS", "KEY PROJECTS")),
            ("certifications", ("CERTIFICATIONS",)),
        ):
            sec_lines = _extract_section_lines(text, headers)
            if sec_lines:
                prov = find_source_provenance(sec_lines[0], pages, fallback_snippet=sec_lines[0])
                fields.append(
                    ExtractedFieldItem(
                        field_name=field_name,
                        value=sec_lines,
                        normalized_value=f"{len(sec_lines)} entries",
                        confidence=compute_heuristic_confidence(
                            ocr_confidence=prov.ocr_confidence, match_strength=0.86, has_anchor=True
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
