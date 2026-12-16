"""将既有取整槽调用候选绑定到真实指令边界，保留未识别导入缺口。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native


if __name__ == '__main__':
    prior = Path(__file__).with_name('villa_merge_pool_contract_20261202.json')
    source = json.loads(prior.read_bytes())
    functions, sites = {}, []
    for address in source['unknown_indirect_slot']['candidate_call_sites']:
        function = function_evidence(int(address, 16))
        entry = function['range'][0]
        functions[entry] = {key: value for key, value in function.items() if key != 'query'}
        rows = function['instructions']
        index = next(index for index, row in enumerate(rows) if row['address'] == address)
        raw = bytes.fromhex(rows[index]['bytes'])
        if len(raw) != 6 or raw[:2] != bytes.fromhex('ff15') or (
                int(address, 16)+6+struct.unpack('<i', raw[2:])[0] != 0x4EB1F08):
            raise ValueError(('原候选不是真实槽调用', address, raw.hex()))
        sites.append(dict(address=address, function_entry=entry,
                          instruction_window=rows[max(0, index-3):index+4]))
    slot = 0x4EB1F08
    slot_bytes = native.PE.get_data(slot-native.IB, 8)
    record_rva = struct.unpack('<Q', slot_bytes)[0]
    slot_captured = any(region['va'] <= slot and slot+8 <= region['va']+region['size']
                        for region in native.MAP['regions'])
    if slot_captured:
        raise ValueError('历史转储覆盖已变化，应直接核对原槽而非套用缺口')
    report = dict(schema='villa-rounding-import-review-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source=dict(path=str(prior), sha256=sha256(prior.read_bytes()).hexdigest()),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            dump=str(native.DUMP_PATH), dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        current_pe_slot=dict(address=hex(slot), rva=hex(slot-native.IB), bytes=slot_bytes.hex(),
            file_offset=hex(native.PE.get_offset_from_rva(slot-native.IB)),
            encoded_record_rva=hex(record_rva), encoded_record_va=hex(native.IB+record_rva),
            encoded_record_file_offset=hex(native.PE.get_offset_from_rva(record_rva)),
            encoded_record_bytes=native.PE.get_data(record_rva, 10).hex(),
            covered_by_historical_dump=slot_captured, resolved_runtime_target=False),
        verified_call_sites=sites, functions=list(functions.values()),
        conclusion=f'{len(sites)}处候选确为原指令边界上的间接调用；float32调用惯例不能识别round/floor/trunc或确定半整数/负数行为。',
        residual='需要同构建已解析IAT的槽值及目标模块/RVA，或静态复现编码导入解码得到该记录对应的DLL/函数。',
        limitations=['候选来自既有FF15有界扫描，未声明穷尽所有引用形式。',
                     '当前PE的槽值是编码记录RVA，不是保留的运行态函数地址。',
                     '函数原代码来自历史text，当前PE提供异常范围元数据；两者hash分别记录。'],
        production_behavior_changed=False)
    output = Path(__file__).with_name('villa_rounding_import_review_20261202.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if json.loads(output.read_bytes())['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('导入审计producer读回不符')
    print(json.dumps(dict(report=str(output), verified_calls=len(sites), functions=len(functions),
        function_name_resolved=False), ensure_ascii=False))
