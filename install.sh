#!/usr/bin/env bash
# Instala o serviço, o canal adb, a janela e a extensão do Eltob Link para o usuário. Não usa sudo, não ativa nem inicia nada.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
DEST="$DATA_HOME/eltob-link"
BUS_DIR="$DATA_HOME/dbus-1/services"

/usr/bin/python3 -c "import gi" 2>/dev/null || { echo "ERRO: falta python3-gobject (sudo dnf install python3-gobject)" >&2; exit 1; }
rpm -q kde-connect >/dev/null 2>&1 || echo "AVISO: kde-connect não instalado (sudo dnf install kde-connect)"

mkdir -p "$DEST/service/link_service" "$DEST/adb" "$DEST/app/link_app" "$BUS_DIR" "$DATA_HOME/applications"
install -m 755 "$ROOT/service/eltob-linkd" "$DEST/service/"
install -m 644 "$ROOT"/service/link_service/*.py "$DEST/service/link_service/"
install -m 755 "$ROOT/adb/link-adb" "$DEST/adb/"
install -m 644 "$ROOT/adb/adb_lib.py" "$DEST/adb/"
install -m 755 "$ROOT/app/eltob-link" "$DEST/app/"
install -m 644 "$ROOT"/app/link_app/*.py "$DEST/app/link_app/"
/usr/bin/python3 "$ROOT/scripts/eltob-setup.py" render --template "$ROOT/app/style.tpl.css" \
    --out "$DEST/app/style.css" --title "Eltob Link"
sed "s|@DEST@|$DEST|" "$ROOT/app/io.github.eltobsjr.Link.Window.desktop.in" > "$DATA_HOME/applications/io.github.eltobsjr.Link.Window.desktop"

# pareamento antigo do Celular Indicator: aproveita, para não parear de novo
OLD="$DATA_HOME/celular/last-device.json"
[ -f "$OLD" ] && [ ! -f "$DEST/last-device.json" ] && cp "$OLD" "$DEST/"

# scrcpy: copia o que o Celular Indicator baixou; sem ele, vale o do sistema
if [ ! -x "$DEST/scrcpy/scrcpy" ] && [ -x "$DATA_HOME/celular/scrcpy/scrcpy" ]; then
    cp -a "$DATA_HOME/celular/scrcpy" "$DEST/scrcpy"
fi
if [ ! -x "$DEST/scrcpy/scrcpy" ] && ! command -v scrcpy >/dev/null; then
    echo "AVISO: sem scrcpy o espelhamento não funciona"
fi

# app do celular: copia o já compilado (make apk), para o botão «Instalar no celular»
APK=$(ls "$ROOT"/android/build/outputs/apk/release/*.apk 2>/dev/null | head -1 || true)
if [ -z "${ELTOB_LINK_NO_APK:-}" ] && [ -n "$APK" ]; then
    install -m 644 "$APK" "$DEST/helper.apk"
fi

# QR code: um venv só com o segno (como no Celular Indicator)
if [ -z "${ELTOB_LINK_NO_VENV:-}" ] && [ ! -x "$DEST/venv/bin/python" ]; then
    /usr/bin/python3 -m venv "$DEST/venv" && "$DEST/venv/bin/pip" install -q --disable-pip-version-check segno ||
        echo "AVISO: sem o segno o pareamento por QR não funciona (o código de 6 dígitos funciona)"
fi

cat > "$BUS_DIR/io.github.eltobsjr.Link.service" <<UNIT
[D-BUS Service]
Name=io.github.eltobsjr.Link
Exec=/usr/bin/python3 "$DEST/service/eltob-linkd"
UNIT
UUID="link@eltobsjr.gmail.com"
EXT="$DATA_HOME/gnome-shell/extensions/$UUID"
mkdir -p "$EXT/icons/glass"
install -m 644 "$ROOT"/extension/*.js "$ROOT/extension/metadata.json" "$EXT/"
install -m 644 "$ROOT"/extension/icons/glass/*.svg "$EXT/icons/glass/"
/usr/bin/python3 "$ROOT/scripts/eltob-setup.py" render --template "$ROOT/extension/stylesheet.tpl.css" \
    --out "$EXT/stylesheet.css" --title "Eltob Link"
echo "Instalado. Para ligar o ícone: sair e entrar na sessão e rodar  gnome-extensions enable $UUID"
