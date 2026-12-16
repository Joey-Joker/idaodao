"""追溯71BB批量实体快照到创建记录，不推造底板布局。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native


if __name__ == '__main__':
    targets = (0x2E27230, 0x36D43C0, 0x36D5900, 0x36D6960, 0x36FC0D0, 0x3681510)
    windows = [function_evidence(target) for target in targets]
    registration_start, registration_end = 0x1D523FF, 0x1D52413
    registration_bytes = native.rd(registration_start, registration_end-registration_start)
    registration = [dict(address=hex(row.address), bytes=row.bytes.hex(),
        asm=(row.mnemonic+' '+row.op_str).rstrip())
        for row in native.MD.disasm(registration_bytes, registration_start)]
    if sum(len(bytes.fromhex(row['bytes'])) for row in registration) != len(registration_bytes):
        raise ValueError('71BB注册窗口解码不完整')
    asm = {row['address']: row['asm'] for window in windows for row in window['instructions']}
    asm.update({row['address']: row['asm'] for row in registration})
    checks = {
        '0x1d523ff': 'lea r8, [rip + 0x10d4e2a]',
        '0x1d52406': 'mov edx, 0x71bb',
        '0x1d5240e': 'call 0x1d507e0',
        '0x2e27236': 'lea rdi, [rcx + 4]',
        '0x2e2724b': 'call 0x36d43c0',
        '0x36d43df': 'add rcx, 0x98',
        '0x36d4417': 'call 0x36fc0d0',
        '0x36d441c': 'cmp dword ptr [rdi + 0xc], -1',
        '0x36d4425': 'call 0x36d5900',
        '0x36fc0e9': 'lea rax, [rdi + 0x2118c8]',
        '0x36fc0f0': 'mov r8d, 0x2118c8',
        '0x36fc105': 'jmp 0x40b0648',
        '0x36d5ee2': 'mov r12, qword ptr [r15 + 0x98]',
        '0x36d5f33': 'cmp dword ptr [r12 + 0x10], 0',
        '0x36d5f3f': 'lea r14, [r12 + 0x14]',
        '0x36d5f44': 'cmp esi, 0x7530',
        '0x36d5f6c': 'mov r9, qword ptr [r14 + 0xc]',
        '0x36d5f76': 'call 0x36d51e0',
        '0x36d5f7e': 'imul rdx, rax, 0x3a',
        '0x36d5f8c': 'call 0x36d6960',
        '0x36d60ba': 'add r14, 0x3a',
        '0x36d6a8f': 'mov qword ptr [r14], rbp',
        '0x36d6a92': 'mov eax, dword ptr [r15 + 8]',
        '0x36d6ad6': 'call 0x2962c40',
        '0x36d6ae2': 'call 0x3681510',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError(f'批量实体数据链变化: {address}: {asm[address]}')
    if registration_start+7+struct.unpack_from('<i', registration_bytes, 3)[0] != 0x2E27230:
        raise ValueError('71BB注册处理器不是已核实的2E27230')

    calls = []
    call_targets = {0x36D43C0, 0x36D5900, 0x36D6960, 0x36D4570}
    for region in native.MAP['regions']:
        code = native.DUMP[region['off']:region['off']+region['size']]
        at = 0
        while True:
            at = code.find(bytes([0xE8]), at)
            if at < 0:
                break
            if at+5 <= len(code):
                address = region['va']+at
                target = address+5+struct.unpack_from('<i', code, at+1)[0]
                if target in call_targets:
                    caller = function_evidence(address)
                    instruction = next((row for row in caller['instructions'] if row['address'] == hex(address)), None)
                    if instruction is not None and instruction['asm'] == f'call {target:#x}':
                        calls.append(dict(address=hex(address), target=hex(target),
                            caller_range=caller['range'], instruction=instruction))
            at += 1
    expected_calls = {('0x2e2724b', '0x36d43c0'), ('0x36d4425', '0x36d5900'),
                      ('0x2e272e4', '0x36d4570'), ('0x36d45ea', '0x36d6960'),
                      ('0x36d5f8c', '0x36d6960')}
    if {(row['address'], row['target']) for row in calls} != expected_calls:
        raise ValueError('映射转储内批量/增量创建直接调用集合变化')
    report = dict(schema='villa-batch-entity-source-contract-v1', as_of='2026-12-01',
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            historical_map=str(native.MAP_PATH), historical_map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest(),
            script_sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        exception_windows=windows, instruction_checks=len(checks),
        registration=dict(range=[hex(registration_start), hex(registration_end)], bytes=registration_bytes.hex(),
            instructions=registration, message='0x71bb', handler='0x2e27230'), direct_calls=calls,
        observed=[
            '71BB注册到2E27230；该处理器跳过本地解码结果首4字节后，将消息交给36D43C0。',
            '36D43C0将0x2118C8字节的已有解码记录加入manager+0x98队列；记录+0xC为-1时调用36D5900处理整批。',
            '36D5900读取队列记录+0x10的实体数量（最多30000）及+0x14的0x3A步长CREATE_ROW，原样送入与7211共用的36D6960。',
            '36D6960保留传入RID/模板，并通过2962C40复制父关系和位姿；此路径的输入来自网络快照，不是已证实的本地默认布局生成器。',
            '在已映射历史代码的已核实E8直接调用中，36D6960只有7211和71BB两条创建路径；间接调用不在此次枚举覆盖内。',
        ],
        unresolved=[
            '71BB记录的来源已确定，仍无501/509/510底板的原始服务端CREATE_ROW数值或默认模板1/5/6/7实体清单。',
            '异常表窗口2E27230和36FC0D0在当前PE中拆分；本报告只断言窗口内的数据流，不把窗口称为完整历史函数。',
            '历史代码与当前PE的哈希分别记录，未核实时进程；未启动游戏或访问官方服务。',
        ])
    output = Path(__file__).with_name('villa_batch_entity_source_contract_20261201.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf8')
    print(json.dumps(dict(output=str(output), windows=len(windows), instruction_checks=len(checks), direct_calls=len(calls)), ensure_ascii=False))
