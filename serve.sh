#!/usr/bin/env bash
# Codespaces veya herhangi bir Linux ortamında tarayıcı uygulamasını sunar.
set -euo pipefail
cd "$(dirname "$0")"
rm -rf _site && mkdir -p _site/futbol_lab
cp web/* _site/ && cp research/lockbox_registry.json _site/ && mkdir -p _site/futbol_lab/sources && cp futbol_lab/*.py _site/futbol_lab/ && cp futbol_lab/sources/*.py _site/futbol_lab/sources/
echo "Uygulama: http://localhost:8000"
python3 -m http.server 8000 --directory _site
