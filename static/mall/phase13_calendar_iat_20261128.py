from datetime import datetime
import hashlib
import json
from pathlib import Path
import struct

import pefile

ROOT = Path(__file__).resolve().parents[2]
PE_PATH = ROOT.parents[1] / 'XVersion/WuXia_Client_dx12.exe'
EXPECTED = 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'
SLOT, SIZE = 0x4EB2550, 8
PREFIX = Path(__file__).with_suffix('')
META = ROOT / 'static/mall/phase11_lottery_callees_20261128.meta.json'
CLOCK = ROOT / 'static/fitting_lottery/clock_resolution.json'

initial_stat = PE_PATH.stat()
with PE_PATH.open('rb') as stream:
    actual = hashlib.file_digest(stream, 'sha256').hexdigest()
if actual != EXPECTED:
    raise ValueError('Original PE full SHA-256 does not match the authorized target')
saved_meta = json.loads(META.read_bytes())
saved_clock = json.loads(CLOCK.read_bytes())
if saved_meta['sha256'] != actual:
    raise ValueError('Saved selected-import result has a different PE identity')

# Parse only PE headers/sections; never enumerate import directories.
pe = pefile.PE(str(PE_PATH), fast_load=True)
base = pe.OPTIONAL_HEADER.ImageBase
if base != 0x400000:
    raise ValueError('Unexpected image base for the selected VA')
rva = SLOT - base
section = pe.get_section_by_rva(rva)
if section is None:
    raise ValueError('Selected VA has no section mapping')
section_rva = section.VirtualAddress
raw_size = section.SizeOfRawData
raw_start = section.PointerToRawData
delta = rva - section_rva
if delta < 0 or delta + SIZE > raw_size:
    raise ValueError('The complete selected range is not backed by section raw bytes')
offset = raw_start + delta
if offset < 0 or offset + SIZE > initial_stat.st_size:
    raise ValueError('Selected range exceeds the original PE file')
mapping_rows = []
for i in range(SIZE):
    selected_rva = rva + i
    selected_offset = pe.get_offset_from_rva(selected_rva)
    selected_section = pe.get_section_by_rva(selected_rva)
    if selected_section is None or selected_section.VirtualAddress != section_rva:
        raise ValueError('Selected range crosses an unexpected section boundary')
    if selected_offset != offset + i or pe.get_rva_from_offset(selected_offset) != selected_rva:
        raise ValueError('Non-reversible or non-contiguous VA/disk mapping')
    mapping_rows.append(dict(va=hex(SLOT + i), rva=hex(selected_rva), file_offset=hex(selected_offset)))
with PE_PATH.open('rb') as stream:
    stream.seek(offset)
    raw = stream.read(SIZE)
if len(raw) != SIZE or pe.get_data(rva, SIZE) != raw:
    raise ValueError('Selected eight disk bytes could not be verified')
value = struct.unpack('<Q', raw)[0]
section_record = dict(name=section.Name.rstrip(b'\0').decode('ascii'),
                      virtual_address_rva=hex(section_rva),
                      virtual_size=section.Misc_VirtualSize,
                      raw_start=hex(raw_start), raw_size=raw_size,
                      selected_section_relative_offset=hex(delta))
pe.close()
final_stat = PE_PATH.stat()
if (initial_stat.st_size, initial_stat.st_mtime_ns) != (final_stat.st_size, final_stat.st_mtime_ns):
    raise ValueError('Original PE size or modification time changed during read')
selected_matches = [i for i in saved_meta['selected_imports'] if int(i['iat_va'], 16) == SLOT]
if selected_matches:
    raise ValueError('Existing selected-import evidence differs from the inspected empty result')

record = dict(recorded_at=datetime.now().astimezone().isoformat(),
              authority='Original PE disk slot; no runtime IAT resolution or target execution',
              target=dict(path=str(PE_PATH), size=initial_stat.st_size,
                          expected_full_sha256=EXPECTED, actual_full_sha256=actual,
                          full_sha256_matched=True, image_base=hex(base),
                          size_and_mtime_unchanged=True),
              method='pefile fast_load headers/sections; all eight VA bytes reverse-mapped; direct file read compared with pefile.get_data; no parse_data_directories or import enumeration',
              pefile_version=pefile.__version__,
              selected_range=dict(start_va=hex(SLOT), stop_va_exclusive=hex(SLOT + SIZE),
                                  start_rva=hex(rva), start_file_offset=hex(offset),
                                  stop_file_offset_exclusive=hex(offset + SIZE),
                                  unique_slot_bytes_read=SIZE, adjacent_bytes_read=0,
                                  raw_hex=raw.hex(), uint64_little_endian=hex(value),
                                  raw_sha256=hashlib.sha256(raw).hexdigest(),
                                  full_range_disk_mapping_confirmed=True,
                                  section=section_record, byte_mappings=mapping_rows),
              saved_naming_evidence=[
                  dict(path=str(META), sha256=hashlib.sha256(META.read_bytes()).hexdigest(),
                       source_pe_sha256=saved_meta['sha256'], selected_imports_for_this_slot=selected_matches),
                  dict(path=str(CLOCK), sha256=hashlib.sha256(CLOCK.read_bytes()).hexdigest(),
                       selected_slot=saved_clock['slot_va'], thunk_value=saved_clock['slot_value'],
                       exact_exports=saved_clock['exact_exports'], applies_to_requested_slot=False,
                       reason='The saved named thunk belongs to slot 0x4eb0650, not 0x4eb2550; not a naming bridge.')],
              binding=dict(status='unknown', exact_function_name=None,
                           reason='Existing same-PE selected import result has no named match; no saved explicitly bound direct thunk for this slot. Disk bytes alone are not resolved runtime function identity.',
                           direct_thunks_followed=0, thunk_bytes_read=0,
                           signature_based_name_inference=False, no_more_names_or_code_searched=True),
              historical_dump_iat_coverage='Unchanged, not revisited; disk evidence does not supply missing historical runtime IAT state.',
              boundaries=dict(import_directories_enumerated=False, whole_pe_scan=False,
                              whole_file_read_only_for_required_sha256=True,
                              native_code_or_thunk_execution=False, mcp_calls=False,
                              services_or_game_touched=False, install_or_configuration_changes=False,
                              production_or_existing_tests_modified=False, tests_run=0,
                              agents_created_or_closed=False))
target = PREFIX.with_suffix('.json')
report = PREFIX.with_suffix('.md')
if target.exists() or report.exists():
    raise FileExistsError('Do not overwrite a prior phase13 observation')
lines = [
    '# 日历转换IAT单槽：原PE磁盘证据', '',
    '2026-11-28。结论：已确认0x4eb2550完整8字节的磁盘映射并保存原始值；转换函数精确身份仍为未知。没有从调用签名推断localtime名称。', '',
    '## 目标和完整映射', '',
    '- 原PE：' + str(PE_PATH),
    '- 完整SHA-256：' + actual + '，与授权e551完整摘要匹配。',
    '- PE image base：' + hex(base),
    '- VA范围：[' + hex(SLOT) + ', ' + hex(SLOT + SIZE) + ')；RVA起点：' + hex(rva),
    '- 所在节：' + section_record['name'] + '；节内偏移：' + hex(delta),
    '- 文件范围：[' + hex(offset) + ', ' + hex(offset + SIZE) + ')；共8字节。',
    '- 原始字节：' + raw.hex(),
    '- 小端uint64数值：' + hex(value) + '。这是磁盘数值，不预设它是已解析函数VA或RVA。',
    '- 原始8字节SHA-256：' + hashlib.sha256(raw).hexdigest(),
    '- 对8个VA逐字节确认pefile偏移连续、RVA/offset双向一致，全部位于同一节raw范围和文件范围；直接文件读值与pefile.get_data相同。没有把虚拟零填充尾部当成磁盘字节。', '',
    '## 命名链边界', '',
    '- 只复用phase11_lottery_callees_20261128.meta.json内的同PE selected_imports结果，该目标slot没有对应命名项。没有重新枚举导入目录，也未对整个PE作代码/字符串扫描。',
    '- 既有clock_resolution.json已明示thunk链属于另一slot 0x4eb0650；它及其他slot的_time64证据不能绑定本槽。',
    '- 磁盘原始值没有已有可靠的本槽import/selected-thunk绑定，故exact_function_name=null、status=unknown。没有把该数值猜作新thunk地址继续取指。实际跟进thunk为0条，读取thunk代码0字节。',
    '- 历史dump不覆盖本槽的原有未知保持不变；本次磁盘读值不是历史加载后IAT值，不证明服务器出奖、概率、活动期或业务状态写入。', '',
    '## 实际命令和范围', '',
    "工作目录D:/天涯明月刀/analysis/codex_takeover，执行：& 'E:/Python315/python.exe' -B 'static/mall/phase13_calendar_iat_20261128.py'。成功返回时exit0；PE大小和修改时间前后一致。", '',
    '仅pefile fast_load解析PE头/节映射、为要求的完整SHA-256顺序读取文件、目标8字节读取及已有两份命名证据读取。未读相邻字节，未执行代码或thunk，未调用MCP，未接触服务/游戏，未安装或改配置；生产和既有测试只读，测试执行0。', '',
    '输出仅使用独占phase13_calendar_iat_20261128前缀：本.py、.json和.md。原会话保留，未创建或关闭智能体。',
]
with target.open('x', encoding='utf-8') as stream:
    stream.write(json.dumps(record, ensure_ascii=False, indent=2) + chr(10))
with report.open('x', encoding='utf-8') as stream:
    stream.write(chr(10).join(lines) + chr(10))
print(json.dumps(record, ensure_ascii=False))
