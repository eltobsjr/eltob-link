.PHONY: all check lint test apk install uninstall

all: check lint test

check:
	@python3 -c "import ast,sys; [ast.parse(open(f).read(), f) for f in sys.argv[1:]]" service/eltob-linkd service/link_service/*.py app/eltob-link app/link_app/*.py adb/link-adb adb/adb_lib.py adb/link_adb/*.py remote/link-remote remote/remote_lib.py remote/link-terminal remote/link-shell remote/terminal_lib.py remote/link-gamepad remote/gamepad_lib.py remote/link-speaker remote/speaker_lib.py tests/*.py tests/lab/*.py scripts/eltob-setup.py
	@bash -n install.sh tests/rig/rig.sh
	@d=$$(mktemp -d); for f in extension/*.js tests/rig/harness/*.js; do cp $$f $$d/x.mjs && node --check $$d/x.mjs || { rm -rf $$d; exit 1; }; done; rm -rf $$d
	@python3 scripts/eltob-setup.py contrast
	@echo "check ok"

# precisa do ruff (pip install ruff, ou dnf install ruff); configuração em pyproject.toml
lint:
	@ruff check .

# KDE Connect falso num barramento D-Bus privado: não toca no celular nem na sessão
test:
	@python3 -B -m unittest discover -s tests -v
	@node --test tests/test_model.mjs

# certificados do sistema: o JDK do SDKMAN desta máquina vem sem eles
apk:
	@cd android && ANDROID_HOME="$${ANDROID_HOME:-$$HOME/Android/Sdk}" JAVA_TOOL_OPTIONS="-Djavax.net.ssl.trustStore=/etc/pki/java/cacerts" ./gradlew assembleRelease

install:
	@./install.sh

uninstall:
	@rm -rf "$${XDG_DATA_HOME:-$$HOME/.local/share}/gnome-shell/extensions/link@eltobsjr.github.io" "$${XDG_DATA_HOME:-$$HOME/.local/share}/eltob-link" "$${XDG_DATA_HOME:-$$HOME/.local/share}/applications/io.github.eltobsjr.Link.Window.desktop" "$${XDG_DATA_HOME:-$$HOME/.local/share}/dbus-1/services/io.github.eltobsjr.Link.service"
	@grep -ls "^X-Eltob-Link=" "$${XDG_DATA_HOME:-$$HOME/.local/share}"/applications/org.kde.kdeconnect.*.desktop | xargs -r rm -f
	@echo "Removido."
