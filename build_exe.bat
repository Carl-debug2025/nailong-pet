@echo off
cd /d "%~dp0"
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "奶龙大笑桌宠" ^
  --icon "assets\icon.ico" ^
  --hidden-import numpy ^
  --add-data "assets\nndx_frames.bin;assets" ^
  --add-data "assets\nndx.wav;assets" ^
  --add-data "assets\dead.wav;assets" ^
  --add-data "assets\face1.png;assets" ^
  --add-data "assets\face2.png;assets" ^
  --add-data "assets\face3.png;assets" ^
  --add-data "assets\face4.png;assets" ^
  --add-data "assets\icon.png;assets" ^
  --exclude-module PIL ^
  --exclude-module scipy ^
  --exclude-module tkinter ^
  pet.py
if errorlevel 1 pause
