"""สร้าง PoE2SoundPatcher.exe: py build.py [เวอร์ชัน] (ใช้ทั้งบนเครื่องและ GitHub Actions)"""
import re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = "PoE2SoundPatcher"
version = sys.argv[1].lstrip("v") if len(sys.argv) > 1 else "0.0.0"
if not re.fullmatch(r"\d+\.\d+\.\d+", version):
    sys.exit(f"version must look like 1.2.3, got {version}")
nums = tuple(map(int, version.split("."))) + (0,)
text = {"ProductName": "PoE 2 Filter Sound Patcher", "FileDescription": "PoE 2 Filter Sound Patcher",
        "ProductVersion": version, "FileVersion": version, "OriginalFilename": f"{NAME}.exe", "LegalCopyright": "MIT License"}
info = ROOT / "build" / "version_info.txt"
info.parent.mkdir(exist_ok=True)
info.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}, mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [{", ".join(f"StringStruct({k!r}, {v!r})" for k, v in text.items())}])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])])
""", "utf-8")
sys.exit(subprocess.call([sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--noconsole", "--noupx",
    "--name", NAME, "--icon", str(ROOT / "icon.ico"), "--version-file", str(info), "--specpath", str(ROOT / "build"),
    "--add-data", f"{ROOT / 'index.html'};.", "--add-data", f"{ROOT / 'icon.ico'};.", str(ROOT / "app.py")], cwd=ROOT))
