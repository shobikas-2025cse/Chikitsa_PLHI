"""Conservative normalization for extracted laboratory values, flags, OCR units, and ranges."""

from __future__ import annotations

import math
import re
from typing import Any

_PLAIN_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")
_COMMA_INT = re.compile(r"^[+-]?\d{1,3}(?:,\d{3})+$")
_ZERO_PERCENT_UNIT = re.compile(r"^0\s*%$")

# Numeric value followed by optional H/L flag and optional unit / OCR '0%' artifact.
_VALUE_WITH_FLAG_AND_UNIT = re.compile(
    r"^\s*(?P<num>[+-]?(?:\d+(?:\.\d*)?|\.\d+))"
    r"(?:\s+[\(\[]?(?P<flag>H|L|High|Low)[\)\]]?)?"
    r"(?:\s+(?P<unit>0\s*%|%))?\s*$",
    re.IGNORECASE,
)
_LEADING_FLAG_WITH_VALUE = re.compile(
    r"^\s*[\(\[]?(?P<flag>H|L)[\)\]]?\s+(?P<num>[+-]?(?:\d+(?:\.\d*)?|\.\d+))"
    r"(?:\s+(?P<unit>0\s*%|%))?\s*$",
    re.IGNORECASE,
)

_TEXTUAL_FINDINGS = {
    "negative": "Negative",
    "not present": "Not Present",
    "absent": "Absent",
    "nil": "Nil",
    "non-reactive": "Non-Reactive",
    "non reactive": "Non-Reactive",
    "positive": "Positive",
    "present": "Present",
    "reactive": "Reactive",
    "trace": "Trace",
    "normal": "Normal",
    "detected": "Detected",
    "not detected": "Not Detected",
    "within normal limits": "Within Normal Limits",
    "within normal limit": "Within Normal Limits",
    "straw-yellow": "Straw-Yellow",
    "straw yellow": "Straw-Yellow",
    "pale yellow": "Pale Yellow",
    "yellow": "Yellow",
    "amber": "Amber",
    "clear": "Clear",
    "turbid": "Turbid",
    "occasional": "Occasional",
    "few": "Few",
    "moderate": "Moderate",
    "many": "Many",
}
_RANGE_READING = re.compile(r"^(\d+(?:\.\d+)?)\s*[-–—]\s*(\d+(?:\.\d+)?)$")

_RANGE_BETWEEN = re.compile(
    r"^\s*(?P<min>[+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*(?:-|–|—|to)\s*(?P<max>[+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*$",
    re.IGNORECASE,
)
_RANGE_UPPER = re.compile(r"^\s*(?:<=|≤|<)\s*(?P<max>[+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*$")
_RANGE_LOWER = re.compile(r"^\s*(?:>=|≥|>)\s*(?P<min>[+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*$")


def _normalize_flag(raw_flag: Any) -> str | None:
    if not isinstance(raw_flag, str):
        return None
    cleaned = raw_flag.strip().upper()
    if cleaned in {"H", "HIGH"}:
        return "H"
    if cleaned in {"L", "LOW"}:
        return "L"
    return raw_flag.strip() or None


def parse_plain_numeric(value: Any) -> float | None:
    """Parse a clean numeric value (including 0 and 0.5); never accept embedded units."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        parsed = float(value)
        return parsed if math.isfinite(parsed) else None
    if not isinstance(value, str):
        return None
    trimmed = value.strip()
    if not trimmed or not _PLAIN_NUMBER.fullmatch(trimmed):
        return None
    parsed = float(trimmed)
    return parsed if math.isfinite(parsed) else None


def normalize_ocr_unit(raw_unit: Any) -> tuple[str | None, str | None]:
    """Normalize known OCR unit artifacts conservatively without altering valid units."""
    if not isinstance(raw_unit, str):
        return None, None
    cleaned = " ".join(raw_unit.strip().split())
    if not cleaned:
        return None, None
    if _ZERO_PERCENT_UNIT.fullmatch(cleaned):
        return "%", "OCR unit '0%' was normalized to '%'; please verify against the original report."
    return cleaned, None


def parse_reference_bounds(raw_range: Any) -> tuple[float | None, float | None]:
    """Conservatively parse numeric min/max bounds from a printed reference range."""
    if not isinstance(raw_range, str):
        return None, None
    cleaned = raw_range.strip()
    if not cleaned:
        return None, None
    if match := _RANGE_BETWEEN.fullmatch(cleaned):
        low = parse_plain_numeric(match.group("min"))
        high = parse_plain_numeric(match.group("max"))
        if low is not None and high is not None and low <= high:
            return low, high
        return None, None
    if match := _RANGE_UPPER.fullmatch(cleaned):
        return None, parse_plain_numeric(match.group("max"))
    if match := _RANGE_LOWER.fullmatch(cleaned):
        return parse_plain_numeric(match.group("min")), None
    return None, None


def normalize_textual_finding(raw_value: Any) -> str | None:
    if not isinstance(raw_value, str):
        return None
    cleaned = " ".join(raw_value.strip().split())
    if not cleaned:
        return None
    if cleaned in _TEXTUAL_FINDINGS or cleaned.casefold() in _TEXTUAL_FINDINGS:
        return _TEXTUAL_FINDINGS[cleaned.casefold()]
    if match := _RANGE_READING.fullmatch(cleaned):
        return f"{match.group(1)} - {match.group(2)}"
    return None


def normalize_lab_result_fields(item: dict[str, Any]) -> dict[str, Any]:
    """Normalize one extracted lab result without altering original evidence_text.

    Separates numeric result values from H/L flags and OCR '0%' unit artifacts,
    handles recognized textual findings (e.g., Negative, Not Present), and parses
    numeric reference bounds when unambiguous.
    """
    updated = dict(item)
    warnings: list[str] = []
    if isinstance(updated.get("normalization_warning"), str) and updated["normalization_warning"].strip():
        warnings.append(updated["normalization_warning"].strip())

    raw_unit = updated.get("unit")
    norm_unit, unit_warning = normalize_ocr_unit(raw_unit)
    if unit_warning:
        warnings.append(unit_warning)

    raw_flag = _normalize_flag(updated.get("flag") or updated.get("status"))
    raw_value = updated.get("result_value")
    needs_review = bool(updated.get("needs_review"))
    review_reason = updated.get("review_reason")
    if isinstance(review_reason, str):
        review_reason = review_reason.strip() or None
    else:
        review_reason = None

    if isinstance(raw_value, (int, float)) and not isinstance(raw_value, bool):
        parsed_num = parse_plain_numeric(raw_value)
        updated["result_value"] = str(raw_value) if parsed_num is not None else None
    elif isinstance(raw_value, str):
        trimmed_val = " ".join(raw_value.strip().split())
        if not trimmed_val or trimmed_val in {"-", "–", "—", "--"}:
            updated["result_value"] = None
        elif parse_plain_numeric(trimmed_val) is not None:
            updated["result_value"] = trimmed_val
        elif _ZERO_PERCENT_UNIT.fullmatch(trimmed_val):
            updated["result_value"] = "0"
            if norm_unit is None:
                norm_unit = "%"
            needs_review = True
            warnings.append("Ambiguous value '0%' was interpreted as 0 %; verify against the original report.")
        elif _COMMA_INT.fullmatch(trimmed_val):
            updated["result_value"] = trimmed_val.replace(",", "")
            needs_review = True
            warnings.append(f"Removed thousands separator from '{trimmed_val}'; verify numeric value.")
        elif match := _VALUE_WITH_FLAG_AND_UNIT.fullmatch(trimmed_val):
            num_str = match.group("num")
            matched_flag = _normalize_flag(match.group("flag"))
            matched_unit = match.group("unit")
            updated["result_value"] = num_str
            if matched_flag:
                if raw_flag is None:
                    raw_flag = matched_flag
                needs_review = True
                warnings.append(f"Separated flag '{matched_flag}' from numeric value '{num_str}'.")
            if matched_unit:
                cleaned_unit, matched_unit_warning = normalize_ocr_unit(matched_unit)
                if norm_unit is None and cleaned_unit:
                    norm_unit = cleaned_unit
                if matched_unit_warning:
                    warnings.append(matched_unit_warning)
                needs_review = True
        elif match := _LEADING_FLAG_WITH_VALUE.fullmatch(trimmed_val):
            num_str = match.group("num")
            matched_flag = _normalize_flag(match.group("flag"))
            matched_unit = match.group("unit")
            updated["result_value"] = num_str
            if matched_flag:
                if raw_flag is None:
                    raw_flag = matched_flag
                needs_review = True
                warnings.append(f"Separated flag '{matched_flag}' from numeric value '{num_str}'.")
            if matched_unit:
                cleaned_unit, matched_unit_warning = normalize_ocr_unit(matched_unit)
                if norm_unit is None and cleaned_unit:
                    norm_unit = cleaned_unit
                if matched_unit_warning:
                    warnings.append(matched_unit_warning)
                needs_review = True
        elif textual := normalize_textual_finding(trimmed_val):
            updated["result_value"] = None
            if raw_flag is None:
                raw_flag = textual
        else:
            # Preserve unrecognized string so review flags it as invalid/non-numeric.
            updated["result_value"] = trimmed_val
            needs_review = True
            if not review_reason:
                review_reason = f"Value '{trimmed_val}' could not be parsed cleanly; please edit before confirming."

    updated["unit"] = norm_unit
    updated["flag"] = raw_flag

    ref_min = updated.get("reference_min")
    ref_max = updated.get("reference_max")
    if ref_min is None and ref_max is None and updated.get("reference_range"):
        parsed_min, parsed_max = parse_reference_bounds(updated.get("reference_range"))
        updated["reference_min"] = parsed_min
        updated["reference_max"] = parsed_max
    else:
        updated.setdefault("reference_min", ref_min)
        updated.setdefault("reference_max", ref_max)

    if warnings:
        needs_review = True
        deduped = list(dict.fromkeys(warnings))
        updated["normalization_warning"] = " ".join(deduped)
        if not review_reason:
            review_reason = updated["normalization_warning"]

    updated["needs_review"] = needs_review
    updated["review_reason"] = review_reason
    return updated
