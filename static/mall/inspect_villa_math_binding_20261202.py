"""由另一版本完整转储和53项CRT导出轮廓补证数学绑定；不冒充DX12实时IAT。"""
import ctypes
from hashlib import sha256
import json
from math import ceil, floor
from pathlib import Path
import re
import struct
import sys

import pefile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native


SNAPSHOT_PATH = Path('D:/mb-rev/unpack/exe_mem_raw.bin')
OTHER_PE_PATH = SNAPSHOT_PATH.with_name('WuXia_Client_x64_unpacked.exe')
CRT_PATH = Path('C:/Windows/System32/ucrtbase.dll')
SNAPSHOT = SNAPSHOT_PATH.read_bytes()
OTHER_PE = pefile.PE(str(OTHER_PE_PATH), fast_load=True)
OTHER_BASE = OTHER_PE.OPTIONAL_HEADER.ImageBase
if OTHER_BASE != native.IB or len(SNAPSHOT) != OTHER_PE.OPTIONAL_HEADER.SizeOfImage:
    raise ValueError('另版本映像布局不符')


def correspondence(evidence):
    start, end = map(lambda value: int(value, 16), evidence['range'])
    pattern, mask = bytearray(), bytearray()
    for row in evidence['instructions']:
        instruction = next(native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16)))
        raw = instruction.bytes
        fixed = bytearray([1]*len(raw))
        if instruction.mnemonic == 'call' and raw[0] == 0xE8:
            fixed[1:] = bytes(len(raw)-1)
        for operand in instruction.operands:
            if operand.type == 3 and instruction.reg_name(operand.mem.base) == 'rip':
                fixed[instruction.disp_offset:instruction.disp_offset+instruction.disp_size] = bytes(instruction.disp_size)
        pattern.extend(raw)
        mask.extend(fixed)
    expression = b''.join(re.escape(bytes([value])) if fixed else b'.'
                          for value, fixed in zip(pattern, mask))
    hits = [match.start() for match in re.finditer(expression, SNAPSHOT, flags=re.DOTALL)]
    result = dict(current_range=evidence['range'], current_historical_sha256=evidence['historical_sha256'],
        current_pe_sha256=evidence['current_pe_sha256'], instruction_count=len(evidence['instructions']),
        masked_bytes=sum(value == 0 for value in mask),
        mask_sha256=sha256(mask).hexdigest(), normalized_sha256=sha256(bytes(v if m else 0
            for v, m in zip(pattern, mask))).hexdigest(), snapshot_matches=[hex(OTHER_BASE+hit) for hit in hits])
    if len(hits) == 1:
        offset = hits[0]
        other = list(native.MD.disasm(SNAPSHOT[offset:offset+end-start], OTHER_BASE+offset))
        if len(other) != len(evidence['instructions']):
            raise ValueError('完整函数指令边界不符')
        result['snapshot_range'] = [hex(OTHER_BASE+offset), hex(OTHER_BASE+offset+end-start)]
        result['snapshot_sha256'] = sha256(SNAPSHOT[offset:offset+end-start]).hexdigest()
        constants = []
        for row, original in zip(evidence['instructions'], other):
            current = next(native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16)))
            if current.mnemonic == 'call':
                continue
            for operand in current.operands:
                if operand.type == 3 and current.reg_name(operand.mem.base) == 'rip':
                    address = current.address+current.size+operand.mem.disp
                    other_address = original.address+original.size+original.disp
                    current_bytes = native.rd(address, operand.size)
                    other_bytes = SNAPSHOT[other_address-OTHER_BASE:other_address-OTHER_BASE+operand.size]
                    constants.append(dict(current_address=hex(address), current_bytes=current_bytes.hex(),
                        current_data_source='historical dump' if any(region['va'] <= address and
                            address+operand.size <= region['va']+region['size'] for region in native.MAP['regions'])
                            else 'current protected PE data',
                        snapshot_address=hex(other_address), snapshot_bytes=other_bytes.hex(), equal=current_bytes == other_bytes))
        result['referenced_data_checks'] = constants
    return result


def import_pair(current, other):
    if current.bytes[:2] == bytes.fromhex('ff15'):
        current_slot = current.address+current.size+current.disp
        other_slot = other.address+other.size+other.disp
    elif current.bytes[0] == 0xE8:
        target, other_target = current.operands[0].imm, other.operands[0].imm
        current_thunk = native.rd(target, 6)
        other_thunk = SNAPSHOT[other_target-OTHER_BASE:other_target-OTHER_BASE+6]
        if current_thunk[:2] != bytes.fromhex('ff25') or other_thunk[:2] != bytes.fromhex('ff25'):
            return None
        current_slot = target+6+struct.unpack('<i', current_thunk[2:])[0]
        other_slot = other_target+6+struct.unpack('<i', other_thunk[2:])[0]
    else:
        return None
    target = struct.unpack_from('<Q', SNAPSHOT, other_slot-OTHER_BASE)[0]
    return dict(current_call_site=hex(current.address), current_slot=hex(current_slot),
        snapshot_call_site=hex(other.address), snapshot_slot=hex(other_slot), snapshot_runtime_target=hex(target))


if __name__ == '__main__':
    cores, pairs = [], []
    for address in (0x2E33C30, 0x2E25A00, 0x10E1590, 0x2E25380, 0x12800D0, 0x13F1360):
        evidence = function_evidence(address)
        match = correspondence(evidence)
        if len(match['snapshot_matches']) != 1 or not all(row['equal'] for row in match['referenced_data_checks']):
            raise ValueError(('核心函数/常量不能完整对应', hex(address), match))
        start, end = (int(value, 16) for value in match['snapshot_range'])
        other_rows = list(native.MD.disasm(SNAPSHOT[start-OTHER_BASE:end-OTHER_BASE], start))
        for row, other in zip(evidence['instructions'], other_rows):
            current = next(native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16)))
            if current.mnemonic == 'call':
                pair = import_pair(current, other)
                if pair is not None:
                    pairs.append(pair)
        cores.append(match)
    crt = pefile.PE(str(CRT_PATH), fast_load=True)
    crt.parse_data_directories(directories=[0])
    exports = {}
    for symbol in crt.DIRECTORY_ENTRY_EXPORT.symbols:
        if symbol.name and not symbol.forwarder:
            exports.setdefault(symbol.address, []).append(symbol.name.decode('ascii'))
    candidates = None
    for pointer in {int(row['snapshot_runtime_target'], 16) for row in pairs}:
        bases = {pointer-rva for rva in exports if (pointer-rva) % 65536 == 0}
        candidates = bases if candidates is None else candidates & bases
    if len(candidates) != 1:
        raise ValueError(('CRT导出轮廓不能唯一对应', sorted(map(hex, candidates))))
    base, = candidates
    for row in pairs:
        row['crt_export_rva'] = hex(int(row['snapshot_runtime_target'], 16)-base)
        row['inferred_export_names'] = exports[int(row['crt_export_rva'], 16)]
    seed = int(next(row['snapshot_slot'] for row in pairs if row['current_slot'] == '0x4eb1f08'), 16)-OTHER_BASE
    start = end = seed
    while struct.unpack_from('<Q', SNAPSHOT, start-8)[0]:
        start -= 8
    while struct.unpack_from('<Q', SNAPSHOT, end)[0]:
        end += 8
    profile = []
    for slot in range(start, end, 8):
        target = struct.unpack_from('<Q', SNAPSHOT, slot)[0]
        profile.append(dict(slot=hex(slot+OTHER_BASE), target=hex(target),
                            export_rva=hex(target-base), export_names=exports.get(target-base, [])))
    if not all(row['export_names'] for row in profile):
        raise ValueError('整个另版本数学导入块与CRT轮廓不完全匹配')
    prior = Path(__file__).with_name('villa_merge_pool_contract_20261202.json')
    caller_matches, caller_checks = {}, []
    for site in json.loads(prior.read_bytes())['unknown_indirect_slot']['candidate_call_sites']:
        evidence = function_evidence(int(site, 16))
        entry = evidence['range'][0]
        if entry not in caller_matches:
            caller_matches[entry] = correspondence(evidence)
        match = caller_matches[entry]
        if len(match['snapshot_matches']) != 1:
            caller_checks.append(dict(current_call_site=site, complete_function_match=False))
            continue
        other_site = int(match['snapshot_matches'][0], 16)+int(site, 16)-int(entry, 16)
        current = next(native.MD.disasm(native.rd(int(site, 16), 6), int(site, 16)))
        other = next(native.MD.disasm(SNAPSHOT[other_site-OTHER_BASE:other_site-OTHER_BASE+6], other_site))
        pair = import_pair(current, other)
        pair['export_names'] = exports.get(int(pair['snapshot_runtime_target'], 16)-base, [])
        pair['complete_function_match'] = True
        caller_checks.append(pair)
    library = ctypes.CDLL(str(CRT_PATH))
    rounding = library.roundf
    rounding.argtypes = [ctypes.c_float]
    rounding.restype = ctypes.c_float
    probes = []
    for value in (-8388608., -123.5, -2.500000238418579, -2.5, -2.499999761581421,
            -1.5, -.5000000596046448, -.5, -.4999999701976776, -.1, -0.,
            0., .1, .4999999701976776, .5, .5000000596046448, 1.5,
            2.499999761581421, 2.5, 2.500000238418579, 123.5, 8388608.):
        value = struct.unpack('<f', struct.pack('<f', value))[0]
        actual = rounding(value)
        expected = float(floor(value+.5) if value > 0 else ceil(value-.5))
        if actual != expected or (value == 0 and struct.pack('<f', actual) != struct.pack('<f', value)):
            raise ValueError(('当前CRT roundf边界结果不符', value, actual, expected))
        probes.append(dict(input=value, input_f32_hex=struct.pack('<f', value).hex(),
            output=actual, output_f32_hex=struct.pack('<f', actual).hex()))
    output = Path(__file__).with_name('villa_math_binding_contract_20261202.json')
    report = dict(schema='villa-math-binding-cross-version-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity=dict(current_exe=str(native.EXE_PATH), current_exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            current_historical_dump=str(native.DUMP_PATH), current_historical_sha256=sha256(native.DUMP).hexdigest(),
            current_historical_map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest(),
            snapshot=str(SNAPSHOT_PATH), snapshot_sha256=sha256(SNAPSHOT).hexdigest(),
            other_pe=str(OTHER_PE_PATH), other_pe_sha256=sha256(OTHER_PE_PATH.read_bytes()).hexdigest(),
            crt=str(CRT_PATH), crt_sha256=sha256(CRT_PATH.read_bytes()).hexdigest()),
        core_function_correspondence=cores, import_correspondence=pairs,
        historical_crt_base_inferred_from_export_profile=hex(base),
        complete_contiguous_math_import_profile=profile, caller_correspondence=list(caller_matches.values()),
        rounding_caller_checks=caller_checks, actual_local_crt_roundf_probes=probes,
        observations=['另一版本的完整内存转储保留数学导入槽运行地址；6个核心函数全部原指令字节在仅遮蔽call/RIP位移后唯一对应，常量逐项相等。',
            '所有核心数学指针与本地UCRT导出表只有一个共同64KB对齐基址，整个连续53槽块均精确匹配该导出轮廓。',
            '另版本网格函数实际槽对应roundf，世界姿态/轴角/方向路径分别对应sqrtf/sinf/cosf/acosf。',
            '本地UCRT roundf的有限边界探针实测半整数远离0取整，并保留输入零的符号。'],
        inference='这为DX12相应槽绑定提供跨版本强对应证据；当前DX12的同构建已解析IAT仍未直接取得，不把推断表述为实时绑定观察。',
        limitations=['本次只执行当前系统CRT的roundf，不执行游戏代码；另版本游戏代码仅做静态字节比较。',
            '另版本运行库基址由53个精确导出RVA反推，原始采集未附该系统DLL的hash，不能声称已验证历史DLL逐字节身份。',
            '不依据导入记录的相对排序或邻近槽名称作映射，不将跨版本对应等同于当前DX12直接IAT恢复。'],
        current_dx12_direct_iat_resolution=False, production_behavior_changed=False)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if json.loads(output.read_bytes())['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('数学绑定证据producer读回不符')
    print(json.dumps(dict(report=str(output), core_functions=len(cores), math_profile=len(profile),
        matched_callers=sum(row['complete_function_match'] for row in caller_checks),
        candidates=len(caller_checks), actual_crt_probes=len(probes), current_dx12_direct_iat_resolution=False), ensure_ascii=False))
