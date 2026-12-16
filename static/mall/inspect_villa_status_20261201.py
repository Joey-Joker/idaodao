"""保存原家具状态字段及请求、回执、独立同步、入场数组的离线解码证据。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from capstone.x86 import X86_OP_MEM, X86_REG_RIP
from static import current_listen_static as native
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from housing_placement_protocol import EntityCreate, ENTITY_ADD, entity_update
import housing_villa_status as wire


if __name__ == '__main__':
    windows = [window(start, end) for start, end in (
        (0x3BB3060, 0x3BB313B), (0x3BB3140, 0x3BB323E),
        (0x3914A20, 0x3914A5B), (0x3914A60, 0x3914B57),
        (0x3914870, 0x3914944), (0x3914950, 0x39149D3),
        (0x3915D70, 0x3915E79), (0x3BB9520, 0x3BB960D),
        (0x3BB8714, 0x3BB8719))]
    asm = {row['address']: row['asm'] for item in windows for row in item['instructions']}
    checks = {
        '0x3bb3118': 'call 0x38e8430',
        '0x3bb3121': 'lea rcx, [r10 + 0x10]',
        '0x3bb312c': 'jmp 0x3914a20',
        '0x3914a30': 'call 0x38e8430',
        '0x3914a40': 'call 0x39147d0',
        '0x3914a49': 'lea rcx, [r11 + 0xc]',
        '0x3914a51': 'jmp 0x38f4dd0',
        '0x3914884': 'movzx eax, byte ptr [rcx]',
        '0x39148bb': 'movzx eax, byte ptr [rsi + 1]',
        '0x39148e3': 'movzx eax, byte ptr [rsi + 2]',
        '0x391490b': 'movzx eax, byte ptr [rsi + 3]',
        '0x3914964': 'mov eax, dword ptr [rcx]',
        '0x391499a': 'movzx eax, byte ptr [rsi + 4]',
        '0x3bb9590': 'cmp eax, 0x3e8',
        '0x3bb95b7': 'imul rbx, rax, 0x11',
        '0x3bb8714': 'call 0x3914a20',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError((address, expected, asm[address]))
    labels = []
    for item in windows:
        for row in item['instructions']:
            ins = next(native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16)))
            for operand in ins.operands:
                if operand.type == X86_OP_MEM and operand.mem.base == X86_REG_RIP:
                    address = ins.address+ins.size+operand.mem.disp
                    name = native.string(address)
                    if name and name.startswith('['):
                        labels.append(dict(instruction=hex(ins.address), address=hex(address), name=name))
    required = {'[ullEntity_rid]', '[stNew_status]', '[stLight]', '[stRotate]', '[bRed]',
                '[bGreen]', '[bBlue]', '[bLight]', '[iRotate_speed]', '[bRotate_direction]'}
    if not required <= {row['name'] for row in labels}:
        raise ValueError(('原状态字段名不全', required-{row['name'] for row in labels}))
    probes = []
    for speed, direction, color in ((0, 0, bytes(4)), (45, 1, bytes((66, 120, 200, 155))),
            (-2**31, 255, bytes((255, 0, 255, 0))), (2**31-1, 1, bytes((1, 2, 3, 4)))):
        rid = 0x7E00000000000001
        body = struct.pack('>iiQQ4siB', 72, 9, rid, rid, color, speed, direction)
        cpu = CPU(body); cpu.reg.update(rdx=0x71B7, r8=STREAM)
        result = cpu.run(0x3BB73C0)
        expected = (72, 9, rid, rid, color, speed, direction)
        actual = struct.unpack('<iiQQ4siB', cpu.bytes(OUTPUT, 33))
        if result != (0, len(body)) or actual != expected:
            raise ValueError(('原状态请求字段', result, actual))
        probes.append(dict(mid='0x71b7', body=body.hex(), result=result, speed=speed, direction=direction))
        reply = struct.pack('>iiiQ', 72, 10, 0, rid)
        cpu = CPU(reply); cpu.reg.update(rdx=0x71B8, r8=STREAM)
        result = cpu.run(0x3BB73C0)
        if result != (0, len(reply)) or struct.unpack('<iiiQ', cpu.bytes(OUTPUT, 20)) != (72, 10, 0, rid):
            raise ValueError(('原状态回执字段', result))
        probes.append(dict(mid='0x71b8', body=reply.hex(), result=result))
        status = (rid, color, speed, direction)
        sync = wire.sync((status,))
        cpu = CPU(sync[12:]); cpu.reg.update(rdx=0x7214, r8=STREAM)
        result = cpu.run(0x3BBA900)
        if (result != (0, len(sync)-12) or cpu.read(OUTPUT, 4) != 1
                or struct.unpack('<Q4siB', cpu.bytes(OUTPUT+4, 17)) != status):
            raise ValueError(('原独立状态同步', result))
        probes.append(dict(mid='0x7214', body=sync[12:].hex(), result=result))
        entity = EntityCreate(rid, 3021, 0x7300000000000001,
            (86400., 316800., 50117.375), (0., 0., 0., 1.), 3, 10, 0, 0, 0, color)
        packet = entity_update(ENTITY_ADD, (entity,), statuses=(status,))
        cpu = CPU(packet[12:]); cpu.reg.update(rdx=0x7211, r8=STREAM)
        result = cpu.run(0x3BBA900)
        if (result != (0, len(packet)-12) or cpu.read(OUTPUT+0x14FF8, 4) != 1
                or struct.unpack('<Q4siB', cpu.bytes(OUTPUT+0x14FFC, 17)) != status):
            raise ValueError(('原入场第三状态数组', result))
        probes.append(dict(mid='0x7211', body=packet[12:].hex(), result=result,
            native_status_count_offset='0x14ff8', native_status_array_offset='0x14ffc'))
    capacities = []
    row = struct.pack('>Q4siB', 0x7E00000000000001, bytes((10, 20, 30, 40)), 60, 1)
    for count in (0, 1, 1000, 1001):
        payload = struct.pack('>i', count)+row*count
        cpu = CPU(payload); cpu.reg.update(rdx=0x7214, r8=STREAM)
        result = cpu.run(0x3BBA900)
        if count <= 1000 and result != (0, len(payload)) or count > 1000 and result[0] == 0:
            raise ValueError(('原状态数组容量', count, result))
        capacities.append(dict(count=count, body_bytes=len(payload), result=result, interpreted_instructions=cpu.steps))
    output = Path(__file__).with_name('villa_status_contract_20261201.json')
    report = dict(schema='villa-status-contract-v1', as_of='2026-12-01',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            dump_map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        windows=windows, instruction_checks=checks, original_labels=labels,
        native_packet_probes=probes, native_capacity_probes=capacities,
        confirmed=['71B7为两个i32操作号、外层u64目标编号和17字节stNew_status，总body33字节；71B8回执为3i32/u64，20字节。',
            '17字节状态为内层u64物件编号、bRed/bGreen/bBlue/bLight四u8、iRotate_speed:i32和bRotate_direction:u8。',
            '7214为至多1000条状态的独立同步；7211的第三数组也是同一17字节记录，原解码内存计数/数组位置分别为+14ff8/+14ffc。'],
        implementation_choices=['请求内外目标RID必须一致为本地输入校验，不声称已恢复原服的零RID或不同RID兼容规则。',
            '颜色唯一持久来源为原EntityCreate.color；新增statuses只存RID、速度、方向，发送时重组完整原状态。',
            '速度和方向保持原i32/u8字段范围，没有编造未确证的速度单位、业务上下限或方向枚举。'],
        limits=['CPU探针只解释保留指令，不启动游戏；历史指令与当前PE独立留hash，不声称实时等价。',
            '本轮未观察真实UI是否发出71B7、灯光/旋转的实际视觉效果、速度单位及具体方向含义；最终原客户端画面验收仍待用户执行。',
            '完整状态保存和原解码器消费不等于已完成自动融合或池塘/边界业务。'],
        scope=dict(offline_only=True, game_client_started=False, official_services_contacted=False,
                   production_role_saves_modified=False))
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    if json.loads(output.read_bytes())['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('状态报告脚本身份不一致')
    print(json.dumps(dict(report=str(output), instruction_checks=len(checks), native_packet_probes=len(probes),
                         native_capacity_probes=len(capacities)), ensure_ascii=False))
