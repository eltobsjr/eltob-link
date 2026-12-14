"""Achar, parear e conectar o celular pela Depuração por Wi-Fi."""
import os
import random
import time

import adb_lib as lib

from link_adb.runtime import LOG, RT, emit, emit_state, emit_warning, step

PAIR_TIMEOUT = 180

SEARCH_TIMEOUT = 15


def list_devices():
    return lib.parse_devices(lib.adb("devices", "-l", timeout=8).out)


def find_device(last, want=None, timeout=SEARCH_TIMEOUT, ip_hint=None):
    """Espera um aparelho online, conectando pelos serviços mDNS (e pelo IP:porta salvo).

    Retorna (serial, mdns_name, addr, código_do_último_problema, viu_algum_serviço).
    """
    end = time.monotonic() + timeout
    tried, addr_name, name_addr = set(), {}, {}
    last_code, saw_services, direct_tried, disconnected = None, False, False, set()
    started, restarted = time.monotonic(), False
    while True:
        devs = list_devices()
        on = lib.online(devs)
        if want:
            on = [d for d in on if d["serial"] == want]
        d = lib.pick_device(on, last)
        if d:
            addr = d["serial"] if ":" in d["serial"] else None
            name = addr_name.get(addr)
            for n, a in name_addr.items():
                if d["serial"].startswith(n + "."):  # serial mDNS: "adb-XXX-yyy._adb-tls-connect._tcp"
                    name, addr = n, a
            return d["serial"], name, addr, None, True
        for x in devs:
            if x["state"] == "unauthorized":
                last_code = "unauthorized"
            elif x["state"] == "offline" and lib.is_wireless(x["serial"]) and x["serial"] not in disconnected:
                disconnected.add(x["serial"])
                lib.adb("disconnect", x["serial"], timeout=5)  # conexão velha (IP/porta mudou)
        if time.monotonic() >= end:
            break
        services = lib.parse_mdns(lib.adb("mdns", "services", timeout=5).out)
        connects = [s for s in services if s[1].startswith("_adb-tls-connect")]
        saw_services = saw_services or bool(connects)
        if not connects and not saw_services and not restarted and time.monotonic() - started > 6:
            # seis segundos sem NENHUM serviço mDNS: o servidor adb pode estar preso à rede antiga
            restarted = True
            if lib.adb_restart_allowed() and lib.adb_restart_safe():
                LOG.write("mDNS sem serviços: reiniciando o servidor adb uma vez")
                lib.note_adb_restart()
                lib.adb("kill-server", timeout=8)
                lib.adb("start-server", timeout=20)
        mine = [s for s in connects if lib.mdns_instance_matches(s[0], last)
                or (ip_hint and s[2].startswith(ip_hint + ":"))]
        for name, _kind, addr in (mine or connects):
            addr_name[addr] = name
            name_addr[name] = addr
            if addr in tried:
                continue
            tried.add(addr)
            res = lib.adb("connect", addr, timeout=8)
            ok, code = lib.classify_connect(res.out)
            LOG.write(f"adb connect {addr}: {res.out[:120]}")
            if not ok:
                last_code = code
        if not connects and last and last.get("addr") and not direct_tried:
            direct_tried = True
            ip, port = lib.split_addr(last["addr"])
            if ip and lib.tcp_probe(ip, port, timeout=1.5) == "open":
                res = lib.adb("connect", last["addr"], timeout=8)
                ok, code = lib.classify_connect(res.out)
                if not ok:
                    last_code = code
        time.sleep(1.5)
    return None, None, None, last_code, saw_services


def make_qr(name, password):
    try:
        import segno  # só aqui: fora do pareamento não paga o custo do import
    except ImportError:
        return None
    rt = lib.runtime_dir()
    for old in os.listdir(rt):
        if old.startswith("qr-") and old.endswith(".png"):
            try:
                os.remove(os.path.join(rt, old))
            except OSError:
                pass
    path = os.path.join(rt, f"qr-{name}.png")
    segno.make(f"WIFI:T:ADB;S:{name};P:{password};;", error="m", micro=False).save(
        path, kind="png", scale=8, border=4, dark="#000000", light="#ffffff")
    return path


def pair_qr():
    """Mostra o QR e espera o celular. Retorna (ip, código_de_erro)."""
    name = "celular-%04d" % random.randint(0, 9999)
    password = "%06d" % random.randint(0, 999999)
    RT.qr_path = make_qr(name, password)
    if not RT.qr_path:
        return None, "internal"
    emit_state("pairing", "Escaneie o QR code com o celular", qr=RT.qr_path, timeout=PAIR_TIMEOUT)
    end = time.monotonic() + PAIR_TIMEOUT
    try:
        while time.monotonic() < end:
            for svc, kind, addr in lib.parse_mdns(lib.adb("mdns", "services", timeout=5).out):
                if kind.startswith("_adb-tls-pairing") and svc == name:
                    emit_state("connecting", "Pareando…")
                    res = lib.adb("pair", addr, password, timeout=20)
                    LOG.write(f"adb pair: {res.out[:200]}")
                    code = "pair_failed" if res.timed_out else lib.classify_pair(res.out)
                    return (addr.rsplit(":", 1)[0] if not code else None), code
            time.sleep(1)
    finally:
        if RT.qr_path:
            try:
                os.remove(RT.qr_path)
            except OSError:
                pass
            RT.qr_path = None
    return None, "pair_timeout"


def pair_code(code, addr=None):
    """Pareia com o código de 6 dígitos da tela do celular. Retorna (ip, código_de_erro).

    Sem `addr`, descobre o IP:porta pelo mDNS (a tela de código do celular o anuncia);
    com `addr`, vai direto.
    """
    code = code.strip()
    if not lib.valid_pair_code(code):
        return None, "pair_code_invalid"
    if addr:
        addr = lib.normalize_pair_addr(addr)
        if not addr:
            return None, "pair_code_invalid"
    else:
        emit_state("pairing", "Procurando o celular… abra a tela «Parear com código» nele",
                   timeout=PAIR_TIMEOUT)
        end = time.monotonic() + PAIR_TIMEOUT
        while not addr and time.monotonic() < end:
            addr = lib.pick_pairing_service(lib.parse_mdns(lib.adb("mdns", "services", timeout=5).out))
            if not addr:
                time.sleep(1)
        if not addr:
            return None, "pair_code_timeout"
    emit_state("connecting", "Pareando com o código…")
    res = lib.adb("pair", addr, code, timeout=20)
    LOG.write(f"adb pair (código) {addr}: {res.out[:200]}")
    err = "pair_code_failed" if res.timed_out else lib.classify_pair(res.out, by_code=True)
    return (addr.rsplit(":", 1)[0] if not err else None), err


def check_adb():
    return "adb_missing" if lib.adb("version", timeout=5).missing else None


def check_tools():
    adb = lib.adb("version", timeout=5)
    if adb.missing:
        return "adb_missing", None
    sc = lib.run([lib.scrcpy_path(), "--version"], timeout=8)
    if sc.missing:
        return "scrcpy_missing", None
    ver = lib.scrcpy_version(sc.out)
    if ver and ver < (2, 0):
        return "scrcpy_too_old", ver
    return None, ver


def refresh_adb_server(nets=None, force=False):
    """`adb start-server`, reiniciando antes se o PC mudou de rede desde a última vez."""
    fp = lib.net_fingerprint(nets)
    if force or lib.adb_server_stale(fp):
        if lib.adb_restart_safe():
            LOG.write(f"rede mudou ({fp}): reiniciando o servidor adb")
            lib.note_adb_restart()
            lib.adb("kill-server", timeout=8)
        else:
            LOG.write(f"rede mudou ({fp}), mas há aparelho online no adb: servidor mantido")
    res = lib.adb("start-server", timeout=20)
    if res.ok:
        lib.remember_adb_net(fp)
    return res, fp


def pc_network():
    nets = lib.local_networks()
    lans = lib.lan_networks(nets)
    if lans:
        return None, nets, lans
    wifi = lib.wifi_status()
    if wifi and not wifi["enabled"] and not wifi["ethernet"]:
        return "wifi_off", nets, lans
    return "no_network", nets, lans


def connect_flow(a, last, need_scrcpy=True):
    """Passos 1–4. Retorna (serial, registro_do_dispositivo) ou levanta _Fail."""
    step(1, "run")
    code, ver = check_tools() if need_scrcpy else (check_adb(), None)
    if code:
        step(1, "fail")
        raise _Fail(code)
    if a.app and ver and ver < (3, 0):
        step(1, "fail")
        raise _Fail("scrcpy_too_old")
    code, nets, lans = pc_network()
    if code:
        step(1, "fail")
        raise _Fail(code)
    step(1, "ok", "PC na rede " + ", ".join(str(n.network) for _, n in lans[:2]))

    step(2, "run")
    res, net_fp = refresh_adb_server(nets)
    code = lib.classify_server(res)
    if code:
        step(2, "fail")
        raise _Fail(code, detail=res.out[-200:])
    step(2, "ok")

    step(3, "run")
    paired_at = None
    serial = name = addr = None
    if a.pair_code:
        a.pair = True
    if not a.pair:
        serial, name, addr, code, saw = find_device(last, a.serial, timeout=a.search_timeout)
        if not serial:
            if code in ("unauthorized", "pairing_revoked"):
                step(3, "fail")
                raise _Fail(code)
            if last is None and not a.no_auto_pair:
                a.pair = True  # nunca pareou: vai direto para o QR code
            else:
                diag, details = lib.diagnose_unreachable(last, nets, fp=net_fp)
                if diag == "phone_not_found" and code:
                    diag = code
                step(3, "fail")
                raise _Fail(diag, details=details)
    if a.pair:
        if a.pair_code:
            ip, code = pair_code(a.pair_code, a.pair_addr)
        else:
            emit_state("pairing", "Preparando o QR code…")
            ip, code = pair_qr()
        if code:
            step(3, "fail")
            raise _Fail(code)
        paired_at = int(time.time())
        emit_state("connecting", "Pareado! Conectando…")
        serial, name, addr, code, _ = find_device(None, None, timeout=25, ip_hint=ip)
        if not serial:
            step(3, "fail")
            raise _Fail(code if code in ("unauthorized",) else "connect_failed")
    step(3, "ok")

    step(4, "run")
    emit_state("connecting", "Conectando…")
    info = lib.device_info(serial) or {}
    rec = {"serial": serial, "connected_at": int(time.time()), "online": True, "net": net_fp}
    if addr:
        rec["addr"] = addr
    elif ":" in serial:
        rec["addr"] = serial
    if rec.get("addr"):
        rec["port"] = lib.split_addr(rec["addr"])[1]
    if name and not name.startswith("_"):
        rec["mdns_name"] = name
    if paired_at:
        rec["paired_at"] = paired_at
    rec.update(info)
    if last and last.get("paired_at") and not paired_at and \
            last.get("hw_serial") in (None, info.get("hw_serial")):
        rec.setdefault("paired_at", last["paired_at"])
    try:
        rec = lib.save_device(rec)
    except OSError as e:
        LOG.write(f"não salvou o dispositivo: {e}")
    emit({"event": "device", "device": rec})
    if info.get("awake") is False:
        emit_warning("phone_asleep", "A tela do celular está apagada",
                     "Se a imagem não aparecer, desbloqueie o celular.")
    step(4, "ok", f"Conectado a {rec.get('name') or serial}")
    return serial, rec


class _Fail(Exception):
    def __init__(self, code, detail=None, details=None):
        super().__init__(code)
        self.code, self.detail, self.details = code, detail, details
