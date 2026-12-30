"""解释原家具门槛属性注册和缺项初始化，不推导服务端自动授予时机。"""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import struct

from housing_villa_catalog import furniture, level_materials
from static.mall.emulate_empty_actor import CPU, OUTPUT, STACK
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_entity_create_transform_20261130 import current_vtable_evidence, function_evidence, native
from static.mall.inspect_villa_owned_level_flow_20261202 import run


HERE = Path(__file__).resolve().parent
REPORT = HERE/'villa_unlock_defaults_contract_20261203.json'
PROPERTY = OUTPUT+0x90000
PARENT = OUTPUT+0x91000
VECTOR = OUTPUT+0x92000
ROW = OUTPUT+0x93000
NAME = OUTPUT+0x94000
NAME_INFO = OUTPUT+0x94100
ALLOCATOR = OUTPUT+0x94200
NODE = OUTPUT+0x95000
ATTRIBUTE = OUTPUT+0x95100
ATTRIBUTE_VALUE = OUTPUT+0x95200
INT_VTABLE = 0x535F728
STRUCT_VTABLE = 0x535D7B0


def text_bytes(cpu, pointer, value):
    for index, byte in enumerate(value.encode('ascii')+bytes(1)):
        cpu.write(pointer+index, byte, 1)


def property_case(label, value, *, node_present=True, known_attribute=True):
    cpu = CPU(b'')
    entry_stack = STACK+0x80000
    cpu.write(entry_stack+0x38, ROW, 8)
    cpu.write(entry_stack+0x40, PARENT, 8)
    cpu.write(PARENT, STRUCT_VTABLE, 8)
    cpu.write(PARENT+0x50, VECTOR, 8)
    cpu.write(PARENT+0x58, VECTOR, 8)
    cpu.write(PARENT+0x60, VECTOR+8, 8)
    cpu.write(NAME_INFO+0x18, NAME, 8)
    cpu.write(NAME, 0x52081F8, 8)
    for offset in range(0x50):
        cpu.write(PROPERTY+offset, 0xA5, 1)
    binding_calls = []

    def allocate():
        assert cpu.get('edx') == 0x50 and cpu.get('r8d') == 4
        binding_calls.append(dict(kind='allocate', bytes=0x50, alignment=4))
        cpu.put('rax', PROPERTY)

    def field_name():
        assert cpu.get('rdx') == 0x52081F8
        binding_calls.append(dict(kind='name', value=native.string(cpu.get('rdx'))))
        cpu.put('rax', NAME)

    def default_double_to_single():
        number = struct.unpack('<d', (cpu.get('xmm1') & (2**64-1)).to_bytes(8, 'little'))[0]
        assert number == 0
        cpu.put('xmm0', int.from_bytes(struct.pack('<f', number), 'little'))

    def default_single_to_integer():
        number = struct.unpack('<f', cpu.bytes(cpu.get('rbx')+0x48, 4))[0]
        assert number == 0
        cpu.put('ecx', int(number))

    _, registration_sites = run(cpu, 0x489BBA8, stop=0x489BC98, fixtures={
        0x489BBB7: lambda: cpu.put('rax', NAME),
        0x489BBFA: field_name,
        0x70BF7F: lambda: cpu.put('rcx', ALLOCATOR),
        0x70BF92: allocate,
        0x70BB05: lambda: cpu.put('rax', NAME_INFO),
        0x70CE53: default_double_to_single,
    })
    assert cpu.read(PROPERTY, 8) == INT_VTABLE
    assert cpu.read(PROPERTY+0x28, 2) == 0x54
    assert cpu.read(PROPERTY+0x2A, 2) == 4
    assert cpu.read(PROPERTY+0x48, 4) == 0
    assert cpu.read(PARENT+0x58, 8) == VECTOR+8
    assert cpu.read(VECTOR, 8) == PROPERTY
    assert cpu.read(PROPERTY+0x30, 8) == PARENT
    registration_steps = cpu.steps
    before = bytes([0xA5])*0x190
    for offset, byte in enumerate(before):
        cpu.write(ROW+offset, byte, 1)
    cpu.write(PARENT+0x20, 0x5207FE8, 8)
    cpu.put('rcx', PARENT)
    cpu.put('rdx', NODE if node_present else 0)
    cpu.put('r8', ROW)
    cpu.put('r9d', 0)
    lookup_calls = []
    conversion_calls = []
    if value is not None:
        cpu.write(NODE+0x40, ATTRIBUTE, 8)
        text_bytes(cpu, ATTRIBUTE_VALUE+0x100, 'iOther')
        cpu.write(ATTRIBUTE, 0x52081F8 if known_attribute else ATTRIBUTE_VALUE+0x100, 8)
        text_bytes(cpu, ATTRIBUTE_VALUE, value)
        cpu.write(ATTRIBUTE+8, ATTRIBUTE_VALUE, 8)

    def description_string():
        # Only the diagnostic label is modeled; no field data is initialized here.
        target = cpu.get('rcx')
        cpu.write(target, 0, 8)
        cpu.write(target+8, 0, 8)
        cpu.write(target+15, 15, 1)
        cpu.put('rax', target)

    def lookup_property():
        pointer = cpu.get('rdx')
        key = cpu.bytes(pointer, 16).split(bytes(1), 1)[0].decode('ascii')
        lookup_calls.append(key)
        cpu.put('rax', PROPERTY if key == 'iUnlockInfo' else 0)

    def integer_conversion():
        assert cpu.get('rcx') == ATTRIBUTE_VALUE
        raw = cpu.bytes(ATTRIBUTE_VALUE, len(value)+1).split(bytes(1), 1)[0].decode('ascii')
        number = int(raw)
        assert -(2**31) <= number < 2**31
        conversion_calls.append(dict(input=raw, result=number))
        cpu.put('eax', number)

    _, reader_sites = run(cpu, 0x710E30, fixtures={
        0x710E9C: description_string,
        0x710FB9: lookup_property,
        0x70E037: integer_conversion,
        0x70DEC2: default_single_to_integer,
    })
    expected = (int(value) if known_attribute and value is not None else 0) if node_present else 0xA5A5A5A5
    actual = cpu.read(ROW+0x54, 4)
    assert actual == expected & 0xFFFFFFFF, (label, actual, expected)
    after = cpu.bytes(ROW, len(before))
    assert after[:0x54] == before[:0x54] and after[0x58:] == before[0x58:]
    assert cpu.get('rax') == (NODE if node_present else 0)
    assert len(conversion_calls) == int(node_present and value is not None and known_attribute)
    return dict(label=label, node_present=node_present, attribute=value, known_attribute=known_attribute,
                registration=dict(offset=0x54, bytes=4, default_bits=cpu.read(PROPERTY+0x48, 4),
                                  original_parent_inserted=True, steps=registration_steps),
                poisoned_row_before=before[0x54:0x58].hex(), result_unsigned=actual,
                result_signed=actual-2**32 if actual & 2**31 else actual,
                adjacent_bytes_unchanged=True, property_lookups=lookup_calls,
                external_bindings=binding_calls, integer_conversions=conversion_calls,
                original_reader_steps=cpu.steps-registration_steps,
                registration_modeled_sites=[hex(site) for site in registration_sites],
                reader_modeled_sites=[hex(site) for site in reader_sites])


def main():
    assert native.string(0x52081F8) == 'iUnlockInfo'
    assert native.string(0x5207FE8) == 'BuildingEntityCfg'
    cases = [property_case('missing-field', None),
             property_case('unrelated-attribute', '7', known_attribute=False),
             property_case('explicit-zero', '0'), property_case('explicit-one', '1'),
             property_case('explicit-level20', '20'), property_case('explicit-negative-control', '-1'),
             property_case('null-node-control', None, node_present=False)]
    catalog = furniture()
    missing = sorted(tid for tid in level_materials() if 'iUnlockInfo' not in catalog[tid])
    assert len(missing) == 10
    thresholds = Counter(int(catalog[tid]['iUnlockInfo']) if 'iUnlockInfo' in catalog[tid] else 0
                         for tid in level_materials())
    source_paths = [Path(__file__).resolve(), HERE/'villa_furniture_original_20261128.json',
                    HERE/'villa_unlock_receivers_contract_20261203.json', native.EXE_PATH,
                    native.DUMP_PATH, native.MAP_PATH]
    windows = [window(start, end) for start, end in (
        (0x489BBA8, 0x489BC98), (0x70CE50, 0x70CE5F), (0x70DEB0, 0x70DECF),
        (0x711340, 0x711360), (0x711360, 0x711381), (0x72A060, 0x72A068),
        (0x70E000, 0x70E04E))]
    functions = [function_evidence(at) for at in (0x70BF50, 0x70BAD0, 0x70CB30,
        0x711230, 0x7111C0, 0x710E30)]
    vtables = [current_vtable_evidence(at, 82) for at in (INT_VTABLE, STRUCT_VTABLE)]
    assert [item['complete_object_locator']['type_name'] for item in vtables] == [
        '.?AVIntProperty@@', '.?AVStructProperty@@']
    report = dict(schema='villa-unlock-defaults-v1', as_of='2026-12-03', goal_status='active',
        cases=cases, case_count=len(cases), original_windows=windows, original_functions=functions,
        current_pe_vtables=vtables, absent_level_materials=[dict(tid=tid, row=catalog[tid], client_default=0)
                                                         for tid in missing],
        client_effective_threshold_counts=dict(sorted(thresholds.items())),
        findings=[
            '原BuildingEntityCfg注册把iUnlockInfo声明为偏移+0x54的4字节IntProperty，默认浮点槽为0。',
            '原StructProperty读取非空记录时先遍历属性调用默认初始化，再处理输入属性；缺失字段写0，显式值覆盖0。',
            '空记录指针直接返回且不初始化；不得把此控制案例当作有效但缺失字段的记录。',
            '原父属性登记、字段列表遍历和默认字段写入均执行；不是给最终记录直接填入推测默认值。',
            '175类等级制作原资源中缺失iUnlockInfo的10类在此客户端反射路径下默认0；这不单独证明服务端解锁时机。'
        ],
        boundaries=[
            '基于历史保存指令和当前PE元数据；未启动游戏，也未访问官方服务或正式角色档。',
            'Q名字串/名字池、单次分配、诊断字符串构造和属性名字查找为显式外部绑定。',
            '注册所需double到float与默认写入所需float到int转换在已检查指令地址建模，测试输入均为0。',
            '显式属性值的CRT十进制转换以测试整数建模；字段类型、偏移、默认初始化和覆盖逻辑执行原指令。',
            'StructProperty仅包含本次注册的一个原属性；字段vector预置1槽容量，不覆盖扩容、完整表加载和其他字段。',
            '客户端缺省值不是服务端获取/升级、无地皮权限或发放数量的规则，不据此自动授予家具。'
        ],
        sources=[dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest()) for path in source_paths],
        scope=dict(production_changed=[], game_started=False, production_role_saves_modified=False),
        next_action='结合原获取规则补接服务端等级解锁/资材来源；客户端缺省门槛已留证，仍不以7277调试入口代替公开功能。')
    REPORT.write_bytes((json.dumps(report, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    saved = json.loads(REPORT.read_bytes())
    assert saved['case_count'] == 7 and len(saved['absent_level_materials']) == 10
    print(json.dumps(dict(report=str(REPORT), sha256=sha256(REPORT.read_bytes()).hexdigest(),
                         cases=len(cases), missing_thresholds=len(missing),
                         client_thresholds=dict(sorted(thresholds.items()))), ensure_ascii=False))


if __name__ == '__main__':
    main()
