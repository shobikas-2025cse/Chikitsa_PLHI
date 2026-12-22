"""Controlled clinical analyte synonym normalization and validated unit conversions."""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
import unicodedata


@dataclass(frozen=True)
class AnalyteDefinition:
    analyte_id: str
    display_name: str
    measurement_type: str
    canonical_unit: str | None


@dataclass(frozen=True)
class ConversionOutcome:
    value: float | None
    unit: str | None
    compatible: bool
    converted: bool
    reason: str | None = None


_ANALYTES: tuple[AnalyteDefinition, ...] = (
    AnalyteDefinition("hemoglobin", "Haemoglobin", "mass_concentration", "g/dL"),
    AnalyteDefinition("rbc_count", "RBC Count", "cell_count_millions", "million/cu mm"),
    AnalyteDefinition("wbc_count", "WBC Count", "cell_count", "cells/cu mm"),
    AnalyteDefinition("platelet_count", "Platelet Count", "cell_count", "cells/cu mm"),
    AnalyteDefinition("hematocrit", "Hematocrit (HCT / PCV)", "percentage", "%"),
    AnalyteDefinition("mcv", "Mean Corpuscular Volume (MCV)", "volume", "fL"),
    AnalyteDefinition("mch", "Mean Corpuscular Hemoglobin (MCH)", "mass", "pg"),
    AnalyteDefinition("mchc", "Mean Corpuscular Hemoglobin Conc. (MCHC)", "mass_concentration", "g/dL"),
    AnalyteDefinition("rdw", "Red Cell Distribution Width (RDW)", "percentage", "%"),
    AnalyteDefinition("mpv", "Mean Platelet Volume (MPV)", "volume", "fL"),
    AnalyteDefinition("plateletcrit", "Plateletcrit (PCT)", "percentage", "%"),
    AnalyteDefinition("reticulocyte_percent", "Reticulocyte (%)", "percentage", "%"),
    AnalyteDefinition("neutrophils_percent", "Neutrophils (%)", "percentage", "%"),
    AnalyteDefinition("lymphocytes_percent", "Lymphocytes (%)", "percentage", "%"),
    AnalyteDefinition("monocytes_percent", "Monocytes (%)", "percentage", "%"),
    AnalyteDefinition("eosinophils_percent", "Eosinophils (%)", "percentage", "%"),
    AnalyteDefinition("basophils_percent", "Basophils (%)", "percentage", "%"),
    AnalyteDefinition("neutrophils_absolute", "Neutrophils (Abs Count)", "cell_count", "cells/cu mm"),
    AnalyteDefinition("lymphocytes_absolute", "Lymphocytes (Abs Count)", "cell_count", "cells/cu mm"),
    AnalyteDefinition("monocytes_absolute", "Monocytes (Abs Count)", "cell_count", "cells/cu mm"),
    AnalyteDefinition("eosinophils_absolute", "Eosinophils (Abs Count)", "cell_count", "cells/cu mm"),
    AnalyteDefinition("glucose_fasting", "Fasting Blood Glucose", "glucose_concentration", "mg/dL"),
    AnalyteDefinition("glucose_random", "Blood Glucose", "glucose_concentration", "mg/dL"),
    AnalyteDefinition("hba1c", "HbA1c", "percentage", "%"),
    AnalyteDefinition("total_cholesterol", "Total Cholesterol", "cholesterol_concentration", "mg/dL"),
    AnalyteDefinition("ldl_cholesterol", "LDL Cholesterol", "cholesterol_concentration", "mg/dL"),
    AnalyteDefinition("hdl_cholesterol", "HDL Cholesterol", "cholesterol_concentration", "mg/dL"),
    AnalyteDefinition("triglycerides", "Triglycerides", "triglyceride_concentration", "mg/dL"),
    AnalyteDefinition("creatinine", "Serum Creatinine", "creatinine_concentration", "mg/dL"),
    AnalyteDefinition("bun", "Blood Urea Nitrogen (BUN)", "urea_concentration", "mg/dL"),
    AnalyteDefinition("sodium", "Sodium", "electrolyte", "mmol/L"),
    AnalyteDefinition("potassium", "Potassium", "electrolyte", "mmol/L"),
    AnalyteDefinition("calcium", "Calcium", "calcium_concentration", "mg/dL"),
    AnalyteDefinition("tsh", "TSH", "hormone_mIU", "mIU/L"),
    AnalyteDefinition("esr", "ESR", "rate", "mm/hr"),
)

ANALYTE_BY_ID: dict[str, AnalyteDefinition] = {item.analyte_id: item for item in _ANALYTES}

_ANALYTE_ALIASES: dict[str, str] = {
    "hb": "hemoglobin",
    "hgb": "hemoglobin",
    "haemoglobin": "hemoglobin",
    "hemoglobin": "hemoglobin",
    "rbc": "rbc_count",
    "rbc count": "rbc_count",
    "total rbc": "rbc_count",
    "total r b c": "rbc_count",
    "total rbc count": "rbc_count",
    "red blood cells": "rbc_count",
    "red blood cell": "rbc_count",
    "red blood cell count": "rbc_count",
    "wbc": "wbc_count",
    "wbc count": "wbc_count",
    "total wbc": "wbc_count",
    "total wbc count": "wbc_count",
    "total wbc count tlc": "wbc_count",
    "tlc": "wbc_count",
    "total leucocyte count": "wbc_count",
    "total leukocyte count": "wbc_count",
    "white blood cells": "wbc_count",
    "white blood cell": "wbc_count",
    "white blood cell count": "wbc_count",
    "plt": "platelet_count",
    "platelet plt": "platelet_count",
    "platelet count plt": "platelet_count",
    "platelet": "platelet_count",
    "platelets": "platelet_count",
    "platelet count": "platelet_count",
    "hct": "hematocrit",
    "haematocrit": "hematocrit",
    "hematocrit": "hematocrit",
    "haematocrit hct": "hematocrit",
    "hematocrit hct": "hematocrit",
    "pcv": "hematocrit",
    "packed cell volume": "hematocrit",
    "mcv": "mcv",
    "mean cell volume": "mcv",
    "mean cell volume mcv": "mcv",
    "mean corpuscular volume": "mcv",
    "mch": "mch",
    "mean cell haemoglobin mch": "mch",
    "mean cell hemoglobin mch": "mch",
    "mean corpuscular haemoglobin": "mch",
    "mean corpuscular hemoglobin": "mch",
    "mchc": "mchc",
    "mean cell haemoglobin conc mchc": "mchc",
    "mean cell hemoglobin conc mchc": "mchc",
    "mean corpuscular haemoglobin concentration": "mchc",
    "mean corpuscular hemoglobin concentration": "mchc",
    "rdw": "rdw",
    "rdw cv": "rdw",
    "red cell distribution width": "rdw",
    "red cell distribution width rdw": "rdw",
    "mpv": "mpv",
    "mean platelet volume": "mpv",
    "mean platelet volume mpv": "mpv",
    "plateletecrit": "plateletcrit",
    "plateletcrit": "plateletcrit",
    "reticulocyte": "reticulocyte_percent",
    "reticulocytes": "reticulocyte_percent",
    "reticulocyte count": "reticulocyte_percent",
    "neutrophils": "neutrophils_percent",
    "neutrophil": "neutrophils_percent",
    "neutrophil percent": "neutrophils_percent",
    "neutrophil percentage": "neutrophils_percent",
    "neutrophils percentage": "neutrophils_percent",
    "lymphocytes": "lymphocytes_percent",
    "lymphocyte": "lymphocytes_percent",
    "lymphocyte percent": "lymphocytes_percent",
    "lymphocyte percentage": "lymphocytes_percent",
    "lymphocytes percentage": "lymphocytes_percent",
    "monocytes": "monocytes_percent",
    "monocyte": "monocytes_percent",
    "monocyte percent": "monocytes_percent",
    "monocyte percentage": "monocytes_percent",
    "monocytes percentage": "monocytes_percent",
    "eosinophils": "eosinophils_percent",
    "eosinophil": "eosinophils_percent",
    "eosinophil percent": "eosinophils_percent",
    "eosinophil percentage": "eosinophils_percent",
    "eosinophils percentage": "eosinophils_percent",
    "basophils": "basophils_percent",
    "basophil": "basophils_percent",
    "basophil percent": "basophils_percent",
    "basophil percentage": "basophils_percent",
    "basophils percentage": "basophils_percent",
    "neutrophils abs count": "neutrophils_absolute",
    "absolute neutrophil count": "neutrophils_absolute",
    "anc": "neutrophils_absolute",
    "lymphocytes abs count": "lymphocytes_absolute",
    "absolute lymphocyte count": "lymphocytes_absolute",
    "alc": "lymphocytes_absolute",
    "monocytes abs count": "monocytes_absolute",
    "absolute monocyte count": "monocytes_absolute",
    "eosinophils abs count": "eosinophils_absolute",
    "absolute eosinophil count": "eosinophils_absolute",
    "aec": "eosinophils_absolute",
    "fasting blood glucose": "glucose_fasting",
    "fasting glucose": "glucose_fasting",
    "fbs": "glucose_fasting",
    "glucose": "glucose_random",
    "blood glucose": "glucose_random",
    "random blood sugar": "glucose_random",
    "rbs": "glucose_random",
    "hba1c": "hba1c",
    "glycated hemoglobin": "hba1c",
    "glycated haemoglobin": "hba1c",
    "total cholesterol": "total_cholesterol",
    "cholesterol total": "total_cholesterol",
    "ldl": "ldl_cholesterol",
    "ldl cholesterol": "ldl_cholesterol",
    "hdl": "hdl_cholesterol",
    "hdl cholesterol": "hdl_cholesterol",
    "triglycerides": "triglycerides",
    "serum triglycerides": "triglycerides",
    "creatinine": "creatinine",
    "serum creatinine": "creatinine",
    "bun": "bun",
    "blood urea nitrogen": "bun",
    "sodium": "sodium",
    "serum sodium": "sodium",
    "na": "sodium",
    "potassium": "potassium",
    "serum potassium": "potassium",
    "k": "potassium",
    "calcium": "calcium",
    "serum calcium": "calcium",
    "tsh": "tsh",
    "thyroid stimulating hormone": "tsh",
    "esr": "esr",
    "erythrocyte sedimentation rate": "esr",
}


def normalize_token(value: str | None) -> str:
    if not isinstance(value, str):
        return ""
    normalized = unicodedata.normalize("NFKD", value)
    normalized = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return " ".join(re.findall(r"[\w]+", normalized.casefold(), flags=re.UNICODE))


def normalize_analyte_identity(raw_name: str | None) -> AnalyteDefinition:
    """Map an original test name to a conservative canonical analyte definition."""
    token = normalize_token(raw_name)
    if not token:
        return AnalyteDefinition("unknown", "Unnamed test", "unknown", None)
    analyte_id = _ANALYTE_ALIASES.get(token)
    if analyte_id and analyte_id in ANALYTE_BY_ID:
        return ANALYTE_BY_ID[analyte_id]
    cleaned = " ".join(str(raw_name or "").split()) or "Unnamed test"
    return AnalyteDefinition(
        analyte_id=f"custom:{token}",
        display_name=cleaned,
        measurement_type="custom",
        canonical_unit=None,
    )


def normalize_unit_token(raw_unit: str | None) -> str | None:
    """Normalize unit formatting carefully while preserving meaningful case."""
    if not isinstance(raw_unit, str) or not raw_unit.strip():
        return None
    cleaned = raw_unit.strip().replace("μ", "u").replace("µ", "u")
    cleaned = re.sub(r"\s+", "", cleaned)
    return cleaned or None


# (analyte_id_or_measurement_type, normalized_unit_lower) -> (canonical_family_unit, multiplier_to_base)
_UNIT_FACTORS_BY_TYPE: dict[str, dict[str, tuple[str, float]]] = {
    "mass_concentration": {
        "g/dl": ("g/dL", 1.0),
        "gm/dl": ("g/dL", 1.0),
        "g/100ml": ("g/dL", 1.0),
        "g/l": ("g/dL", 0.1),
        "gm/l": ("g/dL", 0.1),
    },
    "cell_count_millions": {
        "millions/cumm": ("million/cu mm", 1.0),
        "millions/cu.mm": ("million/cu mm", 1.0),
        "millions/cu": ("million/cu mm", 1.0),
        "mil/cumm": ("million/cu mm", 1.0),
        "mill/cumm": ("million/cu mm", 1.0),
        "million/cumm": ("million/cu mm", 1.0),
        "million/ul": ("million/cu mm", 1.0),
        "10^6/ul": ("million/cu mm", 1.0),
        "x10^6/ul": ("million/cu mm", 1.0),
        "10^12/l": ("million/cu mm", 1.0),
    },
    "cell_count": {
        "cells/cumm": ("cells/cu mm", 1.0),
        "cells/cu.mm": ("cells/cu mm", 1.0),
        "/cumm": ("cells/cu mm", 1.0),
        "/cu.mm": ("cells/cu mm", 1.0),
        "/ul": ("cells/cu mm", 1.0),
        "cells/ul": ("cells/cu mm", 1.0),
        "x1000/cu.mm": ("cells/cu mm", 1000.0),
        "x1000/cumm": ("cells/cu mm", 1000.0),
        "10^3/ul": ("cells/cu mm", 1000.0),
        "x10^3/ul": ("cells/cu mm", 1000.0),
        "k/ul": ("cells/cu mm", 1000.0),
        "10^9/l": ("cells/cu mm", 1000.0),
        "x10^9/l": ("cells/cu mm", 1000.0),
        "lakhs/cumm": ("cells/cu mm", 100_000.0),
        "lakh/cumm": ("cells/cu mm", 100_000.0),
    },
    "percentage": {
        "%": ("%", 1.0),
    },
    "volume": {
        "fl": ("fL", 1.0),
        "um^3": ("fL", 1.0),
    },
    "mass": {
        "pg": ("pg", 1.0),
    },
    "glucose_concentration": {
        "mg/dl": ("mg/dL", 1.0),
        "mg/l": ("mg/dL", 0.1),
        "mmol/l": ("mg/dL", 18.016),
    },
    "cholesterol_concentration": {
        "mg/dl": ("mg/dL", 1.0),
        "mmol/l": ("mg/dL", 38.67),
    },
    "triglyceride_concentration": {
        "mg/dl": ("mg/dL", 1.0),
        "mmol/l": ("mg/dL", 88.57),
    },
    "creatinine_concentration": {
        "mg/dl": ("mg/dL", 1.0),
        "umol/l": ("mg/dL", 1.0 / 88.42),
    },
    "urea_concentration": {
        "mg/dl": ("mg/dL", 1.0),
        "mmol/l": ("mg/dL", 2.801),
    },
    "calcium_concentration": {
        "mg/dl": ("mg/dL", 1.0),
        "mmol/l": ("mg/dL", 4.008),
    },
    "electrolyte": {
        "mmol/l": ("mmol/L", 1.0),
        "meq/l": ("mmol/L", 1.0),
    },
    "hormone_mIU": {
        "miu/l": ("mIU/L", 1.0),
        "uiu/ml": ("mIU/L", 1.0),
    },
    "rate": {
        "mm/hr": ("mm/hr", 1.0),
        "mm/1sthr": ("mm/hr", 1.0),
    },
}


def convert_analyte_measurement(
    analyte_id: str,
    value: float | None,
    raw_unit: str | None,
    target_unit: str | None = None,
) -> ConversionOutcome:
    """Convert a numeric analyte value only when a validated conversion factor exists."""
    analyte = ANALYTE_BY_ID.get(analyte_id)
    norm_raw_unit = normalize_unit_token(raw_unit)
    norm_target_unit = normalize_unit_token(target_unit)

    if value is None or not math.isfinite(value):
        return ConversionOutcome(None, norm_raw_unit, False, False, "Numeric value unavailable")

    measurement_type = analyte.measurement_type if analyte else "custom"
    family = _UNIT_FACTORS_BY_TYPE.get(measurement_type)
    if family and norm_raw_unit:
        src_entry = family.get(norm_raw_unit.casefold())
        if src_entry is not None:
            canonical_unit, src_factor = src_entry
            if not norm_target_unit:
                converted_val = float(f"{value * src_factor:.12g}")
                return ConversionOutcome(
                    value=converted_val,
                    unit=canonical_unit,
                    compatible=True,
                    converted=(norm_raw_unit.casefold() != canonical_unit.casefold()),
                )
            dst_entry = family.get(norm_target_unit.casefold())
            if dst_entry is not None and dst_entry[0] == canonical_unit:
                dst_factor = dst_entry[1]
                ratio = src_factor / dst_factor
                converted_val = float(f"{value * ratio:.12g}")
                return ConversionOutcome(
                    value=converted_val,
                    unit=target_unit.strip() if isinstance(target_unit, str) and target_unit.strip() else canonical_unit,
                    compatible=True,
                    converted=(abs(ratio - 1.0) > 1e-12),
                )

    # Custom or unmapped units: compatible ONLY on exact normalized unit equality.
    if norm_raw_unit and norm_target_unit and norm_raw_unit == norm_target_unit:
        return ConversionOutcome(
            value=value,
            unit=target_unit.strip() if isinstance(target_unit, str) and target_unit.strip() else norm_raw_unit,
            compatible=True,
            converted=False,
        )
    if norm_raw_unit and not norm_target_unit and not family:
        return ConversionOutcome(value=value, unit=raw_unit.strip() if raw_unit else None, compatible=True, converted=False)

    return ConversionOutcome(
        value=None,
        unit=raw_unit,
        compatible=False,
        converted=False,
        reason=(
            f"Incompatible or unconvertible unit '{raw_unit}'"
            + (f" vs '{target_unit}'" if target_unit else "")
        ),
    )
