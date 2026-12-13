@echo off
REM ============================================================
REM  build.bat - dong goi LordPilot thanh thu muc dist\LordPilot
REM  (LordPilot.exe + _internal) va file nen dist\LordPilot-<phien ban>.zip
REM  Chay: bam dup file nay (dung .venv trong thu muc nay, khong co thi .venv o thu muc cha).
REM  Du lieu nguoi dung (dist\LordPilot\data) duoc giu lai khi build lai.
REM ============================================================
cd /d "%~dp0"
set PY=.venv\Scripts\python.exe
if not exist %PY% set PY=..\.venv\Scripts\python.exe
set APPDIR=dist\LordPilot
set KEEP=build\userdata_backup

if exist %KEEP% rmdir /s /q %KEEP%
mkdir %KEEP%
if exist %APPDIR%\data xcopy /e /i /q /y %APPDIR%\data %KEEP%\data >nul

%PY% -m PyInstaller --noconfirm --clean --windowed --name LordPilot ^
  --icon "%~dp0assets\icon.ico" ^
  --add-data "%~dp0assets;assets" ^
  --collect-all customtkinter ^
  --collect-all rapidocr_onnxruntime ^
  --collect-binaries onnxruntime ^
  --hidden-import win32timezone ^
  --exclude-module matplotlib --exclude-module pandas --exclude-module scipy ^
  --exclude-module fastapi --exclude-module uvicorn --exclude-module pytesseract ^
  --distpath dist --workpath build --specpath build ^
  app.py
if errorlevel 1 (
    echo [Loi] Build that bai.
    pause
    exit /b 1
)

REM OpenCV kem thu vien doc video (~29 MB) - app khong dung
del /q %APPDIR%\_internal\cv2\opencv_videoio_ffmpeg*.dll 2>nul

if exist %KEEP%\data xcopy /e /i /q /y %KEEP%\data %APPDIR%\data >nul

%PY% release.py
if errorlevel 1 (
    echo [Loi] Nen goi that bai.
    pause
    exit /b 1
)
echo.
echo Xong: dist\LordPilot\LordPilot.exe  va  dist\LordPilot-*.zip
if not "%1"=="--no-pause" pause
