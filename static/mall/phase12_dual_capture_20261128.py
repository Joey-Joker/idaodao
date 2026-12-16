"""仅追踪0x286612B到0x2898050：历史快照一个有界窗口。"""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib
import json
import capstone

ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).with_suffix('')
DUMP_PATH = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP_PATH = DUMP_PATH.with_suffix('.map.json')
PRIOR_PATH = ROOT / 'static/mall/phase11_dual_owner_edge_20261128.json'
EXPECTED_DUMP = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
EXPECTED_MAP = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'
TARGET = 0x2898050
WINDOW_SIZE = 0x100


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    dump = DUMP_PATH.read_bytes()
    map_raw = MAP_PATH.read_bytes()
    dump_sha, map_sha = digest(dump), digest(map_raw)
    if dump_sha != EXPECTED_DUMP or map_sha != EXPECTED_MAP:
        raise ValueError('历史dump/map身份不符，停止取证')
    mapping = json.loads(map_raw.decode('utf-8'))
    prior_raw = PRIOR_PATH.read_bytes()
    prior = json.loads(prior_raw.decode('utf-8'))

    def read_window(va, size):
        regions = [r for r in mapping['regions']
                   if r['va'] <= va and va + size <= r['va'] + r['size']]
        if len(regions) != 1:
            raise ValueError('窗口必须完整位于单个历史region')
        region = regions[0]
        offset = region['off'] + va - region['va']
        raw = dump[offset:offset + size]
        if len(raw) != size:
            raise ValueError('历史快照窗口短读')
        return raw, offset, region

    prior_window = next(w for w in prior['windows'] if w['va'] == '0x2865f30')
    saved = bytes.fromhex(prior_window['raw_hex'])
    anchor_va, anchor_size = 0x2866124, 12
    anchor, anchor_offset, _ = read_window(anchor_va, anchor_size)
    start = anchor_va - int(prior_window['va'], 16)
    if anchor != saved[start:start + anchor_size]:
        raise ValueError('phase11原调用点字节不一致')
    raw, offset, region = read_window(TARGET, WINDOW_SIZE)
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    decoder.detail = True
    instructions = []
    first_ret = None
    for ins in decoder.disasm(raw, TARGET):
        instructions.append({'va': hex(ins.address), 'bytes': ins.bytes.hex(),
                             'mnemonic': ins.mnemonic, 'operands': ins.op_str})
        if ins.mnemonic in ('ret', 'retf'):
            first_ret = hex(ins.address)
            break
    decoded = sum(len(bytes.fromhex(ins['bytes'])) for ins in instructions)
    result = {
        'schema': 'phase12-dual-capture-20261128-v1',
        'recorded_at': datetime.now(timezone(timedelta(hours=8))).isoformat(),
        'status': 'ONE_WINDOW_CAPTURED_PENDING_STRUCTURAL_INTERPRETATION',
        'identity': {'dump': str(DUMP_PATH), 'size': len(dump), 'dump_sha256': dump_sha,
                     'map': str(MAP_PATH), 'map_sha256': map_sha, 'sha_checks_passed': True,
                     'current_pe_read': False, 'provider_function_range_claimed': False},
        'prior_evidence': {'path': str(PRIOR_PATH), 'sha256': digest(prior_raw),
                           'anchor_va': hex(anchor_va), 'anchor_size': anchor_size,
                           'anchor_dump_file_offset': anchor_offset,
                           'anchor_raw_hex': anchor.hex(), 'anchor_raw_sha256': digest(anchor),
                           'matches_phase11': True,
                           'parameter_source': 'phase11原调用点：mov rdx,rdi; lea rcx,[rbp-0x28]; call 0x2898050。'},
        'window': {'va': hex(TARGET), 'end_exclusive': hex(TARGET + WINDOW_SIZE),
                   'requested_bytes': WINDOW_SIZE, 'dump_file_offset': offset,
                   'region': region, 'raw_sha256': digest(raw), 'raw_hex': raw.hex(),
                   'instructions': instructions, 'decoded_bytes': decoded,
                   'first_observed_ret': first_ret,
                   'bytes_after_stopped_decode': len(raw) - decoded,
                   'stop_rule': '在首次ret停止解码；后方窗口原字节只留证，不分析相邻函数。',
                   'complete_function_proven': False},
        'method': {'decoder': 'Capstone ' + capstone.__version__ + ' x86_64',
                   'maximum_initial_window': '0x400', 'actual_initial_window': hex(WINDOW_SIZE),
                   'additional_tail_bytes': 0, 'historical_region_only': True,
                   'rea_calls': 0, 'native_execution': False},
        'observations': [], 'remaining_direct_edge': None,
        'scope': {'production_writes': [], 'existing_test_writes': [], 'test_runs': 0,
                  'broad_owner_search': False, 'game_launch_or_attach': False,
                  'formal_save_access': False, 'agents_created_or_closed': 0}
    }
    PREFIX.with_suffix('.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'identity_checks_passed': True, 'window_va': hex(TARGET),
                      'raw_bytes': len(raw), 'raw_sha256': digest(raw),
                      'first_observed_ret': first_ret, 'decoded_bytes': decoded}, ensure_ascii=False))
    for ins in instructions:
        print(f"{ins['va']} {ins['bytes']:24s} {ins['mnemonic']:8s} {ins['operands']}")


if __name__ == '__main__':
    main()

