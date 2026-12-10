#!/bin/bash
# Creates a SUBFLIX launcher on the macOS desktop.
# Run once from the project folder:  bash scripts/install-desktop-shortcut.sh
set -e
root="$(cd "$(dirname "$0")/.." && pwd)"

if ! grep -qs '^NTFY_TOPIC=.' "$root/.env"; then
  read -r -p "ntfy topic for phone notifications (press Enter to skip): " topic
  if [ -n "$topic" ]; then
    echo "NTFY_TOPIC=$topic" >> "$root/.env"
    echo "Saved the topic to .env"
  fi
fi

chmod +x "$root/scripts/start-subflix.command"
desktop="${SUBFLIX_DESKTOP:-$HOME/Desktop}"
launcher="$desktop/SUBFLIX.command"
printf '#!/bin/bash\nexec "%s/scripts/start-subflix.command"\n' "$root" > "$launcher"
chmod +x "$launcher"

echo "SUBFLIX launcher created on your desktop ($launcher). Double-click it to start."
