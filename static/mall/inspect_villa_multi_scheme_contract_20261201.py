"""复核共建方案形状枚举、地块计数及多地块原消息边界。"""
from hashlib import sha256
from compression import zstd
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM


if __name__ == '__main__':
    geometry_path = Path(__file__).with_name('villa_union_geometry_contract_20261128.json')
    geometry = json.loads(geometry_path.read_bytes())
    table = geometry['tables']['VillaUnionBuildTypeTable']
    with (native.ROOT / 'SFC/TableBin.sfc').open('rb') as stream:
        stream.seek(table['entry_offset'])
        compressed = stream.read(struct.unpack('<I', stream.read(4))[0])
    if sha256(compressed).hexdigest() != table['compressed_sha256'] or sha256(zstd.decompress(compressed)).hexdigest() != table['decoded_sha256']:
        raise ValueError('原共建槽位形状SFC成员发生变化')
    enum_start, enum_end = 0x4804C48, 0x4804ED9
    enum_bytes = native.rd(enum_start, enum_end-enum_start)
    enum_instructions = list(native.MD.disasm(enum_bytes, enum_start))
    if sum(row.size for row in enum_instructions) != len(enum_bytes):
        raise ValueError('共建枚举注册窗口解码不完整')
    names = {}
    enum_checks = []
    for i, row in enumerate(enum_instructions):
        if row.mnemonic == 'call' and row.op_str == '0x70f390':
            name, value, receiver = enum_instructions[i-3:i]
            if name.mnemonic != 'lea' or not name.op_str.startswith('r8, [rip'):
                raise ValueError('共建枚举注册名称参数变化')
            address = name.address+name.size+struct.unpack_from('<i', name.bytes, 3)[0]
            term = native.string(address)
            if value.mnemonic == 'xor' and value.op_str == 'edx, edx':
                number = 0
            elif value.mnemonic == 'mov' and value.op_str.startswith('edx, '):
                number = int(value.op_str.split(', ')[1], 0)
            else:
                raise ValueError('共建枚举注册数值参数变化')
            names[term] = number
            enum_checks.append(dict(site=hex(row.address), name_address=hex(address), name=term, value=number))
    expected_names = {'E_VUBT_ONE', *(row['eType'] for row in geometry['tables']['VillaUnionBuildTypeTable']['rows'])}
    if names.keys() != expected_names or set(names.values()) != set(range(17)):
        raise ValueError('原共建形状枚举集合变化')
    counts = {}
    for value in (*range(17), 17, 0xffffffff):
        cpu = CPU(b'')
        cpu.reg.update(rdx=value)
        result, consumed = cpu.run(0x36872D0)
        expected = 1 if value == 0 else 2 if value <= 2 else 3 if value <= 8 else 4 if value <= 14 else 5 if value <= 16 else 0
        if (result, consumed) != (expected, 0):
            raise ValueError(f'原形状地块计数变化: {value}: {(result, consumed)}')
        counts[str(value)] = result
    leaf_start, leaf_end = 0x36872D0, 0x368730C
    leaf = native.rd(leaf_start, leaf_end-leaf_start)
    jump_table = native.rd(0x368730C, 17*4)
    patterns = [dict(pattern_type=names[row['eType']], name=row['eType'],
        slots=[int(value) for value in row['iSlotId'].split(';')],
        shared_slots=[int(value) for value in row['iShareSlotId'].split(';')])
        for row in geometry['tables']['VillaUnionBuildTypeTable']['rows']]
    if any(len(row['slots']) != counts[str(row['pattern_type'])] for row in patterns):
        raise ValueError('原形状表与原计数函数不一致')

    probes = []
    client = struct.pack('>II', 0, 1)+bytes(1)+struct.pack('>ii', 1795840000, 0)
    for count in (1, 2, 5, 11, 12):
        lands = tuple(0x7300000000000000+i for i in range(1, count+1))
        request = struct.pack('>iii', 0, 0, count)+struct.pack(f'>{count}Q', *lands)+client
        reply = struct.pack('>iiii', 0, 0, 1, count)+struct.pack(f'>{count}Q', *lands)+struct.pack('>Q', 1)
        for mid, payload in ((0x728F, request), (0x7290, reply)):
            cpu = CPU(payload)
            cpu.reg.update(rdx=mid, r8=STREAM)
            status, consumed = cpu.run(0x3BAC610)
            if count <= 11 and (status, consumed) != (0, len(payload)):
                raise ValueError(f'多地块方案原解码失败: {mid:#x} count{count}')
            if count == 12 and status == 0:
                raise ValueError('原地块数组上限发生变化')
            probes.append(dict(mid=hex(mid), land_count=count, status=status, consumed=consumed,
                body_bytes=len(payload), body_hex=payload.hex()))

    source = dict(schema='villa-union-shapes-original-v1',
        enum_sha256=sha256(enum_bytes).hexdigest(),
        table_sha256=geometry['tables']['VillaUnionBuildTypeTable']['decoded_sha256'],
        enums=names, patterns=patterns)
    source_path = Path(__file__).with_name('villa_union_shapes_original_20261201.json')
    source_path.write_text(json.dumps(source, ensure_ascii=False, indent=2)+chr(10), encoding='utf8')
    windows = [function_evidence(address) for address in
               (0x3685200, 0x36BD7D0, 0x3702860, 0x3686150, 0x3687F30)]
    asm = {row['address']: row['asm'] for window in windows for row in window['instructions']}
    checks = {
        '0x3685280': 'call 0x36d55f0',
        '0x3685462': 'mov r12d, dword ptr [rbp + 0x88]',
        '0x36bd9a6': 'mov edi, dword ptr [r14 + 0x60]',
        '0x36bd9d3': 'call 0x36872d0',
        '0x36bd9fa': 'mov edx, dword ptr [r14 + 0x60]',
        '0x37028b4': 'lea rdx, [rbx + 0x48]',
        '0x37028b8': 'call 0x3686150',
        '0x3686300': 'movzx ebx, word ptr [rdi - 2]',
        '0x368635e': 'movzx ebx, word ptr [rdi]',
        '0x3686366': 'mov dword ptr [rax], ebx',
        '0x368636f': 'movzx ecx, word ptr [rdi]',
        '0x3686372': 'add dword ptr [rax], ecx',
        '0x3688172': 'lea rcx, [rbx + 0x48]',
        '0x3688176': 'mov r8d, 0x1ff98',
        '0x368817f': 'call 0x40b0648',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError(f'方案形状/摘要消费链变化: {address}')
    report = dict(schema='villa-multi-scheme-contract-v1', as_of='2026-12-01',
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            historical_map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest(),
            script_sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        enum_window=dict(range=[hex(enum_start), hex(enum_end)], sha256=sha256(enum_bytes).hexdigest(),
            instructions=[dict(address=hex(row.address), bytes=row.bytes.hex(), asm=row.mnemonic+' '+row.op_str)
                          for row in enum_instructions], checks=enum_checks),
        count_leaf=dict(range=[hex(leaf_start), hex(leaf_end)], bytes=leaf.hex(),
            jump_table_address='0x368730c', jump_table_bytes=jump_table.hex(), counts=counts),
        exception_windows=windows, instruction_checks=len(checks), wire_probes=probes,
        extracted_source=dict(path=str(source_path), sha256=sha256(source_path.read_bytes()).hexdigest()),
        observed=[
            '原枚举注册直接确定ONE=0与16种多户形状=1..16；52条槽位组合逐项符合原计数函数的2..5地块数。',
            '原728F/7290地块数组最多11项；1/2/5/11项可完整解码，12项明确失败。正式共建持地人数仍为2..5。',
            'GetSchemeDetail的异步转换从已保存Pattern_info读取形状值，原36872D0据此输出land_count；形状值决定type_image路径。',
            '原3686150从家具摘要读取每条u16模板和u16数量；同模板的多条摘要累计到同一计数，可用于总量超过65535时分条表达。',
        ],
        unresolved=[
            'detail_array各QWORD仍未取得全部语义；本地多地块方案以实际土地RID列表作显式映射，不把它们当几何或默认模板实体。',
            '本报告不证明原服多地块家具库存归属、应用事务、底板或共建融合几何；未运行游戏。',
        ])
    output = Path(__file__).with_name('villa_multi_scheme_contract_20261201.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf8')
    print(json.dumps(dict(output=str(output), enums=len(names), patterns=len(patterns),
        count_probes=len(counts), wire_probes=len(probes), instruction_checks=len(checks),
        source_sha256=sha256(source_path.read_bytes()).hexdigest()), ensure_ascii=False))
