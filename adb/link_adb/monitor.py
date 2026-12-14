"""Acompanhar o celular (eventos e presença) e diagnosticar a conexão."""
import io
import json
import queue
import subprocess
import threading
import time

import adb_lib as lib

from link_adb.actions import online_serial
from link_adb.connect import check_tools, find_device, list_devices, pc_network, refresh_adb_server
from link_adb.runtime import LOG, RT, _child_setup, emit, install_handlers


def cmd_watch(a):
    """Sincronização em tempo real *por evento*: acompanha o buffer de eventos do logcat
    do celular (notification_enqueue / battery_level) — o processo fica bloqueado lendo,
    sem polling. Notificação nova → um `dumpsys notification` (com debounce) → avisa só
    as novas. Termina sozinho quando o celular sai da rede.
    """
    install_handlers()
    serial = online_serial(a.serial, connect=True)
    if not serial:
        emit({"event": "offline"})
        return 1
    emit({"event": "watching", "serial": serial})
    LOG.write(f"tempo real: acompanhando {serial}", sync=True)

    def snapshot():
        res = lib.adb("shell", "dumpsys", "notification", "--noredact", serial=serial, timeout=20)
        return lib.parse_notifications(res.out, limit=50) if res.ok else []

    labels = {}
    try:
        with open(lib.apps_file()) as f:
            labels = {x["pkg"]: x["label"] for x in json.load(f).get("apps", [])}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    seen = {(n["pkg"], n["title"], n["text"]) for n in snapshot()}
    cmd = [lib.adb_path(), "-s", serial, "logcat", "-b", "events", "-T", "1", "-v", "brief",
           "-s", "notification_enqueue", "battery_level"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL, env=lib.adb_env(), preexec_fn=_child_setup)
    RT.child = proc
    lines = queue.Queue()

    def reader():
        for raw in io.TextIOWrapper(proc.stdout, encoding="utf-8", errors="replace"):
            lines.put(raw)
        lines.put(None)

    threading.Thread(target=reader, daemon=True).start()
    def announce_new():
        fresh = []
        for n in snapshot():
            key = (n["pkg"], n["title"], n["text"])
            if key not in seen:
                seen.add(key)
                n["app"] = labels.get(n["pkg"], n["pkg"].rsplit(".", 1)[-1].capitalize())
                fresh.append(n)
        for n in fresh[:5]:
            emit({"event": "notification", **n})

    pending_at, last_fetch, last_battery = None, 0.0, None
    while True:
        # bloqueia até chegar evento; só acorda antes se houver um debounce pendente
        wait = None
        if pending_at:
            wait = max(0.05, max(pending_at, last_fetch + 5) - time.monotonic())
        try:
            line = lines.get(timeout=wait)
        except queue.Empty:
            line = ""
        if line is None:
            if pending_at:
                announce_new()  # última rajada antes de a conexão cair
            break
        ev = lib.parse_event_line(line) if line else None
        if ev and ev[0] == "battery" and ev[1] != last_battery:
            last_battery = ev[1]
            emit({"event": "battery", "level": ev[1]})
        elif ev and ev[0] == "notification" and ev[1] not in lib._NOISY_PKGS:
            pending_at = pending_at or time.monotonic() + 1.5  # junta rajadas
        now = time.monotonic()
        if pending_at and now >= pending_at and now - last_fetch >= 5:
            pending_at, last_fetch = None, now
            announce_new()
    proc.wait()
    RT.child = None
    LOG.write(f"tempo real: logcat terminou ({proc.returncode}) — celular fora da rede?", sync=True)
    try:
        lib.save_device({"online": False, "last_seen": int(time.time())})
    except OSError:
        pass
    emit({"event": "offline"})
    return 0


def cmd_presence(a):
    """Sonda leve: o celular está na rede e acessível? Não abre scrcpy.

    A extensão chama isto quando a rede muda, o PC acorda ou o menu abre com o celular
    offline. Se o PC trocou de rede, reinicia o servidor adb (o mDNS dele não acompanha)."""
    install_handlers()
    last = lib.load_device()

    def done(online, code=None, **extra):
        emit({"event": "presence", "online": online, "code": code, **extra})
        return 0

    if not last:
        return done(False, "never_paired")
    code, nets, lans = pc_network()
    if code:
        return done(False, code)
    res, net_fp = refresh_adb_server(nets)
    code = lib.classify_server(res)
    if code:
        return done(False, code)
    serial, name, addr, code, _saw = find_device(last, a.serial, timeout=a.search_timeout)
    if serial:
        update = {"serial": serial, "online": True, "last_seen": int(time.time()), "net": net_fp}
        if addr:
            update["addr"] = addr
            update["port"] = lib.split_addr(addr)[1]
        if name and not name.startswith("_"):
            update["mdns_name"] = name
        rec = lib.save_device(update)
        emit({"event": "device", "device": rec})
        return done(True)
    diag, details = lib.diagnose_unreachable(last, nets, fp=net_fp)
    if diag == "phone_not_found" and code:
        diag = code
    try:
        lib.save_device({"online": False})
    except OSError:
        pass
    return done(False, diag, details=details)


def cmd_diagnose(a):
    install_handlers()
    items = []

    def add(level, text):
        items.append({"level": level, "text": text})
        emit({"event": "check", "level": level, "text": text})

    last = lib.load_device()
    code, ver = check_tools()
    if code:
        add("error", lib.error_info(code)["text"])
    else:
        add("ok", f"adb e scrcpy {'.'.join(map(str, ver)) if ver else ''} instalados")
    nets = lib.local_networks()
    lans = lib.lan_networks(nets)
    wifi = lib.wifi_status()
    if lans:
        add("ok", "PC na rede " + ", ".join(f"{n.network} ({i})" for i, n in lans[:3]))
    else:
        add("error", "PC sem rede local")
    if wifi:
        if not wifi["enabled"]:
            add("warn" if wifi["ethernet"] else "error", "Wi-Fi do PC desligado")
        elif wifi["connected"]:
            add("ok", f"Wi-Fi do PC conectado em «{wifi['ssid']}»")
    vpns = lib.active_vpns(nets)
    if vpns:
        via = lib.default_route_iface() in vpns
        add("warn" if via else "ok",
            f"VPN ativa: {', '.join(vpns)}" + (" (todo o tráfego passa por ela!)" if via else " (não é a rota padrão)"))
    fw = lib.firewall_blocks_mdns()
    if fw:
        add("warn", "O firewall não libera mDNS (5353/UDP) na zona padrão")
    elif fw is False:
        add("ok", "Firewall libera mDNS")
    res = lib.adb("start-server", timeout=20)
    scode = lib.classify_server(res)
    add("error" if scode else "ok", lib.error_info(scode)["text"] if scode else "Servidor adb rodando")
    if not scode:
        add("ok" if lib.mdns_ok() else "error",
            "Descoberta mDNS do adb funcionando" if lib.mdns_ok() else "Descoberta mDNS do adb indisponível")
        services = lib.parse_mdns(lib.adb("mdns", "services", timeout=5).out)
        connects = [s for s in services if s[1].startswith("_adb-tls-connect")]
        mine = [s for s in connects if lib.mdns_instance_matches(s[0], last)]
        if mine:
            add("ok", f"Celular visível na rede em {mine[0][2]}")
        elif connects:
            add("warn", f"{len(connects)} aparelho(s) com Depuração por Wi-Fi visível(is), mas não o último usado")
        else:
            add("warn", "Nenhum celular com Depuração por Wi-Fi visível na rede")
        for d in list_devices():
            level = "ok" if d["state"] == "device" else "warn"
            add(level, f"adb: {d.get('model') or d['serial']} — {d['state']}")
    if last:
        ip = last.get("ip")
        if ip:
            same = lib.same_subnet(ip, lans)
            add("ok" if same else "error",
                f"Último IP do celular {ip} " + ("está na mesma rede do PC" if same else "NÃO está na rede do PC"))
    diag = None
    online = [d for d in list_devices() if d["state"] == "device"] if not scode else []
    if not online:
        diag, _details = lib.diagnose_unreachable(last, nets)
    info = lib.error_info(diag) if diag else {"code": None, "text": "Tudo certo: o celular está conectado", "hint": ""}
    emit({"event": "diagnosis", "items": items, **info})
    return 0
