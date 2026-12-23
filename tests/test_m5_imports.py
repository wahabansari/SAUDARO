"""Module 5, part 2: bulk product upload."""

import io
import zipfile
from typing import Any

import pytest
from openpyxl import Workbook

from saudaro_api import import_core as imp
from tests.m2 import sql
from tests.test_m3_rfq import World, w  # noqa: F401

HEAD = "name,category,hs_code,price,unit,moq,incoterm,description,picture_links\n"


def csv_file(*lines: str, head: str = HEAD) -> tuple[str, bytes, str]:
    return ("products.csv", (head + "\n".join(lines) + "\n").encode(), "text/csv")


def upload(w: World, file: tuple[str, bytes, str], who: dict[str, Any] | None = None) -> Any:  # noqa: F811
    return w.c.post("/v1/product-imports", files={"file": file}, headers=w.h(who or w.a))


GOOD = "Sella rice 1121,rice,100630,900,MT,25,FOB,fine grain,http://evil.example/x.png"


def test_a_good_file_is_checked_and_created_as_drafts(w: World) -> None:  # noqa: F811
    r = upload(w, csv_file(GOOD, "Brown rice premium,rice,,820.50,MT,10,CIF,,"))
    assert r.status_code == 201, r.text
    job = r.json()
    assert (job["status"], job["total_rows"], job["ok_rows"], job["error_rows"]) == ("ready", 2, 2, 0)
    pub = w.c.post(f"/v1/product-imports/{job['id']}/publish", json={}, headers=w.h(w.a))
    assert pub.status_code == 200, pub.text
    assert pub.json()["status"] == "done" and pub.json()["created"] == 2
    made = sql("SELECT title, status, import_job_id FROM app.products WHERE import_job_id IS NOT NULL ORDER BY title")
    assert [m["title"] for m in made] == ["Brown rice premium", "Sella rice 1121"] and {m["status"] for m in made} == {
        "draft"
    }
    again = w.c.post(f"/v1/product-imports/{job['id']}/publish", json={}, headers=w.h(w.a))
    assert again.status_code == 422  # nothing left to create


def test_bad_rows_are_reported_fixed_or_skipped(w: World) -> None:  # noqa: F811
    r = upload(w, csv_file(GOOD, "Sella rice 1121 premium,rice,,900,MT,25,FOB,,", "ab,nowhere,12,$10,tons,0,XXX,,"))
    job = r.json()
    assert (job["ok_rows"], job["error_rows"]) == (1, 2)
    rows = w.c.get(f"/v1/product-imports/{job['id']}/rows?status=error", headers=w.h(w.a)).json()["items"]
    assert [x["row_no"] for x in rows] == [2, 3]
    assert "duplicate" in rows[0]["errors"][0]["message"]
    assert {e["field"] for e in rows[1]["errors"]} >= {
        "name",
        "category",
        "hs_code",
        "price",
        "unit",
        "moq",
        "incoterm",
    }
    blocked = w.c.post(f"/v1/product-imports/{job['id']}/publish", json={"only_ok": False}, headers=w.h(w.a))
    assert blocked.status_code == 422 and blocked.json()["error"]["code"] == "ROW_NOT_OK"
    fixed = w.c.patch(f"/v1/product-imports/{job['id']}/rows/2", json={"name": "Golden rice 386"}, headers=w.h(w.a))
    assert fixed.status_code == 200 and fixed.json()["status"] == "ok"
    skipped = w.c.post(f"/v1/product-imports/{job['id']}/rows/3/skip", headers=w.h(w.a))
    assert skipped.json()["status"] == "skipped"
    done = w.c.post(f"/v1/product-imports/{job['id']}/publish", json={"only_ok": False}, headers=w.h(w.a))
    assert done.status_code == 200 and done.json()["created"] == 2
    csv = w.c.get(f"/v1/product-imports/{job['id']}/errors.csv", headers=w.h(w.a))
    assert csv.status_code == 200 and csv.headers["content-type"].startswith("text/csv")


def test_the_file_is_judged_by_its_content(w: World) -> None:  # noqa: F811
    wrong_head = upload(w, csv_file(GOOD, head="title,kind\n"))
    assert wrong_head.status_code == 422 and wrong_head.json()["error"]["code"] == "IMPORT_HEADER_INVALID"
    too_many = upload(w, csv_file(*[f"Item number {i} rice,rice,,10,MT,1,FOB,," for i in range(501)]))
    assert too_many.status_code == 422 and too_many.json()["error"]["code"] == "IMPORT_TOO_MANY_ROWS"
    exe = upload(w, ("products.csv", b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 200, "text/csv"))
    assert exe.status_code == 422 and exe.json()["error"]["code"] == "IMPORT_FILE_INVALID"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("xl/vbaProject.bin", b"x")
    macro = upload(w, ("products.xlsm", buf.getvalue(), "application/vnd.ms-excel.sheet.macroEnabled.12"))
    assert macro.status_code == 422
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("xl/big.xml", b"0" * (3 * 1024 * 1024))
    assert upload(w, ("p.xlsx", bomb.getvalue(), "application/octet-stream")).status_code == 422


def test_xlsx_semicolon_csv_and_formula_cells(w: World) -> None:  # noqa: F811
    book = Workbook()
    sheet = book.active
    sheet.append(list(imp.HEADERS))
    sheet.append(['=HYPERLINK("http://x")+1', "rice", "", "10", "USD", "MT", "5", "FOB", "", ""])
    sheet.append(["Real xlsx rice", "rice", "", 10, "USD", "MT", 5, "FOB", "", ""])
    out = io.BytesIO()
    book.save(out)
    r = upload(w, ("p.xlsx", out.getvalue(), "application/octet-stream"))
    assert r.status_code == 201 and r.json()["ok_rows"] == 1 and r.json()["error_rows"] == 1
    semi = "name;category;price;unit;moq;incoterm\nSemi rice long;rice;10;MT;5;FOB\n"
    assert upload(w, ("p.csv", b"\xef\xbb\xbf" + semi.encode(), "text/csv")).json()["ok_rows"] == 1
    evil = upload(w, csv_file("=cmd|calc,rice,,10,MT,5,FOB,,"))
    csv = w.c.get(f"/v1/product-imports/{evil.json()['id']}/errors.csv", headers=w.h(w.a)).content.decode("utf-8-sig")
    assert "'=cmd" in csv  # a spreadsheet will not run it


def test_templates_and_ownership(w: World) -> None:  # noqa: F811
    assert w.c.get("/v1/product-imports/template.xlsx", headers=w.h(w.a)).status_code == 200
    assert w.c.get("/v1/product-imports/template.csv", headers=w.h(w.a)).content.startswith(b"\xef\xbb\xbfname,")
    job = upload(w, csv_file(GOOD)).json()
    assert w.c.get(f"/v1/product-imports/{job['id']}", headers=w.h(w.b)).status_code == 404
    assert upload(w, csv_file(GOOD), who=w.buyer).status_code in (403, 404)
    assert w.c.delete(f"/v1/product-imports/{job['id']}", headers=w.h(w.a)).status_code == 204


@pytest.mark.parametrize("n", [11])
def test_the_listing_limit_stops_a_big_upload(w: World, n: int) -> None:  # noqa: F811
    r = upload(w, csv_file(*[f"Unique product {chr(97 + i) * 5},rice,,10,MT,1,FOB," for i in range(n)]))
    assert r.json()["ok_rows"] == n
    pub = w.c.post(f"/v1/product-imports/{r.json()['id']}/publish", json={}, headers=w.h(w.a))
    assert pub.status_code == 402 and pub.json()["error"]["code"] == "LISTING_LIMIT"
