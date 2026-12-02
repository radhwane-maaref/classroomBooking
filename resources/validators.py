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
    "rien",
    "aucun",
    "inconnu",
    "bidon",
    "salle",
    "objet",
    "truc",
}

CLASSROOM_CODE_REGEX = re.compile(r"^[A-Z0-9]{1,8}(-[A-Z0-9]{1,8}){0,2}$")
INVENTORY_CODE_REGEX = re.compile(r"^[A-Z]{2,8}-[A-Z0-9]{2,10}(-[A-Z0-9]{1,6})?$")


def validate_meaningful_text(value: str) -> None:
    """
    Empêche la publication de libellés factices, purement numériques ou répétitifs.
    """
    cleaned = re.sub(r"\s+", " ", (value or "").strip())
    if len(cleaned) < 3:
        raise ValidationError("Veuillez saisir une description claire (au moins 3 caractères).")

    letters = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ]", cleaned)
    if len(letters) < 3:
        raise ValidationError(
            "La saisie doit contenir des mots significatifs (au moins 3 lettres), et non uniquement des chiffres ou symboles."
        )

    lowered = cleaned.lower()
    if lowered in FORBIDDEN_PLACEHOLDER_TERMS:
        raise ValidationError(
            f"« {cleaned} » ressemble à un terme générique ou factice. Veuillez saisir le nom officiel."
        )

    # Rejette 4+ caractères consécutifs identiques (ex. "aaaa", "xxxx", "11111")
    if re.search(r"(.)\1{3,}", lowered):
        raise ValidationError(
            "Les répétitions factices de caractères (telles que « aaaa » ou « xxxx ») ne sont pas autorisées."
        )

    # Rejette les chaînes dominées par la ponctuation ou les symboles
    alnum_count = len(re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9 ]", cleaned))
    if alnum_count / len(cleaned) < 0.7:
        raise ValidationError("Trop de symboles spéciaux ; veuillez saisir un texte lisible.")


def validate_classroom_code(value: str) -> None:
    normalized = (value or "").strip().upper()
    if len(normalized) < 2:
        raise ValidationError("Le code de salle doit contenir au moins 2 caractères (ex. B1-102 ou AMPHI-A).")
    if not CLASSROOM_CODE_REGEX.match(normalized):
        raise ValidationError(
            "Format de code salle invalide. Utilisez des majuscules, des chiffres et éventuellement des tirets (ex. B1-102, AMPHI-A, CS-LAB-1)."
        )
    if not re.search(r"[A-Z]", normalized):
        raise ValidationError(
            "Le code de salle doit inclure une lettre de bâtiment ou d'aile (ex. A-101 ou AMPHI-1), pas uniquement des chiffres."
        )
    if re.search(r"(.)\1{3,}", normalized):
        raise ValidationError("Le code de salle ne peut pas contenir de répétitions factices.")


def validate_inventory_code(value: str) -> None:
    normalized = (value or "").strip().upper()
    if not INVENTORY_CODE_REGEX.match(normalized):
        raise ValidationError(
            "Code d'inventaire invalide. Utilisez le format CATÉGORIE-MODÈLE-NUMÉRO (ex. PROJ-EPSON-01, LAB-OSC-03, AV-MIC-02)."
        )
    if re.search(r"(.)\1{3,}", normalized):
        raise ValidationError("Le code d'inventaire ne peut pas contenir de répétitions factices.")
