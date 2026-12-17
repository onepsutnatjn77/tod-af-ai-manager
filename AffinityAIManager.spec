# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files,collect_dynamic_libs
root=Path(r'D:\affinity-dev\ai-manager')
datas=[(str(root/'native'/'PassiveProgressForm.dll'),'native'),(str(root/'web'),'web'),(str(root/'config.default.json'),'.'),(str(root/'version.json'),'.'),(str(root/'README.txt'),'.'),(str(root/'AGENT.md'),'.')]
for package in ['webview','pythonnet','clr_loader']:datas+=collect_data_files(package)
binaries=collect_dynamic_libs('webview')+collect_dynamic_libs('clr_loader')
a=Analysis([str(root/'ai_manager.py')],pathex=[str(root),r'D:\affinity-dev\ai-manager-venv\Lib\site-packages',r'D:\affinity-dev\bgremove\.venv\Lib\site-packages'],binaries=binaries,datas=datas,hiddenimports=['webview.platforms.winforms','webview.platforms.edgechromium','clr','pythonnet','clr_loader','legacy_ui','web_test','ui31_test','ui31_deep_test','desktop','autostart','clipboard_guard','updater','publish_update','queue_progress','progress_owner','queue_test','queue_focus_test','prompt_store','editor','routing','core','proxy','PIL.Image','PIL.ImageDraw','PIL.ImageFilter','PIL.ImageChops','PIL.ImageCms','PIL.PngImagePlugin','PIL.ImageTk','numpy'],hookspath=[],hooksconfig={},runtime_hooks=[],excludes=['torch','torchvision','fastapi','uvicorn','cv2','transformers','scipy','pandas','matplotlib','sklearn','PyQt5','PyQt6','PySide2','PySide6','cefpython3','gi','wx'],noarchive=False)
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name='AffinityAIManager',debug=False,bootloader_ignore_signals=False,strip=False,upx=False,console=False,icon=str(root/'web'/'app.ico'))
coll=COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name='AffinityAIManager')

