#!/usr/bin/env bash
# Usage: bash push.sh
set -euo pipefail
USER_NAME="${1:-obedjoshua}"
SRC="$(cd "$(dirname "$0")" && pwd)"
URL="https://github.com/$USER_NAME/$USER_NAME.git"
WORK="$(mktemp -d)"

if ! git clone -q "$URL" "$WORK" 2>/dev/null; then
  if command -v gh >/dev/null; then
    gh repo create "$USER_NAME/$USER_NAME" --public
    git clone -q "$URL" "$WORK"
  else
    echo "First create an empty PUBLIC repo named $USER_NAME at https://github.com/new, then rerun."
    exit 1
  fi
fi

if [ -f "$WORK/README.md" ]; then
  read -r -p "This repo already has a README. Replace it? [y/N] " ok
  [ "$ok" = "y" ] || exit 0
fi

cp -r "$SRC/README.md" "$SRC/assets" "$SRC/profile" "$SRC/.github" "$SRC/push.sh" "$WORK/"
cd "$WORK"
git add -A README.md assets profile .github push.sh
if git diff --cached --quiet; then echo "Nothing to push."; exit 0; fi
git commit -q -m "Add animated profile README"
git push -q -u origin HEAD
echo "Done: https://github.com/$USER_NAME"
