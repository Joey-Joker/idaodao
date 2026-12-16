"""保存原左键事件、预览容器及原动作字段契约，供隔离输入验收使用。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
from static.mall.inspect_villa_entity_create_transform_20261130 import (
    current_vtable_evidence, function_evidence, native)
from static.mall.inspect_villa_building_resource_boundary_20261201 import window


def main():
    functions = [function_evidence(a) for a in (0x36E4EB0, 0x36E6220, 0x2E256F0,
        0x274A0E0, 0x3686150)]
    lookup = window(0x36D4090, 0x36D418A)
    asm = {r['address']: r['asm'] for f in functions+[lookup] for r in f['instructions']}
    checks = {
        '0x36e4eda': 'mov eax, dword ptr [rdx + 4]',
        '0x36e4edd': 'cmp eax, 1',
        '0x36e4ee6': 'mov eax, dword ptr [rdx + 8]',
        '0x36e4eeb': 'jne 0x36e4f87',
        '0x36e4ef1': 'mov eax, dword ptr [rdx + 0xc]',
        '0x36e4ef4': 'cmp eax, 1',
        '0x36e4f26': 'mov qword ptr [r14 + 0x88], rax',
        '0x36e4f87': 'cmp eax, 1',
        '0x36e4f8c': 'mov eax, dword ptr [rdx + 0xc]',
        '0x36e4f8f': 'cmp eax, 1',
        '0x36e4fc3': 'sub rdx, qword ptr [r14 + 0x88]',
        '0x36e4fe6': 'jbe 0x36e4f2d',
        '0x36e5084': 'cmp byte ptr [rdi + 0x81], 0',
        '0x36e517b': 'call 0x36dbce0',
        '0x36d4094': 'mov eax, dword ptr [rcx + 0x20]',
        '0x36d40a0': 'mov r8, qword ptr [rcx + 0x28]',
        '0x36d40a6': 'mov r9d, dword ptr [rcx + 0x40]',
        '0x36d40ad': 'mov r10, qword ptr [rcx + 0x38]',
        '0x36d40c0': 'cmp r8, qword ptr [rcx]',
        '0x36d40c5': 'mov rcx, qword ptr [rcx + 0xb0]',
        '0x36d40df': 'add rcx, 0x10',
        '0x2e25717': 'mov qword ptr [rcx], rax',
        '0x2e2571d': 'mov dword ptr [rcx + 8], eax',
        '0x2e25777': 'mov qword ptr [rdi + 0x20], rax',
        '0x2e25786': 'mov dword ptr [rdi + 0x2c], eax',
        '0x2e2578c': 'mov dword ptr [rdi + 0x30], eax',
        '0x2e25792': 'mov dword ptr [rdi + 0x34], eax',
        '0x274a0fc': 'cmp eax, 2',
        '0x274a0ff': 'je 0x274a19b',
        '0x274a123': 'test eax, eax',
        '0x274a168': 'call 0x2748de0',
        '0x274a18d': 'call 0x2748de0',
        '0x274a19b': 'movzx eax, bp',
        '0x36861a2': 'xor r14d, r14d',
        '0x3686546': 'mov ecx, 2',
        '0x368654e': 'cmovne ecx, r14d',
    }
    for a, expected in checks.items():
        assert asm[a] == expected, (a, asm[a])
    table = current_vtable_evidence(0x57943A8, 8)
    assert table['entries'][1] == '0x36e4eb0'
    # 原时间差单位与点击阈值来自对应RIP常量，不以QA延时替代。
    constants = {}
    for address in (0x582FAA8, 0x582F6A8):
        constants[hex(address)] = struct.unpack('<d', native.rd(address, 8))[0]
    guards = (0x36E4EB0, 0x36E6220, 0x1511480, 0x36DCEA0, 0x36D1A00,
              0x36DBCE0, 0x36DAE10, 0x2E26110, 0x2E256F0, 0x274A0E0)
    result = dict(schema='villa-original-input-contract-v1', as_of='2026-12-03',
        producer=dict(path=str(Path(__file__)), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
        historical_dump_sha256=sha256(native.DUMP).hexdigest(), functions=functions,
        preview_lookup=lookup, plane_vtable=table, instruction_checks=checks,
        guard_addresses=[hex(a) for a in guards], click_constants=constants,
        source_correction=dict(warehouse_key_type=0, zero_quantity_key_type=2,
            prior_qa_parameters=[801, 40, 0, 2], warehouse_qa_parameters=[801, 0, 0, 0],
            note='此前QA将key类型2标为仓库不准确；类型0才经过原仓库数量查找。历史会话及冻结源保留。'),
        event=dict(kind_offset=4, kind_mouse=1, action_offset=8, press=0, release=1,
                   button_offset=12, left=1),
        limits=['此为原生事件边界契约；QA合成事件不证明实体鼠标或Flash前端派发。',
                '容器与字段由原指令定位；运行时仍需保留实际字节、真实线程及自然校验结果。'])
    path = Path(__file__).with_name('villa_native_input_contract_20261203.json')
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    assert json.loads(path.read_bytes())['producer']['sha256'] == sha256(Path(__file__).read_bytes()).hexdigest()
    print(json.dumps(dict(report=str(path), instruction_checks=len(checks), constants=constants)))


if __name__ == '__main__':
    main()
