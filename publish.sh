#!/usr/bin/env bash
# Açık veri reposunun gh-pages dalına yayınlar. Sadece verilen alt klasörü
# değiştirir, diğerlerini korur. Geçmiş tutulmaz (tek commit, force push),
# böylece repo boyutu büyümez.
# Kullanım: DATA_REPO=kullanici/nearrow-data ./yayinla.sh <yeni_site_klasoru> <alt_klasor>
# Actions'ın kendi geçici GITHUB_TOKEN'ı kullanılır; kalıcı anahtar yok.
set -euo pipefail
YENI="$1"; ALT="$2"
: "${DATA_REPO:?DATA_REPO ayarlanmalı}"
: "${GITHUB_TOKEN:?GITHUB_TOKEN gerekli}"
URL="https://x-access-token:${GITHUB_TOKEN}@github.com/${DATA_REPO}.git"
IS=$(mktemp -d)
git clone --depth 1 --branch gh-pages "$URL" "$IS/eski" 2>/dev/null || mkdir -p "$IS/eski"
mkdir -p "$IS/yeni"
# eski içeriği al (alt klasör hariç), yenisini üstüne koy
rsync -a --exclude .git --exclude "/${ALT}/" "$IS/eski/" "$IS/yeni/"
rsync -a --delete "${YENI}/${ALT}/" "$IS/yeni/${ALT}/"
touch "$IS/yeni/.nojekyll"
# Güvenlik: anahtar benzeri bir şey yayınlanmasın
if grep -rIlE '(apiKey=|api_key|BEGIN [A-Z ]*PRIVATE KEY|ghp_[A-Za-z0-9]{20}|github_pat_)' "$IS/yeni" ; then
  echo "HATA: yayın klasöründe anahtar benzeri metin var, yayın durduruldu"; exit 1
fi
cd "$IS/yeni"
git init -q -b gh-pages
git config user.name "nearrow-bot"
git config user.email "nearrow-bot@users.noreply.github.com"
git add -A
git commit -q -m "data $(date -u +%Y-%m-%dT%H:%MZ) (${ALT})"
git push -q -f "$URL" gh-pages
echo "yayınlandı: ${ALT}"
