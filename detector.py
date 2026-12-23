"""Tracking + cheating detection pipeline (same logic as the notebook)."""
from collections import deque
from datetime import datetime
import cv2
import numpy as np

import config as C


def normalize(name):
    return str(name).strip().lower().replace("_", " ").replace("-", " ")


THRESHOLDS = {normalize(k): v for k, v in C.CLASS_CONF_THRESHOLDS.items()}
BASE_PREDICT_CONF = min([C.DEFAULT_CHEAT_CONF] + list(C.CLASS_CONF_THRESHOLDS.values()))


def is_normal(name):
    return normalize(name) in C.NORMAL_CLASS_NAMES


def containment(person_box, cheat_box):
    px1, py1, px2, py2 = person_box
    cx1, cy1, cx2, cy2 = cheat_box
    inter = max(0.0, min(px2, cx2) - max(px1, cx1)) * max(0.0, min(py2, cy2) - max(py1, cy1))
    area = max(0.0, cx2 - cx1) * max(0.0, cy2 - cy1)
    return inter / area if area > 0 else 0.0


def point_to_box_distance(px, py, box):
    x1, y1, x2, y2 = box
    return float(np.hypot(max(x1 - px, 0.0, px - x2), max(y1 - py, 0.0, py - y2)))


def associate(cheat_box, person_boxes, person_ids):
    cx1, cy1, cx2, cy2 = cheat_box
    ccx, ccy = (cx1 + cx2) / 2.0, (cy1 + cy2) / 2.0
    cands = []
    for pb, tid in zip(person_boxes, person_ids):
        px1, py1, px2, py2 = pb
        pw, ph = max(1.0, px2 - px1), max(1.0, py2 - py1)
        cont = containment(pb, cheat_box)
        if cont < C.MIN_CONTAINMENT:
            continue
        diag = max(1.0, float(np.hypot(pw, ph)))
        norm_d = np.hypot(ccx - (px1 + px2) / 2.0, ccy - (py1 + py2) / 2.0) / diag
        edge_d = point_to_box_distance(ccx, ccy, pb) / diag
        size_pen = np.log1p((pw * ph) / 12000.0) * 0.12
        score = 1.15 * cont - 0.45 * norm_d - 0.60 * edge_d - size_pen
        cands.append((score, tid))
    if not cands:
        return None
    cands.sort(key=lambda x: x[0], reverse=True)
    if cands[0][0] < C.MIN_ASSOCIATION_SCORE:
        return None
    if len(cands) > 1 and (cands[0][0] - cands[1][0]) < C.AMBIGUITY_MARGIN:
        return None
    return cands[0][1]


def longest_streak(history):
    best = cur = 0
    for h in history:
        cur = cur + 1 if h else 0
        best = max(best, cur)
    return best


def confirmed(history):
    if not history:
        return False
    required = max(C.MIN_TOTAL_HITS, int(np.ceil(len(history) * C.MIN_HITS_RATIO)))
    return sum(history) >= required and longest_streak(history) >= C.MIN_CONSECUTIVE_HITS


def sustained(behavior, history):
    # Exchanges can last only a fraction of a second and require evidence
    # from two tracked people plus a paper-like region in the same frames.
    if behavior == "Paper exchange":
        return len(history) >= 2 and bool(history[-1] and history[-2])
    return confirmed(history)


class StudentState:
    def __init__(self, behaviors, window):
        self.hist = {b: deque(maxlen=window) for b in behaviors}
        self.conf = {b: deque(maxlen=window) for b in behaviors}
        self.confirmed = set()
        self.last_alert = {b: -10**9 for b in behaviors}
        self.last_seen = 0
        self.window = window

    def observe(self, frame_no, detections):
        # A missed track breaks consecutive hits. Age evidence by video time,
        # including gaps where the tracker returned no box for this person.
        gap = min(self.window, frame_no - self.last_seen - 1) if self.last_seen else 0
        for behavior, history in self.hist.items():
            scores = self.conf[behavior]
            if gap:
                history.extend([0] * gap)
                scores.extend([0.0] * gap)
                if not sustained(behavior, history):
                    self.confirmed.discard(behavior)
            score = detections.get(behavior, 0.0)
            history.append(int(score > 0))
            scores.append(score)
        self.last_seen = frame_no
        current = {b for b, history in self.hist.items() if sustained(b, history)}
        new = current - self.confirmed
        self.confirmed = current
        return new


class CheatingDetector:
    def __init__(self):
        self.cheat_model = None
        self.names = []
        self.suspicious = []

    def load(self):
        if self.cheat_model is not None:
            return
        from ultralytics import YOLO
        if C.CLASSROOM:
            from classroom import ReviewModels, LABELS
            self.review_models = ReviewModels()
            self.suspicious = list(LABELS[1:]) + ["Paper exchange"]
            self.cheat_model = YOLO(str(C.POSE_MODEL))
            return
        self.cheat_model = YOLO(str(C.CHEAT_MODEL))
        self.names = [str(self.cheat_model.names[i]) for i in sorted(self.cheat_model.names)]
        self.suspicious = [n for n in self.names if not is_normal(n)]

    def run(self, video_path, on_frame, on_alert, stop_event, show_raw=False, out_path=None, on_tracks=None):
        """on_frame(frame_bgr, idx, total, stats) / on_alert(dict) are called from this thread.
        If out_path is given the annotated video is written there. Returns the saved path or None."""
        from ultralytics import YOLO
        self.load()
        if C.CLASSROOM:
            from classroom import Classroom
            room = Classroom(self.review_models)
        else:
            person_model = YOLO(str(C.PERSON_MODEL))  # new tracker per session

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise FileNotFoundError(f"Cannot open video: {video_path}")
        fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
        window = max(5, int(round(fps * C.WINDOW_SECONDS)))
        cooldown = max(1, int(round(fps * C.COOLDOWN_SECONDS)))
        video_name = str(video_path).replace("\\", "/").split("/")[-1]

        students = {}
        frame_no = 0
        writer = None
        saved = None
        try:
            while not stop_event.is_set():
                ok, frame = cap.read()
                if not ok:
                    break
                frame_no += 1

                if C.CLASSROOM:
                    result = self.cheat_model.predict(frame, imgsz=C.PERSON_IMG_SIZE,
                                                      conf=.25, verbose=False)[0]
                    n = len(result.boxes)
                    poses = np.hstack((result.boxes.data.cpu().numpy()[:, :5],
                                       result.keypoints.data.cpu().numpy().reshape(n, 51)))
                    p_boxes, p_ids, frame_beh = room.analyze(frame, poses, show_raw)
                else:
                    # --- A. person tracking (BoT-SORT + Re-ID) ---
                    pres = person_model.track(frame, classes=[0], conf=C.PERSON_CONF,
                                              imgsz=max(C.IMG_SIZE, min(C.PERSON_IMG_SIZE, max(frame.shape[:2]))),
                                              tracker=str(C.TRACKER_YAML), persist=True, verbose=False)
                    p_boxes, p_ids = [], []
                    if pres and pres[0].boxes is not None and pres[0].boxes.id is not None:
                        p_boxes = list(pres[0].boxes.xyxy.cpu().numpy())
                        p_ids = pres[0].boxes.id.int().cpu().tolist()
                    # --- B. cheating detection ---
                    cres = self.cheat_model.predict(frame, conf=BASE_PREDICT_CONF, imgsz=C.IMG_SIZE, verbose=False)
                    frame_beh = {tid: {} for tid in p_ids}
                    if cres and cres[0].boxes is not None:
                        for box, cls, conf in zip(cres[0].boxes.xyxy.cpu().numpy(),
                                                  cres[0].boxes.cls.int().cpu().tolist(),
                                                  cres[0].boxes.conf.cpu().tolist()):
                            name = str(self.cheat_model.names[cls])
                            if is_normal(name) or conf < THRESHOLDS.get(normalize(name), C.DEFAULT_CHEAT_CONF):
                                continue
                            tid = associate(box, p_boxes, p_ids)
                            if tid is not None:
                                frame_beh[tid][name] = max(frame_beh[tid].get(name, 0.0), float(conf))
                            if show_raw:
                                x1, y1, x2, y2 = map(int, box)
                                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 165, 255), 1)
                                cv2.putText(frame, f"{name} {conf:.2f}", (x1, max(y1 - 6, 15)),
                                            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 165, 255), 1)

                first_seen = []
                h, w = frame.shape[:2]
                for tid, box in zip(p_ids, p_boxes):
                    if tid not in students:
                        x1, y1, x2, y2 = map(float, box)
                        first_seen.append((tid, (x1+x2)/(2*w), (y1+y2)/(2*h)))
                        students[tid] = StudentState(self.suspicious, window)
                if on_tracks and first_seen:
                    on_tracks(first_seen)
                # --- C/D. temporal history + confirmation ---
                new_incidents = []
                for tid in p_ids:
                    st = students[tid]
                    for b in st.observe(frame_no, frame_beh[tid]):
                        if frame_no - st.last_alert[b] < cooldown:
                            continue
                        vals = [c for c in st.conf[b] if c > 0]
                        if vals:
                            new_incidents.append((tid, b, max(vals)))
                            st.last_alert[b] = frame_no

                # Red boxes mark observations for review.
                for pb, tid in zip(p_boxes, p_ids):
                    x1, y1, x2, y2 = map(int, pb)
                    conf_set = students[tid].confirmed
                    color = C.RED if conf_set else C.GREEN
                    label = f"ID:{tid} | " + (", ".join(sorted(conf_set)) if conf_set else "Tracked")
                    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                    cv2.putText(frame, label, (x1, max(y1 - 10, 20)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)

                # --- F. screenshot + alert ---
                for tid, behavior, conf in new_incidents:
                    now = datetime.now()
                    safe = behavior.replace(" ", "_").replace("/", "-")
                    shot = C.SCREENSHOTS_DIR / f"student_{tid}_{safe}_f{frame_no}_{now:%Y%m%d_%H%M%S_%f}.jpg"
                    C.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
                    if not cv2.imwrite(str(shot), frame):
                        continue
                    secs = (frame_no - 1) / fps
                    on_alert({
                        "event_time": now.strftime("%Y-%m-%d %H:%M:%S"),
                        "clock": now.strftime("%I:%M %p"),
                        "video_name": video_name,
                        "video_time": f"{int(secs // 60):02d}:{int(secs % 60):02d}",
                        "frame_number": frame_no,
                        "review_box": list(map(int, p_boxes[p_ids.index(tid)])),
                        "student_id": tid,
                        "behavior": behavior,
                        "confidence": conf,
                        "screenshot_path": str(shot),
                    })

                if out_path and writer is None:
                    h, w = frame.shape[:2]
                    writer = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
                    if not writer.isOpened():
                        writer = None
                        out_path = None
                if writer is not None:
                    writer.write(frame)
                    saved = str(out_path)

                stats = {"unique": len(students),
                         "flagged": sum(1 for t in p_ids if students[t].confirmed),
                         "visible": len(p_ids)}
                on_frame(frame, frame_no, total, stats)
        finally:
            cap.release()
            if writer is not None:
                writer.release()
        return saved
