# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the single-file CheckMe installer.

Bundles the built application from dist/CheckMe as the installer payload, so
CheckMe.spec must be built first.
"""

from PyInstaller.utils.hooks import collect_all

datas = [('dist/CheckMe', 'app_files')]
binaries = []
hiddenimports = ['winreg', 'tkinter.filedialog', 'tkinter.messagebox']

pkg_datas, pkg_binaries, pkg_hidden = collect_all('customtkinter')
datas += pkg_datas
binaries += pkg_binaries
hiddenimports += pkg_hidden

excludes = [
    'matplotlib', 'scipy', 'pandas', 'numpy', 'cv2', 'pytest',
    'IPython', 'notebook', 'tornado',
]

a = Analysis(
    ['setup_wizard.py'],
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
    a.binaries,
    a.datas,
    [],
    name='Setup',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
