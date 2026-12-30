"""复用隔离场景生命周期，只读核对当前客户端根缓存函数，不应用修正。"""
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


def main(supervisor_pid):
    import npc_terrain
    import offline_prototype as offline
    from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native

    observer = Path(__file__).with_name('villa_runtime_root_identity_20261203.js')
    selected = []
    for address in (0x2E21D20, 0x2E21F20, 0xA53690, 0xE89AF0, 0x2E24B90, 0x2E24390):
        rows = function_evidence(address)['instructions']
        end = max(int(row['address'], 16)+len(bytes.fromhex(row['bytes'])) for row in rows)
        body = native.rd(address, end-address)
        selected.append(dict(address=address, size=len(body), expected_hex=body.hex(),
                             historical_sha256=sha256(body).hexdigest()))
    frozen = HERE/'backups/villa_runtime_root_identity_20261203'/str(time.time_ns())
    frozen.mkdir(parents=True)
    manifests = []
    for source in (Path(__file__), observer, Path(__file__).with_name('run_villa_runtime_root_identity_admin_20261203.ps1')):
        copy = frozen/source.name
        shutil.copyfile(source, copy)
        manifests.append(dict(path=str(source), frozen=str(copy), sha256=sha256(copy.read_bytes()).hexdigest()))
    (frozen/'manifest.json').write_text(json.dumps(manifests, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    script = 'globalThis.VILLA_RUNTIME_ROOT_FUNCTIONS='+json.dumps(selected)+';'+chr(10)+observer.read_text(encoding='utf-8')
    original = npc_terrain.build_hook
    npc_terrain.build_hook = lambda: original()+chr(10)+script
    started = time.time()
    error = None
    try:
        lifecycle.main(supervisor_pid)
    except BaseException as caught:
        error = repr(caught)
        raise
    finally:
        npc_terrain.build_hook = original
        sessions = [offline.load_record(path) for path in offline.session_paths()]
        owned = [row for row in sessions if row['owner']['pid'] == os.getpid() and row['started'] >= started]
        report = dict(schema='villa-runtime-root-identity-v1', as_of='2026-12-03', goal_status='active',
            supervisor_pid=supervisor_pid, owner_pid=os.getpid(), frozen=str(frozen), manifests=manifests,
            error=error, owned_sessions=[row['token'] for row in owned], selected=selected,
            production_patch_applied=False, native_code_written=False, official_services_contacted=False)
        if len(owned) == 1:
            token = owned[0]['token']
            hook_path = HERE/'offline_sessions'/(token+'.hook.jsonl')
            hook = [json.loads(line) for line in hook_path.read_text(encoding='utf-8').splitlines()]
            events = [row['payload'] for row in hook if row.get('type') == 'send'
                      and row['payload'].get('kind') == 'villa_runtime_root_identity']
            samples = [row['payload'] for row in hook if row.get('type') == 'send'
                       and row['payload'].get('kind') == 'villa_runtime_root_identity_sample']
            report.update(identity_events=events, sample_events=samples, session_record=owned[0],
                          hook_sha256=sha256(hook_path.read_bytes()).hexdigest())
            for event in [*events, *samples]:
                for function in event.get('functions', ()):
                    function['observed_sha256'] = sha256(bytes.fromhex(function['observed_hex'])).hexdigest()
            output = HERE/'offline_sessions'/(token+'.runtime_root_identity.json')
        else:
            output = frozen/'runtime_root_identity_failure.json'
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
        if json.loads(output.read_bytes()) != json.loads(json.dumps(report)):
            raise ValueError('runtime root identity report readback differs')
        print(json.dumps(dict(runtime_root_identity_report=str(output), owned_sessions=report['owned_sessions'],
            error=error), ensure_ascii=False), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--supervisor-pid', type=int, required=True)
    main(parser.parse_args().supervisor_pid)
