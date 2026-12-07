from dataclasses import dataclass
from io import BytesIO
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile
from zlib import error as ZlibError

from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.cell.read_only import EMPTY_CELL
from openpyxl.utils.exceptions import InvalidFileException

from .models import CATEGORIES

MAX_UPLOAD = 2 * 1024 * 1024
MAX_UNPACKED = 16 * 1024 * 1024
SHEET = "Отчёт"
HEADERS = ("Категория", "Поступило", "Решено")
MAX_ROW = 100
MAX_COLUMN = 12
MAX_COUNT = 1_000_000


@dataclass(frozen=True)
class Row:
    category: str
    received: int
    resolved: int
    excel_row: int


def issue(code, message, row=None, column=None, sheet=SHEET):
    return {"code": code, "message": message, "row": row, "column": column, "sheet": sheet}


def read_report(data):
    if len(data) > MAX_UPLOAD:
        return [], [issue("file_size", "Размер файла превышает 2 МБ.", sheet=None)]
    try:
        with ZipFile(BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > 256 or sum(item.file_size for item in members) > MAX_UNPACKED:
                return [], [issue("archive_size", "Слишком большой объём содержимого Excel.", sheet=None)]
            if any(item.flag_bits & 1 for item in members):
                return [], [issue("encrypted", "Загрузите файл без защиты паролем.", sheet=None)]
            if any(item.filename.casefold() == "xl/vbaproject.bin" for item in members):
                return [], [issue("macros", "Загрузите книгу без макросов.", sheet=None)]
        workbook = load_workbook(BytesIO(data), read_only=True, keep_links=False)
        try:
            if SHEET not in workbook.sheetnames:
                return [], [issue("sheet", "Добавьте лист «Отчёт».", sheet=None)]
            return validate_sheet(workbook[SHEET])
        finally:
            workbook.close()
    except (BadZipFile, InvalidFileException, ParseError, DefusedXmlException,
            ValueError, KeyError, TypeError, IndexError, OSError, NotImplementedError, ZlibError):
        return [], [issue("invalid_xlsx", "Не удалось прочитать файл как книгу Excel .xlsx.", sheet=None)]


def validate_sheet(sheet):
    if (sheet.max_row or 0) > MAX_ROW or (sheet.max_column or 0) > MAX_COLUMN:
        return [], [issue("sheet_size", "Уберите лишние строки и столбцы из шаблона.")]
    # Ignore declared dimensions so rows hidden by incorrect workbook metadata are still checked.
    sheet.reset_dimensions()
    bounded = sheet.iter_rows()
    headers = tuple(cell.value for cell in next(bounded, ()))
    if headers[:3] != HEADERS or any(value is not None for value in headers[3:]):
        return [], [issue("headers", "Ожидаются колонки «Категория», «Поступило», «Решено».", 1)]

    rows, issues, seen = [], [], set()
    for number, cells in enumerate(bounded, 2):
        if number > MAX_ROW:
            issues.append(issue("sheet_size", "Данные выходят за пределы шаблона.", number))
            break
        cells = (*cells, *([EMPTY_CELL] * max(0, 3 - len(cells))))
        values = tuple(cell.value for cell in cells)
        if all(value is None for value in values):
            continue
        if any(value is not None for value in values[3:]):
            issues.append(issue("extra_data", "Данные выходят за пределы шаблона.", number))
            continue
        category, received, resolved = values[:3]
        issue_count = len(issues)
        if category not in CATEGORIES:
            issues.append(issue("category", "Укажите код lighting, roads или cleaning.", number, "A"))
        elif category in seen:
            issues.append(issue("duplicate_category", "Категория уже указана в этом отчёте.", number, "A"))
        else:
            seen.add(category)

        for column, cell in zip(("B", "C"), cells[1:3]):
            if cell.data_type == "f":
                issues.append(issue("formula", "Введите число вместо формулы.", number, column))
            elif type(cell.value) is not int or not 0 <= cell.value <= MAX_COUNT:
                issues.append(issue("count", "Ожидается целое число от 0 до 1 000 000.", number, column))
        if len(issues) == issue_count:
            if resolved > received:
                issues.append(issue("resolved", "Решено больше, чем поступило.", number, "C"))
            else:
                rows.append(Row(category, received, resolved, number))

    for category in (code for code in CATEGORIES if code not in seen):
        issues.append(issue("missing_category", f"Добавьте строку с категорией {category}."))
    return rows, issues
