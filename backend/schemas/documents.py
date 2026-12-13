from typing import Literal
from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

DocumentType = Literal["prescription", "lab_report"]


class ExtractedPage(BaseModel):
    """Extracted text payload for a single PDF page."""

    page_number: int = Field(..., ge=1, description="1-based page number.")
    text: str = Field(..., description="Extracted text content for this page.")
    ocr_required: bool = Field(
        ...,
        description="True when this page has little or no extractable text.",
    )
    ocr_status: Literal["not_required", "completed", "failed"] = Field(
        default="not_required",
        description="Outcome of OCR for this page, when OCR was required.",
    )


class PdfExtractionData(BaseModel):
    """Structured result of PyMuPDF text extraction."""

    filename: str = Field(..., description="Uploaded PDF filename.")
    total_pages: int = Field(..., ge=1, description="Total number of pages in the PDF.")
    extraction_status: Literal["completed", "ocr_required"] = Field(
        ...,
        description="Extraction outcome: 'completed' or 'ocr_required'.",
    )
    ocr_required: bool = Field(
        ...,
        description="True when at least one page was flagged for OCR, regardless of OCR outcome.",
    )
    pages: list[ExtractedPage] = Field(
        default_factory=list,
        description="Ordered list of page-wise extracted text.",
    )


class PdfExtractionResponse(BaseModel):
    """API response envelope for PDF text extraction."""

    success: bool = True
    message: str
    data: PdfExtractionData


class PrescriptionMedication(BaseModel):
    """Structured medication entry extracted from a prescription document."""

    medicine_name: str | None = Field(
        default=None,
        description="Medication name exactly as stated, or null if missing.",
    )
    dosage: str | None = Field(
        default=None,
        description="Strength/dose (preserving original units), or null if missing.",
    )
    frequency: str | None = Field(
        default=None,
        description="Dosing frequency/schedule, or null if missing.",
    )
    duration: str | None = Field(
        default=None,
        description="Treatment duration, or null if missing.",
    )
    instructions: str | None = Field(
        default=None,
        description="Administration instructions, or null if missing.",
    )
    evidence_text: str | None = Field(
        default=None,
        description="Verbatim source snippet from the document supporting this entry.",
    )
    needs_review: bool = Field(
        default=False,
        description="True when any field is ambiguous, partial, or uncertain.",
    )
    review_reason: str | None = Field(
        default=None,
        description="Reason user review is recommended, or null.",
    )


class LabTestResult(BaseModel):
    """Structured lab parameter entry extracted from a lab report document."""

    test_name: str | None = Field(
        default=None,
        description="Panel or test category name, or null if missing.",
    )
    parameter: str | None = Field(
        default=None,
        description="Specific analyte/parameter measured, or null if missing.",
    )
    result_value: str | None = Field(
        default=None,
        description="Observed value preserving original formatting, or null if missing.",
    )
    unit: str | None = Field(
        default=None,
        description="Measurement unit preserving original text, or null if missing.",
    )
    reference_range: str | None = Field(
        default=None,
        description="Reference/normal range as printed, or null if missing.",
    )
    report_date: str | None = Field(
        default=None,
        description="Report or sample date as printed, or null if missing.",
    )
    evidence_text: str | None = Field(
        default=None,
        description="Verbatim source snippet from the document supporting this entry.",
    )
    needs_review: bool = Field(
        default=False,
        description="True when any field is ambiguous, partial, or uncertain.",
    )
    review_reason: str | None = Field(
        default=None,
        description="Reason user review is recommended, or null.",
    )


class ExtractedMedicalFields(BaseModel):
    """Typed container for structured medical entities extracted from a document."""

    medications: list[PrescriptionMedication] = Field(
        default_factory=list,
        description="Extracted prescription medications (populated for 'prescription').",
    )
    lab_results: list[LabTestResult] = Field(
        default_factory=list,
        description="Extracted lab test rows (populated for 'lab_report').",
    )


class StructuredExtractionData(BaseModel):
    """Structured AI extraction payload pending user confirmation."""

    filename: str = Field(..., description="Uploaded PDF filename.")
    document_type: DocumentType = Field(
        ...,
        description="Target medical document type ('prescription' or 'lab_report').",
    )
    extraction_status: Literal["completed", "needs_review"] = Field(
        ...,
        description="'completed' or 'needs_review' when warnings/uncertain fields exist.",
    )
    verification_status: Literal["pending_user_confirmation", "confirmed", "rejected"] = Field(
        default="pending_user_confirmation",
        description="Document-level verification state.",
    )
    total_pages: int = Field(..., ge=1, description="Total number of pages in the PDF.")
    ocr_required: bool = Field(
        ...,
        description="True when one or more pages were flagged for OCR, regardless of outcome.",
    )
    ocr_required_pages: list[int] = Field(
        default_factory=list,
        description="1-based page numbers that were flagged as requiring OCR.",
    )
    ocr_failed_pages: list[int] = Field(
        default_factory=list,
        description="1-based page numbers where OCR could not complete.",
    )
    extracted_fields: ExtractedMedicalFields = Field(
        ...,
        description="Structured fields extracted for the given document type.",
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Extraction caveats, ambiguity notes, or OCR failure warnings.",
    )


class StructuredExtractionResponse(BaseModel):
    """API response envelope for Gemini structured medical document extraction."""

    success: bool = True
    message: str
    data: StructuredExtractionData


class PersistedDocumentResponse(BaseModel):
    success: bool = True
    message: str
    document_id: UUID
    profile_id: UUID
    storage_path: str
    report_date: date | None = None
    extraction_status: Literal["pending", "pending_confirmation"]
    extraction: StructuredExtractionData | None = None


class ConfirmedHealthRecordInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    test_name: str = Field(min_length=1, max_length=200)
    value: float | None = None
    unit: str | None = None
    reference_min: float | None = None
    reference_max: float | None = None
    status: str | None = None


class ConfirmDocumentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    records: list[ConfirmedHealthRecordInput] = Field(min_length=1, max_length=500)


class ConfirmDocumentResponse(BaseModel):
    success: bool = True
    document_id: UUID
    status: Literal["confirmed", "already_confirmed"]
    records_inserted: int


class SaveDocumentReportDateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    report_date: date


class SaveDocumentReportDateResponse(BaseModel):
    success: bool = True
    document_id: UUID
    report_date: date


class PrescriptionConfirmationResponse(BaseModel):
    success: bool = True
    document_id: UUID
    status: Literal["confirmed", "already_confirmed"]
    items_inserted: int = Field(ge=0)


class PrescriptionRejectionResponse(BaseModel):
    success: bool = True
    document_id: UUID
    status: Literal["rejected", "already_rejected"]
