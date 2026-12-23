"""Run the packaged detector in a temporary test session using Test Guard Demo 2.1."""
import hashlib
import json
from pathlib import Path
import platform
import time
import cv2
import torch
from app import App
import config as C
from download_models import ensure_models
from roster import read_roster
import tkinter as tk
import ultralytics.utils.torch_utils as tu


def digest(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def benchmark(video, roster):
    print("DEMO21", platform.platform(), torch.__version__, digest(video), flush=True)
    ensure_models()
    assert C.CLASSROOM and digest(C.POSE_MODEL) == C.POSE_SHA256
    print("MODELS", *(digest(C.ASSETS_DIR / f) for f in ("phone.npz","action.npz")), flush=True)
    torch.set_num_threads(2)
    tu.NUM_THREADS = 2
    cv2.setNumThreads(1)
    root = tk.Tk()
    root.withdraw()
    app = App(root)
    data = read_roster(roster)
    assert len(data) == 14
    print('ARCH', platform.machine(), flush=True)
    start = time.monotonic()
    counts = []
    events = []
    def progress(frame, idx, total, stats):
        counts.append(stats['visible'])
        if idx % 100 == 0 or idx == total:
            print('PROGRESS', idx, total, stats, round(time.monotonic()-start, 1), flush=True)

    def alert(info):
        evt = [info[k] for k in ('frame_number','student_id','behavior','confidence','video_time')]
        print("TARGET", info.get("review_box"), flush=True)
        shot = cv2.imread(info["screenshot_path"])
        # Find the annotated red boxes to review position independently of track ID.
        mask = cv2.inRange(shot, (0,0,180), (65,65,255))
        rects = [list(cv2.boundingRect(c)) for c in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]]
        evt.append([r for r in rects if r[2] > 55 and r[3] > 50])
        events.append(evt)
        print('EVENT', json.dumps(evt), flush=True)
        original(info)
    original = app._on_alert
    app._on_frame = lambda f,i,t,s,mode: progress(f,i,t,s)
    app._on_alert = alert
    app.mode.set('offline')
    app.start_processing(str(video))
    assert app.active_demo
    app.worker.join()
    done = False
    while not app.q.empty():
        kind, arg = app.q.get()
        if kind == 'error':
            raise RuntimeError(arg)
        if kind == 'done':
            done = True
            assert arg
            cap = cv2.VideoCapture(str(arg))
            assert int(cap.get(7)) == 1452
            cap.release()
    assert done and events and len(counts) == 1452
    assert len(app.db.list_alerts(app.session)) == len(events)
    tracks = app.db.tracks(app.session)
    assert len([s for s in app.db.students(app.session) if s["track"] is not None]) == 14
    assert all(r["name"] for r in app.db.list_alerts(app.session))
    print("TRACKS", json.dumps([list(t) for t in tracks]), flush=True)
    check_tables(app, data, tracks, events)
    print("RESULT", len(counts), max(counts), sum(counts)/len(counts), len(events), flush=True)
    app.on_close()



def check_tables(app, data, tracks, events):
    # Independent references from Demo 2.1 Doi-chieu.html, 760 x 428.
    pins = [(122,351),(516,314),(137,225),(440,202),(169,151),(400,143),
            (185,98),(385,104),(202,71),(360,63),(635,189),(582,118),(530,85),(490,54)]
    assert len(tracks) == len(pins) == len(data) == 14
    app.refresh_students()
    expected = {}
    for (code, name, seat), (x, y) in zip(data, pins):
        # Right-side pins mark heads, not box centers. Verify lateral
        # position and front-to-back row order independently of box height.
        if code in ("HV11", "HV12", "HV13", "HV14"):
            right = sorted(((v, u, t) for t, u, v in tracks if u > .61 and v < .65), reverse=True)
            assert len(right) == 4
            v, u, t = right[int(code[2:]) - 11]
            assert abs(u * 760 - x) < 22 and 0 < v * 428 - y < 70
            y = v * 428
        dist, tid = min((((u*760-x)**2 + (v*428-y)**2)**.5, t) for t,u,v in tracks)
        assert dist < 30 and tid not in expected, (code, dist, tid)
        expected[tid] = name
        row = app.student_tree.item(code, 'values')
        assert tuple(row[:4]) == (code, name, seat, str(tid)), row
        print('SEAT', code, tid, name, row[4], flush=True)
    app.show_panel(False)
    app.refresh_history()
    rows = [app.tree.item(i, 'values') for i in app.tree.get_children()]
    assert len(rows) == len(events) > 0
    for row, event in zip(rows, reversed(events)):
        frame, tid, behavior = event[:3]
        assert row[2] == f"{expected[tid]} · {tid}" and row[3] == behavior, (row, event)
        print('HISTORY', frame, row[2], behavior, flush=True)
    print('VERIFIED', len(expected), len(rows), len(set(e[1] for e in events)), flush=True)


def assemble():
    import shutil
    directory = Path(__file__).resolve().parents[1] / 'demo21'
    video = C.DATA_DIR / 'Phong-thi.mp4'
    with video.open('wb') as out:
        for part in sorted(directory.glob('part??')):
            with part.open('rb') as source:
                shutil.copyfileobj(source, out)
    assert digest(video) == '137863d5b6565e16406fc54ae18dffdfc2166f718f9debf015292b7bd0865831'
    return video


if __name__ == '__main__':
    benchmark(assemble(), Path(__file__).with_name('roster-demo.csv'))
