"""核对7211/7213实体同步接收路径及客户端父子变换传播。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static import current_listen_static as native


directory = native.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
exceptions = sorted((native.IB+start, native.IB+end, unwind) for start, end, unwind in
    struct.iter_unpack('<III', native.PE.get_data(directory.VirtualAddress, directory.Size)))


def function_evidence(target):
    start, end, unwind = next(row for row in exceptions if row[0] <= target < row[1])
    historical = native.rd(start, end-start)
    instructions = [dict(address=hex(row.address), bytes=row.bytes.hex(),
        asm=(row.mnemonic+' '+row.op_str).rstrip()) for row in native.MD.disasm(historical, start)]
    if sum(len(bytes.fromhex(row['bytes'])) for row in instructions) != end-start:
        raise ValueError(f'incomplete instruction decode for {start:#x}..{end:#x}')
    current = native.PE.get_data(start-native.IB, end-start)
    if len(current) != end-start:
        raise ValueError(f'incomplete current PE bytes for {start:#x}..{end:#x}')
    return dict(query=hex(target), range=[hex(start), hex(end)], unwind_info_rva=hex(unwind),
        historical_sha256=sha256(historical).hexdigest(), current_pe_sha256=sha256(current).hexdigest(),
        historical_equals_current_pe=historical == current, instructions=instructions)


def current_vtable_evidence(address, slots):
    size = slots * 8
    table = native.PE.get_data(address-native.IB, size)
    col_pointer = struct.unpack('<Q', native.PE.get_data(address-native.IB-8, 8))[0]
    col = native.PE.get_data(col_pointer-native.IB, 24)
    signature, offset, cd_offset, type_rva, hierarchy_rva, self_rva = struct.unpack('<6I', col)
    name = native.PE.get_data(type_rva+16, 256).split(b'\0', 1)[0].decode('ascii')
    if signature != 1 or native.IB + self_rva != col_pointer:
        raise ValueError('invalid current PE complete object locator')
    return dict(address=hex(address), bytes=table.hex(), sha256=sha256(table).hexdigest(),
        entries=[hex(value) for value in struct.unpack(f'<{slots}Q', table)],
        complete_object_locator=dict(address=hex(col_pointer), bytes=col.hex(),
            sha256=sha256(col).hexdigest(), type_name=name, offset=offset, cd_offset=cd_offset,
            class_hierarchy_rva=hex(hierarchy_rva)))


if __name__ == '__main__':
    targets = (0x2E272A0, 0x2E27330, 0x2E273C0, 0x36D4570, 0x36D48F0, 0x36D4B20,
               0x36D5360, 0x36D51E0, 0x36D6960, 0x36D7EB0, 0x36D8730,
               0x36DBCE0, 0x1B17020, 0x1B172E0, 0x1B17320,
               0x36D0E80, 0x36D0450, 0x36DAE10)
    functions = [function_evidence(address) for address in targets]
    asm = {row['address']: row['asm'] for function in functions for row in function['instructions']}
    registration_start = 0x1D52387
    registration_bytes = native.rd(registration_start, 0x64)
    registration = [dict(address=hex(row.address), bytes=row.bytes.hex(),
        asm=(row.mnemonic+' '+row.op_str).rstrip())
        for row in native.MD.disasm(registration_bytes, registration_start)]
    if sum(len(bytes.fromhex(row['bytes'])) for row in registration) != len(registration_bytes):
        raise ValueError('incomplete entity message registration decode')
    registration_asm = {row['address']: row['asm'] for row in registration}
    create_copy_bytes = native.rd(0x2962C40, 0xA8)
    create_copy = [dict(address=hex(row.address), bytes=row.bytes.hex(),
        asm=(row.mnemonic+' '+row.op_str).rstrip())
        for row in native.MD.disasm(create_copy_bytes, 0x2962C40)]
    if sum(len(bytes.fromhex(row['bytes'])) for row in create_copy) != len(create_copy_bytes):
        raise ValueError('incomplete entity field-copy helper decode')
    copy_asm = {row['address']: row['asm'] for row in create_copy}

    checks = {
        '0x2e272e4': 'call 0x36d4570',
        '0x2e27374': 'call 0x36d48f0',
        '0x2e27404': 'call 0x36d4b20',
        '0x36d45b9': 'mov r14, qword ptr [rbx]',
        '0x36d45c2': 'call 0x36d5360',
        '0x36d45df': 'call 0x36d51e0',
        '0x36d45ea': 'call 0x36d6960',
        '0x36d45f5': 'add rbx, 0x3a',
        '0x36d4b7b': 'call 0x36d7eb0',
        '0x36d7f24': 'call 0x36d5360',
        '0x36d7fdf': 'subss xmm4, dword ptr [rbx + 0x2c]',
        '0x36d7ff1': 'subss xmm2, dword ptr [rbx + 0x30]',
        '0x36d8003': 'subss xmm3, dword ptr [rbx + 0x34]',
        '0x36d800e': 'movups xmm0, xmmword ptr [rdi + 0x14]',
        '0x36d8553': 'lea r8, [rbp - 4]',
        '0x36d8557': 'mov rdx, qword ptr [rbx]',
        '0x36d855d': 'call 0x36d8730',
        '0x36d8a99': 'call 0x36d8730',
        '0x36d8906': 'movss xmm4, dword ptr [r15 + 0xc]',
        '0x36d89b2': 'addss xmm8, dword ptr [r15 + 0x18]',
        '0x36d89f7': 'call 0x13f1d40',
        '0x36d8a27': 'movss dword ptr [r13 + 0x2c], xmm11',
        '0x36d8a39': 'movss dword ptr [r13 + 0x3c], xmm3',
        '0x36dbd14': 'call 0x36d0e80',
        '0x36dbf2f': 'call 0x1b17020',
        '0x36dbf8b': 'call 0x36dae10',
        '0x1b1708d': 'lea rax, [rip + 0x39aea04]',
        '0x1b17094': 'mov qword ptr [r15], rax',
        '0x1b17097': 'lea rbx, [r15 + 0xc0]',
        '0x1b172ff': 'call 0x36dae10',
        '0x1b1733f': 'call 0x36dae10',
        '0x36db13f': 'call 0x36d0e80',
        '0x36d0ec2': 'call 0x36d0450',
        '0x36d0d41': 'mov qword ptr [rbx + 0x28], rax',
        '0x36d0d3d': 'mov rax, qword ptr [rsi + 0x20]',
        '0x36db369': 'mov rax, qword ptr [r10 + 0x28]',
        '0x36db372': 'movss xmm2, dword ptr [r10 + 0x38]',
        '0x36db378': 'movss xmm0, dword ptr [r10 + 0x3c]',
        '0x36db384': 'movss xmm1, dword ptr [r10 + 0x34]',
        '0x36db39b': 'movups xmm0, xmmword ptr [r10 + 0x44]',
        '0x36db4cc': 'add r11, 0x3a',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError(f'entity path check failed at {address}: {asm[address]}')
    registrations = {
        '0x1d523af': 'lea r8, [rip + 0x10d4eea]',
        '0x1d523b6': 'mov edx, 0x7211',
        '0x1d523be': 'call 0x1d507e0',
        '0x1d523c3': 'lea r8, [rip + 0x10d4f66]',
        '0x1d523ca': 'mov edx, 0x7212',
        '0x1d523d7': 'lea r8, [rip + 0x10d4fe2]',
        '0x1d523de': 'mov edx, 0x7213',
    }
    for address, expected in registrations.items():
        if registration_asm[address] != expected:
            raise ValueError(f'message registration check failed at {address}')
    expected_handlers = {'0x1d523af': '0x2e272a0', '0x1d523c3': '0x2e27330',
                         '0x1d523d7': '0x2e273c0'}
    for site, expected in expected_handlers.items():
        lea = next(row for row in registration if row['address'] == site)
        displacement = struct.unpack('<i', bytes.fromhex(lea['bytes'])[3:7])[0]
        target = int(site, 16) + 7 + displacement
        if target != int(expected, 16):
            raise ValueError(f'message handler registration mismatch at {site}')
    copy_checks = {
        '0x2962c40': 'mov rax, qword ptr [rdx + 0xc]',
        '0x2962c44': 'mov qword ptr [rcx], rax',
        '0x2962c47': 'movss xmm0, dword ptr [rdx + 0x14]',
        '0x2962c56': 'movss dword ptr [rcx + 0xc], xmm0',
        '0x2962c65': 'mov eax, dword ptr [rdx + 0x20]',
        '0x2962c77': 'mov dword ptr [rcx + 0x1c], eax',
        '0x2962c7a': 'movss dword ptr [rcx + 0x20], xmm0',
    }
    for address, expected in copy_checks.items():
        if copy_asm[address] != expected:
            raise ValueError(f'entity field-copy check failed at {address}')
    auto_make_vtable = current_vtable_evidence(0x54C5A98, 8)
    if auto_make_vtable['complete_object_locator']['type_name'] != '.?AVQSCmdVillaAutoMakeEntity@@':
        raise ValueError('auto-make command vtable RTTI mismatch')
    if auto_make_vtable['entries'][0] != '0x1b17200' or auto_make_vtable['entries'][2:5] != [
            '0x1b172e0', '0x1b17320', '0x1b17360']:
        raise ValueError('auto-make command vtable slots changed')

    exe_bytes = native.EXE_PATH.read_bytes()
    dump_bytes = native.DUMP_PATH.read_bytes()
    map_bytes = native.MAP_PATH.read_bytes()
    report = dict(schema='villa-entity-create-transform-contract-v1', as_of='2026-11-30',
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(exe_bytes).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(dump_bytes).hexdigest(),
            dump_map_sha256=sha256(map_bytes).hexdigest()),
        message_registration=dict(range=[hex(registration_start), hex(registration_start+len(registration_bytes))],
            bytes=registration_bytes.hex(), instructions=registration,
            handlers={'0x7211':'0x2e272a0','0x7212':'0x2e27330','0x7213':'0x2e273c0'}),
        functions=functions, entity_create_field_copy=dict(address='0x2962c40', bytes=create_copy_bytes.hex(),
            sha256=sha256(create_copy_bytes).hexdigest(), instructions=create_copy),
        auto_make_command_vtable=auto_make_vtable,
        coordinate_frame_assessment=dict(status='inferred_not_confirmed', candidate='absolute scene-space XYZ',
            basis=['7213 supplies a target pose; 0x36d7eb0 subtracts the stored pose before constructing an update transform.',
                   '0x36d8730 applies that transform to the moved entity and recursively to child entity poses, writing transformed XYZ/quaternion values back.'],
            boundary='This supports shared scene-space coordinates for grouped movement; it does not establish the 7211 initial-create frame or the land/base entity anchor.'),
        record_parent_flow=dict(snapshot='0x36d0e80 -> 0x36d0450',
            snapshot_copy='source component+0x20 -> snapshot row+0x28',
            sender='0x36dae10 reads row+0x28 as CREATE_ROW.parent; XYZ from row+0x34/0x38/0x3c and quaternion from row+0x44',
            create_row_stride='0x3a',
            status='serializer preserves an existing edit-record parent value; the writer that originally supplies the component+0x20 value remains unresolved'),
        instruction_checks=checks,
        observations=[
            '消息注册把0x7211、0x7212、0x7213分别分派到新增、删除、移动处理器；0x7211逐条按0x3a字节读取记录。',
            '0x7211处理器先按RID查找实体、更新父子关联，再创建实体组件；字段复制叶函数将父RID、XYZ和四元数对应字节原样复制，接收器中未见地块偏移换算。',
            '0x7213按0x35字节读取移动记录，查找同一实体表并计算父对象移动差值；其子树路径调用0x36d8730，对子实体位置及四元数应用变换并写回。',
            '0x36dbce0在该操作分支创建RTTI为QSCmdVillaAutoMakeEntity的对象；其0x1b172e0/0x1b17320方法最终调用0x36dae10发送器。此处确认一个原生自动生成命令路径，但没有取得土地根实体变换。',
            '父子移动代码支持子实体使用共享场景坐标的推断，但静态路径尚未证实7211初始创建的坐标系；也未取得501/509底板实例或把71B6/72F6地块记录连接到实体父节点，根RID仍未知。'
        ],
        next_boundary=dict(outbound_71ad='0x36dae10', source_record_parent_field='record+0x28',
            auto_make_command='QSCmdVillaAutoMakeEntity; constructed by 0x36dbce0',
            remaining='追踪PlaceFurniture/自动生成状态如何写入实体组件parent+0x20及初始XYZ/quat；或取得对应原始7211实体记录。'),
        limits=[
            '历史转储与当前PE逐段独立留hash；当前PE异常表只提供取字节窗口，未证明两者运行时等价。',
            '静态分析，没有运行客户端或网络请求；未修改生产代码或正式角色存档。'
        ],
        validation=dict(exception_ranges=len(functions), raw_copy_bytes=len(create_copy_bytes),
            instruction_checks=len(checks)+len(registrations)+len(copy_checks), client_launched=False))
    output = Path(__file__).with_name('villa_entity_create_transform_contract_20261130.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), **report['validation']), ensure_ascii=False))
