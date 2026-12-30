"""独立QA存档验收当前原融合dispatcher输出提交及回包消费。"""
import argparse
from copy import deepcopy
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


def main(supervisor_pid, visual=False):
    import npc_terrain
    import offline_prototype as offline
    import native_travel
    from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
    observer = Path(__file__).with_name('villa_native_door_commit_20261203.js')
    guards = []
    for address in (0x2e26110, 0x2e223c0, 0x2e220c0, 0x2e22560, 0x2e24b90,
                    0x2e24390, 0x2e23c00, 0x2e4caf0, 0x36e6220, 0x36d5290):
        evidence = function_evidence(address)
        start, end = (int(x, 16) for x in evidence['range'])
        guards.append(dict(address=start, hex=native.rd(start, end-start).hex()))
    config = dict(guards=guards)
    frozen = HERE/'backups/villa_native_door_commit_20261203'/str(time.time_ns())
    frozen.mkdir(parents=True)
    manifest = []
    for source in (Path(__file__), observer, Path(lifecycle.__file__), Path(lifecycle.verify.__file__),
                   observer.with_name('villa_native_sequence_protocol_20261203.py'),
                   observer.with_name('villa_native_observer_20261128.js'),
                   HERE/'npc_terrain.py', HERE/'static/npc/villa_root_cache_repair.js',
                   HERE/'housing_villa_placement.py', HERE/'housing_placement_protocol.py'):
        destination = frozen/source.name
        shutil.copyfile(source, destination)
        manifest.append(dict(path=str(source), frozen=str(destination), sha256=sha256(destination.read_bytes()).hexdigest()))
    (frozen/'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    original_hook, original_probe = npc_terrain.build_hook, lifecycle.verify.native_probe
    original_prepare, original_qa = lifecycle.verify.prepare, lifecycle.verify.QA
    qa = HERE/'villa_native_door_commit_verify_20261203'/str(time.time_ns())
    qa.mkdir(parents=True)
    visual_control = qa/'visual'
    if visual:
        visual_control.mkdir()
    lifecycle.verify.QA = qa
    script = ('globalThis.VILLA_NATIVE_OBSERVER_TEMPLATES=[801,815];'+chr(10)
        +'globalThis.VILLA_NATIVE_DOOR_COMMIT_CONFIG='+json.dumps(config)+';'+chr(10)+observer.read_text(encoding='utf-8'))
    inventory = {}
    def prepare_stock(**kwargs):
        from native_purchase_store import PurchaseStore
        from role_appearance_store import store_path, item_policies
        original_prepare(**kwargs)
        actor = json.loads((qa/'offline_roles.json').read_bytes())['roles'][0]['actor_id']
        path = store_path(qa, actor)
        store = PurchaseStore(path, actor, item_policies())
        if store.state.villa_furniture.get('entities'):
            raise ValueError('原墙门QA存档非空')
        draft = deepcopy(store.state)
        draft.furniture[815] = 3
        store._commit(draft)
        inventory.update(path=str(path), actor=actor, stocks={801: 3, 815: 3}, restored=False)
    def sequence_probe(*args, **kwargs):
        kwargs.update(edit_count=3, static_scene=True, native_sequence=True)
        if visual:
            kwargs.update(seconds=900, native_sequence_control=visual_control)
        return original_probe(*args, **kwargs)
    original_change_instance = native_travel.Travel.change_instance
    def qa_arrival(travel, target, context, token, *args, **kwargs):
        if context is not None and target['map_id'] == 260007:
            target = dict(target, x=86500, y=317400)
        return original_change_instance(travel, target, context, token, *args, **kwargs)
    lifecycle.verify.prepare, lifecycle.verify.native_probe = prepare_stock, sequence_probe
    npc_terrain.build_hook = lambda: original_hook()+chr(10)+script
    if visual:
        native_travel.Travel.change_instance = qa_arrival
    started, error = time.time(), None
    try:
        lifecycle.main(supervisor_pid)
    except BaseException as caught:
        error = repr(caught)
    finally:
        npc_terrain.build_hook, lifecycle.verify.native_probe = original_hook, original_probe
        lifecycle.verify.prepare, lifecycle.verify.QA = original_prepare, original_qa
        native_travel.Travel.change_instance = original_change_instance
        owned = [record for path in offline.session_paths() if
                 (record := offline.load_record(path))['owner']['pid'] == os.getpid() and record['started'] >= started]
        report = dict(schema='villa-native-door-commit-v1', as_of='2026-12-03', goal_status='active',
            owner_pid=os.getpid(), supervisor_pid=supervisor_pid, error=error, owned_sessions=[r['token'] for r in owned],
            qa=str(qa), inventory=inventory, config=config, manifest=manifest, frozen=str(frozen),
            visual=visual, visual_control=str(visual_control) if visual else None,
            qa_arrival_xy=[86500, 317400] if visual else None,
            execution_mode='current_native_dispatch_in_handler_onleave',
            boundaries=['墙体种子和协议提交由QA驱动；融合动作由当前原完整dispatcher逐步生成。',
                '每步等待原7211/7213/7212消费后，再用当前真实实体生成下一步；非保留fixture重放。',
                '本轮不代表鼠标动作生成、Flash选择链或GPU画面验收。'])
        output = frozen/'native_door_commit_failure.json'
        if len(owned) == 1:
            from native_purchase_store import PurchaseStore
            from role_appearance_store import item_policies
            token = owned[0]['token']
            hook = HERE/'offline_sessions'/(token+'.hook.jsonl')
            rows = [json.loads(line) for line in hook.read_text(encoding='utf-8').splitlines()]
            payloads = [r['payload'] for r in rows if r.get('type') == 'send']
            report.update(session_record=owned[0], hook_sha256=sha256(hook.read_bytes()).hexdigest(),
                results=[r for r in payloads if r.get('kind', '').startswith('villa_native_door_commit')])
            store = PurchaseStore(inventory['path'], inventory['actor'], item_policies())
            inventory.update(restored=not store.state.villa_furniture['entities'] and all(
                store.state.furniture[tid] == count for tid, count in inventory['stocks'].items()),
                final_layout_version=store.state.villa_furniture['version'],
                final_sha256=sha256(Path(inventory['path']).read_bytes()).hexdigest())
            output = HERE/'offline_sessions'/(token+'.native_door_commit.json')
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
        if json.loads(output.read_bytes()) != json.loads(json.dumps(report)):
            raise ValueError('原墙门报告读回不一致')
        print(json.dumps(dict(report=str(output), owned_sessions=report['owned_sessions'], error=error), ensure_ascii=False), flush=True)
    if error is not None or len(owned) != 1 or not inventory['restored']:
        raise SystemExit('原墙门连续提交验收未通过')
    complete = [r for r in report['results'] if r['kind'] == 'villa_native_door_commit_complete']
    if len(complete) != 1 or not complete[0]['completed']:
        raise SystemExit('原墙门dispatcher流程未完成')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--supervisor-pid', type=int, required=True)
    parser.add_argument('--visual', action='store_true')
    args = parser.parse_args()
    main(args.supervisor_pid, args.visual)
