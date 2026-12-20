#!/bin/bash
# Lazy Album Cleaner - double-click to start on macOS.
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 not found. Please install Python 3.10 or newer first."
  read -n 1 -s -r -p "Press any key to close..."
  exit 1
fi
python3 -m pip install -r requirements.txt && python3 -m streamlit run app.py
read -n 1 -s -r -p "Press any key to close..."
