"""核验隔离家具选择事件、原生预览状态、参数所有权及退出清理。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
from static.mall.inspect_villa_ui_sessions_20261203 import BASELINES, session, source


def preview_session(token):
    checked = session(token)
    root = HERE/'offline_sessions'/token
    metadata = json.loads(root.with_suffix('.ui_lifecycle.json').read_bytes())
    assert metadata['preview_entry'] and metadata['deferred_ui']
    assert metadata['preview_arguments'] == [801, 40, 0, 2]
    hook = [json.loads(line) for line in root.with_suffix('.hook.jsonl').read_text(encoding='utf-8').splitlines()]
    payloads = [row['payload'] for row in hook if row['type'] == 'send']
    entry, = [row for row in payloads if row.get('kind') == 'villa_native_preview_entry']
    later, = [row['state'] for row in payloads if row.get('kind') == 'villa_native_preview_later_state']
    exit_state, = [row for row in payloads if row.get('kind') == 'villa_native_preview_exit_state']
    assert entry['completed'] and entry['caller_variant_released']
    assert not entry['direct_merge_dispatch_called'] and not entry['preview_coordinates_written']
    assert entry['inputs'] == metadata['preview_arguments']
    assert entry['original_key'] == dict(template=801, source_type=2)
    assert entry['before']['current_type'] == '.?AVPlaceSelectObject@@'
    assert entry['before']['held'] == '0x0'
    assert entry['argument_refs_before_caller_release'] == 2
    assert entry['after']['held_refcount'] == 2
    assert entry['after_caller_release']['held_refcount'] == 1
    expected_values = [dict(tag=2, value=x) for x in metadata['preview_arguments']]
    assert entry['after_caller_release']['held_values'] == expected_values
    assert later['current_type'] == '.?AVPlacePlaneModel@@'
    assert later['current_vtable'] == '0x57943a8' and later['event_slot'] == '0x36deaa0'
    assert later['held_refcount'] == 1 and later['held_values'] == expected_values
    assert exit_state['held'] == '0x0' and exit_state['current'] == '0x0'
    errors = [row for row in payloads if row.get('kind') == 'villa_native_preview_observation_error']
    assert not errors, errors
    manifest = {Path(row['path']).name: row for row in metadata['manifest']}
    static_contract = json.loads(Path(manifest['villa_preview_entry_contract_20261203.json']['frozen']).read_bytes())
    producer = manifest['inspect_villa_preview_entry_20261203.py']
    assert static_contract['producer']['sha256'] == producer['sha256']
    assert {hex(row['site']) for row in metadata['preview_guards']} == set(static_contract['guard_addresses'])
    assert all('return_eax32' in row and not row['modeled_calls']
               for row in static_contract['original_key_interpretation'])
    probe = Path(manifest['villa_preview_entry_probe_20261203.js']['frozen']).read_text(encoding='utf-8')
    frames = [row for row in payloads if row.get('kind') == 'villa_native_preview_frame_state']
    if 'observeVillaNativePreviewFrame' in probe:
        assert 1 <= len(frames) <= 16
        assert [row['sample'] for row in frames] == list(range(1, len(frames)+1))
        getter = entry['preview_manager_getter']
        assert getter['returned_va'] == '0x7166460'
        function, = [row for row in static_contract['functions'] if row['query'] == '0x1ab6a10']
        assert getter['code_74'] == ''.join(row['bytes'] for row in function['instructions'])
        for row in frames:
            observed = row['state']['preview']
            raw = bytes.fromhex(observed['raw_90'])
            assert observed['field44'] == int.from_bytes(raw[0x44:0x48], 'little', signed=True)
            assert observed['field81'] == raw[0x81]
    server = [json.loads(line) for line in root.with_suffix('.server.jsonl').read_text(encoding='utf-8').splitlines()]
    checked['preview'] = dict(entry=entry, later=later, exit=exit_state, frame_samples=frames,
        blocked_samples={str(value): sum(row['state']['preview']['field81'] == value for row in frames)
                         for value in (0, 1)},
        live_property_echo_consumptions=[row for row in server if row['kind'] == 'native_property_update_echo_ignored'],
        static_instruction_checks=len(static_contract['instruction_checks']),
        native_key_cases=static_contract['original_key_interpretation'],
        legacy_label_note='首轮parent_state仅指current+8的原始指针；不据此宣称父状态语义。')
    return checked


def failed_session(token):
    root = HERE/'offline_sessions'/token
    paths = [root.with_suffix(suffix) for suffix in
             ('.json', '.hook.jsonl', '.villa_verification.json', '.ui_lifecycle.json')]
    state, verification, metadata = [json.loads(path.read_bytes()) for path in (paths[0], paths[2], paths[3])]
    assert state['state'] == 'complete' and state['cleanup_errors'] == []
    assert state['replay_cleanup'] == 'restored' and state['firewall_cleanup'] == 'complete'
    for row in metadata['manifest']:
        assert source(row['frozen'])['sha256'] == row['sha256']
    hook = [json.loads(line) for line in paths[1].read_text(encoding='utf-8').splitlines()]
    payloads = [row['payload'] for row in hook if row['type'] == 'send']
    entry, = [row for row in payloads if row.get('kind') == 'villa_native_preview_entry']
    assert entry['completed'] is False and 'access violation accessing 0x10000000d' in entry['reason']
    assert not [row for row in payloads if row.get('kind') == 'villa_native_preview_entry_started']
    assert not [row for row in hook if row['type'] == 'error']
    assert all(verification[key] for key in ('native_scene_synced', 'native_player_grounded', 'native_return_loaded'))
    return dict(token=token, classification='probe_failed',
        failure=entry, sources=[source(path) for path in paths],
        frozen_hashes_verified=len(metadata['manifest']), cleanup_errors=state['cleanup_errors'],
        replay_cleanup=state['replay_cleanup'], firewall_cleanup=state['firewall_cleanup'],
        note='新增只读采样在选择事件前读取无效指针；原服务端事务及返回成功不能替代本轮探针失败。')


def interrupted_session(token):
    root = HERE/'offline_sessions'/token
    paths = [root.with_suffix(suffix) for suffix in
             ('.json', '.hook.jsonl', '.server.jsonl', '.villa_verification.json', '.ui_lifecycle.json')]
    state, verification, metadata = [json.loads(path.read_bytes()) for path in (paths[0], paths[3], paths[4])]
    assert state['state'] == 'complete' and state['cleanup_errors'] == []
    assert state['replay_cleanup'] == 'restored' and state['firewall_cleanup'] == 'complete'
    for row in metadata['manifest']:
        assert source(row['frozen'])['sha256'] == row['sha256']
    hook = [json.loads(line) for line in paths[1].read_text(encoding='utf-8').splitlines()]
    assert not [row for row in hook if row['type'] == 'error']
    payloads = [row['payload'] for row in hook if row['type'] == 'send']
    entry, = [row for row in payloads if row.get('kind') == 'villa_native_preview_entry']
    assert entry['completed'] and entry['caller_variant_released']
    frames = [row for row in payloads if row.get('kind') == 'villa_native_preview_frame_state']
    assert len(frames) == 16
    assert all(row['state']['preview']['field81'] == 1 for row in frames)
    assert all(row['state']['plane']['tool_identity']['type'] == '.?AVAlignMove@PlacePlaneModel@@' for row in frames)
    server = [json.loads(line) for line in paths[2].read_text(encoding='utf-8').splitlines()]
    error, = [row for row in server if row['kind'] == 'connection_error']
    prefix = '0000002400000da300000da300010000'
    assert prefix in error['error'] and '603979776' in error['error']
    sent = [row for row in server if row['kind'] == 'scheduled_response' and row['mid'] == 0xda3
            and row['time'] < error['time']]
    last_sent = sent[-1]
    assert last_sent['length'] == 36 and last_sent['hex'].startswith(prefix)
    assert verification['native_scene_synced'] and verification['native_player_grounded']
    assert not verification['native_return_loaded']
    return dict(token=token, classification='transport_failed', game_exit_code=state['game_exit_code'],
        entry=entry, frame_samples=frames, sent_response=last_sent, connection_error=error,
        delay_after_response_ms=(error['time']-last_sent['time'])*1000,
        inbound_bytes_retained=16, full_inbound_echo_captured=False,
        verification=verification, sources=[source(path) for path in paths],
        frozen_hashes_verified=len(metadata['manifest']), cleanup_errors=state['cleanup_errors'],
        replay_cleanup=state['replay_cleanup'], firewall_cleanup=state['firewall_cleanup'])


def main(tokens, failed_tokens, interrupted_tokens):
    baselines = []
    expected_baselines = dict(BASELINES, **{'native_local_server.py':
        '556fe88eb0a9bcd302f08f26f49e4da432a8f0c47aa13b71ea66ef449be9ae7e'})
    for name, expected in expected_baselines.items():
        row = source(HERE/name)
        assert row['sha256'] == expected, (name, row['sha256'])
        baselines.append(row)
    sessions = [preview_session(token) for token in tokens]
    failures = [failed_session(token) for token in failed_tokens]
    interrupted = [interrupted_session(token) for token in interrupted_tokens]
    regression = Path(__file__).with_name('villa_preview_transport_regression_20261203.log').read_text(encoding='utf-8')
    tests, seconds = re.search(r'Ran (\d+) tests in ([0-9.]+)s', regression).groups()
    assert int(tests) == 56 and regression.rstrip().endswith('OK')
    static_gate_path = Path(__file__).with_name('villa_preview_gate_contract_20261203.json')
    gate_contract = json.loads(static_gate_path.read_bytes())
    assert len(gate_contract['instruction_checks']) == 30
    report = dict(schema='villa-original-preview-progress-v1', as_of='2026-12-03',
        classification='progress', overall_goal_complete=False, production_changed=['native_local_server.py'],
        producer=source(__file__), production_baselines_checked=baselines, sessions=sessions, failed_attempts=failures,
        analysis_dependencies=[source(Path(__file__).with_name(name)) for name in (
            'inspect_villa_ui_sessions_20261203.py', 'inspect_villa_preview_gates_20261203.py')],
        interrupted_attempts=interrupted,
        static_gate_contract=source(static_gate_path),
        transport_change=dict(before=BASELINES['native_local_server.py'], after=expected_baselines['native_local_server.py'],
            outgoing_length=36, opcode='0x0da3', matching='本连接已成功发送的完整响应逐字节相同且仅消费一次',
            credit_limit=32, new_flags=False, other_lengths_allowed=False,
            diff=source(Path(__file__).with_name('villa_preview_transport_repair_20261203.diff')),
            tests=int(tests), seconds=float(seconds),
            regression_logs=[source(Path(__file__).with_name(name)) for name in (
                'villa_preview_transport_before_20261203.log','villa_preview_transport_regression_20261203.log')]),
        completed=[
            '从原转换后选择事件进入PlacePlaneModel；未直接调用融合dispatcher或写预览坐标。',
            '原生四整数参数被保留，调用方释放后引用计数为1，切回普通地图时原状态及保留参数指针清空。'],
        remaining=[
            '实际鼠标与Flash参数转换、预览落点和自动融合提交链、GPU画面仍需验收。',
            '其他墙族、旋转附着根、门框、水体及原记录其余范围仍未完成。'])
    path = Path(__file__).with_name('villa_preview_entry_progress_20261203.json')
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    readback = json.loads(path.read_bytes())
    assert readback['producer']['sha256'] == sha256(Path(__file__).read_bytes()).hexdigest()
    print(json.dumps(dict(report=str(path), sessions=[dict(token=row['token'],
        versions=[edit['version'] for edit in row['edits']],
        current_type=row['preview']['later']['current_type'],
        frame_samples=len(row['preview']['frame_samples'])) for row in sessions],
        frozen_hashes_verified=sum(len(row['frozen_files_checked']) for row in sessions)
            +sum(row['frozen_hashes_verified'] for row in failures+interrupted),
        production_hashes_verified=len(baselines), failed_probes_recorded=len(failures),
        interrupted_sessions_recorded=len(interrupted)), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sessions', nargs='+', required=True)
    parser.add_argument('--failed-sessions', nargs='*', default=[])
    parser.add_argument('--interrupted-sessions', nargs='*', default=[])
    args = parser.parse_args()
    main(args.sessions, args.failed_sessions, args.interrupted_sessions)
