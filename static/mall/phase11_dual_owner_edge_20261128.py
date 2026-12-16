"""衍武UI owner邻接窗口；只读显式历史快照，不导入当前PE读取器。"""
import hashlib
import json
import sys
from pathlib import Path
from datetime import datetime, timezone, timedelta
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).with_suffix('')
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
PHASE6 = ROOT / 'static/mall/career_dual_idle_feasibility_phase6_20261127.json'
EXPECTED_DUMP = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
EXPECTED_MAP = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    dump = DUMP.read_bytes()
    map_raw = MAP.read_bytes()
    if sha256(dump) != EXPECTED_DUMP or sha256(map_raw) != EXPECTED_MAP:
        raise ValueError('历史dump/map SHA256与原phase6身份不符，停止解码')
    mapping = json.loads(map_raw.decode('utf-8'))
    phase6_raw = PHASE6.read_bytes()
    phase6 = json.loads(phase6_raw.decode('utf-8'))

    def read(va, size):
        matches = [region for region in mapping['regions']
                   if region['va'] <= va and va + size <= region['va'] + region['size']]
        if len(matches) != 1:
            raise ValueError(f'窗口必须完整位于一个历史region: {va:#x}+{size:#x}')
        region = matches[0]
        offset = region['off'] + va - region['va']
        raw = dump[offset:offset + size]
        if len(raw) != size:
            raise ValueError('历史dump窗口短读')
        return raw, offset, region

    anchors = []
    for name in ('dual_selection_and_unlock_senders', 'dual_switch_sender'):
        old = phase6['native_windows'][name]
        raw, offset, region = read(int(old['va'], 16), old['requested_bytes'])
        if raw.hex() != old['raw_hex'] or sha256(raw) != old['raw_sha256']:
            raise ValueError(f'原摘录锚点字节不一致: {name}')
        anchors.append({'name': name, 'va': old['va'], 'size': len(raw),
                        'dump_file_offset': offset, 'raw_sha256': sha256(raw),
                        'matches_saved_phase6': True})

    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    if sys.argv[1:] not in ([], ['--third-only']):
        raise ValueError('仅允许初次两窗口或--third-only追加第三窗口')
    third_only = sys.argv[1:] == ['--third-only']
    output = PREFIX.with_suffix('.json')
    prior = json.loads(output.read_text(encoding='utf-8')) if third_only else None
    windows = prior['windows'] if third_only else []
    if third_only and len(windows) != 2:
        raise ValueError('第三窗口只能追加于已有两窗口记录')
    requests = [
        ('selection_sender_preceding_adjacent_window', 0x28A2EF0, 0x200,
         '紧邻原选择sender 0x28A30F0之前；仅搜索已选邻接窗口中的callback捕获/owner构造指令，不宣称入口或函数范围。'),
        ('adjusted_callback_direct_jump_target_window', 0x286ABD0, 0x180,
         'phase6原指令0x28A3190 add rcx,8；0x28A3194 jmp 0x286ABD0的直接目标。'),
    ]
    if third_only:
        requests = [('adjacent_allocator_direct_constructor_candidate_window', 0x2865F30, 0x240,
                     '新窗口0x28A2FE3/0x28A3044/0x28A30AC直接call的目标；邻接代码先申请0x760字节再以rax作rcx传入，属于构造候选，未证明与sender owner相同。')]
    new_windows = []
    for name, va, size, reason in requests:
        raw, offset, region = read(va, size)
        instructions = [{'va': hex(ins.address), 'bytes': ins.bytes.hex(),
                         'mnemonic': ins.mnemonic, 'operands': ins.op_str}
                        for ins in decoder.disasm(raw, va)]
        decoded_bytes = sum(len(bytes.fromhex(ins['bytes'])) for ins in instructions)
        window = {'name': name, 'va': hex(va), 'end_exclusive': hex(va + size),
                        'requested_bytes': size, 'dump_file_offset': offset,
                        'region': region, 'raw_sha256': sha256(raw), 'raw_hex': raw.hex(),
                        'decoded_bytes': decoded_bytes,
                        'complete_linear_decode': decoded_bytes == size,
                        'function_boundary_proven': False, 'selection_reason': reason,
                        'instructions': instructions}
        windows.append(window)
        new_windows.append(window)

    result = {
        'schema': 'phase11-dual-owner-edge-20261128-v1',
        'recorded_at': datetime.now(timezone(timedelta(hours=8))).isoformat(),
        'status': 'CAPTURED_BOUNDED_WINDOWS_PENDING_INTERPRETATION',
        'first_capture_at': prior['recorded_at'] if third_only else None,
        'task': '衍武UI owner+0x20直接写入边；不推断Q身份、费用/CD或槽位初始化。',
        'identity': {'dump': str(DUMP), 'dump_size': len(dump),
                     'dump_sha256': sha256(dump), 'map': str(MAP),
                     'map_sha256': sha256(map_raw), 'verified_against_phase6': True,
                     'current_pe_read': False, 'provider_identity_or_function_range_claimed': False},
        'prior_evidence': {'path': str(PHASE6), 'sha256': sha256(phase6_raw),
                           'anchors_verified_without_redecoding': anchors},
        'method': {'decoder': 'Capstone x86_64, detail=True, skipdata default False',
                   'raw_file_windows_only': True, 'snapshot_region_complete_coverage_required': True,
                   'pe_fallback': False, 'binary_session_called': False, 'rea_provider_called': False,
                   'window_budget': 3, 'new_windows_captured': len(windows)},
        'windows': windows,
        'scope': {'production_writes': [], 'existing_test_writes': [], 'test_runs': 0,
                  'game_launch_or_attach': False, 'service_actions': False,
                  'formal_save_access': False, 'broad_scan': False,
                  'agents_created_or_closed': 0},
        'observations': [], 'unresolved': ['owner构造/捕获及owner+0x20直接写入源待分析。']
    }
    output = PREFIX.with_suffix('.json')
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'output': str(output), 'identity_verified': True,
                      'windows': [{k: window[k] for k in ('name', 'va', 'requested_bytes',
                                  'decoded_bytes', 'raw_sha256')} for window in new_windows]},
                     ensure_ascii=False))
    for window in new_windows:
        print('WINDOW', window['name'], window['va'], window['end_exclusive'])
        for ins in window['instructions']:
            print(f"{ins['va']} {ins['bytes']:24s} {ins['mnemonic']:8s} {ins['operands']}")


if __name__ == '__main__':
    main()

