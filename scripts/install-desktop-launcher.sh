#!/bin/bash
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
APP="$HOME/Desktop/青龙仪表盘.app"
SRC="$REPO/scripts/qinglong-dashboard.applescript"
rm -rf "$APP"
osacompile -o "$APP" "$SRC"
echo "created $APP"
