#!/bin/sh
# Builds the macOS app with the Loop Runner server inside it (Contents/Resources/backend), so the app can start its
# own server (app/lib/helper.dart). Only code goes in: never .env, databases or the local Python environment.
# Output: app/build/LoopRunner-mac.zip. Signed ad hoc (not notarized): the first open needs right-click > Open.
set -eu
cd "$(dirname "$0")/.."
(cd app && flutter build macos --release)
APP=app/build/macos/Build/Products/Release/LoopRunner.app
rsync -a --delete \
  --exclude '.env*' --exclude '*.db' --exclude '.venv' --exclude '__pycache__' --exclude '.pytest_cache' \
  --exclude 'tests' --exclude 'benchmarks' --exclude 'Dockerfile' \
  backend/ "$APP/Contents/Resources/backend/"
# Nothing secret slipped in
if find "$APP/Contents/Resources/backend" -name '.env*' -o -name '*.db' | grep -q .; then echo "secret or database in the bundle" >&2; exit 1; fi
codesign --force --deep --sign - "$APP"
rm -f app/build/LoopRunner-mac.zip
ditto -c -k --keepParent "$APP" app/build/LoopRunner-mac.zip
echo "app/build/LoopRunner-mac.zip ($(du -h app/build/LoopRunner-mac.zip | cut -f1))"
