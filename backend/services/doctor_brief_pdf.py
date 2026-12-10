"""Multi-page PDF generator for approved Chikitsa AI Doctor Briefs."""

from __future__ import annotations

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from backend.schemas.doctor_briefs import CitedStatement, DoctorBriefResponse


def _latin_safe(text: str) -> str:
    """Normalize Unicode punctuation so built-in Helvetica renders cleanly without crashing."""
    replacements = {
        "\u2014": "-",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u2192": "->",
    }
    cleaned = text
    for k, v in replacements.items():
        cleaned = cleaned.replace(k, v)
    return cleaned.encode("latin-1", errors="replace").decode("latin-1")


class _BriefPDF(FPDF):
    def header(self) -> None:
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(4, 120, 87)
        self.cell(
            0,
            6,
            "CHIKITSA - Personal Longitudinal Health Intelligence",
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
        self.set_draw_color(203, 213, 225)
        self.line(10, 17, 200, 17)
        self.ln(3)

    def footer(self) -> None:
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(
            0,
            8,
            _latin_safe(f"AI-generated summary for doctor review only | Page {self.page_no()}/{{nb}}"),
            align="C",
        )


def render_doctor_brief_pdf(brief: DoctorBriefResponse) -> bytes:
    """Render an approved DoctorBriefResponse into a multi-page PDF byte stream."""
    pdf = _BriefPDF()
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    content = brief.generated_content
    ov = content.patient_overview

    def _section_title(title: str) -> None:
        pdf.ln(3)
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(15, 23, 42)
        pdf.multi_cell(pdf.epw, 7, _latin_safe(title), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", "", 10)
        pdf.set_text_color(30, 41, 59)

    def _bullet(text: str) -> None:
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 5.5, _latin_safe(f"* {text}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def _cited_list(label: str, items: list[CitedStatement]) -> None:
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "B", 10)
        pdf.multi_cell(pdf.epw, 5.5, _latin_safe(label), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", "", 10)
        if not items:
            _bullet("None recorded in available records.")
            return
        for item in items:
            refs = ", ".join(item.source_ref_ids) if item.source_ref_ids else "No citation"
            d_part = f" [{item.date}]" if item.date else ""
            _bullet(f"{item.statement}{d_part} ({item.evidence_origin}; refs: {refs})")

    # Title & metadata
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(15, 23, 42)
    pdf.multi_cell(
        pdf.epw,
        9,
        _latin_safe(f"AI Doctor Brief (Version {brief.version})"),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(51, 65, 85)
    pdf.multi_cell(
        pdf.epw,
        5.5,
        _latin_safe(
            f"Generated: {ov.generated_on} | Approved: {brief.approved_at.isoformat() if brief.approved_at else 'Approved'}\n"
            f"Covered Period: {ov.period_covered} | Records Analysed: {brief.records_analysed}\n"
            f"Patient Context: {ov.patient_context}"
        ),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    # Disclaimer box
    pdf.ln(2)
    pdf.set_x(pdf.l_margin)
    pdf.set_fill_color(254, 243, 199)
    pdf.set_font("Helvetica", "B", 9)
    pdf.multi_cell(
        pdf.epw,
        5,
        _latin_safe(f"DISCLAIMER: {content.ai_disclaimer}"),
        fill=True,
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    # Sections 2-5
    _section_title("1. Medical History")
    _cited_list("Documented Conditions", content.medical_history.documented_conditions)
    _cited_list("Important Health Events", content.medical_history.important_health_events)
    _cited_list("Hospital & Consultation Records", content.medical_history.hospital_or_consultation_records)

    _section_title("2. Current Health Status")
    _cited_list("Recent Medical Information", content.current_health_status.recent_medical_information)
    _cited_list("Recent Reported Symptoms", content.current_health_status.recent_reported_symptoms)
    _cited_list("Unresolved Health Concerns", content.current_health_status.unresolved_health_concerns)

    _section_title("3. Medication Overview")
    _cited_list("Confirmed Medications", content.medication_history.confirmed_medications)
    _cited_list("Prescription Details", content.medication_history.prescription_details)
    _cited_list("Medication Changes", content.medication_history.medication_changes)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 5.5, _latin_safe(f"Note: {content.medication_history.active_status_note}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    _section_title("4. Allergy Information")
    _cited_list("Documented Allergies", content.allergy_information.documented_allergies)
    _cited_list("Reactions", content.allergy_information.reactions)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 5.5, _latin_safe(content.allergy_information.allergy_status_note), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # Section 6: Labs
    _section_title("5. Laboratory and Diagnostic Findings")
    if not content.laboratory_and_diagnostic_analysis.results:
        _bullet(content.laboratory_and_diagnostic_analysis.summary_note or "No lab results recorded.")
    else:
        for lab in content.laboratory_and_diagnostic_analysis.results:
            unit = f" {lab.unit}" if lab.unit else ""
            rng = f" | Ref: {lab.reference_range}" if lab.reference_range else ""
            dt = f" | Date: {lab.test_date}" if lab.test_date else ""
            prev = f" | Prev: {lab.comparable_previous_result}" if lab.comparable_previous_result else ""
            note = f" | Note: {lab.comparability_note}" if lab.comparability_note else ""
            ref = f" | RefID: {lab.source_ref_id}" if lab.source_ref_id else ""
            _bullet(f"{lab.test_name}: {lab.value}{unit}{rng}{dt}{prev}{note}{ref}")

    # Section 7: Longitudinal Analysis
    _section_title("6. Longitudinal Health Analysis")
    _cited_list("Chronological Events", content.longitudinal_health_analysis.chronological_events)
    _cited_list("Recurring Symptoms", content.longitudinal_health_analysis.recurring_symptoms)
    _cited_list("Comparable Lab Trends", content.longitudinal_health_analysis.comparable_lab_trends)
    _cited_list("Chronological Patterns", content.longitudinal_health_analysis.chronological_patterns)

    # Section 8 & 9
    _section_title("7. Important Findings for Doctor Review")
    if not content.important_findings_for_doctor_review:
        _bullet("No flagged findings.")
    for f in content.important_findings_for_doctor_review:
        refs = ", ".join(f.source_ref_ids) if f.source_ref_ids else "No citation"
        _bullet(f"{f.finding} - Relevance: {f.relevance} ({f.evidence_origin}; refs: {refs})")

    _section_title("8. Questions to Discuss With the Doctor")
    if not content.questions_to_discuss_with_doctor:
        _bullet("None generated.")
    for q in content.questions_to_discuss_with_doctor:
        refs = ", ".join(q.source_ref_ids) if q.source_ref_ids else "Missing info"
        _bullet(f"{q.question} (Rationale: {q.rationale}; refs: {refs})")

    # Patient notes & Missing info
    if brief.patient_consultation_notes:
        _section_title("9. Patient Consultation Notes")
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 5.5, _latin_safe(brief.patient_consultation_notes), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    _section_title("10. Missing or Unverified Information & Source References")
    for m in content.missing_or_unverified_information:
        _bullet(m)
    for src_ref in brief.source_record_references:
        _bullet(
            f"[{src_ref.ref_id}] {src_ref.title_or_label} | date={src_ref.event_date or 'N/A'} | status={src_ref.verification_status} | origin={src_ref.evidence_origin}"
        )

    return bytes(pdf.output())
