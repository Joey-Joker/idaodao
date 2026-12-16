"""执行原地砖四邻包边到输出路径，Lua查表边界显式建模。"""
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.emulate_empty_actor import OUTPUT
from static.mall.inspect_villa_entity_create_transform_20261130 import (
    current_vtable_evidence, function_evidence, native)
from static.mall.inspect_villa_intersection_output_20261202 import interpreted, original_tables
from static.mall.inspect_villa_merge_pool_20261202 import DIRECTIONS, pool_fixture


def edge_tables(lua):
    variants = {}
    section = lua.split('edgeMergedConfig =', 1)[1].split('edgeTypeConfig', 1)[0]
    for tid, body in re.findall(r'\[(\d+)\]\s*=\s*\{([^{}]*)\}', section):
        variants[int(tid)] = {int(group): int(value) for group, value in
                              re.findall(r'\[(\d+)\]\s*=\s*(\d+)', body)}
    names = {'NeighborRight': 1, 'NeighborUp': 4, 'NeighborLeft': 16, 'NeighborDown': 64}
    shapes = {}
    section = lua.split('edgeTypeConfig =', 1)[1].split('function GetIntersectionMergedTypeId', 1)[0]
    for expression, body in re.findall(r'\[([^\]]+)\]\s*=\s*\{([^{}]*)\}', section):
        mask = sum(names[name.strip()] for name in expression.split('+'))
        fields = dict(re.findall(r'(rotation|edgeTypeGroup)\s*=\s*(\d+)', body))
        shapes[mask] = int(fields['edgeTypeGroup']), int(fields['rotation'])
    if len(variants) != 15 or len(shapes) != 15:
        raise ValueError('原包边表数量变化')
    return variants, shapes


def edge_probe(template, present, difference, variants, shapes, *, diagonal=False):
    key = (0x7F00000000000001, template, 1, -16, 24)
    records = {}
    for index, direction in enumerate((1, 4, 16, 64)):
        if not present & (1 << index):
            continue
        dx, dy = DIRECTIONS[direction]
        candidate = [key[0], template, key[2], key[3]+dx*8, key[4]+dy*8]
        if difference is not None:
            candidate[difference] += 1
        records[tuple(candidate)] = 0
    if diagonal:
        for direction in (2, 8, 32, 128):
            dx, dy = DIRECTIONS[direction]
            records[(key[0], template, key[2], key[3]+dx*8, key[4]+dy*8)] = 0
    cpu, provider, query, _ = pool_fixture(key, 8, records)
    algorithm, result = OUTPUT+0x30000, OUTPUT+0xB0000
    cpu.write(algorithm+8, provider, 8)
    initial = bytes.fromhex('112233445566778899aabbccddeeff00')
    for at, value in enumerate(initial):
        cpu.write(result+at, value, 1)
    mapping_calls = []
    def mapped():
        tid, mask = cpu.get('edx'), cpu.get('r8d')
        mapping_calls.append((tid, mask))
        group, degrees = shapes[mask]
        cpu.write(cpu.get('r9'), variants[tid][group], 4)
        cpu.write(cpu.read(cpu.get('rsp')+0x20, 8), degrees, 4)
        cpu.put('eax', 1)
    cpu.reg.update(rcx=algorithm, rdx=query, r8=result)
    modeled = interpreted(cpu, 0x2E20F20, {0x2E20FB1: mapped})
    mask = sum(direction for index, direction in enumerate((1, 4, 16, 64))
               if difference is not None or not present & (1 << index))
    expected = mask != 0
    wanted = initial
    if expected:
        group, degrees = shapes[mask]
        wanted = struct.pack('<i', variants[template][group])+initial[4:12]+struct.pack('<i', degrees)
    if (bool(cpu.get('al')) != expected or cpu.bytes(result, 16) != wanted
            or mapping_calls != ([(template, mask)] if expected else [])):
        raise ValueError(('原地砖包边不符', template, present, difference, diagonal, mapping_calls))
    return dict(template=template, present_fixture=present, changed_key_index=difference,
                diagonal_neighbors=diagonal, expected_missing_mask=mask, success=expected,
                output_hex=wanted.hex(), interpreted_instructions=cpu.steps, modeled_sites=modeled)


if __name__ == '__main__':
    source, _, _, _ = original_tables()
    variants, shapes = edge_tables(source['source'])
    tiles = sorted(set(variants)-{1, 2})
    probes = [edge_probe(tid, present, difference, variants, shapes)
              for tid in tiles for present in range(16) for difference in (None, 0, 1, 2, 3, 4)]
    probes += [edge_probe(tid, present, None, variants, shapes, diagonal=True)
               for tid in tiles for present in range(16)]
    wrapper = function_evidence(0x2E21000)
    strings = {}
    from capstone.x86 import X86_OP_MEM, X86_REG_RIP
    for row in wrapper['instructions']:
        for ins in native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16)):
            for op in ins.operands:
                if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                    address = ins.address+ins.size+op.mem.disp
                    value = native.string(address)
                    if value and all(char.isprintable() for char in value):
                        strings[hex(address)] = value
    if 'Logic.GamePlay.Villa.MergeConfig.GetEdgeMergedTypeId' not in strings.values():
        raise ValueError('原GetEdgeMergedTypeId绑定缺失')
    functions = [function_evidence(address) for address in (0x2E20280, 0x2E20F20, 0x2E54670)]
    functions.append(wrapper)
    output = Path(__file__).with_name('villa_edge_output_contract_20261202.json')
    report = dict(schema='villa-edge-output-contract-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        original_lua=dict(member=source['member'], sha256=source['decoded_sha256']),
        variants=variants, shapes=shapes, functions=functions, wrapper_strings=strings,
        callback_vtable=current_vtable_evidence(0x56B8028, 5), native_edge_output_probes=probes,
        observations=['原包边lambda只枚举四个正方向；缺少完全匹配的邻居时将该方向记入包边掩码。',
            '13类原家具地砖的所有16种四邻组合、五个键字段的差异及额外对角邻居均执行原查询与调用方。',
            '四邻齐全时返回false并保持输出不变；其余15种掩码按原Lua表输出模板与整数角度。'],
        limitations=['注册表/附着网格/朝向预先构造，未执行世界坐标到网格的未知数学导入。',
            'Lua表映射回调为原表fixture；原枚举器、std::function、lambda、虚接口、邻居偏移和树查找均执行历史原指令。',
            '水体类型1/2仅保留原表，不把家具合并池fixture当作水体provider验证。',
            '此报告只恢复规则，不构成实时客户端或生产功能验收。'], production_behavior_changed=False)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    if json.loads(output.read_bytes())['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('地砖探针producer读回不符')
    print(json.dumps(dict(report=str(output), probes=len(probes), tiles=len(tiles),
        max_steps=max(row['interpreted_instructions'] for row in probes)), ensure_ascii=False))
