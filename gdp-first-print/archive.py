"""Read the publisher workbooks using their data values and vintage labels."""

from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
import re

from openpyxl.reader.excel import ExcelReader

DATA = Path(__file__).resolve().parent / "data"
REVISED_VINTAGE = 2026 * 12 + 7
FIRST_YEAR = 1997
LAST_YEAR = 2025


class DataReader(ExcelReader):
    def read_properties(self):
        # Some source XLSX files have date-only document metadata.
        # The workbook reader needs only cell values for this replay.
        pass


def workbook(filename):
    reader = DataReader(DATA / filename, read_only=True, data_only=True, keep_links=False)
    reader.read()
    return reader.wb


def month(year, number):
    return year * 12 + number - 1


def quarter(year, number):
    return year * 4 + number - 1


def quarter_name(index):
    year, offset = divmod(index, 4)
    return f"{year} Q{offset + 1}"


def workbook_period(value):
    match = re.fullmatch(r"(\d{4}):(Q?)(\d{1,2})", str(value))
    if match is None:
        return None
    year, flag, offset = match.groups()
    convert = quarter if flag else month
    return convert(int(year), int(offset))


def number(value):
    if isinstance(value, (int, float)):
        return float(value)
    return None


def read_vintages(filename, prefix, minimum_period):
    """Return vintage-month → observation-period → level."""
    book = workbook(filename)
    try:
        rows = iter(book.worksheets[0].values)
        header = next(rows)
        columns = {}
        for column, name in enumerate(header):
            match = re.fullmatch(rf"{prefix}(\d{{2}})M(\d{{1,2}})", str(name), re.IGNORECASE)
            if match:
                year, offset = map(int, match.groups())
                year += 2000 if year < 50 else 1900
                vintage = month(year, offset)
                if month(FIRST_YEAR, 3) <= vintage <= month(LAST_YEAR, 12) or vintage == REVISED_VINTAGE:
                    columns[column] = vintage
        if REVISED_VINTAGE not in columns.values():
            raise ValueError(f"{filename}: missing August 2026 vintage")
        vintages = {vintage: {} for vintage in columns.values()}
        for row in rows:
            period = workbook_period(row[0])
            if period is None or period < minimum_period:
                continue
            for column, vintage in columns.items():
                value = number(row[column])
                if value is not None:
                    vintages[vintage][period] = value
        return vintages
    finally:
        book.close()


def read_targets():
    book = workbook("gdp-target.xlsx")
    try:
        rows = list(book["DATA"].values)
        header = next(row for row in rows if row[0] == "Date")
        if header[1] != "First":
            raise ValueError("GDP target workbook no longer has First in column B")
        return {
            workbook_period(row[0]): float(row[1])
            for row in rows
            if workbook_period(row[0]) is not None and number(row[1]) is not None
        }
    finally:
        book.close()


def read_atlanta_archive():
    """Use the published tracking archive from 2014 onward."""
    book = workbook("gdpnow.xlsx")
    try:
        forecast_rows = iter(book["TrackingArchives"].values)
        header = next(forecast_rows)
        nowcast_col = header.index("GDP Nowcast")
        released_col = header.index("Publication Date of Advance Estimate")
        forecasts = defaultdict(dict)
        releases = {}
        for row in forecast_rows:
            issued, target = row[:2]
            if not isinstance(issued, datetime) or not isinstance(target, datetime):
                continue
            period = quarter(target.year, (target.month - 1) // 3 + 1)
            released = row[released_col]
            value = number(row[nowcast_col])
            if isinstance(released, datetime) and released > target:
                if period in releases and releases[period] != released.date():
                    raise ValueError(f"Inconsistent GDPNow release dates for {quarter_name(period)}")
                releases[period] = released.date()
            if value is not None:
                forecasts[period][issued.date()] = value
        return forecasts, releases
    finally:
        book.close()


def as_of_forecast(forecasts, cutoff: date):
    candidates = [day for day in forecasts if day <= cutoff]
    if not candidates:
        return None
    day = max(candidates)
    return day, forecasts[day]
