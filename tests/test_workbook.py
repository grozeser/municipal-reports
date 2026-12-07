from io import BytesIO

from openpyxl import Workbook

from registry.workbook import HEADERS, MAX_UPLOAD, SHEET, read_report


def make_workbook(rows):
    book = Workbook()
    sheet = book.active
    sheet.title = SHEET
    for row in rows:
        sheet.append(row)
    data = BytesIO()
    book.save(data)
    return data.getvalue()


def test_preserves_physical_rows_and_rejects_formulas():
    data = make_workbook([
        HEADERS, ("lighting", 1, 0), (), ("roads", "=2+3", 1), ("cleaning", 7, 5),
    ])
    _, issues = read_report(data)
    assert [(item["code"], item["row"], item["column"]) for item in issues] == [
        ("formula", 4, "B"),
    ]


def test_rejects_broken_and_large_files():
    assert read_report(b"broken")[1][0]["code"] == "invalid_xlsx"
    assert read_report(bytes(MAX_UPLOAD + 1))[1][0]["code"] == "file_size"


def test_rejects_duplicates_and_missing_categories():
    data = make_workbook([HEADERS, ("lighting", 1, 0), ("lighting", 2, 1), ("roads", 1, 1)])
    _, issues = read_report(data)
    assert [item["code"] for item in issues] == ["duplicate_category", "missing_category"]
