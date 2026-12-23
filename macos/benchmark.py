"""Run the packaged detector in a temporary test session using Test Guard Demo 2.1."""
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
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
    for path, expected in zip((C.CHEAT_MODEL, C.PERSON_MODEL, C.TRACKER_YAML), (
        'd331d345effb8acf43c510f9d4bd65133382c105104b71f65bcfaa90a52c16b4',
        'f59b3d833e2ff32e194b5bb8e08d211dc7c5bdf144b90d2c8412c47ccfc83b36',
        '0ddaf6a710134738eaf0924306262bcebc32ae286dc92c0933f7d470110d9a93')):
        assert digest(path) == expected, path.name
    torch.set_num_threads(2)
    tu.NUM_THREADS = 2
    cv2.setNumThreads(1)
    root = tk.Tk()
    root.withdraw()
    app = App(root)
    data = read_roster(roster)
    assert len(data) == 14
    app.db.replace_students(0, data)
    app.session = app.active_session = app.db.start_session(video.name, 0)
    start = time.monotonic()
    counts = []
    events = []
    def progress(frame, idx, total, stats):
        counts.append(stats['visible'])
        if idx % 100 == 0 or idx == total:
            print('PROGRESS', idx, total, stats, round(time.monotonic()-start, 1), flush=True)

    def alert(info):
        evt = [info[k] for k in ('frame_number','student_id','behavior','confidence','video_time')]
        events.append(evt)
        print('EVENT', json.dumps(evt), flush=True)
        original(info)
    app._on_frame = lambda f,i,t,s,mode: progress(f,i,t,s)
    app._on_alert, original = alert, app._on_alert
    app._work(str(video), False, 'offline')
    while not app.q.empty():
        kind, arg = app.q.get()
        if kind == 'error':
            raise RuntimeError(arg)
        if kind == 'done':
            assert arg
            cap = cv2.VideoCapture(str(arg))
            assert int(cap.get(7)) == 1452
            cap.release()
    assert len(counts) == 1452
    assert len(app.db.list_alerts(app.session)) == len(events)
    tracks = app.db.tracks(app.session)
    print("TRACKS", json.dumps([list(t) for t in tracks]), flush=True)
    print("RESULT", len(counts), max(counts), sum(counts)/len(counts), len(events), flush=True)
    app.on_close()


# ExamCheating_MultiV by Rimsha Majeed et al., Kaggle version 2, CC BY-SA 4.0
# https://www.kaggle.com/datasets/rimmajeed/examcheating-multiv-video-based-dataset
# https://creativecommons.org/licenses/by-sa/4.0/
# Reproduce the original 15 edits in order at 10 fps without audio.
def assemble():
    from concurrent.futures import ThreadPoolExecutor
    import sys
    import urllib.parse
    import tempfile
    target = Path(tempfile.mkdtemp())
    subprocess.run(['uv','pip','install','--target',str(target),'--python',sys.executable,
                    'imageio-ffmpeg==0.6.0'], check=True)
    sys.path.insert(0,str(target))
    from imageio_ffmpeg import get_ffmpeg_exe
    ff = [get_ffmpeg_exe(),'-loglevel','error','-y']
    clips = [35,47,59,96,111,106,56,86,101,121,122,76,81,118,71]
    frames = [112,112,125,56,70,95,119,87,87,111,101,58,110,122,87]
    def download(n):
        path = f'V5/V5/DSC_{n:04d}.MOV'
        url = 'https://api.kaggle.com/v1/datasets/download/rimmajeed/examcheating-multiv-video-based-dataset/'
        subprocess.run(['curl','-fsSL','--retry','3','--max-time','100',url+urllib.parse.quote(path,safe=''),'-o',f'{n}.mov'],check=True)
    with ThreadPoolExecutor(4) as pool:
        jobs = [pool.submit(download,n) for n in clips]
        for n,count,job in zip(clips,frames,jobs):
            job.result()
            twice = n in (35,47,56,59)
            encode = ['-c:v','libx264','-threads','3','-pix_fmt','yuv420p','-preset','veryfast']
            subprocess.run(ff+['-threads','3','-i',f'{n}.mov','-an','-vf','fps=10,scale=1920:1080:out_range=tv,setsar=1',
                             '-frames:v',str(count)]+encode+['-crf','18' if twice else '23',f'm{n}.mp4'], check=True)
            if twice:
                subprocess.run(ff+['-threads','2','-i',f'm{n}.mp4']+encode+['-crf','23',f'r{n}.mp4'],check=True)
                Path(f'r{n}.mp4').replace(f'm{n}.mp4')
            print('CLIP',n,count,flush=True)
    Path('concat.txt').write_text(''.join(f"file 'm{n}.mp4'\n" for n in clips))
    subprocess.run(ff+['-f','concat','-safe','0','-i','concat.txt','-c','copy','-movflags','+faststart','Phong-thi.mp4'],check=True)
    return Path('Phong-thi.mp4').resolve()


if __name__ == '__main__':
    benchmark(assemble(), Path(__file__).with_name('roster-demo.csv'))
