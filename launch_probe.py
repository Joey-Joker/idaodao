"""Bounded client startup probe. Run through run_isolated.ps1.

No disk patches or account/ticket reuse. --gate bytes reproduces the historical
ERRONEOUS asset-cooking flags; normal operation is --gate none. --trace enables
optional late Frida observation. Only the created process is stopped.
Raw observations are not playability.
"""
import argparse
import ctypes as c
from ctypes import wintypes as w
import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "runs"
K = c.WinDLL("kernel32", use_last_error=True)


class SI(c.Structure):
    _fields_ = [("cb", w.DWORD), ("lpReserved", w.LPWSTR),
                ("lpDesktop", w.LPWSTR), ("lpTitle", w.LPWSTR),
                ("dwX", w.DWORD), ("dwY", w.DWORD),
                ("dwXSize", w.DWORD), ("dwYSize", w.DWORD),
                ("dwXCountChars", w.DWORD), ("dwYCountChars", w.DWORD),
                ("dwFillAttribute", w.DWORD), ("dwFlags", w.DWORD),
                ("wShowWindow", w.WORD), ("cbReserved2", w.WORD),
                ("lpReserved2", c.c_void_p), ("hStdInput", w.HANDLE),
                ("hStdOutput", w.HANDLE), ("hStdError", w.HANDLE)]


class PI(c.Structure):
    _fields_ = [("hProcess", w.HANDLE), ("hThread", w.HANDLE),
                ("dwProcessId", w.DWORD), ("dwThreadId", w.DWORD)]


def api(name, restype, *args):
    f = getattr(K, name)
    f.restype, f.argtypes = restype, list(args)
    return f


create = api("CreateProcessW", w.BOOL, w.LPCWSTR, w.LPWSTR,
             c.c_void_p, c.c_void_p, w.BOOL, w.DWORD, c.c_void_p,
             w.LPCWSTR, c.POINTER(SI), c.POINTER(PI))
read = api("ReadProcessMemory", w.BOOL, w.HANDLE, c.c_void_p,
           c.c_void_p, c.c_size_t, c.POINTER(c.c_size_t))
write = api("WriteProcessMemory", w.BOOL, w.HANDLE, c.c_void_p,
            c.c_void_p, c.c_size_t, c.POINTER(c.c_size_t))
resume = api("ResumeThread", w.DWORD, w.HANDLE)
wait = api("WaitForSingleObject", w.DWORD, w.HANDLE, w.DWORD)
exit_code = api("GetExitCodeProcess", w.BOOL, w.HANDLE, c.POINTER(w.DWORD))
terminate = api("TerminateProcess", w.BOOL, w.HANDLE, w.UINT)
close = api("CloseHandle", w.BOOL, w.HANDLE)


def checked(ok):
    if not ok:
        raise c.WinError(c.get_last_error())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--client", choices=["dx12", "x64"], default="dx12")
    ap.add_argument("--gate", choices=["none", "bytes"], default="none",
                    help="bytes reproduces known-bad makebin/cooktable writes; use none")
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--listen-server", action="store_true")
    ap.add_argument("--trace", action="store_true")
    ap.add_argument("--watch-speed", action="store_true")
    ap.add_argument("--replay-loose-file", action="store_true")
    ap.add_argument("--isolation-record", type=Path, required=True)
    args = ap.parse_args()
    if args.watch_speed and (not args.trace or args.client != "dx12"):
        ap.error("watch-speed requires trace and dx12")
    if args.replay_loose_file and (not args.trace or not args.listen_server or args.client != "dx12"):
        ap.error("replay-loose-file requires trace, listen-server and dx12")
    if not 1 <= args.seconds <= 900:
        ap.error("seconds must be 1..900")
    isolation = json.loads(args.isolation_record.read_text(encoding="utf-8-sig"))
    exe = ROOT / ("XVersion/WuXia_Client_dx12.exe" if args.client == "dx12"
                  else "WuXia_Client_x64.exe")
    digest = hashlib.file_digest(exe.open("rb"), "sha256").hexdigest()
    if (args.gate != "none" or args.replay_loose_file) and (args.client != "dx12" or digest !=
            "e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063"):
        raise RuntimeError("Gate addresses are only identified for this DX12 build")
    if str(exe).lower() not in [p.lower() for p in isolation["programs"]]:
        raise RuntimeError("Target absent from isolation record")
    OUT.mkdir(exist_ok=True)
    tag = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y%m%d_%H%M%S")
    logpath = OUT / f"{tag}_{args.client}_{args.gate}.jsonl"
    stop_path = logpath.with_suffix('.stop')
    if stop_path.exists():
        raise RuntimeError('Unexpected existing stop request for new run')
    start = time.monotonic()

    def log(event, **fields):
        entry = dict(event=event, elapsed=round(time.monotonic() - start, 3), **fields)
        with logpath.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        print(json.dumps(entry, ensure_ascii=False), flush=True)

    def rpm(address, size):
        buf, count = c.create_string_buffer(size), c.c_size_t()
        ok = read(pi.hProcess, address, buf, size, c.byref(count))
        return dict(ok=bool(ok), count=count.value,
                    error=0 if ok else c.get_last_error(),
                    hex=buf.raw[:count.value].hex())

    si, pi = SI(), PI()
    si.cb = c.sizeof(si)
    command_args = [str(exe), "-noLauncher"]
    if args.listen_server:
        command_args.extend(["-UseListenServer", "0"])
    command = subprocess.list2cmdline(command_args)
    log("identity", exe=str(exe), sha256=digest, command=command,
        gate=args.gate, replay_loose_file=args.replay_loose_file,
        isolation_record=str(args.isolation_record),
        note="Scoped outbound isolation, not whole-computer network disconnection")
    checked(create(str(exe), c.create_unicode_buffer(command), None, None,
                   False, 0x4, None, str(exe.parent), c.byref(si), c.byref(pi)))
    session, script, trace_attempted = None, None, False
    early_script, early_attempted = None, False
    speed_watch_script = None
    try:
        log("created_suspended", pid=pi.dwProcessId)
        if args.gate != "none":
            for address in (0x67ED1A0, 0x67ED193):
                before = rpm(address, 1)
                if not before["ok"] or before["count"] != 1:
                    raise RuntimeError(f"Cannot read gate {address:x}")
                one, count = c.c_ubyte(1), c.c_size_t()
                checked(write(pi.hProcess, address, c.byref(one), 1, c.byref(count)))
                after = rpm(address, 1)
                if count.value != 1 or after["hex"] != "01":
                    raise RuntimeError("Gate write verification failed")
                log("gate_write", address=hex(address), before=before, after=after)
        if resume(pi.hThread) == 0xFFFFFFFF:
            raise c.WinError(c.get_last_error())
        log("resumed", pid=pi.dwProcessId)
        deadline = time.monotonic() + args.seconds
        sampled = set()
        while time.monotonic() < deadline:
            if stop_path.exists():
                log("stop_requested", path=str(stop_path), note="Stopping only the process owned by this probe")
                break
            state = wait(pi.hProcess, 1000)
            if state == 0:
                code = w.DWORD()
                checked(exit_code(pi.hProcess, c.byref(code)))
                log("exited", code=f"0x{code.value:08X}")
                break
            if state != 258:
                raise c.WinError(c.get_last_error())
            second = int(time.monotonic() - start)
            if args.trace and not early_attempted:
                early_attempted = True
                try:
                    import frida
                    session = frida.get_local_device().attach(pi.dwProcessId)
                    early_script = session.create_script((Path(__file__).parent / "trace_files.js").read_text())
                    early_script.on("message", lambda message, data: log("trace", message=message))
                    early_script.load()
                except Exception as error:
                    log("early_trace_error", error=str(error))
            if args.trace and not trace_attempted and second >= 20:
                trace_attempted = True
                try:
                    import frida
                    if session is None:
                        session = frida.get_local_device().attach(pi.dwProcessId)
                    trace_source = (Path(__file__).parent / "trace_native.js").read_text()
                    trace_source += "\n" + (Path(__file__).parent / "observe_movement.js").read_text()
                    trace_source += "\n" + (Path(__file__).parent / "static/movement/observe_position.js").read_text()
                    if args.replay_loose_file:
                        trace_source += "\n" + (Path(__file__).parent / "trace_replay_fallback.js").read_text()
                    script = session.create_script(trace_source)
                    script.on("message", lambda message, data: log("trace", message=message))
                    script.load()
                    if args.watch_speed:
                        speed_watch_script = session.create_script((Path(__file__).parent / "static/movement/watch_c64.js").read_text())
                        speed_watch_script.on("message", lambda message, data: log("speed_watch", message=message))
                        speed_watch_script.load()
                    log("trace_attached", pid=pi.dwProcessId,
                        limitation="Instrumentation can affect timing and protected code")
                except Exception as error:
                    log("trace_error", error=str(error))
            if second // 5 not in sampled:
                sampled.add(second // 5)
                net = subprocess.run(["netstat", "-ano"], capture_output=True,
                                     text=True, encoding="oem", errors="replace", timeout=10,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
                connections = [line.strip() for line in net.stdout.splitlines()
                               if line.split() and line.split()[-1] == str(pi.dwProcessId)]
                fields = {}
                if args.client == "dx12":
                    fields["startup_flags"] = rpm(0x67ED180, 48)
                    fields["gfs_enabled"] = rpm(0x67EC124, 1)
                    fields["filesystem_mode"] = rpm(0x67ED204, 4)
                    fields["app_pointer"] = rpm(0x67EFA28, 8)
                    fields["listen_config"] = rpm(0x6806DB0, 64)
                    fields["native_server"] = rpm(0x71E32A0, 8)
                    fields["replay_manager_pointer"] = rpm(0x67F10A8, 8)
                    replay_config = rpm(0x67EF690, 8)
                    fields["replay_config_pointer"] = replay_config
                    if replay_config["ok"] and replay_config["count"] == 8:
                        replay_config_ptr = int.from_bytes(bytes.fromhex(replay_config["hex"]), "little")
                        if replay_config_ptr:
                            fields["replay_config_flags"] = rpm(replay_config_ptr + 0x50, 2)
                    manager = fields["replay_manager_pointer"]
                    if manager["ok"] and manager["count"] == 8:
                        manager_ptr = int.from_bytes(bytes.fromhex(manager["hex"]), "little")
                        if manager_ptr:
                            fields["replay_manager_header"] = rpm(manager_ptr, 88)
                    srv = fields["native_server"]
                    if srv["ok"] and srv["count"] == 8:
                        fields["native_server_inline_header"] = rpm(0x71E32A0, 64)
                    app = fields["app_pointer"]
                    if app["ok"] and app["count"] == 8:
                        pointer = int.from_bytes(bytes.fromhex(app["hex"]), "little")
                        if pointer:
                            fields["app_connection_state"] = rpm(pointer + 0x2DC, 36)
                log("sample", pid=pi.dwProcessId, connections=connections, **fields)
        else:
            log("observation_deadline", note="Alive does not mean playable")
    finally:
        if speed_watch_script is not None:
            try:
                speed_watch_script.exports_sync.stop()
                speed_watch_script.unload()
            except Exception as error:
                log("speed_watch_cleanup_error", error=str(error))
        if session is not None:
            try:
                session.detach()
            except Exception:
                pass
        if wait(pi.hProcess, 0) == 258:
            checked(terminate(pi.hProcess, 0xC0DE0001))
            wait(pi.hProcess, 10000)
            log("probe_cleanup", pid=pi.dwProcessId, note="Stopped only this probe's client")
        close(pi.hThread)
        close(pi.hProcess)
        log("finished", log=str(logpath))


if __name__ == "__main__":
    main()
