"""逐步核对原水体动作、原发送器、实收请求、回执、存档与原缓存。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
from housing_villa_dig_protocol import decode, decode_reply


def verify_border_cache(state, saved):
    expected = {row[0]: row for row in saved.get('water', {}).get('borders', [])}
    cache = state['border_cache']
    rows = cache['borders']
    actual = {row['index']: row for row in rows}
    if (cache['source'] != 'original_voxel_getter_0x2e30790'
            or cache['rid_count'] != len(rows) or len(actual) != len(rows)
            or set(actual) != set(expected)):
        raise ValueError('原水体包边缓存格索引或数量与落盘不同')
    for index, row in expected.items():
        current = actual[index]
        if current['rid'] != str(row[1]) or current['rid_map'] != str(row[1]) or current['template'] != row[2]:
            raise ValueError('原水体包边缓存RID或模板与落盘不同')


def verify_cube_sequence(actions, native, wire, style):
    expected = [[x, y, 0, style] for x in range(22, 25) for y in range(22, 25)]
    if sorted(actions) != expected or sorted(native) != expected or native != list(map(list, wire)):
        raise ValueError('原水体动作格集合或原发送器与网络顺序不一致')


def audit(token):
    root = HERE/'offline_sessions'
    path = root/(token+'.native_water.json')
    report = json.loads(path.read_bytes())
    session = json.loads((root/(token+'.json')).read_bytes())
    if (report['owned_sessions'] != [token] or report['error'] is not None
            or session['state'] != 'complete' or session['replay_cleanup'] != 'restored'
            or session['firewall_cleanup'] != 'complete' or session['cleanup_errors']):
        raise ValueError('原水体验收会话或清理不完整')
    hook_path = root/(token+'.hook.jsonl')
    if sha256(hook_path.read_bytes()).hexdigest() != report['hook_sha256']:
        raise ValueError('原水体hook报告绑定变化')
    hook = [json.loads(line) for line in hook_path.read_text(encoding='utf-8').splitlines()]
    if any(row.get('type') == 'error' for row in hook):
        raise ValueError('原水体会话有Frida错误')
    payloads = [row['payload'] for row in hook if row.get('type') == 'send']
    if any(row.get('kind') == 'villa_native_water_failure' for row in payloads):
        raise ValueError('原水体原生序列失败')
    lifecycle_path = root/(token+'.villa_verification.json')
    lifecycle = json.loads(lifecycle_path.read_bytes())
    if not all(lifecycle[key] for key in ('native_scene_synced', 'native_player_grounded', 'native_return_loaded')):
        raise ValueError('原进场、落地或返回未通过')
    requests = [row for row in lifecycle['observations'] if row['kind'] == 'villa_verify_native_water_request']
    if len(requests) != 4:
        raise ValueError('实际水体请求并非四份')
    names = ['paint_style1', 'erase_style1', 'paint_style2', 'erase_style2']
    versions, border_counts, found_counts = [], [], []
    for step, (name, request) in enumerate(zip(names, requests)):
        def one(kind):
            row, = [p for p in payloads if p.get('kind') == 'villa_native_water_'+kind and p.get('step') == step]
            return row
        generated, sender, reply, synced, complete = [one(k) for k in
            ('actions', 'sender', 'reply_consumed', 'sync_consumed', 'step_complete')]
        if generated['name'] != name or complete['name'] != name or request['injected']:
            raise ValueError('水体步骤名称或请求来源不一致')
        chain = [p['event'] for p in payloads if p.get('kind') == 'villa_native_water_chain'
                 and p['step'] == step and p['phase'] == 'enter']
        if chain != ['action_manager', 'automatic_command', 'command_execute'] or sender['caller'] != '0x36dbc61':
            raise ValueError(('未走完整原水体提交链', step, chain, sender['caller']))
        command, = decode(report['inventory']['actor'], bytes.fromhex(request['request_hex']))
        error, results = decode_reply(bytes.fromhex(request['reply_hex'])[12:])
        result, = results
        native, = sender['lands']
        expected_style = [1, 0, 2, 0][step]
        native_actions = generated['actions']
        expected_action = 0 if expected_style else 2
        if (len(native_actions) != 9 or any(row['kind'] != 3 or row['action'] != expected_action
                or int(row['land']) != command.land or row['xyz'][2] != 0 for row in native_actions)
                or error or reply['error'] or reply['lands'] != 1 or request['error']):
            raise ValueError('原水体动作或实际请求未成功')
        cubes = [row['xyz']+[row['style']] for row in native_actions]
        # 原缓存枚举顺序与笔刷动作vector不同；发送器与网络仍须逐项同序。
        verify_cube_sequence(cubes, native['cubes'], command.cubes, expected_style)
        if ((native['land'], native['fix_dirty'], native['operation'], native['version'], native['cube_type'])
                   != (str(command.land), command.fix_dirty, command.operation, command.version, command.cube_type)
                or command.fix_dirty or command.pools or command.cube_type != (1 if expected_style else 0)
                or native['border_count'] != len(command.borders)):
            raise ValueError('原水体动作、原发送结构与实际网络字节不一致')
        saved = request['saved']
        cells = saved.get('water', {}).get('cells', [])
        for state in (synced['after'], complete['after']):
            if sorted(state['cells']) != sorted(cells) or state['pending_cells'] or state['pending_edges']:
                raise ValueError('原水格回包消费或编辑缓存清理不符')
            verify_border_cache(state, saved)
        if len(cells) != (9 if expected_style else 0) or any(row[2] != expected_style for row in cells):
            raise ValueError('落盘水格数量或样式不同')
        saved_borders = {str(row[1]): row for row in saved.get('water', {}).get('borders', [])}
        actual_borders = {row['rid']: row for row in complete['after']['message_borders']}
        if set(saved_borders) != set(actual_borders):
            raise ValueError('原同步包边RID与落盘不同')
        for rid, row in saved_borders.items():
            actual = actual_borders[rid]
            if (actual['template'] != row[2]
                    or max(abs(a-b) for a, b in zip(actual['position'], row[3:6])) > .02
                    or min(sum((a-sign*b)**2 for a, b in zip(actual['rotation'], row[6:]))
                           for sign in (1, -1)) > 4e-10):
                raise ValueError('原同步包边模板或变换与落盘不同')
        if (result.operation != command.operation or result.version != command.version+1
                or result.version != saved['version'] or result.version != complete['version']
                or result.version != complete['after']['cached_version']):
            raise ValueError('原客户端、回执和落盘版本不一致')
        versions.append(result.version)
        border_counts.append(len(saved_borders))
        found_counts.append(sum(row['found'] for row in actual_borders.values()))
    complete, = [row for row in payloads if row.get('kind') == 'villa_native_water_complete']
    if not complete['completed'] or complete['steps'] != 4 or not report['inventory']['restored']:
        raise ValueError('原水体完整擦除及QA清理未完成')
    for item in report['manifest']:
        if sha256(Path(item['frozen']).read_bytes()).hexdigest() != item['sha256']:
            raise ValueError('冻结的原水体验收源发生变化')
    output = root/(token+'.native_water.audit.json')
    result = dict(schema='villa-native-water-audit-v2', session=token, passed=True, goal_status='active',
        versions=versions, water_cell_counts=[9, 0, 9, 0], border_counts=border_counts,
        optional_general_entity_lookup_found=found_counts,
        current_original_brush_action_generation=True, current_original_network_submission=True,
        original_action_cells_match=True, native_sender_wire_order_matches=True,
        original_border_cache_matches_persistent_state=True,
        original_water_cache_matches_persistent_state=True, cleanup_verified=True,
        report_sha256=sha256(path.read_bytes()).hexdigest(), hook_sha256=report['hook_sha256'],
        lifecycle_sha256=sha256(lifecycle_path.read_bytes()).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), boundaries=report['boundaries'])
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if json.loads(output.read_bytes()) != result:
        raise ValueError('原水体审计读回不一致')
    print(json.dumps(dict(output=str(output), passed=True, versions=versions, border_counts=border_counts), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True)
    audit(parser.parse_args().session)
