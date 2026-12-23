import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from openpyxl import load_workbook
import config as C
from database import AlertDB
from roster import parse_rows, read_roster, export_report


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        settings = patch.multiple(C, DB_PATH=self.folder / "test.db", ALERTS_DIR=self.folder,
                                  SCREENSHOTS_DIR=self.folder / "shots")
        settings.start()
        self.addCleanup(settings.stop)
        self.db = AlertDB()
        self.roster = [("001", "Nguyễn An", "A1"), ("002", "=B2", "B2")]
        self.db.replace_students(0, self.roster)
        self.sid = self.db.start_session("demo.mp4", 0)
        self.db.save_tracks(self.sid, [(3, .25, .5)])
        self.db.add_alert(session=self.sid, student_id=3, confidence=.9, event_time="10:05",
                          screenshot_path="shot.jpg", behavior="Phone")

    def test_assign_once_per_session(self):
        db, sid = self.db, self.sid
        db.assign(sid, "001", 3)
        with self.assertRaises(sqlite3.IntegrityError):
            db.assign(sid, "002", 3)
        with self.assertRaises(ValueError):
            db.assign(sid, "002", 999)
        new = db.start_session("demo.mp4", sid)
        self.assertIsNone(db.students(new)[0]["track"])
        db.save_tracks(new, [(3,.25,.5)])
        db.assign(new, "002", 3)
        self.assertEqual(AlertDB().list_alerts(sid)[0]["name"], "Nguyễn An")
        self.assertEqual(db.students(new)[1]["alerts"], 0)
        db.assign(sid, "001", None)
        self.assertIsNone(db.list_alerts(sid)[0]["name"])

    def test_import(self):
        csv = self.folder / "students.csv"
        csv.write_text("Mã HV;Họ tên;Vị trí\n001;Nguyễn An;A1\n002;=B2;B2", encoding="utf-8-sig")
        self.assertEqual(read_roster(csv), self.roster)
        for bad in [("001", "Test", "A2"), ("003","Test","A1"), ("", "Test", "")]:
            with self.assertRaises(ValueError):
                parse_rows([("ID","Name","Seat"), self.roster[0], bad])

    def test_workbook(self):
        self.db.assign(self.sid, "001", 3)
        report = self.folder / "report.xlsx"
        export_report(report, self.db.students(self.sid), self.db.list_alerts(self.sid), "demo")
        wb = load_workbook(report)
        self.assertEqual(wb["Students"]["B3"].data_type, "s")
        self.assertEqual(wb["Alerts"]["G2"].value, "Nguyễn An")
        self.assertEqual(wb["Students"]["E2"].value, 1)
        self.assertEqual(read_roster(report), self.roster)

    def test_legacy(self):
        with sqlite3.connect(C.DB_PATH) as conn:
            conn.execute("DROP INDEX incidents_session")
            conn.execute("ALTER TABLE cheating_incidents DROP COLUMN session")
        migrated = AlertDB()
        self.assertIsNone(migrated.list_alerts(-1)[0]["name"])
        self.assertEqual(migrated.list_alerts(self.sid), [])
