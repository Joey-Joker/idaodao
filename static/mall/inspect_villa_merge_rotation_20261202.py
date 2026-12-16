"""原融合输出计算家具相对四元数，并区分清除旧外观与无须更新。"""
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
from static.mall.inspect_villa_intersection_output_20261202 import interpreted
import housing_villa_placement as placement


def f32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


def store_quaternion(cpu, address, values):
    for at, value in enumerate(struct.pack('<4f', *values)):
        cpu.write(address+at, value, 1)


def rotation_probe(base, world, valid, old_template):
    cpu = CPU(b'')
    node, result, action = OUTPUT+0x10000, OUTPUT+0x20000, OUTPUT+0x30000
    base, world = tuple(map(f32, base)), tuple(map(f32, world))
    cpu.write(node+0x30, action, 8)
    cpu.write(node+0x84, old_template, 4)
    store_quaternion(cpu, action+0x44, base)
    cpu.write(action+0x54, 812, 4)
    initial = (.5, -.5, .5, -.5)
    store_quaternion(cpu, action+0x58, initial)
    cpu.write(result, 803 if valid else 0, 4)
    cpu.write(result+0xC, 90, 4)
    cpu.write(result+0x10, int(valid), 1)
    calls = []
    def merged_world():
        calls.append('world-quaternion-fixture')
        store_quaternion(cpu, cpu.get('rdx'), world)
        cpu.put('rax', cpu.get('rdx'))
    fixtures = {0x2E25B55: lambda: cpu.put('rax', OUTPUT+0x40000),
                0x2E25B90: lambda: cpu.put('rax', OUTPUT+0x40000),
                0x2E25B86: lambda: None, 0x2E25BB7: lambda: None,
                0x2E25C46: merged_world}
    rows = []
    for target in (0x2E25B00, 0x13F1360):
        for row in function_evidence(target)['instructions']:
            rows.extend(native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16)))
    def scalar(row):
        left = cpu.value(row.operands[0], row)
        right = cpu.value(row.operands[1], row)
        if row.mnemonic == 'xorps':
            cpu.store(row.operands[0], row, left ^ right)
            return
        a = struct.unpack('<f', (left & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
        b = struct.unpack('<f', (right & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
        value = {'addss': lambda: a+b, 'subss': lambda: a-b,
                 'mulss': lambda: a*b, 'divss': lambda: a/b}[row.mnemonic]()
        bits = int.from_bytes(struct.pack('<f', value), 'little')
        cpu.store(row.operands[0], row, (left & ~0xFFFFFFFF) | bits)
    for row in rows:
        if row.mnemonic in ('addss', 'subss', 'mulss', 'divss', 'xorps'):
            fixtures[row.address] = lambda row=row: scalar(row)
    cpu.reg.update(rdx=node, r8=result, r9=OUTPUT+0x50000)
    modeled = interpreted(cpu, 0x2E25B00, fixtures)
    updated = valid or old_template != 0
    actual_template = cpu.read(action+0x54, 4)
    actual = struct.unpack('<4f', cpu.bytes(action+0x58, 16))
    if updated:
        norm = sum(value*value for value in base)
        inverse = (*(-value/norm for value in base[:3]), base[3]/norm)
        expected = placement._rotation_product(inverse, world)
        expected_template = 803 if valid else 0
    else:
        expected, expected_template = initial, 812
    if (actual_template != expected_template or bool(cpu.read(action+0xA0, 1)) != updated
            or any(abs(a-b) > 0.000002 for a, b in zip(actual, expected))
            or bool(calls) != updated):
        raise ValueError(('原融合相对姿态/清除不符', base, world, valid, old_template, actual, expected))
    if updated and '0x13f1360' not in {row[1] for row in cpu.calls}:
        raise ValueError('未执行原四元数乘法')
    return dict(base_quaternion=base, world_quaternion_fixture=world, merge_valid=valid,
                previous_merged_template=old_template, updated=updated,
                output_template=actual_template, relative_quaternion=actual,
                modeled_sites=modeled, interpreted_instructions=cpu.steps)


if __name__ == '__main__':
    half = sqrt(.5)
    bases = [(0., 0., 0., 1.), (0., 0., half, half), (half, 0., 0., half),
             (.5, .5, .5, .5), (1., 1., 1., 1.)]
    worlds = [(0., 0., 0., 1.), (0., 0., half, half), (0., half, 0., half),
              (.5, -.5, .5, -.5)]
    probes = [rotation_probe(base, world, valid, old) for base in bases for world in worlds
              for valid in (False, True) for old in (0, 802)]
    output = Path(__file__).with_name('villa_merge_rotation_contract_20261202.json')
    report = dict(schema='villa-merge-rotation-contract-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        functions=[function_evidence(address) for address in (0x2E26110, 0x2E25B00, 0x2E25A00, 0x13F1360)],
        native_relative_rotation_probes=probes,
        observations=['原2e26725先将结果模板清零并将成功标志清零，随后调用交点或包边算法。',
            '原2e25b00在新融合失败且旧外观非零时仍输出模板0；新旧都无融合才不更新。',
            '原2e25bd5..2e25c36计算家具基础四元数的逆，原13f1360左乘世界融合姿态，写入动作+0x58。',
            '因此merged为家具相对旋转；方案整体旋转时基础姿态旋转，merged自身须保持不变。'],
        limitations=['世界融合姿态是明确fixture；原2e25a00旋转轴/角度生成与归一化调用仅保存指令证据。',
            '浮点addss/subss/mulss/divss/xorps在列出的站点按float32显式建模，原分支及四元数乘法指令顺序完整解释。',
            '探针覆盖复用已有动作的分支；生成新动作的容器路径未声称在本探针执行。',
            '历史代码不等于当前PE；不声称观察实时游戏视觉效果。'])
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    if json.loads(output.read_bytes())['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('融合姿态探针producer读回不符')
    print(json.dumps(dict(report=str(output), probes=len(probes),
        max_steps=max(row['interpreted_instructions'] for row in probes)), ensure_ascii=False))
