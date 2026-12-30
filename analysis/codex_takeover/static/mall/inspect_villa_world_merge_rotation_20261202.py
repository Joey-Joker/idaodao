"""串联原世界融合姿态与动作输出；未识别数学导入仅使用显式返回fixture。"""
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
from static.mall.inspect_villa_attachment_frame_20261202 import f32, put_bytes, entity, info_bytes
import housing_villa_placement as placement


FUNCTIONS = (0x2E25A00, 0x2E25B00, 0x10E1590, 0x12800D0, 0x13F1360,
             0x2106DC0, 0x2E256F0)
EVIDENCE = [function_evidence(address) for address in FUNCTIONS]
COPY_ROWS = []
for instruction in native.MD.disasm(native.rd(0x2E4ED70, 0x100), 0x2E4ED70):
    COPY_ROWS.append(dict(address=hex(instruction.address), bytes=instruction.bytes.hex(),
                          asm=(instruction.mnemonic+' '+instruction.op_str).strip()))
    if instruction.mnemonic == 'ret':
        break
if COPY_ROWS[-1]['address'] != '0x2e4ee2b':
    raise ValueError('原动作信息复制叶函数范围变化')
ROWS = [instruction for evidence in EVIDENCE for row in evidence['instructions']
        for instruction in native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16))]
CONSTANTS = []
for address, expected in ((0x58305D0, struct.pack('<4f', 0., 0., 1., 0.)),
        (0x582F064, struct.pack('<f', 3.1415927410125732)), (0x582FC9C, struct.pack('<f', 180.)),
        (0x58314A0, bytes.fromhex('ffffffffffffff7fffffffffffffff7f')),
        (0x582E364, struct.pack('<f', .000001)), (0x582E698, struct.pack('<f', .5))):
    raw = native.PE.get_data(address-native.IB, len(expected))
    if raw != expected:
        raise ValueError(('当前PE常量变化', hex(address), raw.hex(), expected.hex()))
    CONSTANTS.append(dict(address=hex(address), bytes=raw.hex(),
                          source='current PE data, not captured historical runtime memory'))
THUNKS = []
for address, slot in ((0x40B06E4, 0x4EB1E68), (0x40B0708, 0x4EB1FA0), (0x40B0702, 0x4EB1FB0)):
    raw = native.rd(address, 6)
    if raw[:2] != bytes.fromhex('ff25') or address+6+struct.unpack('<i', raw[2:])[0] != slot:
        raise ValueError(('原导入跳板变化', hex(address), raw.hex()))
    THUNKS.append(dict(address=hex(address), historical_bytes=raw.hex(), slot=hex(slot),
                        historical_slot_target_unresolved=True))


def fixture(cpu, returns):
    modeled, events = {}, []
    def arithmetic(row):
        left, right = (cpu.value(op, row) for op in row.operands)
        if row.mnemonic in ('xorps', 'andps'):
            value = left ^ right if row.mnemonic == 'xorps' else left & right
        else:
            count = 4 if row.mnemonic.endswith('ps') else 1
            values = []
            for index in range(count):
                a = struct.unpack('<f', ((left >> (32*index)) & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
                b = struct.unpack('<f', ((right >> (32*index)) & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
                result = {'addss': lambda: a+b, 'subss': lambda: a-b,
                          'mulss': lambda: a*b, 'divss': lambda: a/b,
                          'divps': lambda: a/b}[row.mnemonic]()
                values.append(int.from_bytes(struct.pack('<f', result), 'little'))
            value = sum(bits << (32*index) for index, bits in enumerate(values))
            if count == 1:
                value |= left & ~0xFFFFFFFF
        cpu.store(row.operands[0], row, value)
    def convert(row):
        value = cpu.value(row.operands[1], row)
        if row.mnemonic == 'cvtdq2ps':
            result = b''.join(struct.pack('<f', number) for number in
                              struct.unpack('<4i', value.to_bytes(16, 'little')))
        elif row.mnemonic == 'cvtss2sd':
            number = struct.unpack('<f', (value & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
            upper = cpu.value(row.operands[0], row) >> 64
            result = struct.pack('<dQ', number, upper)
        else:
            numbers = struct.unpack('<2d', value.to_bytes(16, 'little'))
            result = struct.pack('<2f', *numbers)+bytes(8)
        cpu.store(row.operands[0], row, int.from_bytes(result, 'little'))
    def compare(row):
        a, b = (struct.unpack('<f', (cpu.value(op, row) & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
                for op in row.operands)
        cpu.f.update(z=a == b, c=a < b, s=False, o=False)
    def imported(site, label, returned):
        argument = struct.unpack('<f', (cpu.get('xmm0') & 0xFFFFFFFF).to_bytes(4, 'little'))[0]
        events.append(dict(site=hex(site), boundary=label, argument=argument,
                           explicit_return_fixture=f32(returned)))
        cpu.put('xmm0', int.from_bytes(struct.pack('<f', returned), 'little'))
    for row in ROWS:
        if row.mnemonic in ('addss', 'subss', 'mulss', 'divss', 'divps', 'xorps', 'andps'):
            modeled[row.address] = lambda row=row: arithmetic(row)
        elif row.mnemonic in ('cvtdq2ps', 'cvtss2sd', 'cvtpd2ps'):
            modeled[row.address] = lambda row=row: convert(row)
        elif row.mnemonic in ('comiss', 'ucomiss'):
            modeled[row.address] = lambda row=row: compare(row)
        elif row.mnemonic == 'jp':
            # 本探针只生成有限值；JP对应的原UCOMISS不会设置PF。
            modeled[row.address] = lambda: None
        elif row.mnemonic == 'shufps':
            if row.op_str != 'xmm1, xmm1, 0':
                raise ValueError(('未建模shuffle', row.op_str))
            modeled[row.address] = lambda: cpu.put('xmm1',
                (cpu.get('xmm1') & 0xFFFFFFFF)*sum(1 << (32*index) for index in range(4)))
    for site, label, value in zip((0x10E15D8, 0x10E161D, 0x10E1649, 0x2E25AD2),
            ('4eb1e68-axis', '4eb1fa0-half-angle', '4eb1fb0-half-angle', '4eb1e68-product'), returns):
        modeled[site] = lambda site=site, label=label, value=value: imported(site, label, value)
    identity = OUTPUT+0xF0000
    put_bytes(cpu, identity, struct.pack('<4f', 0., 0., 0., 1.))
    modeled[0x2106DD9] = lambda: put_bytes(cpu, cpu.get('rcx'), bytes(16))
    for site in (0x2106DF6, 0x2106E05):
        modeled[site] = lambda: cpu.put('rax', identity)
    for site in (0x2E25B55, 0x2E25B90):
        modeled[site] = lambda: cpu.put('rax', OUTPUT+0xF1000)
    for site in (0x2E25B86, 0x2E25BB7):
        modeled[site] = lambda: None
    return modeled, events


def probe(root, angle, returns, *, base=None, valid=True, old=0, existing=True):
    root = tuple(map(f32, root))
    returns = tuple(map(f32, returns))
    cpu = CPU(b'')
    frame, output = OUTPUT+0x10000, OUTPUT+0x20000
    node, result, action, vector = (OUTPUT+at for at in (0x30000, 0x40000, 0x50000, 0x60000))
    put_bytes(cpu, frame, struct.pack('<i3f4f', 2, 123., 456., 789., *root))
    modeled, events = fixture(cpu, returns)
    if base is None:
        cpu.reg.update(rdx=output, r8=frame, r9=angle & 0xFFFFFFFF)
        start = 0x2E25A00
    else:
        base = tuple(map(f32, base))
        cpu.write(node+0x30, action if existing else 0, 8)
        info = info_bytes(entity(0x7E00000000000007, parent=0x7F00000000000001, rotation=base))
        struct.pack_into('<i4f', info, 0x4C, old, .5, -.5, .5, -.5)
        put_bytes(cpu, node+0x38, info)
        put_bytes(cpu, action+8, info)
        cpu.write(result, 803 if valid else 0, 4)
        cpu.write(result+0xC, angle & 0xFFFFFFFF, 4)
        cpu.write(result+0x10, int(valid), 1)
        cpu.write(vector+8, output, 8)
        cpu.write(vector+0x10, output+0xA8, 8)
        cpu.write(cpu.get('rsp')+0x28, vector, 8)
        cpu.reg.update(rdx=node, r8=result, r9=frame)
        start = 0x2E25B00
    sites = interpreted(cpu, start, modeled)
    updated = base is None or valid or old != 0
    axis = placement._rotate(root, (0., 0., 1.))
    expected_events = []
    expected_world = None
    if updated:
        expected_events.append(('4eb1e68-axis', sum(value*value for value in axis)))
        if abs(returns[0]) <= f32(.000001):
            delta = (0., 0., 0., 1.)
        else:
            half_angle = f32(f32(f32(float(angle))*f32(3.1415927410125732))/180.)*.5
            expected_events.extend((('4eb1fa0-half-angle', half_angle),
                                    ('4eb1fb0-half-angle', half_angle)))
            delta = (*(value*returns[1]/returns[0] for value in axis), returns[2])
        product = placement._rotation_product(delta, root)
        if sum(value*value for value in product) != 0:
            expected_events.append(('4eb1e68-product', sum(value*value for value in product)))
            expected_world = tuple(value/returns[3] for value in product)
        else:
            expected_world = product
    if len(events) != len(expected_events) or any(
            event['boundary'] != label or abs(event['argument']-value) > .00003*max(1., abs(value))
            for event, (label, value) in zip(events, expected_events)):
        raise ValueError(('原数学导入实参链不符', root, angle, returns, events, expected_events))
    actual = None
    if base is None:
        actual = struct.unpack('<4f', cpu.bytes(output, 16))
        expected = expected_world
        if cpu.get('rax') != output:
            raise ValueError('原世界姿态返回地址不符')
    elif updated:
        target = action if existing else output
        if not existing and (cpu.read(vector+8, 8) != output+0xA8
                or cpu.read(target, 8) != 0x7E00000000000007 or cpu.read(target+0x78, 4) != 4):
            raise ValueError('原自动生成融合动作字段不符')
        if cpu.read(target+0x54, 4) != (803 if valid else 0) or cpu.read(target+0xA0, 1) != 1:
            raise ValueError('原融合模板/更新标志不符')
        actual = struct.unpack('<4f', cpu.bytes(target+0x58, 16))
        norm = sum(value*value for value in base)
        inverse = (*(-value/norm for value in base[:3]), base[3]/norm)
        expected = placement._rotation_product(inverse, expected_world)
    else:
        expected = None
        if cpu.read(vector+8, 8) != output or cpu.read(action+0xA0, 1):
            raise ValueError('无新旧融合时不应创建更新')
    if actual is not None and any(abs(a-b) > .00003*max(1., abs(b)) for a, b in zip(actual, expected)):
        raise ValueError(('原世界到相对姿态不符', root, angle, returns, base, actual, expected))
    return dict(root_quaternion=root, degrees=angle, imported_return_fixtures=returns,
                base_quaternion=base, merge_valid=valid, old_template=old, existing_action=existing,
                updated=updated, output_quaternion=actual, world_reference=expected_world,
                imported_calls=events, modeled_sites=sites, interpreted_instructions=cpu.steps)


if __name__ == '__main__':
    half = sqrt(.5)
    roots = [(0., 0., 0., 1.), (0., 0., half, half), (half, 0., 0., half),
             (.5, .5, .5, .5), (1., 1., 1., 1.), (0., 0., 0., 0.)]
    angles = (-360, -135, 0, 45, 90, 180, 270, 360)
    fixtures = [(2., .25, .8, 1.5), (.5, -.75, -.3, .7),
                (.0000005, .25, .8, 1.5), (2., 0., 0., 1.5),
                (-2., .25, .8, 1.5), (-.000001, .25, .8, 1.5),
                (.0000010001, .25, .8, 1.5)]
    worlds = [probe(root, angle, values) for root in roots for angle in angles for values in fixtures]
    chained = [probe(root, angle, fixtures[index], base=base, valid=valid, old=old, existing=existing)
               for root in roots for angle in (-135, 0, 90, 270)
               for index in range(2) for base in ((0., 0., 0., 1.), (.5, -.5, .5, .5), (1., 1., 1., 1.))
               for valid, old in ((True, 0), (True, 802), (False, 802), (False, 0))
               for existing in (False, True)]
    output = Path(__file__).with_name('villa_world_merge_rotation_contract_20261202.json')
    report = dict(schema='villa-world-merge-rotation-contract-v1', as_of='2026-12-02',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        functions=EVIDENCE, copy_leaf=dict(range=['0x2e4ed70', '0x2e4ee2c'], instructions=COPY_ROWS,
            historical_sha256=sha256(native.rd(0x2E4ED70, 0xBC)).hexdigest(),
            current_pe_sha256=sha256(native.PE.get_data(0x2E4ED70-native.IB, 0xBC)).hexdigest()),
        current_pe_constants=CONSTANTS, historical_import_thunks=THUNKS,
        native_world_probes=worlds, native_chained_probes=chained,
        observations=[
            '原2e25a00用附着根四元数旋转+Z得到轴，整数角度乘float32(pi)/180后交给轴角构造路径。',
            '轴角结果左乘根四元数，乘积四分量平方和非零时经4eb1e68返回值逐分量相除；零积直接保留。',
            '原10e1590将轴平方和传给4eb1e68；其返回值绝对值不大于float32(1e-6)时构造单位四元数。',
            '普通轴分支将半角分别传给4eb1fa0/4eb1fb0，前者返回值除轴边界返回值后乘轴XYZ，后者直接作为W。',
            '串联2e25b00后完整执行世界姿态到inverse(家具基础姿态)*世界姿态，覆盖复用动作和容量充足时自动生成type4更新动作。',
            '新融合失败但旧模板非零仍输出模板0；新旧均无融合时不调用世界姿态且不生成动作。'],
        limitations=[
            '四个导入调用的返回值均为显式fixture，故该证据确立参数和组合顺序，不识别sqrt/sin/cos或取整函数的身份及真实返回。',
            'SSE计算/比较/转换仅在记录站点为有限输入显式建模；不覆盖NaN/Inf和浮点异常。',
            '共享句柄构造、单位四元数指针和日志为fixture；动作容器仅覆盖已有容量的原分支，未执行扩容。',
            '历史text与当前受保护PE分别记录hash；没有启动游戏、调用官方服务或改动正式角色存档。'],
        production_behavior_changed=False)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if json.loads(output.read_bytes())['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('世界融合姿态producer读回不符')
    print(json.dumps(dict(report=str(output), world_probes=len(worlds), chained_probes=len(chained),
        max_steps=max(row['interpreted_instructions'] for row in worlds+chained)), ensure_ascii=False))
