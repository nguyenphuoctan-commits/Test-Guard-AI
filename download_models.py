"""Fetch the selected engine's model files before inference."""
import hashlib
import shutil
import tempfile
import urllib.request
from pathlib import Path
import config as C


def ensure_models(log=print):
    C.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    if C.CLASSROOM:
        def valid(path):
            return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == C.POSE_SHA256
        if valid(C.POSE_MODEL):
            return
        log("Downloading YOLO11 pose model…")
        with tempfile.NamedTemporaryFile(dir=C.MODELS_DIR, delete=False) as f:
            temp = Path(f.name)
        try:
            with urllib.request.urlopen(C.POSE_URL, timeout=90) as response, temp.open('wb') as out:
                shutil.copyfileobj(response, out)
            if not valid(temp):
                raise RuntimeError("Incorrect pose model checksum. Download cancelled.")
            temp.replace(C.POSE_MODEL)
        finally:
            temp.unlink(missing_ok=True)
        return
    import gdown
    for path, file_id in C.DRIVE_FILES.items():
        if path.exists() and path.stat().st_size > 0:
            continue
        log(f"Downloading {path.name} ...")
        gdown.download(id=file_id, output=str(path), quiet=False)
        if not path.exists() or path.stat().st_size == 0:
            raise RuntimeError(
                f"Could not download {path.name}. Make sure the Drive file is shared as "
                f"'Anyone with the link', or copy it manually into the models/ folder."
            )
    log("All models ready.")


if __name__ == "__main__":
    ensure_models()
