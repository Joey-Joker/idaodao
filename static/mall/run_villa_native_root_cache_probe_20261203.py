"""隔离客户端原根缓存和候选副本验证；不改客户端原代码或提交动作。"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
import time

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_villa_ui_lifecycle_20261203 as lifecycle


def configuration():
    from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
    address = 0x2E21D20
    rows = function_evidence(address)['instructions']
    size = max(int(row['address'], 16)+len(bytes.fromhex(row['bytes'])) for row in rows)-address
    raw = native.rd(address, size)
    calls = []
    for instruction in native.MD.disasm(raw, address):
        if 'rip' in instruction.op_str:
            raise ValueError('root clone needs an explicit RIP-relative relocation')
        if instruction.mnemonic == 'call' and instruction.bytes[0] == 0xE8:
            if instruction.size != 5:
                raise ValueError('root clone has an unsupported relative call')
            calls.append(dict(offset=instruction.address-address, target=int(instruction.op_str, 16)))
        elif instruction.mnemonic.startswith('j'):
            target = int(instruction.op_str, 16)
            if not address <= target < address+size:
                raise ValueError('root clone has an external jump')
    if raw[0x43:0x45] != bytes.fromhex('7412'):
        raise ValueError('selected root-cache branch changed')
    guards = [dict(address=address, hex=raw.hex())]
    for site in (0x2E21F20, 0xA53690, 0xE89AF0, 0x7F7370, 0x7E68F0,
                 0x1AB6A10, 0x36D5290, *[row['target'] for row in calls]):
        if site != address and not any(row['address'] == site for row in guards):
            guards.append(dict(address=site, hex=native.rd(site, 16).hex()))
    return dict(root=dict(address=address, size=size, calls=calls, branch_offset=0x43),
        guards=guards, synthetic_rid=str(0x7E0F000000000001),
        parents=[str(0x730F000000000001), str(0x730F000000000002), '0', str(0x730F000000000001)],
        repeats=20000)


def main(supervisor_pid):
    import npc_terrain
    import offline_prototype as offline
    config = configuration()
    observer = Path(__file__).with_name('villa_native_root_cache_probe_20261203.js')
    frozen = HERE/'backups/villa_native_root_cache_probe_20261203'/str(time.time_ns())
    frozen.mkdir(parents=True)
    manifest = []
    for source in (Path(__file__), observer, Path(__file__).with_name('run_villa_native_root_cache_probe_admin_20261203.ps1')):
        destination = frozen/source.name
        shutil.copyfile(source, destination)
        manifest.append(dict(path=str(source), frozen=str(destination), sha256=sha256(destination.read_bytes()).hexdigest()))
    (frozen/'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    script = ('globalThis.VILLA_NATIVE_ROOT_CACHE_CONFIG='+json.dumps(config)+';'+chr(10)
              +observer.read_text(encoding='utf-8'))
    original, started, error = npc_terrain.build_hook, time.time(), None
    npc_terrain.build_hook = lambda: original(villa_root_cache=False)+chr(10)+script
    try:
        lifecycle.main(supervisor_pid)
    except BaseException as caught:
        error = repr(caught)
        raise
    finally:
        npc_terrain.build_hook = original
        owned = [record for path in offline.session_paths() if
            (record := offline.load_record(path))['owner']['pid'] == os.getpid() and record['started'] >= started]
        report = dict(schema='villa-native-root-cache-probe-v1', as_of='2026-12-03', goal_status='active',
            owner_pid=os.getpid(), supervisor_pid=supervisor_pid, error=error,
            owned_sessions=[row['token'] for row in owned], config=config, frozen=str(frozen), manifest=manifest,
            production_modules_modified=False, original_game_code_modified=False,
            scratch_executable_clone=True, scene_or_network_actions_submitted_by_probe=False,
            boundaries=['当前游戏原函数执行；缺失父根与临时BasicInfo/缓存为显式输入夹具。',
                        '候选只在新分配副本改变74为EB并重定位外部call；完整dispatcher/真实物理和GPU未由此验收。'])
        output = frozen/'native_root_cache_failure.json'
        if len(owned) == 1:
            record = owned[0]
            hook = HERE/'offline_sessions'/(record['token']+'.hook.jsonl')
            events = [json.loads(line) for line in hook.read_text(encoding='utf-8').splitlines()]
            results = [row['payload'] for row in events if row.get('type') == 'send'
                       and row['payload'].get('kind') == 'villa_native_root_cache_probe']
            report.update(results=results, session_record=record, hook_sha256=sha256(hook.read_bytes()).hexdigest())
            output = HERE/'offline_sessions'/(record['token']+'.native_root_cache.json')
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
        if json.loads(output.read_bytes()) != report:
            raise ValueError('native root-cache report readback differs')
        print(json.dumps(dict(report=str(output), owned_sessions=report['owned_sessions'], error=error), ensure_ascii=False), flush=True)
    if len(owned) != 1 or len(results) != 1 or not results[0]['completed']:
        raise SystemExit('当前根缓存及候选副本验证未通过')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--supervisor-pid', type=int, required=True)
    main(parser.parse_args().supervisor_pid)
