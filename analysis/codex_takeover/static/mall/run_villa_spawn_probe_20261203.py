"""隔离记录别业自然落地的原位置调用；不发送候选修正包。"""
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
import run_villa_client_verify_20261128 as verify


def main(supervisor_pid, world_origin=None, rearm_height_probe=False):
    import native_autoselect_selection as selection
    import npc_terrain
    import offline_prototype

    verify.prepare(template=801)
    inventory = verify.QA/'offline_inventory.mall.json'
    state = json.loads(inventory.read_bytes())
    previous_origin = state['travel']['location']
    if world_origin is not None:
        state['travel']['location'] = dict(previous_origin, map_id=10001,
            x=world_origin[0], y=world_origin[1], z=world_origin[2], layer=0)
        inventory.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
    actor = json.loads((verify.QA/'offline_roles.json').read_bytes())['roles'][0]['actor_id']
    observer = Path(__file__).with_name('villa_spawn_height_observer_20261203.js')
    original_selection, original_hook = selection.read_selection, npc_terrain.build_hook
    frozen = HERE/'backups/villa_spawn_height_20261203'/str(time.time_ns())
    frozen.mkdir(parents=True)
    manifest = []
    for path in (Path(__file__), observer, Path(verify.__file__),
                 Path(__file__).with_name('run_villa_spawn_admin_20261203.ps1'),
                 Path(__file__).with_name('villa_native_observer_20261128.js'),
                 HERE/'npc_terrain.py', HERE/'static/npc/terrain_bridge.js',
                 HERE/'native_local_server.py', HERE/'native_travel.py',
                 HERE/'career_session.py', HERE/'housing_villa_scene.py', HERE/'role_scene.py'):
        relative = path.relative_to(HERE)
        destination = frozen/relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, destination)
        manifest.append(dict(path=str(path), frozen=str(destination), sha256=sha256(destination.read_bytes()).hexdigest()))
    (frozen/'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    (frozen/'origin.json').write_text(json.dumps(dict(previous=previous_origin,
        selected=state['travel']['location']), ensure_ascii=False, indent=2), encoding='utf-8')
    selection.read_selection = lambda root: original_selection(verify.QA)
    script = 'globalThis.VILLA_SPAWN_ACTOR='+json.dumps(str(actor))+';\n'+observer.read_text(encoding='utf-8')
    npc_terrain.build_hook = lambda: original_hook()+'\n'+script
    script = 'globalThis.VILLA_SPAWN_REARM='+json.dumps(rearm_height_probe)+';'+script
    started = time.time()
    try:
        report = verify.native_probe(offline_prototype, auto_enter=True, exercise=True,
            seconds=180, supervisor_pid=supervisor_pid, template=801)
    finally:
        selection.read_selection, npc_terrain.build_hook = original_selection, original_hook
        sessions = [json.loads(path.read_bytes()) for path in offline_prototype.session_paths()]
        owned = [row for row in sessions if row['owner']['pid'] == os.getpid() and row['started'] >= started]
        if len(owned) == 1:
            root = HERE/'offline_sessions'/owned[0]['token']
            shutil.copyfile(verify.QA/'native_verification.json', root.with_suffix('.villa_verification.json'))
            (root.with_suffix('.spawn_probe.json')).write_text(json.dumps(
                dict(session=owned[0]['token'], runtime=str(frozen), manifest=manifest,
                     world_origin=state['travel']['location'], rearm_height_probe=rearm_height_probe),
                ensure_ascii=False, indent=2), encoding='utf-8')
            print(json.dumps(dict(spawn_session=owned[0]['token'], runtime=str(frozen))), flush=True)
    if not all(report[key] for key in ('native_scene_synced', 'native_player_grounded', 'native_return_loaded')):
        raise SystemExit('隔离别业场景、自然落地或返回验收未通过')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--supervisor-pid', type=int, required=True)
    parser.add_argument('--world-origin', type=int, nargs=3, help='仅QA出发坐标对照，目标别业不变')
    parser.add_argument('--rearm-height-probe', action='store_true', help='仅QA调用原重取高度标志接口一次')
    args = parser.parse_args()
    main(args.supervisor_pid, args.world_origin, args.rearm_height_probe)
