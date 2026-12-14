"""Log, saída em JSON, sinais, watchdog e limpeza: o que todo comando usa."""
import ctypes
import json
import os
import signal
import subprocess
import sys
import threading
import time

import adb_lib as lib

STEPS = {
    1: "Verificando a rede do PC",
    2: "Iniciando o adb",
    3: "Procurando o celular na rede",
    4: "Conectando ao celular",
    5: "Abrindo a tela do celular",
}


class Stopped(Exception):
    pass


class Log:
    MAX = 1024 * 1024

    def __init__(self):
        self.f = None
        self.lock = threading.Lock()
        try:
            path = os.path.join(lib.state_dir(), "backend.log")
            if os.path.exists(path) and os.path.getsize(path) > self.MAX:
                os.replace(path, path + ".1")
            self.f = open(path, "a", buffering=1, encoding="utf-8")
        except OSError:
            self.f = None

    def write(self, msg, sync=False):
        if not self.f:
            return
        with self.lock:
            try:
                self.f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + f"[{os.getpid()}] {msg}\n")
                if sync:
                    self.f.flush()
                    os.fsync(self.f.fileno())
            except (OSError, ValueError):
                pass

    def sync(self):
        if self.f:
            with self.lock:
                try:
                    self.f.flush()
                    os.fsync(self.f.fileno())
                except (OSError, ValueError):
                    pass

LOG = Log()


class Runtime:
    def __init__(self):
        self.stopping = False
        self.stop_at = None
        self.child = None
        self.killed_reason = None
        self.qr_path = None
        self.pipe_broken = False

RT = Runtime()


def emit(obj):
    if RT.pipe_broken:
        return
    try:
        sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    except (BrokenPipeError, OSError):
        # a extensão sumiu: não adianta continuar
        RT.pipe_broken = True
        LOG.write("stdout fechado — encerrando", sync=True)
        if not RT.stopping:
            RT.stopping = True
            RT.stop_at = time.monotonic()
            raise Stopped("pipe") from None


def emit_state(state, text="", **extra):
    LOG.write(f"estado {state} {text} {extra.get('code', '')}", sync=True)
    emit({"state": state, "text": text, **extra})


def emit_error(code, text=None, hint=None, detail=None, **extra):
    info = lib.error_info(code, text, hint)
    if detail:
        extra["detail"] = detail
    emit_state("error", info["text"], code=info["code"], hint=info["hint"], **extra)
    return 1


def emit_warning(code, text=None, hint=None):
    info = lib.error_info(code, text, hint)
    LOG.write(f"aviso {code}")
    emit({"event": "warning", **info})


def step(n, status, text=None):
    emit({"event": "step", "step": n, "status": status, "text": text or STEPS[n]})


def on_signal(signum, _frame):
    if RT.stopping:
        return
    RT.stopping = True
    RT.stop_at = time.monotonic()
    LOG.write(f"sinal {signum} recebido — encerrando", sync=True)
    raise Stopped(f"sinal {signum}")


try:
    _LIBC = ctypes.CDLL("libc.so.6", use_errno=True)
except OSError:
    _LIBC = None


def _child_setup():
    # Se o backend morrer (até por SIGKILL), o kernel manda SIGTERM ao scrcpy.
    if _LIBC is not None:
        _LIBC.prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG


def terminate_child(proc, grace=3.0):
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
    except OSError:
        return

    def _kill():
        if proc.poll() is None:
            LOG.write("scrcpy não saiu com SIGTERM — SIGKILL", sync=True)
            try:
                proc.kill()
            except OSError:
                pass

    t = threading.Timer(grace, _kill)
    t.daemon = True
    t.start()


def _read_proc(pid):
    rss = cpu = None
    try:
        with open(f"/proc/{pid}/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    rss = int(line.split()[1])  # kB
                    break
        with open(f"/proc/{pid}/stat") as f:
            fields = f.read().rsplit(")", 1)[1].split()
            cpu = int(fields[11]) + int(fields[12])  # utime + stime
    except (OSError, ValueError, IndexError):
        pass
    return rss, cpu


def _system_pressure():
    avail = psi = None
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    avail = int(line.split()[1]) // 1024
                    break
        with open("/proc/pressure/memory") as f:
            psi = f.readline().split()[1]  # avg10 de "some"
    except (OSError, ValueError, IndexError):
        pass
    return avail, psi


def watchdog(mem_limit_mb, cpu_limit):
    """Thread: pai morto → encerra; scrcpy acima do limite → mata; stop travado → _exit."""
    ppid0 = os.getppid()
    clk = os.sysconf("SC_CLK_TCK")
    last_cpu, hot, tick = None, 0, 0
    while True:
        time.sleep(2)
        tick += 1
        if RT.stop_at and time.monotonic() - RT.stop_at > 6:
            LOG.write("encerramento travado — saindo à força", sync=True)
            if RT.child and RT.child.poll() is None:
                try:
                    RT.child.kill()
                except OSError:
                    pass
            os._exit(3)
        if os.getppid() != ppid0 and not RT.stopping:
            LOG.write("processo pai (gnome-shell) sumiu — encerrando", sync=True)
            os.kill(os.getpid(), signal.SIGTERM)
            continue
        child = RT.child
        if not child or child.poll() is not None:
            last_cpu, hot = None, 0
            continue
        rss, cpu = _read_proc(child.pid)
        if rss is not None and mem_limit_mb and rss > mem_limit_mb * 1024 and not RT.killed_reason:
            RT.killed_reason = "resource_memory"
            LOG.write(f"scrcpy passou do limite de memória ({rss // 1024} MB) — encerrando", sync=True)
            terminate_child(child, grace=2)
        if cpu is not None and last_cpu is not None and cpu_limit:
            usage = (cpu - last_cpu) / clk / 2.0
            hot = hot + 1 if usage > cpu_limit else 0
            if hot >= 8 and not RT.killed_reason:  # ~16 s seguidos acima do limite
                RT.killed_reason = "resource_cpu"
                LOG.write(f"scrcpy acima de {cpu_limit * 100:.0f}% de CPU por 16 s — encerrando", sync=True)
                terminate_child(child, grace=2)
        last_cpu = cpu
        if tick % 5 == 0:
            avail, psi = _system_pressure()
            LOG.write(f"recursos: scrcpy rss={(rss or 0) // 1024}MB mem_livre={avail}MB psi_mem={psi}",
                      sync=True)


def install_handlers(mem_limit_mb=0, cpu_limit=0.0):
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, on_signal)
    t = threading.Thread(target=watchdog, args=(mem_limit_mb, cpu_limit), daemon=True)
    t.start()


def cleanup():
    if RT.child and RT.child.poll() is None:
        terminate_child(RT.child)
        try:
            RT.child.wait(timeout=4)
        except subprocess.TimeoutExpired:
            RT.child.kill()
    if RT.qr_path:
        try:
            os.remove(RT.qr_path)
        except OSError:
            pass
        RT.qr_path = None
