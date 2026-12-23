"""What each verification level means and which papers it needs (doc section 5). The Verification page reads this."""

from typing import Any

STORE_TYPES = ("manufacturer", "trading", "importer")
REQUIRED_L2: dict[str, list[str]] = {
    "manufacturer": ["registration", "tax", "bank_letter"],
    "trading": ["registration", "tax", "export_licence", "bank_letter"],
    "importer": ["registration", "tax"],
}
OPTIONAL_L3: dict[str, str] = {
    "manufacturer": "factory_audit",
    "trading": "supplier_contract",
    "importer": "warehouse_proof",
}
# Shown as optional for importers ("import licence if required").
EXTRA_OPTIONAL: dict[str, list[str]] = {"importer": ["import_licence"]}
CERTIFICATE_PAPER = (
    "certificate"  # manufacturers also need product certificates; these are uploaded as store certificates
)

LEVELS_PAYLOAD: dict[str, Any] = {
    "levels": [
        {"level": 0, "name": "None", "meaning": "Account exists. The store cannot publish products."},
        {"level": 1, "name": "Registered", "meaning": "Email confirmed and company recorded. The store can publish."},
        {
            "level": 2,
            "name": "Verified",
            "meaning": "Staff reviewed the registration, tax number, bank letter and certificates.",
            "renewal": "Valid for 12 months",
        },
        {
            "level": 3,
            "name": "Verified+",
            "meaning": "Level 2 plus a facility visit or a third-party audit report.",
            "renewal": "Renewed every 12 months",
        },
    ],
    "papers": {
        kind: {
            "required_level_2": REQUIRED_L2[kind] + ([CERTIFICATE_PAPER] if kind == "manufacturer" else []),
            "optional_level_3": [OPTIONAL_L3[kind]],
        }
        for kind in STORE_TYPES
    },
    "note": "Documents are reviewed by our staff. A badge says documents were reviewed; it is not a guarantee.",
}


def store_type(company_kind: str, business_type: str | None) -> str:
    if company_kind == "importer":
        return "importer"
    return "manufacturer" if business_type == "manufacturer" else "trading"


def required_kinds(kind: str, target_level: int) -> list[str]:
    papers = list(REQUIRED_L2[kind])
    if target_level == 3:
        papers.append(OPTIONAL_L3[kind])
    return papers


def allowed_kinds(kind: str) -> set[str]:
    return {*REQUIRED_L2[kind], OPTIONAL_L3[kind], *EXTRA_OPTIONAL.get(kind, [])}
