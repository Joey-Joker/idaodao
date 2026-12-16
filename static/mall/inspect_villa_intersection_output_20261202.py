"""核对墙端门框阻挡及交点输出；Lua边界使用可核对的原表fixture。"""
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall import emulate_empty_actor as interpreter
from static.mall.emulate_empty_actor import OUTPUT
from static.mall.inspect_villa_entity_create_transform_20261130 import (
    current_vtable_evidence, function_evidence, native)
from static.mall.inspect_villa_merge_pool_20261202 import DIRECTIONS, pool_fixture


def original_tables():
    path = Path(__file__).with_name('villa_water_grid_contract_20261128.json')
    source = json.loads(path.read_bytes())['lua']
    lua = source['source']
    if sha256(lua.encode('utf-8')).hexdigest() != source['decoded_sha256']:
        raise ValueError('原MergeConfig身份不符')
    variants = {}
    section = lua.split('intersectionMergedConfig =', 1)[1].split('intersectionTypeConfig', 1)[0]
    for tid, body in re.findall(r'\[(\d+)\]\s*=\s*\{([^{}]*)\}', section):
        variants[int(tid)] = {int(group): int(value) for group, value in
                              re.findall(r'\[(\d+)\]\s*=\s*(\d+)', body)}
    names = {'NeighborRight': 1, 'NeighborUpRight': 2, 'NeighborUp': 4,
             'NeighborUpLeft': 8, 'NeighborLeft': 16, 'NeighborDownLeft': 32,
             'NeighborDown': 64, 'NeighborDownRight': 128}
    shapes = {}
    section = lua.split('intersectionTypeConfig =', 1)[1].split('edgeMergedConfig', 1)[0]
    for expression, body in re.findall(r'\[([^\]]+)\]\s*=\s*\{([^{}]*)\}', section):
        mask = sum(names[name.strip()] for name in expression.split('+'))
        fields = dict(re.findall(r'(rotation|intersectionGroup)\s*=\s*(\d+)', body))
        shapes[mask] = int(fields['intersectionGroup']), int(fields['rotation'])
    blocking = {}
    section = lua.split('blockedObject =', 1)[1].split('function IsBlockingObject', 1)[0]
    for tid, body in re.findall(r'\[(\d+)\]\s*=\s*\{([^{}]*)\}', section):
        blocking[int(tid)] = tuple(map(int, re.findall(r'\d+', body)))
    if set(variants) != {801, 816, 833, 849} or blocking != {801: (815,)}:
        raise ValueError('原墙体/门框配置变化')
    return source, variants, shapes, blocking


def list_fixture(cpu, destination, values):
    sentinel = destination
    addresses = []
    def build(rows, parent):
        if not rows:
            return 0
        pivot = len(rows)//2
        node = OUTPUT+0xA1000+len(addresses)*0x80
        addresses.append(node)
        cpu.write(node+0x10, parent, 8)
        cpu.write(node+0x20, rows[pivot], 4)
        cpu.write(node, build(rows[pivot+1:], node), 8)
        cpu.write(node+8, build(rows[:pivot], node), 8)
        return node
    root = build(sorted(values), sentinel)
    ordered = sorted(addresses, key=lambda address: cpu.read(address+0x20, 4))
    cpu.write(sentinel, ordered[-1] if ordered else sentinel, 8)
    cpu.write(sentinel+8, ordered[0] if ordered else sentinel, 8)
    cpu.write(sentinel+0x10, root, 8)


def interpreted(cpu, start, fixtures):
    original = interpreter.instruction
    modeled = []
    def instruction(address):
        row = original(address)
        if address in fixtures:
            fixtures[address]()
        elif address == 0x2E2031F:
            value = cpu.get('eax')
            cpu.put('rax', value-2**32 if value & 0x80000000 else value)
        elif address == 0x2E20449:
            cpu.f['c'] = bool(cpu.get('r8') & (1 << (cpu.get('rax') & 63)))
        elif address == 0x2E2043F:
            cpu.put('r8', row.operands[1].imm)
        else:
            return row
        modeled.append(hex(address))
        return SimpleNamespace(address=address, size=row.size, mnemonic='nop', operands=[], op_str='')
    interpreter.instruction = instruction
    try:
        cpu.run(start)
    finally:
        interpreter.instruction = original
    return sorted(set(modeled))


def blocking_probe(template, direction, *, difference=None, candidate=True, types=None):
    key = (0x7F00000000000001, template, 1, -20, 30)
    dx, dy = DIRECTIONS[direction]
    target = (key[0], 815, key[2], key[3]+dx*2, key[4]+dy*2)
    altered = list(target)
    if difference is not None:
        altered[difference] += 1
    records = {tuple(altered): 3} if candidate else {}
    if candidate:
        for index in range(5):
            for delta in (-2, 2):
                other = list(target); other[index] += delta
                records[tuple(other)] = 0
    cpu, provider, query, _ = pool_fixture(key, 2, records)
    cpu.write(provider+0x68, cpu.read(provider+0x40, 8), 8)
    values = ({801: (815,)}.get(template, ()) if types is None else types)
    cpu.reg.update(rcx=provider, rdx=query, r8=direction)
    def blocked_types():
        if cpu.get('r8d') != template:
            raise ValueError('GetBlockedTid未接收节点逻辑类型')
        list_fixture(cpu, cpu.get('rdx'), values)
    fixtures = {0x2E25F26: lambda: cpu.put('rax', OUTPUT+0xC0000),
                0x2E25F3C: blocked_types, 0x2E260E1: lambda: None}
    modeled = interpreted(cpu, 0x2E25F00, fixtures)
    expected = bool(candidate and difference is None and 815 in values)
    actual = bool(cpu.get('eax'))
    if actual != expected:
        raise ValueError(('门框阻挡不符', template, direction, difference, actual, expected))
    return dict(template=template, direction=direction, changed_key_index=difference,
                candidate=candidate, blocked_types_fixture=list(values), blocked=actual,
                interpreted_instructions=cpu.steps, modeled_sites=modeled)


def output_probe(template, mask, blocked, variants, shapes, *, wall_fixture=None, blocking_difference=None):
    key = (0x7F00000000000001, template, 1, 0, 0)
    records = ({} if wall_fixture is None else
               {(key[0], template, key[2], x*2, y*2): facing
                for x, y, facing in wall_fixture['neighbors']})
    orientation = 0 if wall_fixture is None else wall_fixture['orientation']
    cpu, provider, query, _ = pool_fixture(key, 2, records, orientation)
    algorithm, result = OUTPUT+0x30000, OUTPUT+0xB0000
    cpu.write(algorithm+8, provider, 8)
    initial = bytes.fromhex('112233445566778899aabbccddeeff00')
    for at, value in enumerate(initial):
        cpu.write(result+at, value, 1)
    callbacks = []
    def block_result():
        callbacks.append(dict(kind='block', direction=cpu.get('r8d')))
        cpu.put('eax', int(blocked))
    def lua_result():
        tid, shape = cpu.get('edx'), cpu.get('r8d')
        callbacks.append(dict(kind='GetIntersectionMergedTypeId', template=tid, mask=shape))
        if tid in variants and shape in shapes:
            group, degrees = shapes[shape]
            cpu.write(cpu.get('r9'), variants[tid][group], 4)
            cpu.write(cpu.read(cpu.get('rsp')+0x20, 8), degrees, 4)
            cpu.put('eax', 1)
        else:
            cpu.put('eax', 0)
    fixtures = {0x2E2042D: lambda: cpu.put('eax', mask),
                0x2E20466: block_result, 0x2E2048B: lua_result}
    if wall_fixture is not None:
        del fixtures[0x2E2042D]
        del fixtures[0x2E20466]
        direction = ((mask << 4) | (mask >> 4)) & 255
        dx, dy = DIRECTIONS.get(direction, (0, 0))
        blocker = [key[0], 815, key[2], dx*2, dy*2]
        if blocking_difference is not None:
            blocker[blocking_difference] += 1
        node = OUTPUT+0xD0000
        for at, value in enumerate(struct.pack('<Q4i', *blocker)):
            cpu.write(node+0x20+at, value, 1)
        cpu.write(provider+0x68, node if blocked else 0, 8)
        fixtures.update({0x2E25F26: lambda: cpu.put('rax', OUTPUT+0xC0000),
            0x2E25F3C: lambda: list_fixture(cpu, cpu.get('rdx'), (815,) if template == 801 else ()),
            0x2E260E1: lambda: None})
    cpu.reg.update(rcx=algorithm, rdx=query, r8=result)
    modeled = interpreted(cpu, 0x2E20410, fixtures)
    special = mask in (1, 4, 16, 64)
    effective_block = blocked and (wall_fixture is None or template == 801 and blocking_difference is None)
    expected = template in variants and mask in shapes and not (special and effective_block)
    actual = bool(cpu.get('al'))
    after = cpu.bytes(result, 16)
    if actual != expected:
        raise ValueError(('交点输出状态不符', template, mask, blocked, actual, expected))
    if expected:
        group, degrees = shapes[mask]
        wanted = struct.pack('<I', variants[template][group])+initial[4:12]+struct.pack('<i', degrees)
    else:
        wanted = initial
    expected_direction = ((mask << 4) | (mask >> 4)) & 255
    if (after != wanted or (wall_fixture is None and any(row['kind'] == 'block' for row in callbacks) != special)
            or any(row['kind'] == 'block' and row['direction'] != expected_direction for row in callbacks)):
        raise ValueError(('交点输出内容或阻挡分支不符', template, mask, blocked, after.hex(), wanted.hex(), callbacks))
    return dict(template=template, expected_mask=mask, native_wall_and_blocking=wall_fixture is not None,
                wall_fixture=wall_fixture, blocker_present=blocked, blocking_difference=blocking_difference,
                success=actual,
                output_hex=after.hex(), callbacks=callbacks, modeled_sites=modeled,
                interpreted_instructions=cpu.steps)


if __name__ == '__main__':
    source, variants, shapes, blocking = original_tables()
    blocks = [blocking_probe(tid, direction, difference=difference, candidate=candidate)
              for tid in (801, 816, 833, 849) for direction in DIRECTIONS
              for difference, candidate in [(None, True), (None, False),
                                              *((index, True) for index in range(5))]]
    blocks += [blocking_probe(801, direction, types=types) for direction in DIRECTIONS
               for types in ((814, 815, 816), (814, 816))]
    outputs = [output_probe(tid, mask, blocked, variants, shapes)
               for tid in (*variants, 815) for mask in range(256) for blocked in (False, True)]
    previous = Path(__file__).with_name('villa_merge_pool_contract_20261202.json')
    prior = json.loads(previous.read_bytes())
    witnesses = {}
    for row in prior['native_wall_intersection_probes']:
        witnesses.setdefault(row['mask'], {name: row[name] for name in ('orientation', 'neighbors')})
    if set(shapes)-witnesses.keys():
        raise ValueError('原交点形状缺少真实邻接见证')
    chained = [output_probe(tid, mask, blocked, variants, shapes, wall_fixture=witness)
               for tid in variants for mask, witness in sorted(witnesses.items()) for blocked in (False, True)]
    chained += [output_probe(801, mask, True, variants, shapes, wall_fixture=witnesses[mask],
                             blocking_difference=index)
                for mask in (1, 4, 16, 64) for index in range(5)]
    functions = [function_evidence(address) for address in (0x2E20410, 0x2E204C0, 0x2E25F00, 0x2E2C260)]
    wrappers = {}
    for address, expected in ((0x56B5848, 'Logic.GamePlay.Villa.MergeConfig.GetIntersectionMergedTypeId'),
                              (0x56B5838, 'mergedId'), (0x54685B8, 'rotation'),
                              (0x56B5DD0, 'Logic.GamePlay.Villa.MergeConfig.GetBlockedTid')):
        wrappers[hex(address)] = native.string(address)
        if wrappers[hex(address)] != expected:
            raise ValueError(('原Lua绑定名称不符', hex(address), expected))
    output = Path(__file__).with_name('villa_intersection_output_contract_20261202.json')
    report = dict(schema='villa-intersection-output-contract-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        original_lua=dict(member=source['member'], sha256=source['decoded_sha256']),
        previous_contract=dict(path=str(previous), sha256=sha256(previous.read_bytes()).hexdigest()),
        intersection_variants=variants, intersection_shapes=shapes, blocking=blocking,
        provider_vtable=current_vtable_evidence(0x56B8B70, 3),
        functions=functions, wrapper_strings=wrappers, blocking_probes=blocks, output_probes=outputs,
        chained_wall_blocking_output_probes=chained,
        observations=['原交点包装器只对掩码1/4/16/64查询阻挡；对角端点和多路交点不走此特例。',
            '原阻挡树沿端点相反方向，用GetBlockedTid返回的类型逐个查找，严格隔离root/类型/AttachPlaneType/偏移后的X/Y。',
            '原Lua仅801列出815门框；阻挡查询不读取门框朝向。',
            '输出成功只写16字节结果的+0模板及+12整数角度；失败返回false并保持结果原样。',
            '完整邻接到阻挡再到输出的链式探针覆盖既有邻接报告的全部47种输出掩码，包含全部42种Lua形状。'],
        limitations=['Lua调用和注册表对象为明确fixture，未声称执行Lua VM或未知运行态导入。',
            'output_probes单测包装器时掩码/阻挡为fixture；chained_wall_blocking_output_probes执行原墙体邻接和阻挡查询，唯Lua/注册表/析构边界为fixture。',
            '仅在列出的原站点建模CDQE/BT/MOVABS；未修改通用解释器或游戏二进制。',
            '历史代码与当前PE的身份/相等性单独保存；未观察实时客户端。'],
        production_behavior_changed=False)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    reread = json.loads(output.read_bytes())
    if reread['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('探针producer读回不符')
    print(json.dumps(dict(report=str(output), blocking=len(blocks), outputs=len(outputs), chained=len(chained),
        shapes=len(shapes), max_steps=max(row['interpreted_instructions'] for row in blocks+outputs+chained)), ensure_ascii=False))
