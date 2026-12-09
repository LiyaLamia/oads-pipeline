#!/bin/bash
# OpenAlex topics for every paper, in the background. Run from anywhere:
#     bash run_openalex.sh
# - sets up the Python environment the first time
# - asks for your OpenAlex API key (hidden; never saved to a file or to your shell history)
# - starts the run with nohup, so it keeps going after you close the terminal (and keeps a Mac awake)
# - run it again after a stop: it continues where it left off
# Paper IDs come from the pipeline output if it exists, otherwise straight from the prediction folders
# in config.yaml. Your email for OpenAlex goes in config.yaml (metadata: mailto).
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "First run: creating the Python environment (a few minutes)..."
  python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt || { echo "Setup failed."; exit 1; }
fi
if pgrep -f "run_oads.py --only openalex" >/dev/null; then
  echo "OpenAlex is already running. Watch it with:  tail -f logs/openalex.log"; exit 0
fi
if [ -z "$OPENALEX_API_KEY" ]; then
  read -r -s -p "OpenAlex API key (press Enter to run without one): " OPENALEX_API_KEY; echo
fi
export OPENALEX_API_KEY
mkdir -p logs
KEEPAWAKE=""; command -v caffeinate >/dev/null && KEEPAWAKE="caffeinate -i"
nohup $KEEPAWAKE .venv/bin/python run_oads.py --only openalex >> logs/openalex.log 2>&1 &
echo "Started in the background (process $!)."
echo "Watch:  tail -f logs/openalex.log      Stop:  pkill -f 'run_oads.py --only openalex'"
