"""Bound an existing REA CLI invocation and retain its complete output."""
import argparse
import ctypes as c
from ctypes import wintypes as w
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time

parser = argparse.ArgumentParser()
parser.add_argument('--label', required=True)
parser.add_argument('--seconds', type=int, default=20, choices=range(1, 26))
parser.add_argument('--route', choices=('wrapper', 'public-node'), default='wrapper')
parser.add_argument('args', nargs=argparse.REMAINDER)
options = parser.parse_args()
if not options.label.replace('_', '').isalnum():
    raise ValueError('Use an alphanumeric output label')
arguments = options.args[1:] if options.args[:1] == ['--'] else options.args
prefix = Path(__file__).with_name('phase11_rea_channel_20261128.' + options.label)
if any(Path(str(prefix) + suffix).exists() for suffix in ('.stdout.txt', '.stderr.txt', '.run.json')):
    raise FileExistsError('Retain existing evidence; select a new invocation label')
launcher = Path('C:/Users/ADMIN/.dsh/rea/bin/rea.ps1')
shell = Path('C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/powershell/pwsh.exe')
command = [str(shell), '-NoProfile', '-NonInteractive', '-File', str(launcher), *arguments]
if options.route == 'public-node':
    command = ['C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe',
               'C:/Users/ADMIN/.dsh/rea/package/scripts/rea.mjs', *arguments]
identities = []
if arguments[:1] == ['decompile'] and '--help' not in arguments:
    root = Path(__file__).resolve().parents[2]
    original = (root / '../../XVersion/WuXia_Client_dx12.exe').resolve()
    if len(arguments) < 3 or Path(arguments[1]).resolve() != original or not re.fullmatch(r'0x[0-9a-fA-F]{1,16}', arguments[2]):
        raise ValueError('Native query requires the explicit original PE and one hexadecimal function address')
    for path, expected in (
        (original, 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'),
        ((root / '../protect/out/client_text_nr2.bin').resolve(), 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'),
        ((root / '../protect/out/client_text_nr2.map.json').resolve(), 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'),
    ):
        with path.open('rb') as stream:
            actual = hashlib.file_digest(stream, 'sha256').hexdigest()
        identities.append(dict(path=str(path), expected_sha256=expected, actual_sha256=actual))
        if actual != expected:
            raise ValueError('Historical artifact identity mismatch: ' + str(path))

class Basic(c.Structure):
    _fields_ = [('process_time', c.c_int64), ('job_time', c.c_int64),
                ('flags', w.DWORD), ('min_ws', c.c_size_t), ('max_ws', c.c_size_t),
                ('active_limit', w.DWORD), ('affinity', c.c_size_t),
                ('priority', w.DWORD), ('scheduling', w.DWORD)]

class Counters(c.Structure):
    _fields_ = [(name, c.c_uint64) for name in
                ('read_ops', 'write_ops', 'other_ops', 'read_bytes', 'write_bytes', 'other_bytes')]

class Extended(c.Structure):
    _fields_ = [('basic', Basic), ('io', Counters), ('process_memory', c.c_size_t),
                ('job_memory', c.c_size_t), ('peak_process', c.c_size_t), ('peak_job', c.c_size_t)]

kernel = c.WinDLL('kernel32', use_last_error=True)
kernel.CreateJobObjectW.argtypes = [w.LPVOID, w.LPCWSTR]
kernel.CreateJobObjectW.restype = w.HANDLE
kernel.SetInformationJobObject.argtypes = [w.HANDLE, c.c_int, w.LPVOID, w.DWORD]
kernel.SetInformationJobObject.restype = w.BOOL
kernel.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
kernel.AssignProcessToJobObject.restype = w.BOOL
kernel.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
kernel.TerminateJobObject.restype = w.BOOL
kernel.CloseHandle.argtypes = [w.HANDLE]
kernel.CloseHandle.restype = w.BOOL

job = kernel.CreateJobObjectW(None, None)
if not job:
    raise c.WinError(c.get_last_error())
limits = Extended()
limits.basic.flags = 0x2000  # KILL_ON_JOB_CLOSE: only this invocation and its descendants.
if not kernel.SetInformationJobObject(job, 9, c.byref(limits), c.sizeof(limits)):
    kernel.CloseHandle(job)
    raise c.WinError(c.get_last_error())
record = dict(started_at=datetime.now().astimezone().isoformat(), command=command,
              timeout_seconds=options.seconds, timed_out=False, owned_pid=None,
              launcher_sha256=hashlib.sha256(launcher.read_bytes()).hexdigest(),
              historical_identity_checks=identities)
started = time.monotonic()
try:
    with Path(str(prefix) + '.stdout.txt').open('wb') as stdout, Path(str(prefix) + '.stderr.txt').open('wb') as stderr:
        process = subprocess.Popen(command, stdout=stdout, stderr=stderr, stdin=subprocess.DEVNULL,
                                   creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
        record['owned_pid'] = process.pid
        if not kernel.AssignProcessToJobObject(job, w.HANDLE(int(process._handle))):
            error = c.get_last_error()
            process.kill()
            process.wait(timeout=2)
            raise c.WinError(error)
        try:
            record['exit_code'] = process.wait(timeout=options.seconds)
        except subprocess.TimeoutExpired:
            record['timed_out'] = True
            if not kernel.TerminateJobObject(job, 124):
                raise c.WinError(c.get_last_error())
            record['exit_code'] = process.wait(timeout=2)
finally:
    kernel.CloseHandle(job)
    record['elapsed_seconds'] = round(time.monotonic() - started, 3)
    record['finished_at'] = datetime.now().astimezone().isoformat()
    Path(str(prefix) + '.run.json').write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', 'utf-8')
print(json.dumps(record, ensure_ascii=False, indent=2))
for suffix in ('.stdout.txt', '.stderr.txt'):
    content = Path(str(prefix) + suffix).read_text('utf-8-sig', errors='replace')
    print(suffix + ':\n' + content[:16000])
raise SystemExit(record['exit_code'])
