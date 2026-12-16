"""只读现有本地离线客户端六段代码；不调试附加、不注入、不写进程内存。"""
import argparse
import ctypes as c
from ctypes import wintypes as w
from hashlib import sha256
import json
from pathlib import Path
import re
import time

from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native


HERE = Path(__file__).resolve().parents[2]
FUNCTIONS = (0x2E21D20, 0x2E21F20, 0xA53690, 0xE89AF0, 0x2E24B90, 0x2E24390)


class ModuleEntry(c.Structure):
    _fields_ = [('dwSize', w.DWORD), ('th32ModuleID', w.DWORD), ('th32ProcessID', w.DWORD),
                ('GlblcntUsage', w.DWORD), ('ProccntUsage', w.DWORD), ('modBaseAddr', c.c_void_p),
                ('modBaseSize', w.DWORD), ('hModule', w.HMODULE),
                ('szModule', w.WCHAR*256), ('szExePath', w.WCHAR*260)]


def main(token):
    if not re.fullmatch('[0-9a-f]{32}', token):
        raise ValueError('expected an exact local offline-session token')
    record = json.loads((HERE/'offline_sessions'/(token+'.json')).read_bytes())
    if record['backend'] != 'native_local_server' or record['state'] != 'running':
        raise ValueError('selected session is not a running local native-server session')
    game = record['game']
    image = Path(game['exe'])
    if image != native.EXE_PATH or sha256(image.read_bytes()).hexdigest() != record['game_sha256']:
        raise ValueError('selected game image differs from the analyzed local artifact')
    kernel = c.WinDLL('kernel32', use_last_error=True)
    signatures = {
        'OpenProcess': ([w.DWORD, w.BOOL, w.DWORD], w.HANDLE),
        'CloseHandle': ([w.HANDLE], w.BOOL),
        'GetProcessTimes': ([w.HANDLE, c.POINTER(w.FILETIME), c.POINTER(w.FILETIME),
                             c.POINTER(w.FILETIME), c.POINTER(w.FILETIME)], w.BOOL),
        'QueryFullProcessImageNameW': ([w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)], w.BOOL),
        'CreateToolhelp32Snapshot': ([w.DWORD, w.DWORD], w.HANDLE),
        'Module32FirstW': ([w.HANDLE, c.POINTER(ModuleEntry)], w.BOOL),
        'Module32NextW': ([w.HANDLE, c.POINTER(ModuleEntry)], w.BOOL),
        'ReadProcessMemory': ([w.HANDLE, c.c_void_p, c.c_void_p, c.c_size_t,
                               c.POINTER(c.c_size_t)], w.BOOL),
        'GetExitCodeProcess': ([w.HANDLE, c.POINTER(w.DWORD)], w.BOOL),
    }
    for name, (args, result) in signatures.items():
        getattr(kernel, name).argtypes = args
        getattr(kernel, name).restype = result
    process = snapshot = None
    stage = 'open-read-only-process'
    report = dict(schema='villa-runtime-root-memory-identity-v1', as_of='2026-12-03',
        session=token, game=game, image_sha256=record['game_sha256'],
        read_only=True, debugger_attached=False, instrumentation_injected=False,
        process_memory_written=False, game_started=False, production_patch_applied=False,
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), functions=[])
    def checked(ok):
        if not ok:
            raise c.WinError(c.get_last_error())
    def read(address, size):
        buffer = c.create_string_buffer(size)
        amount = c.c_size_t()
        checked(kernel.ReadProcessMemory(process, address, buffer, size, c.byref(amount)))
        if amount.value != size:
            raise OSError('partial read of selected code span')
        return buffer.raw
    try:
        process = kernel.OpenProcess(0x0400 | 0x0010, False, game['pid'])
        checked(process)
        stage = 'verify-process-identity'
        created, exited, system, user = (w.FILETIME() for _ in range(4))
        checked(kernel.GetProcessTimes(process, c.byref(created), c.byref(exited), c.byref(system), c.byref(user)))
        stamp = created.dwLowDateTime | created.dwHighDateTime << 32
        if stamp != game['created']:
            raise ValueError('selected process creation identity changed')
        name, count = c.create_unicode_buffer(32768), w.DWORD(32768)
        checked(kernel.QueryFullProcessImageNameW(process, 0, name, c.byref(count)))
        if Path(name.value) != image:
            raise ValueError('selected process image path changed')
        stage = 'enumerate-main-module'
        snapshot = kernel.CreateToolhelp32Snapshot(0x8 | 0x10, game['pid'])
        checked(snapshot != c.c_void_p(-1).value)
        entry = ModuleEntry()
        entry.dwSize = c.sizeof(entry)
        checked(kernel.Module32FirstW(snapshot, c.byref(entry)))
        while Path(entry.szExePath) != image:
            checked(kernel.Module32NextW(snapshot, c.byref(entry)))
        base, image_size = entry.modBaseAddr, entry.modBaseSize
        report.update(module_base=hex(base), module_size=image_size, process_identity_verified=True)
        stage = 'read-selected-code'
        for address in FUNCTIONS:
            rows = function_evidence(address)['instructions']
            end = max(int(row['address'], 16)+len(bytes.fromhex(row['bytes'])) for row in rows)
            size, offset = end-address, address-native.IB
            if offset < 0 or offset+size > image_size:
                raise ValueError('selected code span is outside the verified main module')
            observed = read(base+offset, size)
            historical = native.rd(address, size)
            report['functions'].append(dict(address=hex(address), size=size, runtime_address=hex(base+offset),
                observed_hex=observed.hex(), observed_sha256=sha256(observed).hexdigest(),
                historical_sha256=sha256(historical).hexdigest(), historical_equal=observed==historical,
                current_pe_sha256=sha256(native.PE.get_data(offset, size)).hexdigest()))
        stage = 'verify-code-stability'
        for row in report['functions']:
            row['stable_on_second_read'] = read(int(row['runtime_address'], 16), row['size']).hex()==row['observed_hex']
        status = w.DWORD()
        checked(kernel.GetExitCodeProcess(process, c.byref(status)))
        report.update(process_live_after_read=status.value==259,
            all_historical_equal=all(row['historical_equal'] for row in report['functions']),
            all_stable=all(row['stable_on_second_read'] for row in report['functions']))
        report['status'] = 'read-complete'
    except (OSError, ValueError) as error:
        report.update(status='read-failed', stage=stage, error=str(error), winerror=getattr(error, 'winerror', None))
        raise
    finally:
        if snapshot and snapshot != c.c_void_p(-1).value:
            kernel.CloseHandle(snapshot)
        if process:
            kernel.CloseHandle(process)
        output = Path(__file__).with_name('villa_runtime_root_memory_20261203.'+str(game['pid'])+'.'+str(time.time_ns())+'.json')
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
        if json.loads(output.read_bytes()) != report:
            raise ValueError('runtime memory identity report readback differs')
        print(json.dumps(dict(report=str(output), status=report['status'], stage=stage,
            function_count=len(report['functions']), all_historical_equal=report.get('all_historical_equal'),
            all_stable=report.get('all_stable')), ensure_ascii=False), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True)
    main(parser.parse_args().session)
