"""仅分析已存在的历史字节；不读取进程、不运行游戏、不写输入。"""
from pathlib import Path
import bisect
import hashlib
import json
import re
import struct
import sys
from datetime import datetime, timezone

import capstone
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_MEM, X86_REG_RIP

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
EXE = ROOT.parents[1] / 'XVersion/WuXia_Client_dx12.exe'
DUMP = ROOT.parents[1] / 'analysis/protect/out/client_text_nr2.bin'
BASE = 0x400000
TEXT = 0x401000
TEXT_SIZE = 78311424
REPORT = OUT / 'special_offer_native_consumers_20261126.json'
LOG = OUT / 'special_offer_native_consumers_20261126.log'


def digest(b):
    return hashlib.sha256(b).hexdigest()


def run():
    if REPORT.exists() or LOG.exists():
        raise FileExistsError('独占产物已存在，不覆盖：' + str(REPORT))
    exe = EXE.read_bytes()
    dump = DUMP.read_bytes()
    print('STAGE input_bytes_loaded', flush=True)
    if digest(exe) != 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063':
        raise ValueError('客户端身份已变化')
    if digest(dump) != 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061':
        raise ValueError('历史转储身份已变化')
    nt = struct.unpack_from('<I', exe, 0x3c)[0]
    optional = nt + 24
    count = struct.unpack_from('<H', exe, nt + 6)[0]
    table = optional + struct.unpack_from('<H', exe, nt + 20)[0]
    sections = [struct.unpack_from('<IIII', exe, table + 40 * i + 8) for i in range(count)]

    def file_offset(va):
        for vs, rva, rs, off in sections:
            if rva <= va - BASE < rva + rs:
                return off + va - BASE - rva
        raise ValueError(hex(va))

    def virtual_address(off):
        for vs, rva, rs, start in sections:
            if start <= off < start + rs:
                return BASE + rva + off - start
        return None

    pdata_rva, pdata_size = struct.unpack_from('<II', exe, optional + 112 + 3 * 8)
    pdata_offset = file_offset(BASE + pdata_rva)
    pdata = exe[pdata_offset:pdata_offset + pdata_size]
    functions = sorted((BASE + a, BASE + b, BASE + c) for a, b, c in struct.iter_unpack('<III', pdata) if a < b)
    starts = [r[0] for r in functions]
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    md.detail = True
    decoded = {}

    def containing(address):
        i = bisect.bisect_right(starts, address) - 1
        if i >= 0 and address < functions[i][1]:
            return functions[i]
        return None

    def instructions(row):
        if row[0] not in decoded:
            if not TEXT <= row[0] < row[1] <= TEXT + TEXT_SIZE:
                return []
            decoded[row[0]] = list(md.disasm(dump[row[0] - TEXT:row[1] - TEXT], row[0]))
        return decoded[row[0]]

    names = ['m_nIndepDropCtrlId', 'is_limitplay', 'GiftDropControlCfgTable',
             'GiftDropControlCfg', 'm_pGiftDropControlCfgTable', 'NpcDropTableClient',
             'NpcDropTableClient_Retail', 'NpcDropTable', 'LuaActorUseRandomBox',
             'LuaActorUseSpecRandomBox', 'LuaRandomInt', 'GetItemBatchUseCount']
    literals = {}
    targets = {}
    for name in names:
        needle = name.encode('ascii') + b'\0'
        hits = []
        off = exe.find(needle)
        while off >= 0:
            va = virtual_address(off)
            hits.append({'file_offset': off, 'address': hex(va) if va is not None else None})
            if va is not None:
                targets[va] = name
            off = exe.find(needle, off + 1)
        literals[name] = hits
    print('STAGE literal_scan_complete', flush=True)

    pattern = re.compile(rb'(?:[\x40-\x4f])?[\x8b\x8d\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d].{4}', re.S)
    refs = []
    candidate_count = 0
    for match in pattern.finditer(dump, 0, TEXT_SIZE):
        start = match.start()
        address = TEXT + start
        target = address + len(match[0]) + struct.unpack_from('<i', match[0], len(match[0]) - 4)[0]
        if target not in targets:
            continue
        candidate_count += 1
        row = containing(address)
        ins = next((i for i in instructions(row) if i.address == address), None) if row else None
        if ins is None:
            refs.append({'address': hex(address), 'target': hex(target), 'name': targets[target],
                         'verified_instruction_boundary': False})
            continue
        resolved = [ins.address + ins.size + op.mem.disp for op in ins.operands if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP]
        if target not in resolved:
            continue
        refs.append({'address': hex(address), 'target': hex(target), 'name': targets[target],
                     'function': hex(row[0]), 'function_end': hex(row[1]),
                     'verified_instruction_boundary': True, 'bytes': bytes(ins.bytes).hex(),
                     'instruction': ins.mnemonic + ' ' + ins.op_str})
    print('STAGE references_complete count=' + str(len(refs)), flush=True)

    schema_lines = (ROOT / 'static/gifts/npc401_resources_20261112/schema_native.txt').read_text(encoding='utf-8').splitlines()
    checked = []
    for line in schema_lines:
        m = re.match(r'^([0-9a-fA-F]{8})\s+([0-9a-fA-F]+)\s', line)
        if m:
            va = int(m[1], 16)
            expected = bytes.fromhex(m[2])
            checked.append((va, dump[va - TEXT:va - TEXT + len(expected)] == expected))
    comparisons = []
    for address in [0x4b0bebe, 0x4b0c5f2, 0x4ffbbe, 0x4bfdc4e]:
        doff = address - TEXT
        eoff = file_offset(address)
        comparisons.append({'address': hex(address), 'disk_file_offset': eoff,
                            'historical_snapshot_offset': doff,
                            'disk_bytes': exe[eoff:eoff + 32].hex(),
                            'historical_bytes': dump[doff:doff + 32].hex(),
                            'same_32_bytes': exe[eoff:eoff + 32] == dump[doff:doff + 32]})
    func_rows = sorted({containing(int(r['address'], 16)) for r in refs if r['verified_instruction_boundary']})
    lines = ['只读历史字节分析；不代表本轮观察到运行。',
             'snapshot SHA256=' + digest(dump), 'disk SHA256=' + digest(exe),
             'Capstone=' + capstone.__version__,
             '函数范围来源：当前磁盘PE exception directory；指令边界另从每个范围起点顺序解码确认。', '']
    summaries = []
    for row in func_rows:
        insns = instructions(row)
        sites = {int(r['address'], 16) for r in refs if r.get('function') == hex(row[0])}
        windows = {j for i, ins in enumerate(insns) if ins.address in sites
                   for j in range(max(0, i - 16), min(len(insns), i + 17))}
        rip = []
        for ins in insns:
            for op in ins.operands:
                if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                    rip.append({'address': hex(ins.address), 'target': hex(ins.address + ins.size + op.mem.disp),
                                'instruction': ins.mnemonic + ' ' + ins.op_str})
        summaries.append({'entry': hex(row[0]), 'end': hex(row[1]),
                          'bytes': row[1] - row[0], 'instructions': len(insns),
                          'full_range_decoded': bool(insns) and insns[-1].address + insns[-1].size == row[1],
                          'rip_references': rip if row[1] - row[0] < 0x800 else [],
                          'matched_literals': [r['name'] for r in refs if r.get('function') == hex(row[0])]})
        lines.append('FUNCTION %s .. %s' % (hex(row[0]), hex(row[1])))
        for i, ins in enumerate(insns):
            if row[1] - row[0] < 0x800 or i in windows:
                lines.append('%08x %-30s %-8s %s' % (ins.address, bytes(ins.bytes).hex(), ins.mnemonic, ins.op_str))
        lines.append('')
    inputs = [EXE, DUMP, Path(__file__), ROOT / 'tmp/ylg_runtime_image.json',
              ROOT / 'static/gifts/npc401_resources_20261112/schema_native.txt',
              ROOT / 'static/gifts/npc401_resources_20261112/gift_control_enum_native.txt',
              ROOT / 'static/mall/special_offer_original_rule_evidence_20261126.json']
    report = {'schema': 'special-offer-native-consumer-trace-v1',
              'checked_at_utc': datetime.now(timezone.utc).isoformat(),
              'status': 'static_trace_in_progress',
              'read_only': True, 'game_executed': False, 'production_changed': False,
              'input_manifest': [{'path': str(p), 'sha256': digest(p.read_bytes()), 'bytes': p.stat().st_size} for p in inputs],
              'tool': {'name': 'Capstone', 'version': capstone.__version__, 'python': sys.version},
              'mapping': {'snapshot_first_region_va': hex(TEXT), 'snapshot_first_region_size': TEXT_SIZE,
                          'snapshot_later_regions_searched': False, 'disk_image_base': hex(BASE),
                          'pdata_rva': hex(pdata_rva), 'pdata_sha256': digest(pdata),
                          'qualification': '历史代码转储与当前磁盘PE分别保存身份；不推定二者整体字节等价。'},
              'historical_schema_byte_checks': {'instructions': len(checked),
                                                'matched': sum(ok for _, ok in checked),
                                                'mismatched_addresses': [hex(a) for a, ok in checked if not ok]},
              'disk_vs_historical_code': comparisons, 'literal_occurrences_in_disk_pe': literals,
              'rip_mov_lea_refs': refs, 'functions': summaries,
              'coverage': '仅MOV/LEA RIP-relative字节候选，经PE函数范围起点顺序解码核对。非穷尽值流，未覆盖间接调用或纯偏移成员访问。',
              'findings': [], 'unresolved': [],
              'actual_modified_paths': [str(Path(__file__)), str(REPORT), str(LOG)]}
    with LOG.open('x', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    report['log_sha256'] = digest(LOG.read_bytes())
    with REPORT.open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps({'report': str(REPORT), 'log': str(LOG),
                      'literal_counts': {k: len(v) for k, v in literals.items()},
                      'verified_refs': sum(r['verified_instruction_boundary'] for r in refs),
                      'functions': len(summaries), 'schema_byte_checks': report['historical_schema_byte_checks']}, ensure_ascii=False))


if __name__ == '__main__':
    run()
