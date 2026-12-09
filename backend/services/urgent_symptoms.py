"""Deterministic urgent-symptom phrase matcher (NO AI).

REQUIRES REVIEW BY A QUALIFIED CLINICIAN BEFORE LAUNCH.
This list is neither exhaustive nor an emergency-detection system; it provides
neutral safety messaging only and does not diagnose or store an urgent flag.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

# Requires review by a qualified clinician before launch.
URGENT_MEDICAL_PHRASES: tuple[str, ...] = (
    "chest pain",
    "chest tightness",
    "difficulty breathing",
    "shortness of breath",
    "trouble breathing",
    "cannot breathe",
    "severe allergic reaction",
    "anaphylaxis",
    "swelling of face",
    "swelling of throat",
    "swollen tongue",
    "fainting",
    "loss of consciousness",
    "passed out",
    "seizure",
    "convulsion",
    "severe bleeding",
    "heavy bleeding",
    "coughing up blood",
    "vomiting blood",
    "sudden weakness on one side",
    "slurred speech",
)

# Requires review by a qualified clinician before launch.
SELF_HARM_PHRASES: tuple[str, ...] = (
    "thoughts of self-harm",
    "self-harm",
    "self harm",
    "hurt myself",
    "kill myself",
    "end my life",
    "suicidal",
    "suicide",
)


@dataclass(frozen=True)
class SafetyNotice:
    """Transient safety notice returned on create/update; never stored on DB row."""

    level: Literal["none", "urgent", "self_harm"]
    message: str | None = None
    emergency_number: str | None = None


def evaluate_symptom_safety(
    *,
    symptom_name: str,
    description: str | None,
    severity: str,
    emergency_number: str,
) -> SafetyNotice:
    """Match urgent/self-harm phrases case-insensitively and return neutral safety text."""
    combined = f"{symptom_name} {description or ''}".lower()

    if any(phrase in combined for phrase in SELF_HARM_PHRASES):
        return SafetyNotice(
            level="self_harm",
            message=(
                "If you are experiencing thoughts of self-harm or severe distress, please reach out "
                "to a trusted person, a healthcare professional, or local crisis support resources right away. "
                f"In India, you can also call the national emergency number {emergency_number}."
            ),
            emergency_number=emergency_number,
        )

    if severity == "severe" or any(phrase in combined for phrase in URGENT_MEDICAL_PHRASES):
        return SafetyNotice(
            level="urgent",
            message=(
                "If this is severe, sudden, or worrying, seek medical attention promptly or contact "
                f"local emergency services. In India, the emergency number is {emergency_number}."
            ),
            emergency_number=emergency_number,
        )

    return SafetyNotice(level="none")
