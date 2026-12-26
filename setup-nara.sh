#!/bin/bash
mkdir -p ~/.claude
printf "Paste your NaraRouter API key and press enter: "
read K
printf '{\n "env": {\n  "ANTHROPIC_BASE_URL": "https://router.bynara.id",\n  "ANTHROPIC_AUTH_TOKEN": "%s",\n  "ANTHROPIC_MODEL": "agnes-2.5-flash"\n }\n}\n' "$K" > ~/.claude/settings.json
echo "DONE - NaraRouter connected. Now run: claude"
