#!/usr/bin/env bash
# One-time setup for teach-me-kit. Safe to re-run: it skips anything already present.
# Installs Python packages, downloads the kokoro voice model (fp32) and the fonts.
set -euo pipefail
REPO="$(cd "$(dirname "$0")" && pwd)"
MODELS="${TEACHKIT_MODELS:-$HOME/.cache/teachkit/models}"
FONTS="$REPO/fonts"
REL=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0

python3 -c "import kokoro_onnx, soundfile, PIL, numpy" 2>/dev/null || \
  pip install -q --break-system-packages kokoro-onnx soundfile pillow numpy 2>/dev/null || \
  pip install -q kokoro-onnx soundfile pillow numpy
command -v ffmpeg >/dev/null || { echo "ffmpeg is missing: install it (apt-get install -y ffmpeg / brew install ffmpeg)"; exit 1; }

mkdir -p "$MODELS"
# Reuse a model already on this machine if there is one
for old in /home/claude/shared/models; do
  for f in kokoro-v1.0.onnx voices-v1.0.bin; do
    [ -f "$MODELS/$f" ] || [ ! -f "$old/$f" ] || cp "$old/$f" "$MODELS/$f"
  done
done
# fp32 model: about 3.7x faster than the int8 file on typical cloud CPUs
get() { [ -f "$MODELS/$1" ] || { curl -sSL -o "$MODELS/$1.part" "$REL/$1" && mv "$MODELS/$1.part" "$MODELS/$1"; }; }
get kokoro-v1.0.onnx
get voices-v1.0.bin

# Fonts: Inter (UI text) and DejaVu Sans Mono (code). Use system copies if present.
mkdir -p "$FONTS"
have() { ls /usr/share/fonts/*/*/"$1" /usr/share/fonts/*/"$1" /Library/Fonts/"$1" "$HOME/Library/Fonts/$1" "$FONTS/$1" >/dev/null 2>&1; }
if ! have Inter-Regular.otf; then
  tmp=$(mktemp -d)
  curl -sSL -o "$tmp/inter.zip" https://github.com/rsms/inter/releases/download/v4.0/Inter-4.0.zip
  python3 - "$tmp/inter.zip" "$FONTS" <<'EOF'
import sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
for n in z.namelist():
    b = n.split('/')[-1]
    if b in ('Inter-Regular.otf', 'Inter-Bold.otf', 'Inter-SemiBold.otf'):
        open(sys.argv[2] + '/' + b, 'wb').write(z.read(n))
EOF
  rm -rf "$tmp"
fi
if ! have DejaVuSansMono.ttf; then
  tmp=$(mktemp -d)
  curl -sSL -o "$tmp/dv.zip" https://github.com/dejavu-fonts/dejavu-fonts/releases/download/version_2_37/dejavu-fonts-ttf-2.37.zip
  python3 - "$tmp/dv.zip" "$FONTS" <<'EOF'
import sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
for n in z.namelist():
    b = n.split('/')[-1]
    if b in ('DejaVuSansMono.ttf', 'DejaVuSansMono-Bold.ttf'):
        open(sys.argv[2] + '/' + b, 'wb').write(z.read(n))
EOF
  rm -rf "$tmp"
fi
echo "teach-me-kit ready. Models: $MODELS"
