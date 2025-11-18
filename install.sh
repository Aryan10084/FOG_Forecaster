#!/bin/bash

echo "========================================"
echo "Multi-Unit EMG System - Installation"
echo "========================================"
echo ""

echo "Checking Python installation..."
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python3 not found. Please install Python 3.8+ first."
    exit 1
fi

python3 --version

echo ""
echo "Creating virtual environment..."
cd backend
python3 -m venv venv

echo ""
echo "Activating virtual environment..."
source venv/bin/activate

echo ""
echo "Installing Python dependencies..."
pip install -r requirements.txt

echo ""
echo "Creating data directory..."
mkdir -p data/sessions

echo ""
echo "========================================"
echo "Installation Complete!"
echo "========================================"
echo ""
echo "To start the server:"
echo "  1. cd backend"
echo "  2. source venv/bin/activate"
echo "  3. python main.py"
echo ""
echo "Then open browser to: http://localhost:8000"
echo ""
