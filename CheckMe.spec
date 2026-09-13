# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the CheckMe application."""

from PyInstaller.utils.hooks import collect_all

datas = [('src', 'src')]
binaries = []
hiddenimports = []

for package in ('customtkinter', 'cv2', 'PIL'):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

# Modules reached only through ctypes/registry access, plus the Tk dialogs.
hiddenimports += ['winreg', 'tkinter.filedialog', 'tkinter.messagebox']

# Large packages the app never imports. Excluding them keeps the bundle smaller and
# the startup faster.
excludes = [
    'matplotlib', 'scipy', 'pandas', 'pytest', 'setuptools', 'pip',
    'IPython', 'notebook', 'tornado', 'sqlite3', 'pydoc_data',
]

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='CheckMe',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='CheckMe',
)
