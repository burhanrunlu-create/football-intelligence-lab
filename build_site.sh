#!/usr/bin/env bash
# Tarayıcı uygulamasını _site/ klasörüne derler (yayın, CI tarayıcı testi ve serve.sh aynı çıktıyı kullanır).
set -euo pipefail
cd "$(dirname "$0")"
rm -rf _site && mkdir -p _site/futbol_lab/sources
cp web/* _site/
cp research/lockbox_registry.json _site/
cp futbol_lab/*.py _site/futbol_lab/
cp futbol_lab/sources/*.py _site/futbol_lab/sources/
mkdir -p _site/results
cp research/results/*.json _site/results/
cp STATUS.md _site/
