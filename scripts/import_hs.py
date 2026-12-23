"""Build data/hs_*.yml from the open HS 2022 list (github.com/datasets/harmonized-system, ODC-PDDL-1.0, from UN Comtrade).

Usage: python scripts/import_hs.py path/to/harmonized-system.csv
Rows already written by hand in data/hs_codes.yml and data/hs_parents.yml keep their friendly text; every other
chapter, heading and 6-digit code is added from the CSV. Run `python -m saudaro_api.cli content sync` afterwards.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import yaml

DATA = Path(__file__).resolve().parent.parent / "data"

GROUPS: list[tuple[str, str, list[str]]] = [
    ("animals", "Animals and animal products", ["01", "02", "03", "04", "05"]),
    (
        "food",
        "Food and agriculture",
        [
            "06",
            "07",
            "08",
            "09",
            "10",
            "11",
            "12",
            "13",
            "14",
            "15",
            "16",
            "17",
            "18",
            "19",
            "20",
            "21",
            "22",
            "23",
            "24",
        ],
    ),
    ("minerals", "Minerals and fuels", ["25", "26", "27"]),
    (
        "chemicals",
        "Chemicals and plastics",
        ["28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "38", "39", "40"],
    ),
    ("leather", "Leather goods and footwear", ["41", "42", "43", "64"]),
    ("wood", "Wood, paper and print", ["44", "45", "46", "47", "48", "49"]),
    (
        "textiles",
        "Textiles and garments",
        ["50", "51", "52", "53", "54", "55", "56", "57", "58", "59", "60", "61", "62", "63"],
    ),
    ("metals", "Metals and tools", ["72", "73", "74", "75", "76", "78", "79", "80", "81", "82", "83"]),
    ("machinery", "Machinery", ["84"]),
    ("electronics", "Electronics", ["85"]),
    ("transport", "Vehicles and transport", ["86", "87", "88", "89"]),
    ("furniture", "Furniture and household", ["69", "70", "94", "95", "96"]),
    ("other", "Other goods", ["65", "66", "67", "68", "71", "90", "91", "92", "93", "97", "98", "99"]),
]


def main(csv_path: str) -> None:
    with open(csv_path, encoding="utf8") as fh:
        rows = list(csv.DictReader(fh))
    chapter_group = {c: slug for slug, _, chs in GROUPS for c in chs}

    (DATA / "hs_groups.yml").write_text(
        yaml.safe_dump(
            [{"slug": s, "label": label, "chapters": chs} for s, label, chs in GROUPS],
            sort_keys=False,
            allow_unicode=True,
        ),
        encoding="utf8",
    )

    old_parents = {
        str(p["code"]).zfill(2) if len(str(p["code"])) < 2 else str(p["code"]): p["title"]
        for p in yaml.safe_load((DATA / "hs_parents.yml").read_text(encoding="utf8"))
    }
    parents = [
        {"code": r["hscode"], "title": old_parents.get(r["hscode"], r["description"])}
        for r in rows
        if r["level"] in ("2", "4")
    ]
    (DATA / "hs_parents.yml").write_text(
        yaml.safe_dump(parents, sort_keys=False, allow_unicode=True, width=200), encoding="utf8"
    )

    old = {str(c["code"]): c for c in yaml.safe_load((DATA / "hs_codes.yml").read_text(encoding="utf8"))}
    out = []
    for r in rows:
        if r["level"] != "6":
            continue
        code = r["hscode"]
        out.append(
            old.get(code)
            or {"code": code, "description": r["description"], "group": chapter_group[code[:2]], "keywords": []}
        )
    missing = set(old) - {str(c["code"]) for c in out}
    # Sample aliases and tariff rows still point at a few older codes; keep them until staff replace that data.
    out.extend(old[c] for c in sorted(missing))
    if missing:
        print(f"kept hand-written codes that are not in HS 2022: {sorted(missing)}")
    (DATA / "hs_codes.yml").write_text(
        yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=200), encoding="utf8"
    )
    print(f"groups {len(GROUPS)}, parents {len(parents)}, codes {len(out)}")


if __name__ == "__main__":
    main(sys.argv[1])
