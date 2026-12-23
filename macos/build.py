"""Assemble the app using a macOS standalone CPython runtime and macOS wheels."""
import plistlib
import shutil
import sys
from pathlib import Path
from PIL import Image

arch, runtime, packages, output = sys.argv[1:]
root = Path(__file__).resolve().parents[1]
app = Path(output) / "Test Guard.app/Contents"
res = app / "Resources"
src = res / "source"
src.mkdir(parents=True)
(app / "MacOS").mkdir()
shutil.copy2(root / "macos/launch", app / "MacOS/TestGuard")
for path in root.glob("*.py"):
    shutil.copy2(path, src)
shutil.copy2(root / "macos/check.py", src)
shutil.copytree(root / "assets", src / "assets")
shutil.copy2(root / "macos" / (arch + ".txt"), res / "requirements.txt")
shutil.copytree(runtime, res / "runtime", symlinks=True,
                ignore=shutil.ignore_patterns("site-packages", "__pycache__"))
shutil.copytree(packages, res / "packages", symlinks=True,
                ignore=lambda d, names: ["bin"] if Path(d) == Path(packages) else [])
Image.open(src / "assets/icon.png").save(res / "TestGuard.icns")
info = dict(CFBundleName="Test Guard", CFBundleDisplayName="Test Guard",
            CFBundleIdentifier="com.nguyenphuoctan.testguard",
            CFBundleVersion="2", CFBundleShortVersionString="1.1.0",
            CFBundlePackageType="APPL", CFBundleExecutable="TestGuard",
            CFBundleIconFile="TestGuard.icns", LSMinimumSystemVersion="14.0",
            NSHighResolutionCapable=True)
(app / "Info.plist").write_bytes(plistlib.dumps(info))
