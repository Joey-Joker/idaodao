"""保留原动态控制器坐标同步分支及隔离运行的实际门控。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
from static import current_listen_static as native
from static.mall import emulate_empty_actor as decoder


def source(path):
    return dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest())


def main(token):
    windows = []
    for start, end in ((0x1A34500, 0x1A34547), (0x1D156BC, 0x1D156DA),
                       (0x36EB0C0, 0x36EB1C5), (0x36EC0E0, 0x36EC440)):
        data = native.rd(start, end-start)
        instructions = [dict(address=hex(row.address), bytes=row.bytes.hex(),
            asm=(row.mnemonic+' '+row.op_str).strip()) for row in native.MD.disasm(data, start)]
        if sum(len(bytes.fromhex(row['bytes'])) for row in instructions) != len(data):
            raise ValueError(('原控制器窗口未完整解码', hex(start)))
        windows.append(dict(range=[hex(start), hex(end)], bytes=data.hex(),
            historical_sha256=sha256(data).hexdigest(), instructions=instructions,
            current_pe_sha256=sha256(native.PE.get_data(start-native.IB, end-start)).hexdigest()))
    asm = {row['address']: row['asm'] for window in windows for row in window['instructions']}
    checks = {
        '0x1a3453a': 'mov rax, qword ptr [rbx + 0xd80]',
        '0x1d156d3': 'call qword ptr [r8 + 0x298]',
        '0x36eb167': 'cmp byte ptr [r14 + 0x12], 3',
        '0x36eb175': 'test byte ptr [rcx + 0xbc4], 1',
        '0x36eb1a7': 'call 0x36ec0e0',
        '0x36ec16d': 'movzx eax, byte ptr [rax + 0x110]',
        '0x36ec174': 'add al, 0x25',
        '0x36ec176': 'jne 0x36ec3b1',
        '0x36ec1d7': 'mov ecx, dword ptr [r8 + rax*4 + 0x32ec440]',
        '0x36ec435': 'call qword ptr [rax + 0xd8]',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError(('原动态控制器指令变化', address, expected, asm[address]))
    vtable = 0x5793EB8
    target = struct.unpack('<Q', native.rd(vtable+0x298, 8))[0]
    col = struct.unpack('<Q', native.rd(vtable-8, 8))[0]
    locator = struct.unpack('<6I', native.rd(col, 24))
    name = native.rd(native.IB+locator[3]+16, 140).split(b'\0')[0].decode('ascii')
    table = native.rd(0x36EC440, 13*4)
    reasons = {str(reason): hex(native.IB+offset) for reason, offset in
               zip(range(2, 15), struct.unpack('<13I', table))}
    if target != 0x36EB0C0 or name != '.?AVQSDynMoveController@@' or reasons['13'] != '0x36ec3bb':
        raise ValueError('控制器RTTI、BC同步槽或reason13分支不同')
    root = HERE/'offline_sessions'/token
    state_path, hook_path = [root.with_suffix(suffix) for suffix in ('.json', '.hook.jsonl')]
    state = json.loads(state_path.read_bytes())
    hook = [json.loads(line) for line in hook_path.read_text(encoding='utf-8').splitlines()]
    observed = [row['payload'] for row in hook if row.get('type') == 'send' and
                (row['payload'].get('kind') in ('villa_ground_controller', 'position_correction_receive',
                    'position_correction_receive_done', 'position_correction_gate')
                 or row['payload'].get('event') == 'dynamic_cached_kind_gate')]
    if state['state'] != 'complete' or state['cleanup_errors'] or any(row.get('type') == 'error' for row in hook):
        raise ValueError('控制器隔离会话未完成或存在脚本错误')
    entries = [row for row in observed if row.get('event') == 'dynamic_sync_entered']
    if len(entries) != 1 or (entries[0]['status'], entries[0]['reason']) != (3, 13):
        raise ValueError('未取得唯一原动态控制器status3/reason13运行记录')
    kind_gates = [row for row in observed if row.get('event') == 'dynamic_cached_kind_gate']
    reason13 = [row for row in observed if row.get('event') == 'dynamic_reason13_xyz']
    class GateReached(Exception):
        pass

    original = decoder.instruction

    def bounded(address):
        if address in (0x36EC17C, 0x36EC3B1):
            raise GateReached(address)
        return original(address)

    gate_cases = []
    decoder.instruction = bounded
    try:
        for kind in range(256):
            cpu = decoder.CPU(b'')
            cpu.put('rax', decoder.OUTPUT)
            cpu.write(decoder.OUTPUT+0x110, kind, 1)
            try:
                cpu.run(0x36EC16D)
            except GateReached as reached:
                target_address, = reached.args
                if (target_address == 0x36EC17C) != (kind == 219):
                    raise ValueError(('原类型门控解释不同', kind, hex(target_address)))
                gate_cases.append(dict(kind=kind, target=hex(target_address), instructions=cpu.steps-1))
    finally:
        decoder.instruction = original
    actual_main = [row for row in observed if row.get('event') == 'dynamic_main_entered']
    actual_return = [row for row in observed if row.get('event') == 'dynamic_sync_returned']
    if (len(gate_cases) != 256 or kind_gates != [dict(kind=218, event='dynamic_cached_kind_gate', blocked=True)]
            or len(actual_main) != 1 or actual_main[0]['cached_kind'] != 218 or reason13
            or len(actual_return) != 1 or actual_return[0]['player']['physical'] != entries[0]['player']['physical']):
        raise ValueError('类型门控穷举或本次218被拒绝的运行记录不完整')
    report = dict(schema='villa-ground-dynamic-controller-v1', as_of='2026-12-03',
        producer=source(Path(__file__)), session=token, sources=[source(state_path), source(hook_path)],
        identity=dict(exe=source(native.EXE_PATH), historical_dump=source(native.DUMP_PATH),
                      historical_map=source(native.MAP_PATH)),
        vtable=dict(address=hex(vtable), class_name=name, slot='0x298', target=hex(target)),
        windows=windows, instruction_checks=checks, reason_table=dict(bytes=table.hex(), targets=reasons),
        actual_observations=observed, actual_kind_gates=kind_gates, actual_reason13_calls=reason13,
        offline_kind_gate_cases=gate_cases, offline_gate_scope='只解释原MOVZX/ADD/JNE窗口，非完整控制器执行',
        probe_schema_correction=dict(event='dynamic_cached_kind_gate', original_kind_tag=218,
            numeric_field_renamed_to='cached_kind', corrected_source=source(
                Path(__file__).with_name('villa_ground_controller_observer_20261202.js'))),
        cleanup_errors=state['cleanup_errors'],
        limits=['历史指令与当前受保护PE的字节身份单列；运行守卫只覆盖相应显式站点。',
                '基础控制器0x2f4f560不是本次进入别业后的实际同步目标。',
                '本次运行对0xF候选的结果不证明先前未落地会话的完整原因。'],
        overall_goal_complete=False)
    output = Path(__file__).with_name('villa_ground_controller_contract_20261203.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    saved = json.loads(output.read_bytes())
    if len(saved['instruction_checks']) != 10:
        raise ValueError('控制器报告读回缺失')
    print(json.dumps(dict(report=str(output), checks=10, gates=kind_gates, reason13=reason13), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True)
    main(parser.parse_args().session)
