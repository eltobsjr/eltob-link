#!/usr/bin/env bash
# Instala o serviço, o canal adb, a janela e a extensão do Eltob Link para o usuário. Não usa sudo, não ativa nem inicia nada.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
DEST="$DATA_HOME/eltob-link"
BUS_DIR="$DATA_HOME/dbus-1/services"

/usr/bin/python3 -c "import gi" 2>/dev/null || { echo "ERRO: falta python3-gobject (sudo dnf install python3-gobject)" >&2; exit 1; }
/usr/bin/gst-inspect-1.0 pipewiresrc >/dev/null 2>&1 && /usr/bin/gst-inspect-1.0 openh264enc >/dev/null 2>&1 ||
    echo "AVISO: a tela do PC no celular precisa de: sudo dnf install pipewire-gstreamer gstreamer1-plugin-openh264"
rpm -q vte291-gtk4 >/dev/null 2>&1 || echo "AVISO: sem o vte291-gtk4 o terminal não abre dentro da janela (abre separado)"
/usr/bin/python3 -c "import evdev" 2>/dev/null || echo "AVISO: o controle de jogo precisa de: sudo dnf install python3-evdev"
command -v pw-record >/dev/null && command -v pactl >/dev/null || echo "AVISO: a caixa de som precisa de: sudo dnf install pipewire-utils pulseaudio-utils"
rpm -q kde-connect >/dev/null 2>&1 || echo "AVISO: kde-connect não instalado (sudo dnf install kde-connect)"

mkdir -p "$DEST/service/link_service" "$DEST/adb/link_adb" "$DEST/remote" "$DEST/app/link_app" "$BUS_DIR" "$DATA_HOME/applications"
install -m 755 "$ROOT/service/eltob-linkd" "$DEST/service/"
install -m 644 "$ROOT"/service/link_service/*.py "$DEST/service/link_service/"
install -m 755 "$ROOT/adb/link-adb" "$DEST/adb/"
install -m 644 "$ROOT/adb/adb_lib.py" "$DEST/adb/"
install -m 644 "$ROOT"/adb/link_adb/*.py "$DEST/adb/link_adb/"
install -m 755 "$ROOT/remote/link-remote" "$DEST/remote/"
install -m 755 "$ROOT/remote/link-terminal" "$DEST/remote/"
install -m 755 "$ROOT/remote/link-shell" "$DEST/remote/"
install -m 755 "$ROOT/remote/link-gamepad" "$DEST/remote/"
install -m 755 "$ROOT/remote/link-speaker" "$DEST/remote/"
install -m 644 "$ROOT"/remote/*.py "$DEST/remote/"
install -m 755 "$ROOT/app/eltob-link" "$DEST/app/"
install -m 644 "$ROOT"/app/link_app/*.py "$DEST/app/link_app/"
/usr/bin/python3 "$ROOT/scripts/eltob-setup.py" render --template "$ROOT/app/style.tpl.css" \
    --out "$DEST/app/style.css" --title "Eltob Link"
# com a Central Eltob, a janela segue o tema em uso (o render acima só conhece a paleta do instalador)
ELTOB="$HOME/dev/linux/eltob-ui/bin/eltob"
[ ! -x "$ELTOB" ] || "$ELTOB" janela-link || echo "AVISO: a janela ficou com as cores do instalador; rode: eltob tema moldura"
sed "s|@DEST@|$DEST|" "$ROOT/app/io.github.eltobsjr.Link.Window.desktop.in" > "$DATA_HOME/applications/io.github.eltobsjr.Link.Window.desktop"

if [ ! -x "$DEST/scrcpy/scrcpy" ] && ! command -v scrcpy >/dev/null; then
    echo "AVISO: sem scrcpy o espelhamento não funciona"
fi

# O KDE Connect é só o motor: seus atalhos somem do menu, e o que ainda aparece leva o nome do Eltob Link.
# São cópias em ~/.local/share (o pacote não é tocado); «make uninstall» as apaga.
ICON=$(sed -n 's/^Icon=//p' "$ROOT/app/io.github.eltobsjr.Link.Window.desktop.in")
for name in app sms nonplasma daemon handler; do
    system="/usr/share/applications/org.kde.kdeconnect.$name.desktop"
    mine="$DATA_HOME/applications/org.kde.kdeconnect.$name.desktop"
    [ -f "$system" ] || continue
    { [ ! -e "$mine" ] || grep -q '^X-Eltob-Link=' "$mine"; } || continue     # um ajuste feito à mão fica
    awk -v icon="$ICON" '
        /^Name(\[[^]]*\])?=/ { if ($0 ~ /^Name=/) print "Name=Eltob Link"; next }
        /^(Icon|NoDisplay)=/ { next }
        { print }
        /^\[Desktop Entry\]/ { print "Icon=" icon; print "NoDisplay=true"; print "X-Eltob-Link=true" }
    ' "$system" > "$mine"
done

# app do celular: copia o já compilado (make apk), para o botão «Instalar no celular»
APK=$(ls "$ROOT"/android/build/outputs/apk/release/*.apk 2>/dev/null | head -1 || true)
if [ -z "${ELTOB_LINK_NO_APK:-}" ] && [ -n "$APK" ]; then
    install -m 644 "$APK" "$DEST/helper.apk"
fi

# QR code: um venv só com o segno
if [ -z "${ELTOB_LINK_NO_VENV:-}" ] && [ ! -x "$DEST/venv/bin/python" ]; then
    /usr/bin/python3 -m venv "$DEST/venv" && "$DEST/venv/bin/pip" install -q --disable-pip-version-check segno ||
        echo "AVISO: sem o segno o pareamento por QR não funciona (o código de 6 dígitos funciona)"
fi

cat > "$BUS_DIR/io.github.eltobsjr.Link.service" <<UNIT
[D-BUS Service]
Name=io.github.eltobsjr.Link
Exec=/usr/bin/python3 "$DEST/service/eltob-linkd"
UNIT
UUID="link@eltobsjr.github.io"
EXT="$DATA_HOME/gnome-shell/extensions/$UUID"
mkdir -p "$EXT/icons/glass"
install -m 644 "$ROOT"/extension/*.js "$ROOT/extension/metadata.json" "$EXT/"
install -m 644 "$ROOT"/extension/icons/glass/*.svg "$EXT/icons/glass/"
/usr/bin/python3 "$ROOT/scripts/eltob-setup.py" render --template "$ROOT/extension/stylesheet.tpl.css" \
    --out "$EXT/stylesheet.css" --title "Eltob Link"
echo "Instalado. Para ligar o ícone: sair e entrar na sessão e rodar  gnome-extensions enable $UUID"
