# -*- mode: python ; coding: utf-8 -*-
"""The one-file installer. Build CheckMe.spec first: dist/CheckMe is its payload."""

a = Analysis(
    ['setup_wizard.py'],
    datas=[('dist/CheckMe', 'app_files'), ('src/brand/assets', 'src/brand/assets')],
    excludes=['numpy', 'PIL', 'cv2', 'customtkinter', 'webview', 'clr', 'pythonnet', 'psutil', 'matplotlib',
              'pytest', 'setuptools', 'pip', 'sqlite3', 'pydoc_data'],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='CheckMe-Setup', upx=False, console=False,
          icon='src/brand/assets/checkme.ico', version='build/version_info.txt')
