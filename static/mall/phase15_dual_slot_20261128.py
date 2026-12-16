"""仅原PE的B三槽；历史单窗须独立满足身份核对条件。"""
from pathlib import Path
from datetime import datetime
import hashlib
import json
import struct
import pefile

ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).resolve().with_suffix('')
PE = ROOT.parents[1] / 'XVersion/WuXia_Client_dx12.exe'
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
PRIOR_PE = ROOT / 'static/mall/phase13_dual_dispatch_20261128.json'
PRIOR_COPY = ROOT / 'static/mall/phase14_dual_w_copy_20261128.json'
EXPECTED = {
    PE: 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063',
    DUMP: 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061',
    MAP: 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638',
}
BASE, SIZE = 0x535D058, 24


def main():
    hashes = {}
    for path, expected in EXPECTED.items():
        with path.open('rb') as stream:
            actual = hashlib.file_digest(stream, 'sha256').hexdigest()
        if actual != expected:
            raise ValueError(f'完整SHA身份不符：{path}')
        hashes[path] = actual
    pe_prior_raw, copy_prior_raw = PRIOR_PE.read_bytes(), PRIOR_COPY.read_bytes()
    pe_prior, copy_prior = json.loads(pe_prior_raw), json.loads(copy_prior_raw)
    if pe_prior['pe_identity']['sha256'] != hashes[PE]:
        raise ValueError('原PE与既有身份记录不符')
    if (copy_prior['identity']['dump_sha256'], copy_prior['identity']['map_sha256']) != (hashes[DUMP], hashes[MAP]):
        raise ValueError('历史dump/map与字段复制证据身份不符')
    pe = pefile.PE(str(PE), fast_load=True)
    image_base = pe.OPTIONAL_HEADER.ImageBase
    file_size = PE.stat().st_size

    def support(va, size):
        rva = va - image_base
        sections = [s for s in pe.sections if s.VirtualAddress <= rva
                    and rva + size <= s.VirtualAddress + s.SizeOfRawData]
        if len(sections) != 1:
            raise ValueError('选定VA未由唯一PE原始section完整支持')
        section = sections[0]
        offset = section.PointerToRawData + rva - section.VirtualAddress
        if offset + size > file_size or pe.get_offset_from_rva(rva) != offset:
            raise ValueError('PE文件映射不符')
        return {'va': hex(va), 'rva': hex(rva), 'size': size, 'file_offset': offset,
                'section': section.Name.rstrip(bytes([0])).decode('ascii'),
                'section_virtual_address': hex(section.VirtualAddress),
                'section_virtual_size': section.Misc_VirtualSize,
                'section_raw_offset': section.PointerToRawData,
                'section_raw_size': section.SizeOfRawData,
                'section_characteristics': hex(section.Characteristics), 'file_backed': True}

    table_map = support(BASE, SIZE)
    with PE.open('rb') as stream:
        stream.seek(table_map['file_offset'])
        raw = stream.read(SIZE)
    if len(raw) != SIZE:
        raise ValueError('原PE三槽短读')
    mapping = json.loads(MAP.read_bytes())
    entries = []
    for index, value in enumerate(struct.unpack('<3Q', raw)):
        regions = [r for r in mapping['regions'] if r['va'] <= value < r['va'] + r['size']]
        entries.append({'index': index, 'slot': hex(8 * index), 'value': hex(value),
                        'raw_hex': raw[index * 8:index * 8 + 8].hex(),
                        'slot_pe_mapping': support(BASE + 8 * index, 8),
                        'target_pe_mapping': support(value, 1),
                        'historical_regions_covering_target': regions})
    pe.close()
    data = {
        'schema': 'phase15-dual-slot-20261128-v1',
        'recorded_at': datetime.now().astimezone().isoformat(),
        'status': 'THREE_PE_SLOTS_CAPTURED_HISTORICAL_WINDOW_WITHHELD_LINEAGE_UNVERIFIED',
        'identity': {'pe': str(PE), 'pe_sha256': hashes[PE], 'pe_size': file_size,
                     'pe_image_base': hex(image_base), 'dump': str(DUMP),
                     'dump_sha256': hashes[DUMP], 'dump_size': DUMP.stat().st_size,
                     'map': str(MAP), 'map_sha256': hashes[MAP],
                     'full_sha_checks_passed': True,
                     'separate_pe_and_dump_artifacts': True,
                     'same_program_version_or_capture_lineage_proven': False},
        'prior': [
            {'path': str(PRIOR_PE), 'sha256': hashlib.sha256(pe_prior_raw).hexdigest(),
             'used': '原PE既有完整SHA；跨源lineage此前未证明'},
            {'path': str(PRIOR_COPY), 'sha256': hashlib.sha256(copy_prior_raw).hexdigest(),
             'used': 'B=0x535D058及L槽+0x10的this和参数；不重解码'}],
        'table': {'va': hex(BASE), 'size': SIZE, 'mapping': table_map,
                  'raw_hex': raw.hex(), 'raw_sha256': hashlib.sha256(raw).hexdigest(),
                  'entries': entries, 'runtime_vtable_sample': False},
        'cross_artifact_gate': {
            'slot_plus_10_target_va': entries[2]['value'],
            'historical_map_contains_target_address': bool(entries[2]['historical_regions_covering_target']),
            'pe_sha_and_dump_sha_both_verified': True,
            'sha_pair_proves_same_program_version_or_capture_lineage': False,
            'existing_pe_dump_evidence_explicitly_marks_lineage_unproven': True,
            'historical_target_bytes_read': 0,
            'historical_windows_taken': 0,
            'reason': '地址落入map region只证明该历史映射覆盖VA；既有记录未建立PE与dump的版本/来源对应，故不读取该VA的dump代码。',
            'this_is_not_evidence_that_target_is_absent_from_dump': True
        },
        'window': None,
        'findings': [
            {'source': '原PE文件', 'fact': '0x535D058+0x10槽的原PE值为0x71D9C0，24字节三槽均有原文件支持映射。'},
            {'source': '历史map元数据', 'fact': '0x71D9C0地址落在记录的固定region覆盖范围；本轮未读取dump此处任何代码字节。'},
            {'source': '既有跨源记录', 'fact': 'phase13_dual_dispatch记录runtime_or_source_lineage_equivalence_proven=false；phase14_dual_w_copy记录same_program_version_or_capture_lineage_proven=false。完整文件SHA分别识别两个载体，但并不证明彼此同版本或来源对应。'}
        ],
        'conclusion': '停止于交叉身份门槛：不取历史窗口；+0x10目标在dump中的代码内容与是否匹配当前/原PE版本均保持未知。',
        'verification': {'pe_full_sha_verified': True, 'dump_and_map_full_sha_verified': True,
                         'three_pe_slots_and_file_offsets_verified': True,
                         'historical_target_code_bytes_read': 0, 'historical_windows': 0},
        'scope': {'max_history_windows': 1, 'max_history_window_bytes': 512,
                  'production_writes': [], 'old_test_writes': [], 'business_tests': 0,
                  'old_729de0_redecoded': False, 'callee_followed': False,
                  'mcp_calls': 0, 'target_execution_or_attach': False,
                  'service_or_process_control': False, 'formal_save_access': False,
                  'agents_created_or_closed': 0},
        'commands': [{'command': "& 'E:/Python315/python.exe' -B 'static/mall/phase15_dual_slot_20261128.py'"}]
    }
    PREFIX.with_suffix('.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + chr(10), encoding='utf-8')
    print(json.dumps({'identity': data['identity'], 'table': data['table']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
