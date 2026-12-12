#!/usr/bin/env bash
# Installs the optional third-party "effects" skill from its original source.
# It is NOT part of this project and is licensed for personal, non-commercial use only.
set -e
DEST="$HOME/.claude/skills/effects"
if [ -f "$DEST/SKILL.md" ]; then echo "Already installed at $DEST"; exit 0; fi
echo "Installing Vibha-Ramprakash/claude-video-effects to $DEST"
echo "Licence: PolyForm Noncommercial 1.0.0 - personal, non-commercial use only. Do not redistribute."
mkdir -p "$(dirname "$DEST")"
git clone --depth 1 https://github.com/Vibha-Ramprakash/claude-video-effects "$DEST"
# Its face/person tracking (MediaPipe) needs the EGL graphics library, missing on bare Linux servers.
if [ "$(uname)" = "Linux" ] && ! ldconfig -p 2>/dev/null | grep -q libEGL.so.1; then
  echo "Installing libEGL for MediaPipe"; (apt-get install -y -q libegl1 || sudo apt-get install -y -q libegl1) >/dev/null
fi
echo "Done. Its own setup runs the first time an effect is used (see $DEST/SKILL.md)."
