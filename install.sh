#!/usr/bin/env bash
# Copies the dispatcher and its sources into lyra's scripts directory, once.
# It never overwrites a file you already have: the scripts are meant to be
# edited, and an edited copy is yours.
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
dest=${LYRA_CONFIG_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/lyra}/scripts

mkdir -p "$dest"
for item in lyrics-fallback.py sources; do
  if [ -e "$dest/$item" ]; then
    printf 'kept    %s (already there)\n' "$dest/$item"
  else
    cp -R "$here/$item" "$dest/$item"
    printf 'copied  %s\n' "$dest/$item"
  fi
done

cat <<TOML

Add this to your lyra config.toml, then pick a result from the menu bar item:

[lyrics]
fallback_command = ["/usr/bin/python3", "\$LYRA_CONFIG_DIR/scripts/lyrics-fallback.py"]
timeout_ms = 15_000
TOML
