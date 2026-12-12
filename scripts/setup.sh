#!/usr/bin/env bash
# One-time setup. Usage: bash scripts/setup.sh [--full]
#   --full also installs captions/transcription (faster-whisper), offline voiceover (Piper) and person
#   cut-outs (MediaPipe).
set -e
cd "$(dirname "$0")/.."

if ! command -v ffmpeg >/dev/null 2>&1; then
  if command -v apt-get >/dev/null 2>&1; then
    (sudo -n true 2>/dev/null && sudo apt-get update -qq && sudo apt-get install -y -qq ffmpeg) || \
    (apt-get update -qq && apt-get install -y -qq ffmpeg) || true
  elif command -v brew >/dev/null 2>&1; then
    brew install ffmpeg
  elif command -v winget >/dev/null 2>&1; then
    winget install ffmpeg
  fi
fi
command -v ffmpeg >/dev/null 2>&1 || { echo "NEED_FFMPEG: install ffmpeg (Mac: brew install ffmpeg)"; exit 1; }

PY=""
for v in python3.12 python3.13 python3.11 python3.10 python3; do
  if command -v "$v" >/dev/null 2>&1 && "$v" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
    PY="$v"; break
  fi
done
[ -n "$PY" ] || { echo "NEED_PYTHON: install Python 3.10+"; exit 1; }

[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
if [ "$1" = "--full" ]; then
  .venv/bin/python -m pip install -q -r requirements-full.txt pytest
  # MediaPipe (person cut-outs) needs the EGL graphics library, missing on bare Linux servers.
  if [ "$(uname)" = "Linux" ] && ! ldconfig -p 2>/dev/null | grep -q libEGL.so.1; then
    (apt-get install -y -q libegl1 || sudo apt-get install -y -q libegl1) >/dev/null 2>&1 || \
      echo "Note: install libegl1 for person cut-outs (studio style)."
  fi
else
  .venv/bin/python -m pip install -q -r requirements.txt pytest
fi
./studio.sh sfx >/dev/null      # synthesise the sound-effect library
./studio.sh doctor && echo READY
