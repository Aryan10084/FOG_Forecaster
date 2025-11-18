@echo off
echo ========================================
echo Multi-Unit EMG System - Installation
echo ========================================
echo.

echo Checking Python installation...
python --version
if errorlevel 1 (
    echo ERROR: Python not found. Please install Python 3.8+ first.
    pause
    exit /b 1
)

echo.
echo Creating virtual environment...
cd backend
python -m venv venv

echo.
echo Activating virtual environment...
call venv\Scripts\activate

echo.
echo Installing Python dependencies...
pip install -r requirements.txt

echo.
echo Creating data directory...
mkdir data\sessions 2>nul

echo.
echo ========================================
echo Installation Complete!
echo ========================================
echo.
echo To start the server:
echo   1. cd backend
echo   2. venv\Scripts\activate
echo   3. python main.py
echo.
echo Then open browser to: http://localhost:8000
echo.
pause
