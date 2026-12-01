import re
from django.core.exceptions import ValidationError

FORBIDDEN_PLACEHOLDER_TERMS = {
    "test",
    "testing",
    "asdf",
    "qwerty",
    "azerty",
    "none",
    "null",
    "undefined",
    "xxx",
    "zzz",
    "aaa",
    "bbb",
    "bla",
    "blabla",
    "nonsense",
    "dummy",
    "fake",
    "todo",
    "tbd",
    "n/a",
    "na",
    "item",
    "room",
    "gadget",
    "stuff",
    "thing",
    "unknown",
}

CLASSROOM_CODE_REGEX = re.compile(r"^[A-Z0-9]{1,8}(-[A-Z0-9]{1,8}){0,2}$")
INVENTORY_CODE_REGEX = re.compile(r"^[A-Z]{2,8}-[A-Z0-9]{2,10}(-[A-Z0-9]{1,6})?$")


def validate_meaningful_text(value: str) -> None:
    """
    Ensures University Admins cannot publish nonsensical, placeholder, numeric-only,
    or repeated-character names/descriptions.
    """
    cleaned = re.sub(r"\s+", " ", (value or "").strip())
    if len(cleaned) < 3:
        raise ValidationError("Please enter a clear, descriptive value (at least 3 characters).")

    letters = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ]", cleaned)
    if len(letters) < 3:
        raise ValidationError(
            "Value must include meaningful words (at least 3 alphabetical letters), not just numbers or symbols."
        )

    lowered = cleaned.lower()
    if lowered in FORBIDDEN_PLACEHOLDER_TERMS:
        raise ValidationError(
            f"'{cleaned}' looks like a placeholder or generic term. Please enter the real official university name."
        )

    # Reject 4+ identical consecutive characters (e.g. "aaaa", "xxxx", "11111")
    if re.search(r"(.)\1{3,}", lowered):
        raise ValidationError(
            "Repeated placeholder characters (such as 'aaaa' or 'xxxx') are not allowed."
        )

    # Reject strings dominated by punctuation/symbols
    alnum_count = len(re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9 ]", cleaned))
    if alnum_count / len(cleaned) < 0.7:
        raise ValidationError("Too many special symbols; please enter a clean, readable text.")


def validate_classroom_code(value: str) -> None:
    normalized = (value or "").strip().upper()
    if len(normalized) < 2:
        raise ValidationError("Classroom code must be at least 2 characters (e.g. B1-102 or AMPHI-A).")
    if not CLASSROOM_CODE_REGEX.match(normalized):
        raise ValidationError(
            "Invalid classroom code format. Use uppercase letters, digits, and optional hyphens (e.g. B1-102, AMPHI-A, CS-LAB-1)."
        )
    if not re.search(r"[A-Z]", normalized):
        raise ValidationError(
            "Classroom code must include a building or wing letter (e.g. A-101 or AMPHI-1), not digits alone."
        )
    if re.search(r"(.)\1{3,}", normalized):
        raise ValidationError("Classroom code cannot contain nonsensical repeated characters.")


def validate_inventory_code(value: str) -> None:
    normalized = (value or "").strip().upper()
    if not INVENTORY_CODE_REGEX.match(normalized):
        raise ValidationError(
            "Invalid inventory tag. Use format CATEGORY-MODEL-NUMBER (e.g. PROJ-EPSON-01, LAB-OSC-03, AV-MIC-02)."
        )
    if re.search(r"(.)\1{3,}", normalized):
        raise ValidationError("Inventory code cannot contain nonsensical repeated characters.")
