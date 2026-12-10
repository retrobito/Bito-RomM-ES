#!/bin/bash
# Build script for BitoRomMES (macOS .app)
set -euo pipefail
cd "$(dirname "$0")"

APP_NAME="BitoRomMES"
BUNDLE_ID="io.github.retrobito.bito-romm-es"
VERSION="$(python3 -c 'import app_info; print(app_info.APP_VERSION)')"

echo "🔨 Building $APP_NAME $VERSION..."

if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 is required but not installed."
    exit 1
fi

# Reuse the virtual environment if it works. Its python is called directly
# (not activate/pip), since those scripts break if the project folder moves.
if [ -d venv ] && ! venv/bin/python -m pip --version &> /dev/null; then
    echo "♻️  The virtual environment is broken (was the folder moved?). Recreating it..."
    rm -rf venv
fi
if [ ! -d venv ]; then
    echo "📦 Creating virtual environment..."
    python3 -m venv venv
fi
PY="$PWD/venv/bin/python"

echo "📥 Installing dependencies..."
"$PY" -m pip install -q --upgrade pip
"$PY" -m pip install -q -r requirements.txt
"$PY" -m pip install -q pyinstaller

# App icon, generated from assets/icon.png (see tools/make_icon.py)
ICON_ARGS=()
if [ -f assets/icon.png ]; then
    echo "🎨 Making the app icon..."
    "$PY" tools/make_icon.py build/icon
    ICON_ARGS=(--icon build/icon/icon.icns --add-data "build/icon/icon.png:assets")
else
    echo "ℹ️  No assets/icon.png, building with the default icon."
fi

echo "🏗️  Building macOS app..."
"$PY" -m PyInstaller --noconfirm --clean \
    --name "$APP_NAME" \
    --windowed \
    --onedir \
    --osx-bundle-identifier "$BUNDLE_ID" \
    --add-data "assets/fonts:assets/fonts" \
    ${ICON_ARGS[@]+"${ICON_ARGS[@]}"} \
    main.py

# The app's languages, so macOS shows its own parts of the app (e.g. the
# folder picker) in Spanish when the system is in Spanish
PLIST="dist/$APP_NAME.app/Contents/Info.plist"
plutil -remove CFBundleLocalizations "$PLIST" 2> /dev/null || true
plutil -insert CFBundleLocalizations -json '["en", "es"]' "$PLIST"

# The version shown in Finder's Get Info and About
plutil -replace CFBundleShortVersionString -string "$VERSION" "$PLIST"
plutil -replace CFBundleVersion -string "$VERSION" "$PLIST"

# Editing Info.plist breaks the signature PyInstaller added, and a downloaded
# app with a broken signature is reported as "damaged". Sign it again (ad hoc,
# there's no Developer ID yet) and stop if the signature still isn't valid.
echo "🔏 Signing the app..."
codesign --force --sign - "dist/$APP_NAME.app"
if ! codesign --verify --deep --strict "dist/$APP_NAME.app"; then
    echo "❌ The app's signature isn't valid, so macOS would say it's damaged."
    exit 1
fi

# Disk image for GitHub Releases: the app plus a link to Applications, so it
# can be dragged across
echo "💿 Making the disk image..."
DMG="dist/$APP_NAME-$VERSION.dmg"
STAGE="build/dmg"
rm -rf "$STAGE" "$DMG"
mkdir -p "$STAGE"
ditto "dist/$APP_NAME.app" "$STAGE/$APP_NAME.app"
ln -s /Applications "$STAGE/Applications"
hdiutil create -quiet -volname "$APP_NAME $VERSION" -srcfolder "$STAGE" \
    -fs HFS+ -format UDZO -ov "$DMG"
rm -rf "$STAGE"

echo "✅ Build complete!"
echo "📍 App location: dist/$APP_NAME.app"
echo "📍 Disk image: $DMG"
