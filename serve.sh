#!/usr/bin/env bash
# Codespaces veya herhangi bir Linux ortamında tarayıcı uygulamasını sunar.
set -euo pipefail
cd "$(dirname "$0")"
./build_site.sh
echo "Uygulama: http://localhost:8000"
python3 -m http.server 8000 --directory _site
