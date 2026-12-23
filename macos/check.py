import tkinter as tk
from app import App
import cv2
import lap
import gdown
import torch
import torchvision
from ultralytics import YOLO

root = tk.Tk()
root.withdraw()
app = App(root)
root.update_idletasks()
assert root.title() == "Test Guard"
app.on_close()
print("Test Guard OK", torch.__version__, torchvision.__version__, cv2.__version__)

# Exercise roster persistence and the Excel round trip without downloading model weights.
from pathlib import Path
from tempfile import TemporaryDirectory
from roster import read_roster, export_report
from database import AlertDB
import config as C
with TemporaryDirectory() as tmp:
    C.DB_PATH = Path(tmp) / "test.sqlite"
    db = AlertDB()
    csv_file = Path(tmp) / "roster.csv"
    csv_file.write_text("Student ID,Name,Seat\nHV01,Nguyễn Minh An,A1\n", encoding="utf-8-sig")
    students = read_roster(csv_file)
    db.replace_students(0, students)
    sid = db.start_session("demo.mp4", 0)
    db.save_tracks(sid, [(3, 0.2, 0.5)])
    db.assign(sid, "HV01", 3)
    db.add_alert(session=sid, student_id=3, behavior="Test", confidence=0.9,
                 screenshot_path="", event_time="00:00")
    assert db.list_alerts(sid)[0]["name"] == "Nguyễn Minh An"
    report = Path(tmp) / "report.xlsx"
    export_report(report, db.students(sid), db.list_alerts(sid), "Demo")
    assert read_roster(report) == students
    print("Test Guard 1.1 roster and Excel OK")

import os
if os.getenv("GITHUB_ACTIONS") == "true":
    import runpy
    C.DB_PATH = C.DATA_DIR / "demo21.sqlite"
    runpy.run_path(str(Path(os.environ['GITHUB_WORKSPACE']) / 'macos' / 'benchmark.py'), run_name='__main__')
