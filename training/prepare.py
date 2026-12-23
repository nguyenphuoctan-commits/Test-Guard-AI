"""Extract independent clips from a local ExamCheating_MultiV v2 download."""
from pathlib import Path
import subprocess
import sys
import cv2
import numpy as np
from ultralytics import YOLO
from fit import examples
import config as C
from download_models import ensure_models

def prepare(dataset, cache):
    ensure_models()
    pose = YOLO(str(C.POSE_MODEL))
    for n in sorted({row[0] for row in examples}):
        version = n // 1000 or 5
        folder = cache / str(n)
        folder.mkdir(parents=True,exist_ok=True)
        source = dataset / f'V{version}/V{version}/DSC_{n%1000:04d}.MOV'
        subprocess.run(['ffmpeg','-loglevel','error','-y','-threads','2','-skip_frame','nokey',
                        '-i',str(source),'-q:v','2','-fps_mode','vfr',str(folder/'%03d.jpg')],check=True)
        for file in sorted(folder.glob('*.jpg')):
            result = pose(cv2.imread(str(file)),imgsz=960,conf=.25,verbose=False)[0]
            rows = np.hstack([result.boxes.data.cpu().numpy()[:,:5],
                              result.keypoints.data.cpu().numpy().reshape(len(result.boxes),51)])
            np.save(file.with_suffix('.npy'),rows)

if __name__ == '__main__':
    prepare(Path(sys.argv[1]),Path(sys.argv[2]))
