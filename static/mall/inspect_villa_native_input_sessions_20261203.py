"""核验原AlignMove线程合成左键、自动命令、原融合及真实网络请求。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
from static.mall.inspect_villa_ui_sessions_20261203 import BASELINES, source
from housing_placement_protocol import decode_edit, VILLA_CREATE


def inspect(token, wrapper_exit):
    root = HERE/'offline_sessions'/token
    suffixes = ('.json', '.hook.jsonl', '.server.jsonl', '.villa_verification.json', '.ui_lifecycle.json')
    paths = [root.with_suffix(s) for s in suffixes]
    state, verification, metadata = [json.loads(p.read_bytes()) for p in (paths[0], paths[3], paths[4])]
    startup_timeout = state.get('owner_error') == "RuntimeError('Client did not connect to the owned local responder.')"
    assert state['state'] == 'complete' and not state['cleanup_errors']
    assert state['replay_cleanup'] == 'restored' and state['firewall_cleanup'] == 'complete'
    assert metadata['native_input'] and metadata['preview_entry'] and metadata['deferred_ui']
    checked = []
    for row in metadata['manifest']:
        item = source(row['frozen'])
        assert item['sha256'] == row['sha256'], (token, row['frozen'])
        checked.append(item)
    manifest = {Path(r['path']).name: r for r in metadata['manifest']}
    startup_check = None
    if metadata.get('startup_observation_delays_ms'):
        assert metadata['startup_observation_delays_ms'] == [20000,45000]
        startup_check = json.loads(Path(manifest['villa_startup_observer_check_20261203.json']['frozen']).read_bytes())
        assert startup_check['producer']['sha256'] == manifest['verify_villa_startup_observer_20261203.py']['sha256']
        assert startup_check['probe']['sha256'] == manifest['villa_startup_observer_20261203.js']['sha256']
        assert startup_check['child_cleaned'] and startup_check['tested_delays_ms'] == [10,40]
    contract = json.loads(Path(manifest['villa_native_input_contract_20261203.json']['frozen']).read_bytes())
    observer_check = None
    if 'villa_frida_nested_observation_20261203.json' in manifest:
        observer_check = json.loads(Path(manifest['villa_frida_nested_observation_20261203.json']['frozen']).read_bytes())
        assert observer_check['producer']['sha256'] == manifest['verify_villa_frida_nested_observation_20261203.py']['sha256']
        assert observer_check['probe']['sha256'] == manifest['villa_native_input_probe_20261203.js']['sha256']
        assert observer_check['native_wrapper']['submitted']['input_hook_entries'] == 2
    assert contract['producer']['sha256'] == manifest['inspect_villa_native_input_20261203.py']['sha256']
    assert {hex(r['site']) for r in metadata['input_guards']} == set(contract['guard_addresses'])
    hook = [json.loads(l) for l in paths[1].read_text(encoding='utf-8').splitlines()]
    payloads = [r['payload'] for r in hook if r['type'] == 'send']
    script_errors = [r for r in hook if r['type'] == 'error']
    startup_ready = [r for r in payloads if r.get('kind') == 'villa_startup_observer_ready']
    startup_samples = [r for r in payloads if r.get('kind') == 'villa_startup_thread_sample']
    startup_errors = [r for r in payloads if r.get('kind') == 'villa_startup_sample_error']
    if startup_check is not None:
        assert len(startup_ready) == 1
        assert startup_ready[0]['pid'] == state['game']['pid'] and startup_ready[0]['read_only']
        assert startup_ready[0]['delays_ms'] == metadata['startup_observation_delays_ms']
        reported = [r['requested_delay_ms'] for r in startup_samples+startup_errors]
        assert len(reported) == len(set(reported)) and set(reported) <= {20000,45000}
        for sample in startup_samples:
            assert sample['pid'] == state['game']['pid'] and sample['read_only']
            assert sample['elapsed_ms'] >= sample['requested_delay_ms']
            assert 1 <= len(sample['threads']) <= 160
            assert sample['total_threads'] == len(sample['threads'])+sample['omitted_threads']
            assert len({row['id'] for row in sample['threads']}) == len(sample['threads'])
            for row in sample['threads']:
                assert row['id'] > 0 and int(row['pc']['address'],16) != 0
                for address in [row['pc'],*row.get('frames',[])]:
                    if address['reference_va'] is not None:
                        assert address['module'] == 'WuXia_Client_dx12.exe'
                        assert int(address['reference_va'],16) == int(address['offset'],16)+0x400000
    server = [json.loads(l) for l in paths[2].read_text(encoding='utf-8').splitlines()]
    stop_path = Path(state['stop'])
    stopped = stop_path.stat().st_mtime if stop_path.exists() else None
    if stopped is None:
        assert 'game_exit_code' in state or startup_timeout
    connection_errors = [r for r in server if r['kind'] == 'connection_error']
    premature_errors = [r for r in connection_errors if stopped is None or r['time'] < stopped]
    selects = [r for r in payloads if r.get('kind') == 'villa_native_preview_entry']
    samples = [r for r in payloads if r.get('kind') == 'villa_native_input_preview']
    attempts = [r for r in payloads if r.get('kind') == 'villa_native_input_attempt']
    starts = [r for r in payloads if r.get('kind') == 'villa_native_input_started']
    state_checks = [r for r in payloads if r.get('kind') == 'villa_native_input_state_check']
    probe_errors = [r for r in payloads if r.get('kind') == 'villa_native_input_error']
    chain = [r for r in payloads if r.get('kind') == 'villa_native_input_chain']
    counters = [r for r in payloads if r.get('kind') == 'villa_native_input_native_counters']
    native_requests = verification['native_inputs']
    cleanups = [r for r in verification['observations'] if r['kind'] == 'villa_verify_native_input_cleanup']
    assert len(cleanups) <= 1
    cleanup = cleanups[0] if cleanups else None
    if cleanup is None:
        assert ((state.get('game_exit_code') and int(state['game_exit_code'], 16) != 0)
                or (startup_timeout and not verification['observations']))
    else:
        assert cleanup['remaining'] == 3
    recovery_path = root.with_suffix('.fixture_recovery.json')
    recovery = None
    if recovery_path.exists():
        recovery = json.loads(recovery_path.read_bytes())
        assert recovery['session'] == token and recovery['game_validation'] is False
        for phase in ('before', 'after'):
            saved = source(recovery[phase]['path'])
            assert saved['sha256'] == recovery[phase]['sha256']
            inventory = json.loads(Path(saved['path']).read_bytes())
            assert inventory['actor_id'] == recovery['actor']
            assert inventory['villa_furniture']['version'] == recovery[phase]['version']
            assert inventory['furniture']['801'] == recovery[phase]['remaining']
        assert recovery['after']['remaining'] == 3 and not inventory['villa_furniture']['entities']
    for selection in selects:
        if 'original_source' in selection:
            key = bytes.fromhex(selection['original_source']['key_raw'])
            assert len(key) == 8
            assert struct.unpack('<HHi', key) == tuple(
                [selection['inputs'][0], selection['inputs'][1], selection['inputs'][3]])
    for counter in counters:
        counts = counter['counts']
        assert len(counts) == 32 and counts[0] in (0, 1)
        if counts[0] == 0:
            assert not any(counts) and not attempts
        assert len(bytes.fromhex(counter['original_params_before'])) == 0x38
        assert len(bytes.fromhex(counter['original_params_after'])) == 0x38
        for label, index in (('fusion_before', 9), ('fusion_after', 11)):
            size = counter[label+'_bytes']
            assert size == counts[index]
            if label+'_raw' not in counter:
                continue
            raw = bytes.fromhex(counter[label+'_raw'])
            actions = counter[label+'_actions']
            assert len(raw) == size <= 8*0xa8 and size % 0xa8 == 0
            assert len(actions) == size // 0xa8
            for i, action in enumerate(actions):
                offset = i*0xa8
                assert int(action['rid']) == struct.unpack_from('<Q', raw, offset)[0]
                assert action['kind'] == struct.unpack_from('<i', raw, offset+0x78)[0]
                assert action['basic']['template'] == struct.unpack_from('<i', raw, offset+0x10)[0]
                assert action['basic']['position'] == list(struct.unpack_from('<3f', raw, offset+0x34))
    for sample in samples:
        p = sample['preview']
        if p is None:
            continue
        raw = bytes.fromhex(p['raw_90'])
        assert p['count'] == struct.unpack_from('<I', raw, 0x20)[0]
        assert int(p['key']) == struct.unpack_from('<Q', raw, 0x28)[0]
        assert p['blocked'] == raw[0x81]
        if 'node_raw_b8' in p:
            node = bytes.fromhex(p['node_raw_b8'])
            assert int(p['key']) == struct.unpack_from('<Q', node)[0]
            assert p['basic']['template'] == struct.unpack_from('<i', node, 0x18)[0]
            assert p['basic']['position'] == list(struct.unpack_from('<3f', node, 0x3c))
    for attempt in attempts:
        assert attempt['completed']
        assert not any(attempt[k] for k in ('coordinates_written', 'blocked_flag_written',
                                            'direct_fusion_called', 'real_mouse_dispatch'))
        assert attempt['preview']['blocked'] == 0
        assert attempt['preview']['basic']['template'] == 801
        assert int(attempt['original_press_clock']) > 0
        for action, name in ((0, 'press'), (1, 'release')):
            raw = bytes.fromhex(attempt[name+'_raw'])
            assert struct.unpack_from('<3i', raw, 4) == (1, action, 1)
        assert attempt['thread'] in {s['thread'] for s in samples if s['preview'] == attempt['preview']}
    for request in native_requests:
        raw = bytes.fromhex(request['request_hex'])
        actor = int.from_bytes(raw[16:24], 'big')
        decoded = decode_edit(VILLA_CREATE, actor, raw)
        assert request['injected'] is False and decoded.operation == request['operation']
        assert len(decoded.entities) == len(request['decoded']['entities'])
        assert list(decoded.entities[0].position) == request['decoded']['entities'][0]['position']
        reply = bytes.fromhex(request['reply_hex'])
        assert struct.unpack_from('>ii', reply, 12) == (decoded.operation, request['error'])
    if startup_timeout:
        assert not verification['observations'] and not native_requests and not attempts and not starts
        assert [r['kind'] for r in server] == ['listening', 'stopped']
        classification = 'client_connection_timeout'
    elif state.get('game_exit_code') and int(state['game_exit_code'], 16) != 0:
        classification = 'client_abnormal_exit'
    elif not selects:
        classification = 'qa_missing_preview_update'
        assert not samples and not attempts and not native_requests
    elif script_errors or probe_errors or any('reason' in r for r in selects):
        classification = 'probe_failed'
    elif not attempts:
        classification = 'native_input_not_attempted'
    elif not native_requests:
        classification = 'qa_input_without_network_request'
    elif any(r['error'] for r in native_requests):
        classification = 'native_request_rejected'
    else:
        classification = 'native_input_submitted'
        assert cleanup is not None
        assert len(attempts) == len(native_requests) == 1
        assert not premature_errors
        assert all(verification[k] for k in ('native_scene_synced', 'native_player_grounded', 'native_return_loaded'))
        assert native_requests[0]['before_count'] == 2 and native_requests[0]['remaining'] == 1
        if counters:
            assert attempts[0].get('execution_mode') == 'native_trampoline_after_original_update'
            assert observer_check is not None
            checked_counters = observer_check['native_wrapper']['native_counter']
            assert checked_counters['enters'] == checked_counters['leaves'] == 2
            assert checked_counters['execute'] == [1, 1, 1]
            assert checked_counters['fusion'] == [1, 0xa8, 1, 0xa8]
            counts = counters[-1]['counts']
            assert all(counts[i] == 1 for i in (1, 2, 3, 5, 6, 7, 8, 10))
            assert counts[31] == attempts[0]['thread']
            assert counts[9] > 0 and counts[11] > 0
            assert counts[20:23] == [0, 0, 0]
        else:
            for label in ('automatic_command', 'command_execute', 'fusion_dispatch'):
                assert [r['phase'] for r in chain if r['event'] == label] == ['enter', 'leave']
            assert all(r['thread'] == attempts[0]['thread'] for r in chain)
        assert wrapper_exit == 0
    if not attempts and starts:
        assert len(starts) == 1
        counter_scope = ('native_trampoline_incomplete'
            if starts[0].get('execution_mode') == 'native_trampoline_after_original_update'
            else 'nested_interceptor_incomplete')
    elif not attempts:
        counter_scope = 'not_exercised'
    elif attempts[0].get('execution_mode') == 'native_trampoline_after_original_update':
        counter_scope = 'native_trampoline'
    else:
        counter_scope = 'nested_interceptor_inconclusive'
    return dict(token=token, classification=classification, wrapper_exit_observed=wrapper_exit,
        cleanup=dict(state=state['state'], errors=state['cleanup_errors'],
            replay=state['replay_cleanup'], firewall=state['firewall_cleanup'], fixture=cleanup,
            subsequent_fixture_recovery=recovery),
        verification=verification, preview_entries=selects, samples=samples, attempts=attempts,
        source_correction=contract.get('source_correction'),
        input_starts=starts, input_state_checks=state_checks,
        client_requests_without_qa_input=native_requests if not starts else [],
        stock_counter_template=verification['template'],
        native_counter_scope=counter_scope, observer_check=observer_check,
        startup_observation=dict(independent_check=startup_check, ready=startup_ready,
            samples=startup_samples, errors=startup_errors, proves_ui_or_input=False),
        game_exit_code=state.get('game_exit_code'),
        owner_error=state.get('owner_error'),
        chain=chain, native_counters=counters, script_errors=script_errors, probe_errors=probe_errors,
        connection_errors=connection_errors, premature_connection_errors=premature_errors,
        stop_requested_at=stopped, sources=[source(p) for p in paths], frozen_files_checked=checked)


def main(tokens, exits):
    assert len(tokens) == len(exits)
    baselines = dict(BASELINES, **{'native_local_server.py':
        '556fe88eb0a9bcd302f08f26f49e4da432a8f0c47aa13b71ea66ef449be9ae7e',
        'native_travel.py':
        'bc0163b9bcb62b90af6d44681d2a9b333ee74cf022467975a3094ee8a02316e9'})
    current = []
    for name, expected in baselines.items():
        row = source(HERE/name)
        assert row['sha256'] == expected, (name, row['sha256'])
        current.append(row)
    sessions = [inspect(t, e) for t, e in zip(tokens, exits)]
    report = dict(schema='villa-native-input-progress-v1', as_of='2026-12-03',
        classification='progress', overall_goal_complete=False, production_changed=[],
        producer=source(__file__), production_baselines_checked=current, sessions=sessions,
        shared_workspace_baseline_changes=[dict(path='native_travel.py',
            previous_sha256=BASELINES['native_travel.py'], sha256=baselines['native_travel.py'],
            scope='观察到共享工作区新增多人羽林宫加载/超时分支；本任务未修改或回滚',
            regression_report=source(Path(__file__).with_name('villa_native_input_travel_regression_20261203.json')))],
        limits=['QA从原事件边界合成输入，不代表实体鼠标或Flash派发。',
                '客户端自动融合只有实测dispatcher及输出才能成立；GPU画面仍未验证。',
                '其他墙族、旋转附着根、门框、水体及原记录剩余范围仍在总目标内。'])
    path = Path(__file__).with_name('villa_native_input_progress_20261203.json')
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    assert json.loads(path.read_bytes())['producer']['sha256'] == sha256(Path(__file__).read_bytes()).hexdigest()
    print(json.dumps(dict(report=str(path), sessions=[dict(token=r['token'], classification=r['classification'],
        samples=len(r['samples']), attempts=len(r['attempts']), native_requests=len(r['verification']['native_inputs']))
        for r in sessions], frozen_hashes_verified=sum(len(r['frozen_files_checked']) for r in sessions),
        production_hashes_verified=len(current)), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sessions', nargs='+', required=True)
    parser.add_argument('--wrapper-exits', nargs='+', type=int, required=True)
    args = parser.parse_args()
    main(args.sessions, args.wrapper_exits)
