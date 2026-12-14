"""Ações curtas no celular conectado."""
import json
import os
import time

import adb_lib as lib

from link_adb.connect import find_device, list_devices
from link_adb.runtime import LOG, emit, install_handlers

KEYEVENTS = {
    "back": 4, "home": 3, "recents": 187, "power": 26, "wakeup": 224,
    "volume-up": 24, "volume-down": 25, "mute": 164,
    "play-pause": 85, "next": 87, "previous": 88,
    "answer": 5, "hangup": 6,
}

DND_MODES = {"on": "priority", "priority": "priority", "alarms": "alarms", "none": "none", "off": "off"}


def online_serial(want=None, connect=True):
    devs = list_devices()
    last = lib.load_device()
    on = [d for d in lib.online(devs) if not want or d["serial"] == want]
    d = lib.pick_device(on, last)
    if d or not connect:
        return d["serial"] if d else None
    serial, *_ = find_device(last, None, timeout=4)
    return serial


def result(action, ok, text="", **extra):
    emit({"event": "result", "action": action, "ok": ok, "text": text, **extra})
    return 0 if ok else 1


def _dest_dir(a, sub="Celular"):
    base = os.path.expanduser(a.dest) if a.dest else os.path.join(os.path.expanduser("~"), "Imagens")
    path = base if a.dest else os.path.join(base, sub)
    os.makedirs(path, exist_ok=True)
    return path


def cmd_action(a):
    install_handlers()
    name = a.name
    LOG.write(f"ação {name}")
    if name == "forget":
        last = lib.forget_device()
        return result(name, True, "Celular esquecido", device=last)
    if name == "info":
        serial = online_serial(a.serial, connect=False)
        if not serial:
            emit({"event": "offline"})
            return result(name, False, code="phone_not_found")
        info = lib.device_info(serial, timeout=8)
        if not info:
            return result(name, False, code="device_offline")
        rec = lib.save_device({**info, "serial": serial, "online": True, "last_seen": int(time.time())})
        emit({"event": "device", "device": rec})
        return result(name, True)

    serial = online_serial(a.serial)
    if not serial:
        info = lib.error_info("phone_not_found")
        return result(name, False, info["text"], code="phone_not_found", hint=info["hint"])

    if name in KEYEVENTS:
        res = lib.adb("shell", "input", "keyevent", str(KEYEVENTS[name]), serial=serial, timeout=8)
        return result(name, res.ok, "" if res.ok else res.out[-200:])
    if name == "camera":
        res = lib.adb("shell", "am", "start", "-a", "android.media.action.STILL_IMAGE_CAMERA",
                      serial=serial, timeout=10)
        ok = res.ok and "Error" not in res.out
        return result(name, ok, "Câmera aberta no celular" if ok else "Não foi possível abrir a câmera")
    if name == "screenshot":
        path = os.path.join(_dest_dir(a), time.strftime("Celular %Y-%m-%d %H-%M-%S.png"))
        with open(path, "wb") as f:
            res = lib.run([lib.adb_path(), "-s", serial, "exec-out", "screencap", "-p"],
                          timeout=20, env=lib.adb_env(), stdout_file=f)
        ok = res.ok and os.path.getsize(path) > 8
        if ok:
            with open(path, "rb") as f:
                ok = f.read(8) == b"\x89PNG\r\n\x1a\n"
        if not ok:
            os.remove(path)
            return result(name, False, "Não foi possível capturar a tela", detail=res.out[-200:])
        return result(name, True, "Captura salva", path=path)
    if name == "pull-photo":
        script = ("ls -1t -d /sdcard/DCIM/Camera/* /sdcard/DCIM/Screenshots/* "
                  "/sdcard/Pictures/Screenshots/* 2>/dev/null | grep -v '/\\.' | head -n 1")
        res = lib.adb("shell", script, serial=serial, timeout=15)
        remote = res.out.strip().splitlines()[0].strip() if res.ok and res.out.strip() else ""
        if not remote.startswith("/sdcard/"):
            return result(name, False, "Nenhuma foto encontrada no celular")
        dest = _dest_dir(a)
        res = lib.adb("pull", "-a", remote, dest, serial=serial, timeout=180)
        path = os.path.join(dest, os.path.basename(remote))
        return result(name, res.ok, "Foto copiada" if res.ok else res.out[-200:], path=path)
    if name == "push":
        files = [f for f in a.files if os.path.isfile(f)]
        if not files:
            return result(name, False, "Nenhum arquivo para enviar")
        res = lib.adb("push", *files, "/sdcard/Download/", serial=serial, timeout=1800)
        text = (f"{len(files)} arquivo(s) enviado(s) para Download no celular" if res.ok
                else "Falha ao enviar: " + res.out[-200:])
        return result(name, res.ok, text, count=len(files))
    if name == "helper":
        # o app que religa a Depuração por Wi-Fi: instala e dá a permissão uma vez
        pkg = "io.github.eltobsjr.link.phone"
        apk = a.files[0] if a.files else ""
        if not os.path.isfile(apk):
            return result(name, False, "O app do celular não foi compilado neste PC")
        res = lib.adb("install", "-r", apk, serial=serial, timeout=120)
        if not res.ok or "Success" not in res.out:
            return result(name, False, "Não foi possível instalar o app no celular", hint=res.out[-200:])
        res = lib.adb("shell", lib.shell_cmd("pm", "grant", pkg, "android.permission.WRITE_SECURE_SETTINGS"),
                      serial=serial, timeout=15)
        if not res.ok or "Exception" in res.out:
            return result(name, False, "O celular não deu a permissão ao app",
                          hint="Em alguns aparelhos é preciso ligar «Depuração USB (config. de segurança)».")
        lib.adb("shell", lib.shell_cmd("am", "start", "-n", f"{pkg}/org.kde.kdeconnect.ui.MainActivity"), serial=serial, timeout=10)
        return result(name, True, "App instalado: o celular religa a depuração ao trocar de rede")
    if name == "notifications":
        res = lib.adb("shell", "dumpsys", "notification", "--noredact", serial=serial, timeout=20)
        if not res.ok:
            return result(name, False, "Não foi possível ler as notificações")
        items = lib.parse_notifications(res.out)
        labels = {}
        try:
            with open(lib.apps_file()) as f:
                labels = {x["pkg"]: x["label"] for x in json.load(f).get("apps", [])}
        except (OSError, ValueError, KeyError, TypeError):
            pass
        for it in items:
            it["app"] = labels.get(it["pkg"], it["pkg"].rsplit(".", 1)[-1].capitalize())
        emit({"event": "notifications", "items": items})
        return result(name, True)
    if name == "apps":
        env = lib.gpu_safe_env(lib.adb_env())
        res = lib.run([lib.scrcpy_path(), "-s", serial, "--list-apps"], timeout=45, env=env)
        apps = [x for x in lib.parse_apps(res.out)]
        if not apps:
            return result(name, False, "Não foi possível listar os apps", detail=res.out[-200:])
        try:
            os.makedirs(os.path.dirname(lib.apps_file()), exist_ok=True)
            with open(lib.apps_file(), "w") as f:
                json.dump({"serial": serial, "at": int(time.time()), "apps": apps}, f, ensure_ascii=False)
        except OSError:
            pass
        emit({"event": "apps", "items": apps})
        return result(name, True)
    if name == "call":
        number = lib.clean_number(a.files[0] if a.files else "")
        if not number:
            return result(name, False, "Número inválido")
        res = lib.adb("shell", lib.shell_cmd("am", "start", "-a", "android.intent.action.CALL",
                                             "-d", f"tel:{number}"), serial=serial, timeout=10)
        if res.ok and "Error" not in res.out and not lib.permission_denied(res.out):
            return result(name, True, f"Ligando para {number} — fale pelo celular")
        # sem permissão de ligar direto: abre o discador já com o número
        res = lib.adb("shell", lib.shell_cmd("am", "start", "-a", "android.intent.action.DIAL",
                                             "-d", f"tel:{number}"), serial=serial, timeout=10)
        if not res.ok:
            return result(name, False, "Não foi possível abrir o discador no celular")
        return result(name, True, f"Discador aberto no celular com {number} — toque em ligar")
    if name == "calllog":
        keys = ["number", "name", "type", "date", "duration"]
        res = lib.adb("shell", lib.shell_cmd("content", "query", "--uri", "content://call_log/calls",
                                             "--projection", ":".join(keys), "--sort", "date DESC"),
                      serial=serial, timeout=15)
        if lib.permission_denied(res.out):
            info = lib.error_info("permission_denied")
            return result(name, False, info["text"], code="permission_denied", hint=info["hint"])
        rows = lib.parse_content_rows(res.out, keys)[:20]
        kinds = {"1": "recebida", "2": "feita", "3": "perdida", "5": "recusada", "6": "bloqueada"}
        items = [{"number": r.get("number", ""), "name": r.get("name", ""),
                  "kind": kinds.get(r.get("type", ""), ""), "date": int(r.get("date", "0") or 0) // 1000,
                  "duration": int(r.get("duration", "0") or 0)} for r in rows]
        emit({"event": "calls", "items": items})
        return result(name, res.ok)
    if name == "sms-send":
        number = lib.clean_number(a.files[0] if a.files else "")
        body = a.files[1] if len(a.files) > 1 else ""
        if not number:
            return result(name, False, "Número inválido")
        # Abre o app de mensagens já preenchido: o envio é confirmado no celular (o adb
        # não tem permissão de enviar SMS sozinho sem app no celular).
        res = lib.adb("shell", lib.shell_cmd("am", "start", "-a", "android.intent.action.SENDTO",
                                             "-d", f"smsto:{number}", "--es", "sms_body", body,
                                             "--ez", "exit_on_sent", "true"),
                      serial=serial, timeout=10)
        ok = res.ok and "Error" not in res.out
        return result(name, ok, "Mensagem pronta no celular — toque em Enviar (na tela do celular)"
                      if ok else "Não foi possível abrir o app de mensagens")
    if name == "sms-list":
        keys = ["address", "body", "date", "read"]
        res = lib.adb("shell", lib.shell_cmd("content", "query", "--uri", "content://sms/inbox",
                                             "--projection", ":".join(keys), "--sort", "date DESC"),
                      serial=serial, timeout=15)
        if lib.permission_denied(res.out) or not res.ok:
            info = lib.error_info("permission_denied")
            return result(name, False, info["text"], code="permission_denied", hint=info["hint"])
        rows = lib.parse_content_rows(res.out, keys)[:20]
        items = [{"number": r.get("address", ""), "text": r.get("body", "")[:300],
                  "date": int(r.get("date", "0") or 0) // 1000, "unread": r.get("read") == "0"}
                 for r in rows]
        emit({"event": "sms", "items": items})
        return result(name, True)
    if name == "dnd":
        mode = DND_MODES.get(a.files[0] if a.files else "on", "priority")
        res = lib.adb("shell", lib.shell_cmd("cmd", "notification", "set_dnd", mode),
                      serial=serial, timeout=8)
        zen = lib.adb("shell", "settings get global zen_mode", serial=serial, timeout=8).out.strip()
        applied = (zen == "0") == (mode == "off") and zen in ("0", "1", "2", "3")
        if applied:
            try:
                lib.save_device({"dnd": zen != "0"})
            except OSError:
                pass
            return result(name, True, "Não perturbe ligado no celular" if mode != "off"
                          else "Não perturbe desligado no celular", dnd=zen != "0")
        lib.adb("shell", "am start -a android.settings.ZEN_MODE_SETTINGS", serial=serial, timeout=8)
        return result(name, False, "O celular não aceitou mudar o Não perturbe pelo adb",
                      hint="Abri a tela de Não perturbe no celular para você mudar lá.", detail=res.out[-200:])
    if name == "hotspot":
        for cmd in ("am start -n com.android.settings/.TetherSettings",
                    "am start -a android.settings.TETHER_SETTINGS",
                    "am start -a android.settings.WIRELESS_SETTINGS"):
            res = lib.adb("shell", cmd, serial=serial, timeout=8)
            if res.ok and "Error" not in res.out:
                return result(name, True, "Ajustes de ponto de acesso abertos no celular",
                              hint="Ligue o ponto de acesso lá e conecte o PC pela rede Wi-Fi dele.")
        return result(name, False, "Não foi possível abrir os ajustes de ponto de acesso")
    return result(name, False, f"Ação desconhecida: {name}")
