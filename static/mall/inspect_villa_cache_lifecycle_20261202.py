"""保留别业缓存原始入口、隔离运行状态与仓库回显修复证据。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static import current_listen_static as native

HERE = Path(__file__).resolve().parents[2]
STATIC = Path(__file__).parent
PASSIVE = 'c9437fb1878b43c89186c8c32fa39d36'
FAILED = 'f4bdcba6fc95487483d2e30bead6f07a'


def source(path):
    path = Path(path)
    return dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest())


def session(token):
    root = HERE/'offline_sessions'/token
    state_path = root.with_suffix('.json')
    hook_path = root.with_suffix('.hook.jsonl')
    server_path = root.with_suffix('.server.jsonl')
    verification = root.with_suffix('.villa_verification.json')
    state = json.loads(state_path.read_bytes())
    if state['state'] != 'complete' or state['cleanup_errors']:
        raise ValueError(('隔离运行尚未清理完成', token, state['state'], state['cleanup_errors']))
    hook = [json.loads(line) for line in hook_path.read_text(encoding='utf-8').splitlines()]
    server = [json.loads(line) for line in server_path.read_text(encoding='utf-8').splitlines()]
    selected = [row['payload'] for row in hook if row.get('type') == 'send' and
                row['payload'].get('kind') in ('villa_cache_lifecycle', 'villa_native_cache_probe_started',
                    'villa_native_batch_probe_started', 'villa_native_batch_probe', 'villa_native_merge_batch')]
    return dict(session=token, sources=[source(path) for path in
        (state_path, hook_path, server_path, verification)],
        verification=json.loads(verification.read_bytes()), observations=selected,
        script_errors=[row for row in hook if row.get('type') == 'error'],
        transport_errors=[row for row in server if row['kind'] == 'connection_error'],
        ignored_echoes=[row for row in server if row['kind'] == 'native_instance_entry_echo_ignored'],
        game_exit_code=state.get('game_exit_code'), state=state['state'],
        cleanup_errors=state['cleanup_errors'])


def main(batch_session):
    passive, failed, batch = [session(token) for token in (PASSIVE, FAILED, batch_session)]
    code = native.rd(0x36D9EB0, 0x36DA05D-0x36D9EB0)
    instructions = [dict(address=hex(row.address), bytes=row.bytes.hex(),
        asm=(row.mnemonic+' '+row.op_str).strip()) for row in native.MD.disasm(code, 0x36D9EB0)]
    if sum(len(bytes.fromhex(row['bytes'])) for row in instructions) != len(code):
        raise ValueError('缓存完整入口指令未解码至ret')
    windows = []
    for start, end in ((0x2994F0B, 0x2994F18), (0x3683F76, 0x3683F83)):
        data = native.rd(start, end-start)
        windows.append(dict(range=[hex(start), hex(end)], bytes=data.hex(),
            instructions=[dict(address=hex(row.address), asm=(row.mnemonic+' '+row.op_str).strip())
                          for row in native.MD.disasm(data, start)]))
    asm = {row['address']: row['asm'] for row in instructions}
    asm.update((row['address'], row['asm']) for window in windows for row in window['instructions'])
    checks = {
        '0x36d9eb8': 'cmp dword ptr [rip + 0x3b09381], 0',
        '0x36d9ec2': 'jne 0x36da057',
        '0x36d9ec8': 'mov rax, qword ptr [rip + 0x380b189]',
        '0x36d9ed3': 'mov dword ptr [rip + 0x3b09363], 1',
        '0x36d9edd': 'mov rbx, qword ptr [rax + 0x1d58]',
        '0x36d9ef1': 'mov r13, qword ptr [rax + 0x1d60]',
        '0x36d9f2f': 'add rbp, 0x108',
        '0x36d9f40': 'cmp dword ptr [rsi + 0x12c], 0',
        '0x36d9f97': 'call 0x2e2c180',
        '0x36da022': 'mov dword ptr [rbx + 0x2c], r14d',
        '0x36da026': 'add rsi, 0x190',
        '0x36da05c': 'ret',
        '0x2994f0b': 'call 0x1ab6a10',
        '0x2994f13': 'call 0x36d9eb0',
        '0x3683f76': 'call 0x1ab6a10',
        '0x3683f7e': 'call 0x36d9eb0',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError(('原缓存控制流变化', address, expected, asm[address]))
    server_path = HERE/'offline_sessions'/f'{FAILED}.server.jsonl'
    rows = [json.loads(line) for line in server_path.read_text(encoding='utf-8').splitlines()]
    failure = next(row for row in rows if row['kind'] == 'connection_error' and
                   '0000003d000072c0000072c000000000' in row['error'])
    response = next(row for row in reversed(rows[:rows.index(failure)]) if
                    row['kind'] == 'response' and row['connection_id'] == failure['connection_id']
                    and row['mid'] == 0x72C0 and row['length'] == 61)
    packet = bytes.fromhex(response['hex'])
    if len(packet) != 61 or packet[:16].hex() != '0000003d000072c0000072c000000000':
        raise ValueError('原仓库响应与入站前缀不符')
    backup = HERE/'backups/villa_warehouse_transport_20261202'
    baseline = [source(backup/name) for name in ('native_local_server.py', 'test_native_local_server.py')]
    current = [source(HERE/'native_local_server.py'), source(HERE/'static/test_native_local_server.py'),
               source(STATIC/'villa_warehouse_transport_regression_20261202.log')]
    probe, = [row for row in batch['observations'] if row['kind'] == 'villa_native_batch_probe']
    initialization = probe['cache_initialization']
    if (not probe['completed'] or not probe['controller_empty'] or not probe['vector_destroyed']
            or [initialization[key] for key in ('flag_before', 'size_before', 'flag_after', 'size_after')]
            != [0, 0, 1, 40] or probe['resources']['step'] != 2):
        raise ValueError('原缓存初始化或探针清理不符合当前保留结果')
    actions = probe['actions']
    if (len(actions) != 3 or [row['kind'] for row in actions] != [0, 0, 4]
            or [row['merged'] for row in actions] != [0, 802, 802]
            or actions[2]['rid'] != probe['inputs'][0]['source']):
        raise ValueError('原Add批次端点融合/已有墙体kind4结果不符')
    frozen = {}
    for label, directory in (('passive', 'villa_cache_lifecycle_20261202'),
            ('interrupted', 'villa_cache_batch_20261202'),
            ('batch', 'villa_cache_batch_after_warehouse_20261202')):
        frozen[label] = [source(path) for path in sorted((HERE/'backups'/directory).iterdir())
                         if path.is_file()]
    report = dict(schema='villa-cache-lifecycle-and-warehouse-transport-v1', as_of='2026-12-02',
        previous_goal_turn_classification='progress', producer=source(__file__),
        identity=dict(exe=source(native.EXE_PATH), historical_dump=source(native.DUMP_PATH),
                      historical_map=source(native.MAP_PATH)),
        instruction_checks=checks, original_cache_entry=dict(range=['0x36d9eb0', '0x36da05d'],
            historical_sha256=sha256(code).hexdigest(), instructions=instructions),
        original_cache_callers=windows, passive=passive, interrupted=failed, batch=batch,
        frozen_runtime_sources=frozen,
        native_output_checked=dict(cache_entries=40, wall_801_step=2,
            input_actions=2, output_actions=3, merged_templates=[0, 802, 802],
            existing_wall_kind=4, counter_coverage_established=False),
        warehouse_repair=dict(outgoing=response, incoming_failure=failure,
            observed_incoming_bytes=16, observed_complete_incoming_echo=False,
            delay_ms=(failure['time']-response['time'])*1000, before_sources=baseline,
            after_sources=current, regression_before=dict(tests=2, failures=1, errors=1),
            regression_after=dict(tests=54, failures=0, errors=0),
            rule='仅61字节72C0、完整字节匹配本连接已发送响应、一次发送一份信用；复用既有32项有界队列'),
        limitations=[
            '历史完整指令与运行时入口签名分别保留；入口签名通过不声称全部函数体逐字节匹配。',
            '自动进入和编辑由隔离验收服务注入，不能作为实际界面点击或视觉验收。',
            '初始化标志为0的观察只覆盖所选时刻，不声称普通界面永远不会调用原初始化。',
            '原生探针结果独立列出；原初始化/临时动作调用不提交正式存档或融合动作到场景、网络。',
            'JS及CModule入口计数在已证实改变内存/输出的原调用中仍全部为0，不能用于证明内部路径没有执行或已覆盖。',
            '未把此前的客户端0xc0000005退出直接归因于融合探针；该次在探针开始事件前已有传输失败。',
        ], production_changed=['native_local_server.py'], overall_goal_complete=False)
    output = STATIC/'villa_cache_lifecycle_contract_20261202.json'
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    saved = json.loads(output.read_bytes())
    if saved['producer']['sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('缓存证据producer读回不符')
    print(json.dumps(dict(report=str(output), sessions=[PASSIVE, FAILED, batch_session],
        checks=len(checks), batch_results=[row for row in batch['observations']
            if row['kind'] == 'villa_native_batch_probe']), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch-session', required=True)
    main(parser.parse_args().batch_session)
