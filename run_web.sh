#!/bin/bash
# Run the YouTube Shorts Pipeline Web UI

cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi

source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py --server.headless true
