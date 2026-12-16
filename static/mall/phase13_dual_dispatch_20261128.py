"""原PE六个QWORD及最多两个历史dump单窗；不执行目标。"""
from pathlib import Path
from datetime import datetime
import hashlib
import json
import struct
import sys
import pefile
import capstone
from capstone.x86 import X86_OP_IMM

ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).resolve().with_suffix('')
PE = ROOT.parents[1] / 'XVersion/WuXia_Client_dx12.exe'
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
IDENTITY_RECORD = ROOT / 'static/mall/phase13_qizhen_manager_type_bridge_20261128.json'
HASHES = {
    PE: 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063',
    DUMP: 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061',
    MAP: 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638',
}
TABLE, TABLE_SIZE = 0x5625FC0, 48
FIXED_REGION = {'va': 4198400, 'size': 78311424, 'prot': 32, 'off': 0}


def sha_file(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(data):
    PREFIX.with_suffix('.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def table():
    prior_raw = IDENTITY_RECORD.read_bytes()
    prior = json.loads(prior_raw)
    actual = sha_file(PE)
    if actual != HASHES[PE] or prior['source_hashes'][str(PE)] != actual:
        raise ValueError('原PE完整SHA或既有身份记录不符；未读表项')
    pe = pefile.PE(str(PE), fast_load=True)
    image_base = pe.OPTIONAL_HEADER.ImageBase
    file_size = PE.stat().st_size

    def support(va, size):
        rva = va - image_base
        if rva < 0:
            return {'va': hex(va), 'file_backed': False, 'reason': 'VA低于ImageBase'}
        sections = [s for s in pe.sections
                    if s.VirtualAddress <= rva and rva + size <= s.VirtualAddress + s.SizeOfRawData]
        if len(sections) != 1:
            return {'va': hex(va), 'rva': hex(rva), 'file_backed': False,
                    'reason': '未由唯一section的原始文件字节完整支持'}
        section = sections[0]
        offset = section.PointerToRawData + rva - section.VirtualAddress
        if offset + size > file_size or pe.get_offset_from_rva(rva) != offset:
            raise ValueError('PE文件映射与实际文件边界不符')
        return {'va': hex(va), 'rva': hex(rva), 'size': size, 'file_backed': True,
                'file_offset': offset, 'section': section.Name.rstrip(bytes([0])).decode('ascii'),
                'section_virtual_address': hex(section.VirtualAddress),
                'section_virtual_size': section.Misc_VirtualSize,
                'section_raw_offset': section.PointerToRawData,
                'section_raw_size': section.SizeOfRawData,
                'section_characteristics': hex(section.Characteristics)}

    table_map = support(TABLE, TABLE_SIZE)
    if not table_map['file_backed']:
        raise ValueError('授权48字节表不受原PE文件完整支持')
    with PE.open('rb') as stream:
        stream.seek(table_map['file_offset'])
        raw = stream.read(TABLE_SIZE)
    if len(raw) != TABLE_SIZE:
        raise ValueError('原PE表短读')
    entries = []
    for index, value in enumerate(struct.unpack('<6Q', raw)):
        entries.append({'index': index, 'table_offset': hex(index * 8),
                        'raw_hex': raw[index * 8:index * 8 + 8].hex(), 'value': hex(value),
                        'slot_pe_mapping': support(TABLE + index * 8, 8),
                        'target_pe_mapping': support(value, 1),
                        'target_within_fixed_historical_region':
                            FIXED_REGION['va'] <= value < FIXED_REGION['va'] + FIXED_REGION['size']})
    pe.close()
    data = {
        'schema': 'phase13-dual-dispatch-20261128-v1',
        'recorded_at': datetime.now().astimezone().isoformat(),
        'status': 'ORIGINAL_PE_TABLE_CAPTURED_CANDIDATE_SELECTION_PENDING',
        'identity_source': {'path': str(IDENTITY_RECORD),
                            'sha256': hashlib.sha256(prior_raw).hexdigest()},
        'pe_identity': {'path': str(PE), 'sha256': actual, 'expected_sha256': HASHES[PE],
                        'full_sha_matches': True, 'size': file_size, 'image_base': hex(image_base)},
        'table': {'mapping': table_map, 'qword_count': 6, 'raw_hex': raw.hex(),
                  'sha256': hashlib.sha256(raw).hexdigest(), 'entries': entries,
                  'source': '原PE文件48字节，不是历史dump或当前运行虚表'},
        'historical_identity': None, 'windows': [], 'findings': [], 'unknowns': [],
        'scope': {'production_writes': [], 'old_test_writes': [], 'business_tests': 0,
                  'mcp_calls': 0, 'target_execution_or_attach': False, 'service_actions': False,
                  'callee_followed': False, 'max_windows': 2, 'max_bytes_per_window': 128,
                  'max_total_window_bytes': 256, 'agents_created_or_closed': 0},
        'commands': [{'command': "& 'E:/Python315/python.exe' -B 'static/mall/phase13_dual_dispatch_20261128.py' table"}],
    }
    save(data)
    print(json.dumps({'pe_identity': data['pe_identity'], 'table': data['table']}, ensure_ascii=False, indent=2))


def windows(indices):
    if not 1 <= len(indices) <= 2 or len(set(indices)) != len(indices):
        raise ValueError('候选索引须为一到两个不同表项')
    data = json.loads(PREFIX.with_suffix('.json').read_bytes())
    if data['windows']:
        raise ValueError('已有窗口产物，不重复读取或扩大')
    actual = {path: sha_file(path) for path in (DUMP, MAP)}
    if any(actual[path] != HASHES[path] for path in actual):
        raise ValueError('历史dump/map完整SHA不符')
    mapping = json.loads(MAP.read_bytes())
    if FIXED_REGION not in mapping['regions']:
        raise ValueError('固定历史region不符')
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    decoder.detail = True
    for index in indices:
        entry = data['table']['entries'][index]
        start, size = int(entry['value'], 16), 128
        stop = start + size
        if not FIXED_REGION['va'] <= start < stop <= FIXED_REGION['va'] + FIXED_REGION['size']:
            raise ValueError('候选完整0x80窗口不落固定region')
        offset = FIXED_REGION['off'] + start - FIXED_REGION['va']
        with DUMP.open('rb') as stream:
            stream.seek(offset)
            raw = stream.read(size)
        if len(raw) != size:
            raise ValueError('历史窗口短读')
        todo, decoded, exits, calls = [start], {}, [], []
        while todo:
            address = todo.pop(0)
            while address not in decoded:
                if not start <= address < stop:
                    exits.append({'site': hex(address), 'reason': '窗外，不跟随'})
                    break
                ins = next(decoder.disasm(raw[address-start:], address, count=1), None)
                if ins is None:
                    exits.append({'site': hex(address), 'reason': '窗尾无法解码完整指令'})
                    break
                decoded[address] = {'va': hex(address), 'bytes': ins.bytes.hex(),
                                    'mnemonic': ins.mnemonic, 'operands': ins.op_str}
                if ins.group(capstone.CS_GRP_RET) or ins.mnemonic in ('int3', 'ud2', 'hlt'):
                    exits.append({'site': hex(address), 'reason': ins.mnemonic})
                    break
                if ins.group(capstone.CS_GRP_CALL):
                    calls.append({'site': hex(address), 'target': ins.op_str, 'followed': False})
                if ins.group(capstone.CS_GRP_JUMP):
                    if ins.operands[0].type == X86_OP_IMM:
                        target = ins.operands[0].imm
                        if start <= target < stop:
                            todo.append(target)
                        else:
                            exits.append({'site': hex(address), 'target': hex(target), 'reason': '直接跳转窗外，不跟随'})
                    else:
                        exits.append({'site': hex(address), 'target': ins.op_str, 'reason': '间接跳转，不跟随'})
                    if ins.mnemonic == 'jmp':
                        break
                address += ins.size
        row = {'entry_index': index, 'va': hex(start), 'end_exclusive': hex(stop),
               'dump_file_offset': offset, 'region': FIXED_REGION, 'bytes': size,
               'raw_hex': raw.hex(), 'raw_sha256': hashlib.sha256(raw).hexdigest(),
               'instructions': [decoded[a] for a in sorted(decoded)], 'exits': exits,
               'calls': calls, 'provider_function_boundary_proven': False}
        data['windows'].append(row)
    data['historical_identity'] = {
        'dump': str(DUMP), 'dump_sha256': actual[DUMP], 'map': str(MAP),
        'map_sha256': actual[MAP], 'full_sha_matches': True, 'decoder': 'Capstone ' + capstone.__version__,
        'different_artifact_from_original_pe': True, 'runtime_or_source_lineage_equivalence_proven': False}
    data['commands'].append({'command': "& 'E:/Python315/python.exe' -B 'static/mall/phase13_dual_dispatch_20261128.py' windows " + ' '.join(map(str, indices))})
    data['status'] = 'BOUNDED_CANDIDATE_WINDOWS_CAPTURED_PENDING_INTERPRETATION'
    save(data)
    for window in data['windows']:
        print(json.dumps({k:v for k,v in window.items() if k not in ('raw_hex', 'instructions')}, ensure_ascii=False))
        for ins in window['instructions']:
            print(f"{ins['va']} {ins['bytes']:24} {ins['mnemonic']:8} {ins['operands']}")


if __name__ == '__main__':
    if sys.argv[1] == 'table':
        table()
    elif sys.argv[1] == 'windows':
        windows([int(value) for value in sys.argv[2:]])
    else:
        raise ValueError('仅支持table或windows两个有界阶段')
