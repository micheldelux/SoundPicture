# -*- mode: python ; coding: utf-8 -*-
# SoundPicture – PyInstaller leírás a portable (mappás) Windows-változathoz.
# Ne kézzel indítsd: a Keszits_exe.bat használja.
from PyInstaller.utils.hooks import collect_all

datas = [('soundpicture.ico', '.'), ('hangkep_tts.py', '.')]
binaries = []
hiddenimports = ['aafimport', 'arr2aaf', 'arrio', 'audio', 'datrestore', 'fx', 'model', 'video', 'ui',
                 'i18n', 'hkpaths', 'textdoc', 'tools', 'export', 'loudness', 'speech', 'tts', 'ptximport', 'dawproject', 'voicefx', 'gate', 'PySide6.QtMultimedia', 'PySide6.QtMultimediaWidgets',
                 'PySide6.QtPdf', 'PySide6.QtPdfWidgets']

# PortAudio (ASIO-s változattal együtt) és a pedalboard natív része
for pkg in ('_sounddevice_data', 'sounddevice', 'pedalboard',
            'faster_whisper', 'ctranslate2', 'tokenizers', 'onnxruntime', 'av', 'huggingface_hub'):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hiddenimports += h
    except Exception as e:
        print('Figyelem: %s nem gyűjthető (%s)' % (pkg, e))

a = Analysis(
    ['soundpicture.py'],
    pathex=['.'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=['tkinter', 'matplotlib', 'scipy', 'pandas', 'IPython', 'pkg_resources', 'setuptools', 'onnxruntime.quantization', 'torch'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name='SoundPicture',
    icon='soundpicture.ico',
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name='SoundPicture', upx=False)
