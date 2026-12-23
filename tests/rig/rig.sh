#!/usr/bin/env bash
# GNOME Shell aninhado e isolado: barra lateral real + Eltob Link + KDE Connect falso.
# Não toca na sessão, no dconf real nem no celular.
# Depende das extensões listadas em LIST estarem instaladas (é o ambiente do autor). Uso: tests/rig/rig.sh <pasta-de-saída> [moldura|atual]
set -euo pipefail
OUT=$(realpath -m "${1:?pasta de saída}"); mkdir -p "$OUT"
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SRC="$HOME/.local/share/gnome-shell/extensions"
WORK=$(mktemp -d "${TMPDIR:-/tmp}/eltob-link-rig.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
EXT="$WORK/data/gnome-shell/extensions"; mkdir -p "$EXT/rig-harness@local" "$WORK/config" "$WORK/state"

LIST=(dash-to-panel@jderose9.github.com eltob-sidebar@eltobsjr.gmail.com whatsapp-bridge@eltobsjr.gmail.com claude-usage@eltobsjr.gmail.com)
for e in "${LIST[@]}"; do cp -rL "$SRC/$e" "$EXT/$e"; done
ELTOB_LINK_NO_VENV=1 ELTOB_LINK_NO_APK=1 XDG_DATA_HOME="$WORK/data" "$ROOT/install.sh" > /dev/null
rm -f "$WORK/data/eltob-link/last-device.json"   # o rig nunca usa o pareamento real
mkdir -p "$WORK/adb"; printf 'List of devices attached\n' > "$WORK/adb/devices"
# pareamento adb de mentira, para as telas que dependem dele
printf '{"serial":"192.168.1.42:37123","name":"Galaxy A55"}' > "$WORK/rig-device.json"
printf '{"apps":[{"pkg":"com.whatsapp","label":"WhatsApp"},{"pkg":"com.spotify.music","label":"Spotify"},{"pkg":"com.google.android.gm","label":"Gmail"},{"pkg":"br.com.nu","label":"Nubank"},{"pkg":"org.mozilla.firefox","label":"Firefox"}]}' > "$WORK/data/eltob-link/apps-cache.json"
# fotos, contatos e um arquivo recebido de mentira
CAMERA="$WORK/sftp/storage/emulated/0/DCIM/Camera"; mkdir -p "$CAMERA" "$WORK/data/kpeoplevcard/kdeconnect-abc"
n=0; for f in /usr/share/backgrounds/*/default/*.png /usr/share/backgrounds/gnome/*.jpg /usr/share/pixmaps/*.png; do
    [ -f "$f" ] && { cp "$f" "$CAMERA/foto$n.${f##*.}"; n=$((n + 1)); }; [ "$n" -ge 9 ] && break
done
printf 'BEGIN:VCARD\nFN:Ana Souza\nTEL:(11) 98888-7777\nEND:VCARD\n' > "$WORK/data/kpeoplevcard/kdeconnect-abc/1.vcf"
mkdir -p "$WORK/state/eltob-link"
printf '[{"url":"file:///home/x/Downloads/contrato.pdf","at":%s}]' "$(date +%s)" > "$WORK/state/eltob-link/received.json"
# o QR precisa do segno: usa um venv que já exista (só leitura)
v="$HOME/.local/share/eltob-link/venv"
[ -x "$v/bin/python" ] && ln -s "$v" "$WORK/data/eltob-link/venv"
cp "$ROOT"/tests/rig/harness/* "$EXT/rig-harness@local/"
dconf dump /org/gnome/shell/extensions/ > "$WORK/ext.dconf"
dconf dump /org/gnome/desktop/interface/ > "$WORK/iface.dconf"
mkdir -p "$WORK/config/eltob-theme"; echo "{\"geral\":\"${2:-moldura}\"}" > "$WORK/config/eltob-theme/tema.json"
ENABLED="[$(printf "'%s'," "${LIST[@]}")'link@eltobsjr.github.io','rig-harness@local']"

cat > "$WORK/run.sh" <<RUN
set -e
dconf load /org/gnome/shell/extensions/ < "$WORK/ext.dconf"
dconf load /org/gnome/desktop/interface/ < "$WORK/iface.dconf"
python3 -I - <<'PY'
import ast, json, subprocess
base = '/org/gnome/shell/extensions/dash-to-panel/'
get = lambda k: subprocess.check_output(['dconf', 'read', base + k], text=True).strip()
put = lambda k, v: subprocess.run(['dconf', 'write', base + k, v], check=True)
first = next(iter(json.loads(ast.literal_eval(get('panel-element-positions'))).values()))
put('panel-element-positions', repr(json.dumps({"0": first})))
put('panel-positions', repr(json.dumps({"0": "LEFT"})))
put('panel-sizes', repr(json.dumps({"0": 76})))
PY
gsettings set org.gnome.shell disable-user-extensions false
gsettings set org.gnome.shell welcome-dialog-last-shown-version 9999
sleep 1
cp "$WORK/rig-device.json" "$WORK/data/eltob-link/last-device.json"
[ -s "\$XDG_CONFIG_HOME/dconf/user" ] || { echo "ISOLATION FAILED"; exit 1; }
gsettings set org.gnome.shell enabled-extensions "$ENABLED"
ELTOB_LINK_TEST=1 FAKE_SFTP="$WORK/sftp" python3 "$ROOT/tests/fake_kdeconnectd.py" '{"abc": {"name": "Galaxy A55", "isReachable": true, "isPaired": true, "charge": 78, "isCharging": false, "cellularNetworkType": "5G", "cellularNetworkStrength": 4}}' &
FAKE=\$!
sleep 1
CLAUDE_USAGE_DEMO=1 RIG_TELA=eltob-link-rig-${2:-moldura} RIG_DIR="$OUT" timeout 220 gnome-shell --headless --wayland --wayland-display=eltob-link-rig-${2:-moldura} --no-x11 --virtual-monitor 1280x900 || true
kill \$FAKE 2>/dev/null || true
RUN
env -u DISPLAY -u WAYLAND_DISPLAY GDK_BACKEND=wayland XDG_DATA_HOME="$WORK/data" \
    LINKADB_HOME="$WORK/data/eltob-link" LINKADB_STATE="$WORK/state/adb" FAKE_ADB_DIR="$WORK/adb" \
    LINKADB_ADB="$ROOT/tests/fakes/adb" LINKADB_SCRCPY="$ROOT/tests/fakes/scrcpy" XDG_CONFIG_HOME="$WORK/config" XDG_CACHE_HOME="$WORK/cache" XDG_STATE_HOME="$WORK/state" \
    dbus-run-session -- bash "$WORK/run.sh" > "$OUT/log.txt" 2>&1 || true
grep -E "RIG|JS ERROR|ISOLATION|link@|eltob-link" "$OUT/log.txt" | head -60
