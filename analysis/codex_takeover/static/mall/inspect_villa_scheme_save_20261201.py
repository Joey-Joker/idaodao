"""重建原方案保存/改名/查询消息与照片字段的离线证据。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM


if __name__ == '__main__':
    targets = (0x3688230, 0x3688340, 0x3688460, 0x3687EC0, 0x2E28820,
               0x3BA03E0, 0x3BA09D0, 0x3BA0DB0, 0x391A810)
    functions = [function_evidence(address) for address in targets]
    # 这两个窗口不含异常表；前者是完整叶解码器，后者含当前异常表拆开的热/冷分支。
    windows = []
    for start, end in ((0x391E630, 0x391E6B7), (0x2E289D0, 0x2E28AAE)):
        code = native.rd(start, end-start)
        instructions = [dict(address=hex(row.address), bytes=row.bytes.hex(),
            asm=(row.mnemonic+' '+row.op_str).rstrip()) for row in native.MD.disasm(code, start)]
        if sum(len(bytes.fromhex(row['bytes'])) for row in instructions) != end-start:
            raise ValueError(f'方案解码不完整: {start:#x}')
        current = native.PE.get_data(start-native.IB, end-start)
        windows.append(dict(range=[hex(start), hex(end)], historical_sha256=sha256(code).hexdigest(),
            current_pe_sha256=sha256(current).hexdigest(), historical_equals_current_pe=code == current,
            instructions=instructions))
    asm = {row['address']: row['asm'] for function in [*functions, *windows]
           for row in function['instructions']}
    checks = {
        '0x3688260': 'mov eax, dword ptr [rsi + 8]',
        '0x368826a': 'mov dword ptr [rsp + 0x24], eax',
        '0x368826e': 'mov dword ptr [rsp + 0x20], 0',
        '0x3688295': 'call 0xa41560',
        '0x36882aa': 'mov dword ptr [rsp + 0x28], eax',
        '0x36882b6': 'call 0x2e354b0',
        '0x368831c': 'mov edx, 0x728f',
        '0x3688321': 'call 0x1d4f150',
        '0x3688482': 'mov rax, qword ptr [rbx]',
        '0x3688489': 'mov qword ptr [rsp + 0x24], rax',
        '0x3688496': 'mov dword ptr [rsp + 0x20], 0',
        '0x36884a5': 'mov edx, 0x20',
        '0x36884ca': 'mov edx, 0x728b',
        '0x36884cf': 'call 0x1d4f150',
        '0x3687eff': 'mov dword ptr [rsp + 0x20], eax',
        '0x3687f03': 'mov dword ptr [rsp + 0x24], 1',
        '0x3687f0b': 'mov qword ptr [r11 - 0x60], rdx',
        '0x3687f0f': 'mov edx, 0x728d',
        '0x391e695': 'cmp eax, 0x1dfb0',
        '0x391e6a2': 'mov r8, rax',
        '0x391e6a5': 'lea rdx, [r10 + 4]',
        '0x391e6ac': 'jmp 0x38e8530',
        '0x2e2883f': 'mov rbx, qword ptr [rbx + 8]',
        '0x2e28850': 'jmp 0x3687ec0',
        '0x2e289fb': 'movsxd rbx, dword ptr [rcx + 8]',
        '0x2e28a10': 'cmp qword ptr [rcx], rbx',
        '0x2e28a40': 'mov edx, 0x7289',
        '0x2e28a60': 'jmp 0x3687ec0',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError(f'方案数据流变化: {address}: {asm[address]}')
    land = 0x7300000000000001
    desc = '临溪旧筑'.encode()+b'\0'
    photo = b'\xff\xd8\xff\xd9'
    client = struct.pack('>I', len(photo))+photo+struct.pack('>I', len(desc))+desc+struct.pack('>ii', 1795840000, 0)
    probes = []
    for mid, payload in (
            (0x728F, struct.pack('>iiiQ', 0, 3, 1, land)+client),
            (0x7290, struct.pack('>iiiiQQ', 0, 0, 4, 1, land, 4)),
            (0x728B, struct.pack('>iQ', 0, 4)+client),
            (0x728C, struct.pack('>iiQ', 0, 0, 4)),
            (0x728D, struct.pack('>ii4Q', 0, 4, 0, 0, 0, 4))):
        cpu = CPU(payload)
        cpu.reg.update(rdx=mid, r8=STREAM)
        status, count = cpu.run(0x3BAC610)
        if (status, count) != (0, len(payload)):
            raise ValueError(f'方案wire解码失败: {mid:#x}: {(status, count)}')
        probes.append(dict(mid=hex(mid), body_hex=payload.hex(), body_bytes=len(payload),
            decoder_status=status, consumed=count, output_first_u32=cpu.read(OUTPUT, 4)))
    report = dict(schema='villa-scheme-save-contract-v1', as_of='2026-12-01',
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            historical_map=str(native.MAP_PATH), historical_map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest(),
            script_sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        functions=functions, explicit_windows=windows, instruction_checks=len(checks), probes=probes,
        observed=[
            '728F ptype0携带iIdx、iLand_cnt、土地RID数组及stInfo；原发送者把槽位、当前选定土地集合、截图和名称放入这些字段。',
            '728B ptype0携带已有PID和stInfo；其原发送者清零照片/时间等字段、只复制名称。因此本地改名保留已保存照片/时间/布局。',
            '7290完整回复字段为iRet、iPtype、iIdx、iLand_cnt、土地RID数组、ullPid；ptype0客户端实际把iIdx读成32位PID并查当前方案表，不存在则重新查询7289，存在则查询728D。',
            '728C成功后按返回PID发送728D ptype0、count1；728A收到已有方案列表后可以一次查询最多10个PID。',
            'stPhoto是长度不超过122800的原始字节数组，之后交给通用原始字节读取器；不是EntityCreate结构。',
        ],
        local_interpretations=[
            '本地单地块方案按角色、ptype0和槽位分配PID=index+1；7290的iIdx按客户端消费方式返回该PID。',
            '单地块iPattern_type使用原一户形状0，detail_array引用实际捕获地块；详细家具XYZ/quat/父关系独立保存在本地方案布局，未声称这些QWORD含家具变换。',
            '方案列表保留中间空槽为0；空PID不发送详情，非零未知PID发明确失败。原服务器的空槽分配策略未取得。',
        ],
        limits=[
            '只接通一个本人当前地块的方案保存/查询/改名；多地块方案和方案应用尚未接入。',
            '未恢复模板1/5/6/7实际布局，没有把方案照片或描述表冒充空间数据。',
            '只离线解释历史代码并记录当前PE对比哈希，未启动游戏；UI最终验收仍由用户执行。',
        ])
    output = Path(__file__).with_name('villa_scheme_save_contract_20261201.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), functions=len(functions), windows=len(windows),
                         instruction_checks=len(checks), decoder_probes=len(probes)), ensure_ascii=False))
