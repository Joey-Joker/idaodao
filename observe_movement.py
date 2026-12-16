"""Observe a still-running owned probe for 120 seconds; never stop the game."""
import ctypes as c
from ctypes import wintypes as w
import datetime
import hashlib
import json
from pathlib import Path
import sys
import time
import frida

here = Path(__file__).resolve().parent
source = Path(sys.argv[1]).resolve()
if source.parent != (here/'runs').resolve():
    raise RuntimeError('Expected an owned run log')
rows = [json.loads(x) for x in source.read_text(encoding='utf-8').splitlines()]
if any(r['event'] in ('probe_cleanup','exited','finished') for r in rows):
    raise RuntimeError('Probe has already ended')
identity = next(r for r in rows if r['event']=='identity')
pid = next(r['pid'] for r in rows if r['event']=='created_suspended')
expected = here.parents[1]/'XVersion/WuXia_Client_dx12.exe'
if Path(identity['exe']).resolve() != expected.resolve():
    raise RuntimeError('Unexpected executable')
k = c.WinDLL('kernel32',use_last_error=True)
k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD]; k.OpenProcess.restype=w.HANDLE
k.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)]
k.QueryFullProcessImageNameW.restype=w.BOOL
k.GetProcessTimes.argtypes=[w.HANDLE]+[c.POINTER(w.FILETIME)]*4
k.GetProcessTimes.restype=w.BOOL
k.CloseHandle.argtypes=[w.HANDLE]
handle=k.OpenProcess(0x1000,False,pid)
if not handle: raise c.WinError(c.get_last_error())
try:
    name=c.create_unicode_buffer(32768); length=w.DWORD(32768)
    if not k.QueryFullProcessImageNameW(handle,0,name,c.byref(length)):
        raise c.WinError(c.get_last_error())
    if Path(name.value).resolve()!=expected.resolve():
        raise RuntimeError('PID now belongs to a different executable')
    created,ended,kernel,user=(w.FILETIME() for _ in range(4))
    if not k.GetProcessTimes(handle,*[c.byref(t) for t in (created,ended,kernel,user)]):
        raise c.WinError(c.get_last_error())
    created_epoch=((created.dwHighDateTime<<32)|created.dwLowDateTime)/10000000-11644473600
    stat=source.stat()
    if abs(created_epoch-getattr(stat,'st_birthtime',stat.st_ctime))>10:
        raise RuntimeError('PID creation time does not match owned probe')
finally: k.CloseHandle(handle)
if hashlib.sha256(expected.read_bytes()).hexdigest()!=identity['sha256']:
    raise RuntimeError('Executable identity changed')
target=here/'runs'/('movement_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'.jsonl')
start=time.monotonic()
def emit(kind,**fields):
    with target.open('a',encoding='utf-8') as f:
        f.write(json.dumps(dict(kind=kind,elapsed=round(time.monotonic()-start,3),**fields),ensure_ascii=False)+'\n')
session=frida.get_local_device().attach(pid)
try:
    emit('identity',pid=pid,source=str(source),read_only=True)
    script=session.create_script((here/'observe_movement.js').read_text())
    script.on('message',lambda message,data:emit('trace',message=message))
    script.load()
    for _ in range(120): time.sleep(1)
finally:
    session.detach()
    emit('detached')
