#!/bin/sh
# Adds something to click, so the terminal is not needed again.
set -e
FOLDER="$(cd "$(dirname "$0")/.." && pwd)"

if [ "$(uname)" = "Darwin" ]; then
    TARGET="$HOME/Desktop/Spending.command"
    printf '#!/bin/sh\ncd "%s" && make start\n' "$FOLDER" >"$TARGET"
    chmod +x "$TARGET"
    echo "Added \"Spending\" to your Desktop. Double-click it to open the app."
else
    APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
    mkdir -p "$APPS"
    cat >"$APPS/auto-spending-analyser.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Spending
Comment=See where your money goes each month
Exec=make -C "$FOLDER" start
Icon=accessories-calculator
Terminal=false
Categories=Office;Finance;
EOF
    echo "Added \"Spending\" to your applications menu. Search for it like any other app."
fi
