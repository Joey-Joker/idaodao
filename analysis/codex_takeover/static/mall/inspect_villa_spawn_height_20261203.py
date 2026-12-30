"""核实隔离别业落地对照、原重测标志和正式桥接路径。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
from build_scene_probe import decode_scene
from static import current_listen_static as native


def source(path):
    return dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest())


def inspect(token):
    root = HERE/'offline_sessions'/token
    paths = {key: root.with_suffix(suffix) for key, suffix in (
        ('state', '.json'), ('hook', '.hook.jsonl'), ('server', '.server.jsonl'),
        ('verification', '.villa_verification.json'), ('runtime', '.spawn_probe.json'),
        ('launch', '.spawn_launch.log'))}
    state, verification, runtime = [json.loads(paths[key].read_bytes()) for key in ('state', 'verification', 'runtime')]
    hook = [json.loads(line) for line in paths['hook'].read_text(encoding='utf-8').splitlines()]
    server = [json.loads(line) for line in paths['server'].read_text(encoding='utf-8').splitlines()]
    if (state['state'] != 'complete' or state['cleanup_errors'] or state['replay_cleanup'] != 'restored'
            or state['firewall_cleanup'] != 'complete' or any(row.get('type') == 'error' for row in hook)):
        raise ValueError(('隔离会话清理或脚本失败', token))
    frozen = [source(Path(row['frozen'])) for row in runtime['manifest']]
    if [row['sha256'] for row in frozen] != [row['sha256'] for row in runtime['manifest']]:
        raise ValueError(('实际冻结源身份变化', token))
    spawn = [row['payload'] for row in hook if row.get('type') == 'send'
             and row['payload'].get('kind') == 'villa_spawn_height']
    ready = [row for row in spawn if row['event'] == 'ready']
    if len(ready) != 1 or any(row['event'] in ('unavailable', 'rejected') for row in spawn) or len(spawn) >= ready[0]['maximum']:
        raise ValueError(('落地观察不完整', token))
    for guard in ready[0]['guards']:
        if native.rd(guard['site'], 16).hex() != guard['bytes']:
            raise ValueError(('实际守卫与原窗口不同', token, guard))
    landings = [row for row in spawn if row['event'] == 'setter_return'
        and row['name'] == 'player_position_setter' and row['caller'] == '0x1a8e50d'
        and row['before']['physical'] == [96900, 316944, 0]
        and row['after']['physical'] == [96900, 316944, 50117.375]]
    if bool(landings) != verification['native_player_grounded']:
        raise ValueError(('原落地调用与后端物理验收不同', token))
    qa_rearms = [row for row in spawn if row['event'] == 'native_height_rearmed']
    production = [row['payload'] for row in hook if row.get('type') == 'send'
                  and row['payload'].get('kind') == 'npc_villa_height_recheck_result']
    branches = [row for row in spawn if row['event'] == 'height_branch'
                and row['state']['physical'] == [96900, 316944, 0]]
    scenes = []
    for row in server:
        if row.get('kind') != 'response' or row['mid'] != 0x3fd:
            continue
        packet = bytes.fromhex(row['hex'])
        decoded = decode_scene(packet)
        scenes.append(dict(time=row['time'], sha256=sha256(packet).hexdigest(), length=len(packet),
            **{key: decoded[key] for key in ('map_id', 'x', 'y', 'z', 'layer', 'instance')}))
    villa = [row for row in scenes if row['map_id'] == 260007]
    if len(villa) != 1 or (villa[0]['x'], villa[0]['y'], villa[0]['z']) != (96900, 316944, 0):
        raise ValueError(('入场目标不是同一原始Z0输入', token))
    edits = [row for row in verification['observations'] if row['kind'] == 'villa_verify_edit']
    if [row['remaining'] for row in edits] != [2, 2, 3] or not verification['native_return_loaded']:
        raise ValueError(('家具账本或返回验收失败', token))
    requested = [row for row in verification['observations'] if row['kind'] == 'travel_ground_recheck_requested']
    if production and (qa_rearms or production != [dict(kind='npc_villa_height_recheck_result',
            scene=production[0]['scene'], actor=str(state['native_autoselect']['actor']), map_id=260007,
            result='rearmed', target=0x1ab5720)] or len(requested) != 1 or not requested[0]['queued']):
        raise ValueError(('正式桥接路径未与QA触发分离', token))
    return dict(session=token, sources={key: source(path) for key, path in paths.items()},
        runtime=runtime, frozen_hashes_verified=len(frozen), scenes=scenes,
        acceptance={key: verification[key] for key in ('native_scene_synced', 'native_player_grounded', 'native_return_loaded')},
        original_landing_calls=landings, zero_height_branches=branches,
        qa_rearm_calls=qa_rearms, production_recheck=production, production_requests=requested,
        versions=[row['version'] for row in edits], inventories=[3]+[row['remaining'] for row in edits],
        cleanup={key: state[key] for key in ('state', 'cleanup_errors', 'replay_cleanup', 'firewall_cleanup')})


def main(tokens):
    windows = []
    for start, end in ((0x1A8E133, 0x1A8E165), (0x1A8E1BE, 0x1A8E1DE),
                       (0x1A8E30F, 0x1A8E370), (0x1A8E42E, 0x1A8E551),
                       (0x1AB5720, 0x1AB5727), (0x1A701EE, 0x1A701F9), (0x1A1ABC7, 0x1A1ABFC)):
        data = native.rd(start, end-start)
        instructions = [dict(address=hex(row.address), bytes=row.bytes.hex(),
            asm=(row.mnemonic+' '+row.op_str).strip()) for row in native.MD.disasm(data, start)]
        if sum(len(bytes.fromhex(row['bytes'])) for row in instructions) != len(data):
            raise ValueError(('原落地窗口未完整解码', hex(start)))
        windows.append(dict(range=[hex(start), hex(end)], bytes=data.hex(), instructions=instructions,
            historical_sha256=sha256(data).hexdigest(),
            current_pe_sha256=sha256(native.PE.get_data(start-native.IB, end-start)).hexdigest()))
    checks = {
        '0x1a8e144': 'cmp byte ptr [rdi + 0x5ad], r14b',
        '0x1a8e14b': 'je 0x1a8e56b',
        '0x1a8e363': 'cmp byte ptr [rax + 0x227], r14b',
        '0x1a8e4b0': 'call 0x15f0810',
        '0x1a8e4c1': 'mov byte ptr [rdi + 0x5ad], al',
        '0x1a8e4e5': 'jbe 0x1a8e551',
        '0x1a8e507': 'call qword ptr [rax + 0xd8]',
        '0x1ab5720': 'mov byte ptr [rcx + 0x5cd], dl',
        '0x1ab5726': 'ret',
        '0x1a701f4': 'call 0x1a1ab90',
        '0x1a1abf6': 'call qword ptr [rax + 0x1e0]',
    }
    asm = {row['address']: row['asm'] for window in windows for row in window['instructions']}
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError(('原落地指令变化', address, expected, asm[address]))
    reports = [inspect(token) for token in tokens]
    slot = int.from_bytes(native.rd(0x54AEE18+0x1A0, 8), 'little')
    if slot != 0x1AB5720:
        raise ValueError('本角色重取高度虚表槽身份不同')
    output = Path(__file__).with_name('villa_spawn_height_contract_20261203.json')
    output.write_text(json.dumps(dict(schema='villa-spawn-height-contract-v1', as_of='2026-12-03',
        producer=source(Path(__file__)), identity=dict(exe=source(native.EXE_PATH), dump=source(native.DUMP_PATH), map=source(native.MAP_PATH)),
        windows=windows, instruction_checks=checks, sessions=reports,
        original_flag_interface=dict(vtable='0x54aee18', slot='0x1a0', target=hex(slot),
            instruction='mov byte ptr [rcx + 0x5cd], dl; ret', writes_coordinates=False),
        scope='原坐标调用、物理读回与本地隔离事务；不证明GPU画面或完整原UI流程。',
        overall_goal_complete=False), ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(dict(output=str(output), instruction_checks=len(checks),
        sessions=[dict(session=row['session'], **row['acceptance'], qa_rearms=len(row['qa_rearm_calls']),
            production_rechecks=len(row['production_recheck'])) for row in reports]), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sessions', nargs='+', required=True)
    main(parser.parse_args().sessions)
