"""核对普通墙选择的原变体参数、所有权和交互状态转交。"""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_owned_level_flow_20261202 import run
from static.mall.inspect_villa_entity_create_transform_20261130 import (
    current_vtable_evidence, function_evidence, native)
from static.mall.inspect_villa_building_resource_boundary_20261201 import window


def main():
    functions = [function_evidence(va) for va in (0x3660920, 0x36611C0, 0x2749D90,
                 0x76AC00, 0x1A6A180, 0x36E4910, 0x1AB6A10, 0x36E5400, 0x36E4A40, 0x36DEAA0)]
    destruction = window(0x750D00, 0x750D8C)
    asm = {row['address']: row['asm'] for f in functions+[destruction] for row in f['instructions']}
    checks = {
        '0x3660c13': 'mov dword ptr [rsp + 0x78], eax',
        '0x3660c17': 'mov byte ptr [rbp - 0x79], 2',
        '0x3660c3f': 'mov dword ptr [rax + 8], 1',
        '0x3660c61': 'mov qword ptr [rax], rbx',
        '0x3660c74': 'mov r15b, 8',
        '0x3660c84': 'call 0x76ac00',
        '0x2749dd6': 'cmp rdx, 4',
        '0x2749dfd': 'lea rax, [rdx + 0x30]',
        '0x2749e59': 'mov dword ptr [rbx + 4], eax',
        '0x2749e5c': 'cmp eax, 2',
        '0x2749e80': 'mov word ptr [rbx], ax',
        '0x36611ee': 'cmp qword ptr [r14], rax',
        '0x3661238': 'lea rdi, [rax + 0xb8]',
        '0x36612c8': 'movups xmmword ptr [rbx], xmm0',
        '0x36612de': 'inc dword ptr [rax + 8]',
        '0x366134a': 'call 0x36e4910',
        '0x366134f': 'mov rcx, qword ptr [rdi + 0xc0]',
        '0x366136c': 'call qword ptr [rax + 0x10]',
        '0x750d1c': 'dec dword ptr [rax + 8]',
        '0x750d4b': 'call 0x76ab80',
        '0x750d50': 'mov edx, 0x18',
        '0x750d77': 'mov edx, 0x10',
        '0x36e542b': 'mov rdx, qword ptr [rax + 0x48]',
        '0x36e5431': 'cmp dword ptr [rdx + 4], ebx',
        '0x36e544d': 'mov rbp, qword ptr [rax + 0x28]',
        '0x36e54c1': 'mov edi, dword ptr [rax + 0x44]',
        '0x36e5519': 'mov rcx, qword ptr [r14 + 0x78]',
        '0x36e5522': 'call qword ptr [rax + 8]',
        '0x36e4a79': 'mov qword ptr [rbx], rax',
    }
    for address, expected in checks.items():
        assert asm[address] == expected, (address, expected, asm[address])
    assert native.string(0x578B640) == 'SWITCH_2_PLANE_MODEL'
    states = [current_vtable_evidence(va, 10) for va in (0x56B8350, 0x57943A8)]
    assert [table['complete_object_locator']['type_name'] for table in states] == [
        '.?AVPlaceSelectObject@@', '.?AVPlacePlaneModel@@']
    assert states[1]['entries'][3] == '0x36e5400'
    cases = []
    for template, fengshui in ((801, 40), (3021, 0)):
        cpu = CPU(b'')
        variant, key, vector, block, data = [OUTPUT+x for x in (0x100, 0x200, 0x1000, 0x2000, 0x3000)]
        values = [template, fengshui, 0, 2]
        cpu.write(variant, block, 8)
        cpu.write(variant+15, 8, 1)
        cpu.write(block, vector, 8)
        cpu.write(block+8, 1, 4)
        for offset, value in ((0, data), (8, data+64), (16, data+64)):
            cpu.write(vector+offset, value, 8)
        for index, value in enumerate(values):
            cpu.write(data+index*16, value, 4)
            cpu.write(data+index*16+15, 2, 1)
        cpu.put('rcx', key)
        cpu.put('rdx', variant)
        result, modeled = run(cpu, 0x2749D90)
        observed = dict(template=cpu.read(key, 2), source_type=cpu.read(key+4, 4))
        assert observed == dict(template=template, source_type=2) and not modeled
        cases.append(dict(values=values, native_key=observed, instructions=cpu.steps,
                          modeled_calls=modeled, return_eax32=hex(result[0])))
    path = Path(__file__).with_name('villa_preview_entry_contract_20261203.json')
    report = dict(schema='villa-original-preview-entry-v1', as_of='2026-12-03',
        producer=dict(path=str(Path(__file__)), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        identity=dict(exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            historical_map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        functions=functions, variant_destruction=destruction, instruction_checks=checks,
        state_vtables=states,
        original_key_interpretation=cases, guard_addresses=[hex(x) for x in
            (0x1A6A180, 0x714900, 0x714CA0, 0x76AC00, 0x750D00, 0x2749D90, 0x36611C0, 0x36E4910,
             0x1AB6A10, 0x36E5400)],
        event=dict(command='SWITCH_2_PLANE_MODEL', parameters=['entityId:int', 'fengshuiValue:int',
            'clientObjectId:int', 'buildingEntityType:int'], variant_tag=8, integer_tag=2,
            shared_block_bytes=16, vector_bytes=24, element_bytes=16, warehouse_type=2),
        limits=['只解释原生参数与所有权；没有执行预览状态切换或声称原UI/画面验收。',
                '历史解密字节和当前PE身份独立记录；执行仍须校验当前运行入口。'])
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    readback = json.loads(path.read_bytes())
    assert readback['producer']['sha256'] == sha256(Path(__file__).read_bytes()).hexdigest()
    print(json.dumps(dict(report=str(path), instruction_checks=len(checks), key_cases=cases), ensure_ascii=False))


if __name__ == '__main__':
    main()
