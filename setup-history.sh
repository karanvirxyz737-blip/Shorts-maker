#!/bin/bash
mkdir -p ~/history-studio/images ~/history-studio/audio ~/history-studio/scripts ~/history-studio/renders
cp -r ~/Shorts-maker/history-studio/README.md ~/history-studio/ 2>/dev/null
echo "Checking tools..."
command -v node && node -v || echo "Node missing: pkg install nodejs"
command -v ffmpeg >/dev/null && echo "ffmpeg OK" || echo "ffmpeg missing: pkg install ffmpeg"
command -v python >/dev/null && echo "python OK" || echo "python missing: pkg install python"
echo "DONE - history-studio ready in ~/history-studio"
