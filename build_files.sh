#!/bin/bash
set -e
echo "Building Vercel deployment packages..."

# Install dependencies using uv if available, or pip with --break-system-packages
if command -v uv >/dev/null 2>&1; then
    echo "Installing dependencies with uv..."
    uv pip install --system -r requirements.txt || python3 -m pip install -r requirements.txt --break-system-packages
else
    echo "Installing dependencies with pip..."
    python3 -m pip install -r requirements.txt --break-system-packages
fi

echo "Collecting static assets..."
python3 manage.py collectstatic --noinput

echo "Vercel build completed successfully."
