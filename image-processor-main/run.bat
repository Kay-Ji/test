@echo off
chcp 65001 >nul
title DSP Image Studio - Web Server

echo ========================================================
echo   🖼️  DSP IMAGE STUDIO - TRÌNH CHỈNH SỬA ^& XỬ LÝ ẢNH
echo ========================================================
echo.

cd /d "%~dp0"

REM Ưu tiên sử dụng môi trường ảo venv nếu có
set "PYTHON_CMD="
if exist "%~dp0venv\Scripts\python.exe" (
    set "PYTHON_CMD=%~dp0venv\Scripts\python.exe"
    echo [OK] Đã tìm thấy môi trường ảo (venv).
) else (
    where python >nul 2>nul
    if %ERRORLEVEL% equ 0 (
        set "PYTHON_CMD=python"
    ) else (
        echo [LỖI] Không tìm thấy Python trong hệ thống!
        echo Vui lòng cài đặt Python hoặc tạo môi trường ảo venv.
        pause
        exit /b 1
    )
)

REM Kiểm tra các thư viện bắt buộc
echo Đang kiểm tra thư viện...
"%PYTHON_CMD%" -c "import fastapi, uvicorn, cv2, numpy, multipart" >nul 2>nul
if %ERRORLEVEL% neq 0 (
    echo [Thông báo] Đang tự động cài đặt các thư viện cần thiết...
    if exist "%~dp0venv\Scripts\pip.exe" (
        "%~dp0venv\Scripts\pip.exe" install -r "%~dp0requirements.txt"
    ) else (
        "%PYTHON_CMD%" -m pip install -r "%~dp0requirements.txt"
    )
    if %ERRORLEVEL% neq 0 (
        echo.
        echo [CẢNH BÁO] Không thể tự động cài đặt thư viện! Vui lòng kiểm tra kết nối mạng.
    )
)

echo.
echo 🚀 Đang khởi động máy chủ tại http://127.0.0.1:8000 ...
echo 💡 Nhấn Ctrl + C để dừng máy chủ khi hoàn thành.
echo.

REM Mở trình duyệt sau 2 giây để đảm bảo máy chủ đã sẵn sàng
start "" /b cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8000"

"%PYTHON_CMD%" "%~dp0main.py"

if %ERRORLEVEL% neq 0 (
    echo.
    echo [LỖI] Ứng dụng đã dừng với mã lỗi %ERRORLEVEL%.
)
pause
