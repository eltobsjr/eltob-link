"""O som do celular neste PC: pelo scrcpy (USB ou Wi-Fi) ou pelo Bluetooth de áudio."""
import re
import subprocess
import time

import adb_lib as lib

from link_adb.connect import _Fail, connect_flow, list_devices, refresh_adb_server
from link_adb.mirror import run_scrcpy
from link_adb.runtime import LOG, RT, _child_setup, emit_error, emit_state, install_handlers

A2DP_SOURCE = "0000110a-0000-1000-8000-00805f9b34fb"
BUFFER_MS = {"usb": 15, "wifi": 35}
NAMES = {"usb": "USB", "wifi": "Wi-Fi", "bluetooth": "Bluetooth"}


def sound_cmd(serial, link):
    # raw: sem codificar não há a espera do codec. «output» leva tudo e cala o alto-falante do celular
    return [lib.scrcpy_path(), "-s", serial, "--no-video", "--no-window", "--no-control",
            "--audio-source=output", "--audio-codec=raw", "--require-audio",
            f"--audio-buffer={BUFFER_MS[link]}", "--audio-output-buffer=5"]


def cable():
    """O celular ligado por USB, se houver."""
    refresh_adb_server()
    for device in lib.online(list_devices()):
        if not lib.is_wireless(device["serial"]) and not device["serial"].startswith("emulator-"):
            return device["serial"]
    return None


def through_adb(a, serial, rec, link):
    return run_scrcpy(a, serial, rec, cmd=sound_cmd(serial, link), marks=("Device:",),
                      playing=f"Tocando por {NAMES[link]}")


# ---- Bluetooth: o PC vira uma caixa de som comum (A2DP); o PipeWire toca sozinho

def ctl(*args, timeout=20):
    return lib.run(["bluetoothctl", *args], timeout=timeout)


def bluetooth_address(name, text):
    """O endereço do celular na lista de pareados do Bluetooth, pelo nome."""
    for address, found in re.findall(r"(?m)^Device ([0-9A-F:]{17}) (.+?)\s*$", text):
        if name and found.casefold() == name.casefold():
            return address
    return None


def through_bluetooth(name):
    shown = ctl("show")
    if shown.missing or "Controller" not in shown.out:
        raise _Fail("bluetooth_missing")
    address = bluetooth_address(name, ctl("devices", "Paired").out)
    if not address:
        raise _Fail("bluetooth_unpaired")
    powered = "Powered: yes" in shown.out
    emit_state("connecting", "Conectando por Bluetooth…")
    before = powered and "Connected: yes" in ctl("info", address).out
    path = "/org/bluez/hci0/dev_" + address.replace(":", "_")
    try:
        if not powered:
            ctl("power", "on")
        # acompanha antes de conectar: uma queda no meio não passa despercebida
        RT.child = subprocess.Popen(["gdbus", "monitor", "--system", "--dest", "org.bluez", "--object-path", path],
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                    text=True, env=dict(lib.adb_env(), LC_ALL="C"), preexec_fn=_child_setup)
        res = ctl("connect", address, A2DP_SOURCE)
        LOG.write(f"bluetooth connect: {res.out[-200:]}")
        if "Connected: yes" not in ctl("info", address).out:
            raise _Fail("bluetooth_failed")
        emit_state("mirroring", "Tocando por Bluetooth")
        for line in RT.child.stdout:
            if "'Connected': <false>" in line:
                break
        emit_state("stopped", "O Bluetooth desconectou")
        return 0
    finally:                               # também ao receber o sinal de parar
        ctl(*(("disconnect", address, A2DP_SOURCE) if before else ("disconnect", address)), timeout=2)      # o watchdog dá 6 s ao todo
        if not powered:
            ctl("power", "off", timeout=2)


def cmd_sound(a):
    install_handlers(a.memory_limit, a.cpu_limit)
    LOG.write(f"som do celular: {a.link}", sync=True)
    emit_state("searching", "Procurando o celular…")
    last = lib.load_device()
    a.pair, a.pair_code, a.no_auto_pair, a.app = False, None, True, None
    failure = None
    if a.link in ("auto", "usb"):
        serial = cable()
        if serial:
            return through_adb(a, serial, lib.device_info(serial) or {}, "usb")
        failure = _Fail("usb_missing")
    if a.link in ("auto", "wifi"):
        if a.link == "auto":
            a.search_timeout = 6           # ainda há o Bluetooth para tentar
        try:
            started = time.monotonic()
            serial, rec = connect_flow(a, last)
            return through_adb(a, serial, rec, "wifi" if lib.is_wireless(serial) else "usb")
        except _Fail as f:
            LOG.write(f"som por Wi-Fi: {f.code} em {time.monotonic() - started:.1f} s")
            failure = f
    if a.link in ("auto", "bluetooth"):
        try:
            return through_bluetooth(a.name or (last or {}).get("name"))
        except _Fail as f:
            if a.link == "bluetooth":
                failure = f
    return emit_error(failure.code, detail=failure.detail)
