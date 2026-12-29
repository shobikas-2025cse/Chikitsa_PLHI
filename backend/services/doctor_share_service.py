"""Build fixed, allowlisted summaries using only the owner's JWT-scoped reads."""
import hashlib
import re
from datetime import datetime, timezone
from math import isfinite

from fastapi import HTTPException

from backend.services.document_naming import resolve_document_display_name
from backend.services.document_persistence_service import BUCKET
from backend.services.health_profile_service import HealthProfileService
from backend.services.health_timeline_service import _chunks, _fetch_all_pages
from backend.services.report_comparison_service import ReportComparisonService


def now():
    return datetime.now(timezone.utc)


def digest(data: bytes):
    return hashlib.sha256(data).hexdigest()


def scalar(value):
    return value if isinstance(value, (int, float, str)) else None


def interval(low, high):
    if low is None and high is None:
        return None
    if low is None:
        return f"≤ {high}"
    if high is None:
        return f"≥ {low}"
    return f"{low} – {high}"


def lab_result(row, date):
    low, high = row.get("reference_min"), row.get("reference_max")
    status = None
    try:
        value = float(row["value"])
        if isfinite(value):
            if low is not None and value < float(low):
                status = "Below"
            elif high is not None and value > float(high):
                status = "Above"
            elif low is not None and high is not None:
                status = "Within"
    except (ValueError, TypeError):
        pass
    return {"Test": row["test_name"], "Result": row["value"], "Unit": row.get("unit"),
            "Reference": interval(low, high), "Range status": status, "Report date": date}


def comparisons(client, owner, pid, ids):
    result = ReportComparisonService.compare_multiple(client, owner, ids, profile_id=pid)
    changes, trends = [], []
    for param in result["parameters"]:
        cells = [c for c in param["cells"] if c["present"]]
        if len(cells) < 2:
            continue
        name = param["component_name"]
        numeric = [c for c in cells if c["normalized_value"] is not None]
        for cell in cells:
            latest = bool(numeric) and cell is numeric[-1]
            changes.append({
                "Parameter": name, "Date": cell["report_date"],
                "Result": cell["raw_value"], "Unit": cell["raw_unit"],
                "Reference": interval(cell["reference_min"], cell["reference_max"]),
                "Reference unit": cell["reference_unit"], "Source": cell["reference_source_label"],
                "Change from first": param["overall_delta"] if latest else None,
                "Change unit": param["comparison_unit"],
                "Direction": param["direction"] if latest else None,
            })
        if param["direction"] != "unavailable" and len(numeric) >= 2:
            trends.append({"Parameter": name, "From": numeric[0]["report_date"],
                           "To": numeric[-1]["report_date"], "Trend": param["trend"].replace("_", " ")})
    return changes, trends


def verified(client, table, columns, ids):
    for batch in _chunks(ids, 60):
        rows = _fetch_all_pages(lambda: client.table(table).select(
            "id,document_id,verified," + columns, count="exact"
        ).in_("document_id", batch).eq("verified", True).order("id"))
        yield from (r for r in rows if r.get("verified") is True and r["document_id"] in batch)


def build(client, owner, pid, selection=None):
    profile = HealthProfileService.get_owned_profile(client, owner, pid)
    if profile.is_archived:
        raise HTTPException(404, "Profile unavailable")
    sections = {"basic": [{"Patient": profile.full_name, "Age (years)": profile.age_years,
                           "Sex": profile.sex_category}]}
    if profile.clinical_notes:
        sections["history"] = [{"Clinical notes": profile.clinical_notes}]
    refs = {}
    wanted = set(selection.permissions) if selection else None
    if wanted is None or wanted - {"basic", "history"}:
        docs = _fetch_all_pages(lambda: client.table("medical_documents").select(
            "id,profile_id,document_type,report_date,file_name,display_name,storage_path,extracted_data,extraction_status",
            count="exact").eq("profile_id", str(pid)).in_("extraction_status", ["confirmed", "complete"]).order("id"))
        by_id = {d["id"]: d for d in docs if d["profile_id"] == str(pid)
                 and d["extraction_status"] in ("confirmed", "complete")
                 and (d.get("extracted_data") or {}).get("verification_status") != "rejected"}
        labs, meds, timeline, files, dated = [], [], [], [], []
        confirmed = set()
        for row in verified(client, "health_records", "test_name,value,unit,reference_min,reference_max",
                            [k for k, d in by_id.items() if d["document_type"] in ("lab", "lab_report")]):
            key = row["document_id"]
            confirmed.add(key)
            labs.append(lab_result(row, by_id[key]["report_date"]))
        for row in verified(client, "prescription_items", "medicine_name,dosage,frequency,duration",
                            [k for k, d in by_id.items() if d["document_type"] == "prescription"]):
            key = row["document_id"]
            confirmed.add(key)
            data = by_id[key].get("extracted_data") or {}
            meds.append({"Medicine": row["medicine_name"], "Dosage": row.get("dosage"),
                         "Frequency": row.get("frequency"), "Duration": row.get("duration"),
                         "Date": by_id[key]["report_date"], "Provider": scalar(data.get("provider_name")),
                         "Doctor": scalar(data.get("doctor_name"))})
        selected = {str(k) for k in selection.document_ids} if selection else set()
        for key in sorted(confirmed, key=lambda k: (by_id[k]["report_date"] or "", k)):
            doc = by_id[key]
            date = doc["report_date"]
            lab = doc["document_type"] in ("lab_report", "lab")
            kind = "Lab report" if lab else "Prescription"
            if date:
                timeline.append({"Date": date, "Event": kind})
                if lab:
                    dated.append(key)
            path = doc.get("storage_path") or ""
            if re.fullmatch(re.escape(f"{owner}/{key}") + r"\.(pdf|png|jpe?g|webp)", path, re.I):
                if not selection or key in selected:
                    files.append({"id": key, "name": resolve_document_display_name(doc, profile_name=profile.full_name),
                                  "type": kind, "date": date})
                if key in selected:
                    data = client.storage.from_(BUCKET).download(path)
                    refs[key] = {"path": path, "sha256": digest(data)}
        if selected != set(refs):
            raise HTTPException(422, "Original document unavailable")
        sections.update(labs=labs, prescriptions=meds, timeline=timeline, documents=files)
        if len(dated) >= 2 and (wanted is None or wanted & {"comparison", "trends"}):
            sections["comparison"], sections["trends"] = comparisons(client, owner, pid, dated)
    available = {k: v for k, v in sections.items() if v}
    if wanted is None:
        return {"permissions": list(available), "documents": available.get("documents", [])}
    if not wanted <= available.keys():
        raise HTTPException(422, "Selected information unavailable")
    return profile.full_name, {k: v for k, v in available.items() if k in wanted}, refs
