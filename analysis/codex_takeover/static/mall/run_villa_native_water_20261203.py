"""隔离存档验证当前原水体笔刷、真实发包、回包及持久状态。"""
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
    import housing_villa_catalog as catalog
    from native_purchase_store import PurchaseStore
    from role_appearance_store import store_path, item_policies
    from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native

    observer = Path(__file__).with_name('villa_native_water_20261203.js')
    guards = []
    for address in (0x2e252f0, 0x2e2cce0, 0x2e2d6b0, 0x2e2dda0, 0x2e2dce0,
                    0x2e2e200, 0x2e2dc60, 0x2e2cff0, 0x2e31480, 0x2e31c00,
                    0x36cc610, 0x36dae10, 0x36dbce0, 0x2e28130, 0x2e2a8b0, 0x2e2b020):
        evidence = function_evidence(address)
        start, end = (int(x, 16) for x in evidence['range'])
        guards.append(dict(address=start, hex=native.rd(start, end-start).hex()))
    # 原unwind元数据拆分了此函数；保护完整入口至两个返回分支。
    guards.append(dict(address=0x2e30790, hex=native.rd(0x2e30790, 0xff).hex()))
    guards.append(dict(address=0x36dd530, hex=native.rd(0x36dd530, 0x31c).hex()))
    config = dict(guards=guards, land=str(next(iter(catalog.local_lands()))), step_hold_ms=0)
    frozen = HERE/'backups/villa_native_water_20261203'/str(time.time_ns())
    frozen.mkdir(parents=True)
    paths = (Path(__file__), observer, Path(lifecycle.__file__), Path(lifecycle.verify.__file__),
             observer.with_name('verify_villa_native_water_20261203.py'),
             HERE/'npc_terrain.py', HERE/'static/npc/villa_root_cache_repair.js',
             HERE/'housing_villa_dig.py', HERE/'housing_villa_water_state.py', HERE/'housing_villa_water.py')
    manifest = []
    for path in paths:
        destination = frozen/path.name
        shutil.copyfile(path, destination)
        manifest.append(dict(path=str(path), frozen=str(destination), sha256=sha256(path.read_bytes()).hexdigest()))
    (frozen/'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    original_hook, original_probe = npc_terrain.build_hook, lifecycle.verify.native_probe
    original_prepare, original_qa = lifecycle.verify.prepare, lifecycle.verify.QA
    qa = HERE/'villa_native_water_verify_20261203'/str(time.time_ns())
    qa.mkdir(parents=True)
    config['visual_gate_file'] = str(qa/'visual_step.txt') if visual else None
    if visual:
        Path(config['visual_gate_file']).write_text('-1', encoding='ascii')
    lifecycle.verify.QA = qa
    inventory = {}
    def prepare_stock(**kwargs):
        original_prepare(**kwargs)
        actor = json.loads((qa/'offline_roles.json').read_bytes())['roles'][0]['actor_id']
        path = store_path(qa, actor)
        store = PurchaseStore(path, actor, item_policies())
        if store.state.villa_furniture:
            raise ValueError('原水体验收存档非空')
        draft = deepcopy(store.state)
        draft.furniture[1063] = 1
        store._commit(draft)
        inventory.update(path=str(path), actor=actor, restored=False)
    def water_probe(*args, **kwargs):
        kwargs.update(static_scene=True, native_water=True, seconds=900 if visual else 180)
        return original_probe(*args, **kwargs)
    original_change_instance = native_travel.Travel.change_instance
    def qa_arrival(travel, target, context, token, *args, **kwargs):
        if context is not None and target['map_id'] == 260007:
            target = dict(target, x=86500, y=317400)
        return original_change_instance(travel, target, context, token, *args, **kwargs)
    lifecycle.verify.prepare, lifecycle.verify.native_probe = prepare_stock, water_probe
    script = ('globalThis.VILLA_NATIVE_WATER_CONFIG='+json.dumps(config)+';\n'+observer.read_text(encoding='utf-8'))
    npc_terrain.build_hook = lambda: original_hook()+'\n'+script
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
        report = dict(schema='villa-native-water-v1', as_of='2026-12-04', goal_status='active',
            owner_pid=os.getpid(), supervisor_pid=supervisor_pid, error=error,
            owned_sessions=[r['token'] for r in owned], qa=str(qa), inventory=inventory,
            config=config, manifest=manifest, frozen=str(frozen),
            visual=visual, qa_arrival_xy=[86500, 317400] if visual else None,
            boundaries=['QA指定格子和笔刷配置；不是鼠标射线或Flash选择的证据。',
                        '原笔刷校验、预览、动作管理、发送器、真实网络及原回包消费者参与。',
                        '包边独立枚举原voxel的RID树，并调用0x2E30790读模板与RID；回包消息另行保留。',
                        '本轮数据验证；不代表GPU验收。'])
        output = frozen/'native_water_failure.json'
        if len(owned) == 1:
            token = owned[0]['token']
            hook = HERE/'offline_sessions'/(token+'.hook.jsonl')
            payloads = [r['payload'] for line in hook.read_text(encoding='utf-8').splitlines()
                        if (r := json.loads(line)).get('type') == 'send']
            report.update(session_record=owned[0], hook_sha256=sha256(hook.read_bytes()).hexdigest(),
                results=[r for r in payloads if r.get('kind', '').startswith('villa_native_water')])
            store = PurchaseStore(inventory['path'], inventory['actor'], item_policies())
            layout = store.state.villa_furniture
            inventory.update(restored=not layout.get('entities') and not layout.get('water') and
                not layout.get('voxels') and store.state.furniture[801] == 3,
                final_layout_version=layout.get('version'), final_layout=layout,
                final_sha256=sha256(Path(inventory['path']).read_bytes()).hexdigest())
            output = HERE/'offline_sessions'/(token+'.native_water.json')
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        if json.loads(output.read_bytes()) != json.loads(json.dumps(report)):
            raise ValueError('原水体验收报告读回不一致')
        print(json.dumps(dict(report=str(output), owned_sessions=report['owned_sessions'], error=error), ensure_ascii=False), flush=True)
    if error is not None or len(owned) != 1 or not inventory['restored']:
        raise SystemExit('原水体连续提交验收未通过')
    complete = [r for r in report['results'] if r['kind'] == 'villa_native_water_complete']
    if len(complete) != 1 or not complete[0]['completed']:
        raise SystemExit('原水体笔刷流程未完成')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--supervisor-pid', type=int, required=True)
    parser.add_argument('--visual', action='store_true')
    args = parser.parse_args()
    main(args.supervisor_pid, args.visual)
