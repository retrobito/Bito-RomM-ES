#!/bin/bash

# Build script for Bito-RomM-ES

echo "🔨 Building Bito-RomM-ES..."

# Check if Python is installed
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 is required but not installed."
    exit 1
fi

# Create virtual environment
echo "📦 Creating virtual environment..."
python3 -m venv venv
source venv/bin/activate

# Install dependencies
echo "📥 Installing dependencies..."
pip install -r requirements.txt
pip install pyinstaller

# Build the app
echo "🏗️ Building macOS app..."
pyinstaller --name "Bito-RomM-ES" \
    --windowed \
    --onedir \
    --icon resources/icon.icns \
    --add-data "resources:resources" \
    --osx-bundle-identifier "io.github.retrobito.bito-romm-es" \
    main.py

echo "✅ Build complete!"
echo "📍 App location: dist/Bito-RomM-ES.app"
