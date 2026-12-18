#!/usr/bin/env bash
# Copies the dispatcher and its sources into lyra's scripts directory, once.
# It never overwrites a file you already have: the scripts are meant to be
# edited, and an edited copy is yours.
#
# Run it from a clone (./install.sh) or straight from the network:
#   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/GeneralD/lyra-lyrics-scripts/HEAD/install.sh)"
set -euo pipefail

archive=https://github.com/GeneralD/lyra-lyrics-scripts/archive/refs/heads/main.tar.gz
dest=${LYRA_CONFIG_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/lyra}/scripts

# From a clone the files sit next to this script; run through `bash -c` there is
# no script file, so the archive is fetched into a temporary directory instead.
script=${BASH_SOURCE[0]:-}
if [ -n "$script" ] && [ -f "$script" ] && [ -f "$(dirname "$script")/lyrics-fallback.py" ]; then
  here=$(cd "$(dirname "$script")" && pwd)
else
  here=$(mktemp -d)
  trap 'rm -rf "$here"' EXIT
  curl -fsSL "$archive" | tar -xz -C "$here" --strip-components=1
fi

mkdir -p "$dest"
# File by file, so a sources/ directory you already have still gains the files
# it lacks, and nothing you edited is touched.
(cd "$here" && find lyrics-fallback.py sources -type f ! -name '*.pyc' ! -path '*/__pycache__/*') | sort |
  while IFS= read -r file; do
    if [ -e "$dest/$file" ]; then
      printf 'kept    %s (already there)\n' "$dest/$file"
    else
      mkdir -p "$dest/$(dirname "$file")"
      cp "$here/$file" "$dest/$file"
      printf 'copied  %s\n' "$dest/$file"
    fi
  done

cat <<TOML

Add this to your lyra config.toml, then pick a result from the menu bar item:

[lyrics]
fallback_command = ["/usr/bin/python3", "\$LYRA_CONFIG_DIR/scripts/lyrics-fallback.py"]
timeout_ms = 15_000
TOML
