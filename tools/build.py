"""Build dist/CheckMe and dist/CheckMe-Setup.exe:  .venv\\Scripts\\python.exe tools/build.py"""

import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
from src.version import APP_NAME, AUTHOR, INSTALLER_ASSET, VERSION  # noqa: E402

numbers = tuple(int(p) for p in VERSION.split(".")) + (0,)
os.makedirs("build", exist_ok=True)
with open("build/version_info.txt", "w", encoding="utf-8") as handle:
    strings = {"CompanyName": AUTHOR, "FileDescription": f"{APP_NAME} hardware inspector", "FileVersion": VERSION,
               "ProductName": APP_NAME, "ProductVersion": VERSION}
    handle.write(f"VSVersionInfo(ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}), kids=["
                 f"StringFileInfo([StringTable('040904B0', [{', '.join(f'StringStruct({k!r}, {v!r})' for k, v in strings.items())}])]), "
                 "VarFileInfo([VarStruct('Translation', [1033, 1200])])])")
for spec in ("CheckMe.spec", "Setup.spec"):
    print(f"Building {spec}", flush=True)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", spec], check=True)
path = os.path.join("dist", INSTALLER_ASSET)
with open(path, "rb") as handle:
    print(f"{path}  {os.path.getsize(path) / 1024 ** 2:.1f} MB  sha256 {hashlib.file_digest(handle, 'sha256').hexdigest()}")
