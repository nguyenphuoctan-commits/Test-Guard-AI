"""Roster import and review workbook output. Names are assigned by the operator."""
import csv
import unicodedata
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter


def key(value):
    text = unicodedata.normalize("NFD", str(value).casefold()).replace("đ", "d")
    return "".join(c for c in text if c.isalnum())


def parse_rows(rows):
    rows = iter(rows)
    header = [key(v) for v in next(rows, ())]
    def column(aliases):
        return next((i for i, v in enumerate(header) if v in aliases), None)
    code = column({"studentid", "studentcode", "id", "code", "mahv", "mahocvien", "magialap", "masv", "mssv", "masinhvien"})
    name = column({"name", "fullname", "studentname", "hoten", "hovaten", "ten", "tenhocvien", "tengialap"})
    seat = column({"seat", "seatno", "seatnumber", "position", "chongoi", "vitri", "soghe", "vitriluc0000theomanhinh"})
    if code is None or name is None:
        raise ValueError("Use headers Student ID, Name, Seat or Mã HV, Họ tên, Vị trí.")
    result, seen, seats = [], set(), set()
    for n, row in enumerate(rows, 2):
        if not any(v is not None and str(v).strip() for v in row):
            continue
        def field(i):
            return "" if i is None or i >= len(row) or row[i] is None else str(row[i]).strip()
        sid, label, place = map(field, (code, name, seat))
        if not sid or not label:
            raise ValueError(f"Row {n}: missing student ID or name.")
        if sid.casefold() in seen or (place and place.casefold() in seats):
            raise ValueError(f"Row {n}: duplicate student ID or seat.")
        if max(map(len, (sid, label, place))) > 150 or any(ord(c) < 32 for c in sid+label+place):
            raise ValueError(f"Row {n}: use a single line of up to 150 characters per field.")
        seen.add(sid.casefold())
        seats.add(place.casefold())
        result.append((sid, label, place))
    if not result:
        raise ValueError("The student list is empty.")
    return result


def read_roster(path):
    if Path(path).suffix.lower() == ".xlsx":
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            return parse_rows(book.worksheets[0].values)
        finally:
            book.close()
    with open(path, encoding="utf-8-sig", newline="") as f:
        first = f.readline()
        f.seek(0)
        delimiter = max(",;\t", key=first.count)
        return parse_rows(csv.reader(f, delimiter=delimiter))


def export_report(path, students, alerts, session):
    book = Workbook()
    book.remove(book.active)

    def sheet(title, headings, widths, rows):
        ws = book.create_sheet(title)
        ws.append(headings)
        for row in rows:
            ws.append(row)
            for cell in ws[ws.max_row]:
                if isinstance(cell.value, str):
                    cell.data_type = "s"  # never interpret names/paths as formulas
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for i, width in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = width
        for row in ws:
            for cell in row:
                if cell.row == 1:
                    cell.font = Font(color="FFFFFF", bold=True)
                    cell.fill = PatternFill("solid", fgColor="193E67")
                elif cell.row % 2 == 0:
                    cell.fill = PatternFill("solid", fgColor="EDF5FF")
                cell.alignment = Alignment(vertical="center")
        return ws

    sheet("Students", ["Student ID", "Name", "Seat", "Track ID", "Alerts", "Session"],
          [18, 30, 34, 14, 12, 48],
          ((s["code"], s["name"], s["seat"], s["track"], s["alerts"], session) for s in students))
    ws = sheet("Alerts", ["Date / Time", "Video", "Video time", "Frame", "Track ID", "Student ID",
                         "Name", "Seat", "Behavior to review", "Confidence", "Screenshot"],
               [22, 28, 14, 12, 12, 16, 28, 32, 24, 15, 65],
               ((r["event_time"], r["video_name"], r["video_time"], r["frame_number"], r["student_id"],
                 r["code"], r["name"] or "Unassigned", r["seat"], r["behavior"], r["confidence"],
                 r["screenshot_path"]) for r in alerts))
    for cell in ws["J"][1:]:
        cell.number_format = "0.0%"
    book.save(path)
