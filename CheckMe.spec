# -*- mode: python ; coding: utf-8 -*-
"""The application, as a folder in dist/CheckMe."""

a = Analysis(
    ['main.py'],
    datas=[('src/web', 'src/web'), ('src/brand/assets/checkme.ico', 'src/brand/assets')],
    hiddenimports=['webview.platforms.edgechromium', 'webview.platforms.winforms', 'clr'],
    excludes=['tkinter', 'numpy', 'PIL', 'cv2', 'customtkinter', 'matplotlib', 'PyQt5', 'PyQt6', 'PySide6',
              'qtpy', 'gi', 'cefpython3', 'pytest', 'setuptools', 'pip', 'sqlite3', 'pydoc_data'],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='CheckMe', upx=False, console=False,
          icon='src/brand/assets/checkme.ico', version='build/version_info.txt')
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name='CheckMe')
