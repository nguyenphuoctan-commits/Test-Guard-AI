# 🛡️ Test Guard

**Author/Developer:** Samuel Nguyen

**Version:** 1.1.2

The dashboard counts visible tracks per analyzed frame. Track IDs can change after a cut or occlusion. Alerts require human review and do not establish misconduct.

The Education interface adds a light classroom dashboard. Click the empty video area to open a recording or select a roster row to see the full seat description.

### Student review on macOS

1. Select **Import Students** and open a UTF-8 CSV or the first sheet of an XLSX workbook. Use columns **Student ID**, **Name** and optional **Seat**. Store IDs with leading zeros as text. A prepared roster is used on the next upload.
2. Upload the video. A new session copies the selected roster without track assignments. Choose the session above **Student List** to review an earlier run.
3. Select a student and click **Assign Student**. Match the numbered first position to the track shown in the video, then save. Use the dropdown for overlapping positions. **Unassign** removes a match. Assignments apply to the entire session, so check for tracking errors before using a name.
4. Review **Alert History** and screenshots. Alerts are predictions requiring human review. **Export Report** saves the selected session as two worksheets, Students and Alerts. Earlier 1.0 alerts remain separate with no assigned names.

Keep reports private. The roster, history and captured images are stored locally under `~/Library/Application Support/Test Guard` on macOS.

A desktop application that **tracks every student in an exam video, detects cheating behavior, turns the student's box red, takes a screenshot, stores the incident in a database, and shows an instant alert.**

Built with **YOLOv8 + BoT-SORT (Re-ID) + Tkinter + SQLite**.

| | |
|---|---|
| 📓 **Training notebook** | [Kaggle Notebook](https://www.kaggle.com/code/samoura/automated-exam-cheating-detection-tracking) |
| 🎬 **Demo video** | [Watch the demo](docs/demo/AI%20Cheating%20Detection%2C%20Tracking%20%26%20Alert%20System.mp4) |
| 🗂️ **Dataset** | [Cheat-Detect-System v8 (Roboflow)](https://universe.roboflow.com/elgohary-5mdkx/cheat-detect-system-exd63/dataset/8) |

---

## 📸 Screenshots

| Main window |
|:-:|
| ![Main window](docs/screenshots/MAIN.png) |

| Screenshot viewer |
|:-:|
![Viewer](docs/screenshots/Screenshot.png) |

## 🎬 Demo

[![Demo video](docs/screenshots/MAIN.png)](docs/demo/AI%20Cheating%20Detection%2C%20Tracking%20%26%20Alert%20System.mp4)

---

## ✨ Features

- **Student tracking** – persistent student IDs with BoT-SORT + appearance Re-ID (survives occlusion).
- **Cheating detection** – fine-tuned YOLOv8s detecting `Cheating`, `Cheating-Paper`, `Hand-Gestures`, `Phone`.
- **Color-coded boxes** – 🟩 green = normal student, 🟥 red = confirmed cheating.
- **Temporal filtering** – a behavior must persist over a sliding window before it counts, which removes single-frame false alarms.
- **Automatic screenshots** – saved to `alerts/screenshots/`.
- **Database** – every alert (date/time, video time, student ID, behavior, confidence, screenshot path) is saved in a local **SQLite** database.
- **Desktop notification** – instant popup: *Cheating Alert Detected / Behavior / Time / Screenshot saved successfully.*
- **Alert history** – browse past incidents and open their screenshots.
- **Custom app icon.**

## 🧠 How It Works

```
Video frame
   │
   ├─► YOLOv8n (person) + BoT-SORT/Re-ID ──► student boxes + persistent IDs
   │
   └─► YOLOv8s (cheating model) ───────────► behavior boxes
                                   │
                  per-class confidence filter
                                   │
              spatial association (behavior box → student)
                                   │
              temporal confirmation (sliding window)
                                   │
        ┌──────────────────────────┴──────────────────────────┐
   draw RED box                                      save screenshot
                                                     insert row in SQLite
                                                     show desktop notification
```

### Model performance (test set, 290 images)

| Precision | Recall | F1 | mAP@50 | mAP@50-95 | Speed | Size |
|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| 81.2% | 82.9% | 82.0% | 87.0% | 37.7% | 10.8 ms | 21.5 MB |

Per class mAP@50: Hand-Gestures 95.3% · Cheating-Paper 89.9% · Cheating 89.4% · Phone 81.4% · Non-Cheating 78.9%

---

## 📁 Project Structure

```
Test-Guard-AI/
├── app.py                      # Tkinter GUI (upload, video view, history, notifications)
├── detector.py                 # Tracking + detection + association + temporal logic
├── database.py                 # SQLite storage
├── config.py                   # Paths, thresholds, model download IDs
├── download_models.py          # Downloads the 3 model files from Google Drive
├── icon.py                     # Generates the app icon
├── requirements.txt
├── .gitignore
├── assets/                     # icon.png / icon.ico
├── models/                     # cheat_best.pt, yolov8n.pt, botsort_reid.yaml (auto-downloaded)
├── alerts/
│   └── screenshots/            # saved evidence images (+ cheating_alerts.db at runtime)
└── docs/
    ├── screenshots/            # README images
    └── demo/                   # demo video
```

---

## 🚀 Installation

```bash
git clone https://github.com/nguyenphuoctan-commits/Test-Guard-AI.git
cd Test-Guard-AI

python -m venv venv
venv\Scripts\activate            # Windows
# source venv/bin/activate       # Linux / macOS

pip install -r requirements.txt
python app.py
```

On first use the app downloads the model files into `models/` automatically
(or run `python download_models.py`). If the download fails, download them manually:

| File | Link |
|---|---|
| `cheat_best.pt` (cheating model) | [Google Drive](https://drive.google.com/file/d/1Q1Dw_BOUxcF1V371HA_CzncYdfboMfHH/view?usp=sharing) |
| `yolov8n.pt` (person model) | [Google Drive](https://drive.google.com/file/d/1luzJ0EmvAc-JMkL-A6VCwjtWOZgnIlmb/view?usp=sharing) |
| `botsort_reid.yaml` (tracker) | [Google Drive](https://drive.google.com/file/d/1TQDo_Xn6tcYdt8dbGDjSyLy3Pb-4bzzH/view?usp=sharing) |

Place them in the `models/` folder using exactly these names.

## 🖱️ Usage

1. Run `python app.py`.
2. Click **Upload Video** and choose an exam video.
3. Watch the live tracking – normal students have green boxes, cheaters turn red.
4. When cheating is confirmed you get a popup, a screenshot is saved and a row is added to **Alert History**.
5. Select any alert and click **View Screenshot** (or double-click it). **Open Folder** opens `alerts/screenshots/`.

## ⚙️ Configuration

All thresholds live in `config.py`: per-class confidence, association settings, temporal window (`WINDOW_SECONDS`, `MIN_HITS_RATIO`, `MIN_CONSECUTIVE_HITS`) and alert cooldown.

## 📦 Build a Windows executable (optional)

```bash
pip install pyinstaller
pyinstaller --noconfirm --windowed --name "Test Guard" --icon assets/icon.ico --collect-all ultralytics app.py
```
Copy the `models/` and `alerts/` folders next to the generated `.exe`.

## ⚠️ Limitations

- `Phone` has the lowest recall (74%) and mAP@50-95 is modest (37.7%), so alerts should be reviewed by a human proctor.
- In dense seating with identical uniforms, IDs can swap during heavy overlap.
- Results depend on camera angle and video quality.

## 🧰 Tech Stack

Python · Ultralytics YOLOv8 · BoT-SORT (Re-ID) · OpenCV · PyTorch · Tkinter · Pillow · SQLite · Roboflow
