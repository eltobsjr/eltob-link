"""Espelhar a tela com o scrcpy, e o comando de só parear."""
import collections
import io
import shutil
import subprocess
import time

import adb_lib as lib

from link_adb.connect import SEARCH_TIMEOUT, _Fail, connect_flow
from link_adb.runtime import LOG, RT, _child_setup, emit_error, emit_state, emit_warning, install_handlers, step

DOCK_TITLE = "Eltob Link aqui"      # a extensão reconhece a janela por ele (dock.js)


def scrcpy_cmd(a, serial, rec):
    cmd = [lib.scrcpy_path(), "-s", serial]
    if a.max_size > 0:
        cmd.append(f"--max-size={a.max_size}")
    if a.max_fps > 0:
        cmd.append(f"--max-fps={a.max_fps}")
    if a.bit_rate > 0:
        cmd.append(f"--video-bit-rate={a.bit_rate}M")
    if a.render_driver and a.render_driver != "auto":
        cmd.append(f"--render-driver={a.render_driver}")
    title = rec.get("name") or rec.get("model") or "Celular"
    if a.app:
        cmd += ["--new-display", f"--start-app={a.app}", "--no-vd-destroy-content"]
        title = f"{a.app_label or a.app} — {title}"
    if a.docked:
        title = DOCK_TITLE
        cmd.append("--window-borderless")
    cmd.append(f"--window-title={title}")
    if not a.audio:
        cmd.append("--no-audio")
    if a.stay_awake and not a.app:
        cmd.append("--stay-awake")
    for flag in ("turn_screen_off", "fullscreen", "always_on_top"):
        if getattr(a, flag) and not (a.app and flag == "turn_screen_off"):
            cmd.append("--" + flag.replace("_", "-"))
    if a.free_resize:
        cmd.append("--no-window-aspect-ratio-lock")
    return cmd


def run_scrcpy(a, serial, rec, cmd=None, marks=("Renderer:", "Texture:"), playing=None):
    """`cmd`: outro comando do scrcpy (só som); `marks`: o que ele escreve quando começou."""
    step(5, "run")
    cmd = cmd or scrcpy_cmd(a, serial, rec)
    env = lib.adb_env()
    if a.gpu_safe:
        env = lib.gpu_safe_env(env)
    if a.video_driver and a.video_driver != "auto":
        env["SDL_VIDEO_DRIVER"] = a.video_driver
    LOG.write("scrcpy: " + " ".join(cmd), sync=True)
    # Em pipe o stdout do scrcpy vira buffer de bloco e as linhas «INFO: Renderer/Texture»
    # só saem quando ele termina — sem elas o backend nunca marca «mirroring» e a extensão
    # mata o espelhamento por timeout. stdbuf faz exec no scrcpy (mesmo PID).
    stdbuf = shutil.which("stdbuf")
    if stdbuf:
        cmd = [stdbuf, "-oL"] + cmd
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, env=env, preexec_fn=_child_setup)
    except OSError as e:
        step(5, "fail")
        return emit_error("scrcpy_missing", detail=str(e))
    RT.child = proc
    tail = collections.deque(maxlen=60)
    started, warned = False, set()
    stream = io.TextIOWrapper(proc.stdout, encoding="utf-8", errors="replace")
    for line in stream:
        line = line.rstrip()
        if not line:
            continue
        LOG.write("scrcpy> " + line[:300])
        tail.append(line)
        c = lib.classify_scrcpy_line(line)
        if c and not c[1] and c[0] not in warned:
            warned.add(c[0])
            emit_warning(c[0])
        if not started and any(mark in line for mark in marks):
            started = True
            step(5, "ok")
            emit_state("mirroring", playing or rec.get("name") or serial, serial=serial)
    proc.wait()
    rc = proc.returncode
    LOG.write(f"scrcpy saiu com {rc} (motivo: {RT.killed_reason})", sync=True)
    code, detail = lib.classify_scrcpy_exit(rc, tail, RT.killed_reason)
    RT.child = None
    try:
        lib.save_device({"online": False, "last_seen": int(time.time())})
    except OSError:
        pass
    if code:
        if not started:
            step(5, "fail")
        if playing and code == "scrcpy_failed":
            code = "sound_failed"
        return emit_error(code, detail=detail)
    emit_state("stopped", "Som encerrado" if playing else "Espelhamento encerrado")
    return 0


def cmd_mirror(a):
    install_handlers(a.memory_limit, a.cpu_limit)
    shown = {k: ("***" if k == "pair_code" and v else v) for k, v in vars(a).items()}
    LOG.write(f"mirror iniciado: {shown}", sync=True)
    emit_state("searching", "Procurando celular…")
    last = lib.load_device()
    try:
        serial, rec = connect_flow(a, last)
    except _Fail as f:
        extra = {"details": f.details} if f.details else {}
        return emit_error(f.code, detail=f.detail, **extra)
    return run_scrcpy(a, serial, rec)


def cmd_pair(a):
    """Só pareia e conecta (passos 1–4), sem abrir o espelhamento."""
    install_handlers()
    LOG.write("pareamento iniciado (" + ("código" if a.pair_code else "QR") + ")", sync=True)
    emit_state("searching", "Preparando o pareamento…")
    a.pair, a.no_auto_pair, a.app, a.serial, a.search_timeout = True, True, None, None, SEARCH_TIMEOUT
    try:
        serial, rec = connect_flow(a, lib.load_device(), need_scrcpy=False)
    except _Fail as f:
        extra = {"details": f.details} if f.details else {}
        return emit_error(f.code, detail=f.detail, **extra)
    emit_state("paired", f"Pareado com {rec.get('name') or serial}")
    return 0
