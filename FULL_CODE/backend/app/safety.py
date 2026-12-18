import os
from decimal import Decimal, InvalidOperation

ABSTENTION = "Unable to assess reliably. Immediate nurse assessment required."

QUESTIONS = {
    "en": "Add context about the missing or questionable reading.",
    "hi": "गायब या संदिग्ध माप के बारे में जानकारी दें।",
    "te": "లేని లేదా సందేహాస్పద కొలత గురించి వివరించండి.",
}

# Explicit fixture match for the documented scripted walkthrough.
VF104_PHRASES = {
    "breathing has become much more difficult",
    "severe breathing difficulty",
}


def demo_emergency(token, text, readings):
    if os.getenv("ENABLE_VF104_DEMO", "").lower() != "true" or token != "VF-104":
        return False
    if (text or "").casefold().rstrip(".") not in VF104_PHRASES:
        return False
    return any(
        reading["vital_name"].casefold().replace("₂", "2") == "spo2"
        and reading["raw_value"] == "82"
        and reading["unit_text"] == "%"
        for reading in readings
    )


def reading_state(reading):
    if any(reading[key] in (None, "") for key in ("raw_value", "unit_text", "measured_at")):
        return "missing"
    vital = reading["vital_name"].casefold().replace("₂", "2")
    if vital == "blood_pressure":
        parts = reading["raw_value"].split("/")
        if reading["unit_text"] != "mmHg" or len(parts) != 2:
            return "flagged"
        if any(not part.strip().isascii() or not part.strip().isdigit() for part in parts):
            return "flagged"
        systolic, diastolic = (int(part) for part in parts)
        return "valid" if 260 >= systolic >= diastolic >= 20 else "flagged"
    try:
        value = Decimal(reading["raw_value"])
    except InvalidOperation:
        return "flagged"
    units = {"spo2": "%", "pulse": "bpm", "temperature": "°C"}
    if not value.is_finite() or units.get(vital) != reading["unit_text"]:
        return "flagged"
    if vital == "spo2" and not 50 <= value <= 100:
        return "flagged"
    # The intake brief identifies this unit/value mismatch for verification.
    if vital == "temperature" and not 30 <= value <= 45:
        return "flagged"
    if vital == "pulse" and not 25 <= value <= 250:
        return "flagged"
    return "valid" if value >= 0 else "flagged"
