#!/usr/bin/env bash
# Build dist/jarvis-os.zip (no secrets, no data, no venv)
set -e; cd "$(dirname "$0")/.."; mkdir -p dist; rm -f dist/jarvis-os.zip
zip -rq dist/jarvis-os.zip . -x ".git/*" ".venv/*" "data/*" "dist/*" "*/__pycache__/*" "__pycache__/*" ".pytest_cache/*" "config/profile.yaml" ".env" "*.egg-info/*"
echo "dist/jarvis-os.zip"
