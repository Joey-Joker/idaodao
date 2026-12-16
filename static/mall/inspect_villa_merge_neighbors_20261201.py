"""从原布局尺寸表和保留邻居寻址指令核对融合步长，不猜测取整或层判定。"""
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_catalog as catalog
from static import current_listen_static as native
from capstone.x86 import X86_OP_MEM, X86_REG_RIP
from static.mall.decode_common_reward_ptt_20261112 import path_hash
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_entity_create_transform_20261130 import (
    current_vtable_evidence, function_evidence)

ROOT = Path(__file__).resolve().parents[4]
OUTPUT_PATH = Path(__file__).with_name('villa_merge_neighbors_contract_20261201.json')


if __name__ == '__main__':
    archive = ROOT/'SFC/TableBin.sfc'
    members = {}
    with archive.open('rb') as stream:
        header = stream.read(24)
        index_bytes = stream.read(struct.unpack_from('<I', header, 8)[0]*12)
        index = dict(struct.iter_unpack('<QI', index_bytes))
        for member in ('Data/Table/Home2/FurnitureItemTable.xml',
                       'Data/Table/BuildingEntity/PlaceObjectBrushTable.xml',
                       'Data/ClientTable/PlaceObjectConfig.xml'):
            offset = index[path_hash(member)]
            stream.seek(offset)
            packed = stream.read(struct.unpack('<I', stream.read(4))[0])
            data = zstd.decompress(packed)
            members[member] = dict(archive=str(archive), member=member, path_hash=hex(path_hash(member)),
                offset=offset, compressed_sha256=sha256(packed).hexdigest(),
                decoded_sha256=sha256(data).hexdigest(), decoded_bytes=len(data), raw=data)
    layout_member = 'Data/Table/Home2/FurnitureItemTable.xml'
    layout_rows = {}
    for attributes in re.findall(rb'<mItems ([^>]*mID="[0-9]+"[^>]*)>', members[layout_member]['raw']):
        row = {name.decode(): value.decode('utf-8') for name, value in
               re.findall(rb'([A-Za-z0-9_]+)="([^"]*)"', attributes)}
        tid = int(row['mID'])
        if tid in layout_rows:
            raise ValueError(('duplicate original layout', tid))
        layout_rows[tid] = row
    if len(layout_rows) != 1967:
        raise ValueError(('original layout row count', len(layout_rows)))
    brush_member = 'Data/Table/BuildingEntity/PlaceObjectBrushTable.xml'
    brushes = {}
    for attributes in re.findall(rb'<Brushes ([^>]*BrushId="[0-9]+"[^>]*)/>', members[brush_member]['raw']):
        row = {name.decode(): value.decode('utf-8') for name, value in
               re.findall(rb'([A-Za-z0-9_]+)="([^"]*)"', attributes)}
        brushes[int(row['BrushId'])] = row
    if len(brushes) != 17:
        raise ValueError(('original brush row count', len(brushes)))
    lua_path = Path(__file__).with_name('villa_water_grid_contract_20261128.json')
    lua_record = json.loads(lua_path.read_bytes())['lua']
    lua = lua_record['source']
    if sha256(lua.encode('utf-8')).hexdigest() != lua_record['decoded_sha256']:
        raise ValueError('original merge Lua identity mismatch')
    intersection = lua.split('intersectionMergedConfig =', 1)[1].split('intersectionTypeConfig', 1)[0]
    edge = lua.split('edgeMergedConfig =', 1)[1].split('edgeTypeConfig', 1)[0]
    base_ids = set()
    for section in (intersection, edge):
        base_ids.update(int(match[0]) for match in re.findall(
            re.escape('[')+'([0-9]+)'+re.escape(']')+' *= *'+re.escape('{')+'([^{}]*)'+re.escape('}'),
            ' '.join(section.split())))
    base_ids -= {1, 2}  # 水池逻辑类型走独立体素网格，不冒充普通家具编号。
    if len(base_ids) != 17:
        raise ValueError(('mergeable base types', sorted(base_ids)))
    binding_start, binding_end = 0x1CABD9A, 0x1CABDD4
    binding_bytes = native.rd(binding_start, binding_end-binding_start)
    binding_rows = list(native.MD.disasm(binding_bytes, binding_start))
    if sum(row.size for row in binding_rows) != len(binding_bytes):
        raise ValueError('incomplete table binding instruction window')
    binding_strings = []
    for row in binding_rows:
        for operand in row.operands:
            if operand.type == X86_OP_MEM and operand.mem.base == X86_REG_RIP:
                target = row.address+row.size+operand.mem.disp
                value = native.string(target)
                if value:
                    binding_strings.append(dict(address=hex(target), text=value))
    if binding_strings[0]['text'] != 'Data.Table.Home2.FurnitureItemTable':
        raise ValueError('layout table binding name changed')
    if binding_rows[-1].op_str != 'qword ptr [rbx + 0x1d68], rax':
        raise ValueError('layout table registry slot changed')
    binding_current = native.PE.get_data(binding_start-native.IB, len(binding_bytes))
    table_binding = dict(range=[hex(binding_start), hex(binding_end)],
        historical_sha256=sha256(binding_bytes).hexdigest(),
        current_pe_sha256=sha256(binding_current).hexdigest(),
        historical_equals_current_pe=binding_bytes == binding_current, referenced_strings=binding_strings,
        instructions=[dict(address=hex(row.address), bytes=row.bytes.hex(),
                           asm=(row.mnemonic+' '+row.op_str).rstrip()) for row in binding_rows])
    dimensions = []
    for tid in sorted(base_ids):
        furniture = catalog.furniture()[tid]
        layout = layout_rows[int(furniture['iLayoutId'])]
        size_x, size_y = float(layout['mSizeX']), float(layout['mSizeY'])
        if not size_x.is_integer() or not size_y.is_integer() or min(size_x, size_y) <= 0:
            raise ValueError(('merge layout dimensions', tid, layout))
        dimensions.append(dict(entity=tid, entity_name=furniture['szName'],
            entity_layout_id=int(furniture['iLayoutId']), brush=brushes[int(furniture['iBrushId'])],
            layout=layout, cached_step=int(size_x),
            projected_axis_distance_if_divisor_50=int(size_x)*50))
    functions = [function_evidence(address) for address in (
        0x36D9550, 0x36D9EB0, 0x36D9ECF, 0x36D9EED, 0x36D9F01, 0x36D9F2A,
        0x2E2C180, 0x2E2B950, 0x2E25E50, 0x2E25EE0, 0x2E25610,
        0x2E220C0, 0x36DCEA0, 0x489F140, 0x2E23970, 0x2E254B0)]
    # 此函数的异常表范围尾部是跳转表，不能把这些字节当作实际指令。
    neighbor = functions[-1]
    neighbor['code_ranges'] = [['0x2e254b0', '0x2e2556a']]
    neighbor['instructions'] = [row for row in neighbor['instructions']
                                if int(row['address'], 16) < 0x2E2556A]
    neighbor['embedded_data'] = [dict(range=[hex(start), hex(end)],
        bytes=native.rd(start, end-start).hex(), description=description)
        for start, end, description in ((0x2E2556C, 0x2E25590, 'nine relative jump-table destinations'),
            (0x2E25590, 0x2E25610, '128 direction-to-case selector bytes'))]
    instructions = {row['address']: row['asm'] for f in functions for row in f['instructions']}
    checks = {
        '0x36d962e': 'mov qword ptr [rip + 0x3a8cecb], rax',
        '0x36d964a': 'mov qword ptr [rip + 0x3a8cebf], rax',
        '0x36d9f2f': 'add rbp, 0x108',
        '0x36d9f40': 'cmp dword ptr [rsi + 0x12c], 0',
        '0x36d9f6a': 'mov edx, dword ptr [rsi + 0x12c]',
        '0x36d9f97': 'call 0x2e2c180',
        '0x36da022': 'mov dword ptr [rbx + 0x2c], r14d',
        '0x2e2c1dc': 'mov rbx, qword ptr [rcx + 0x1d68]',
        '0x2e2c202': 'mov ecx, dword ptr [rsi + 0x10]',
        '0x2e2c247': 'cvttss2si r8d, dword ptr [rdi + 0x34]',
        '0x2e2c24d': 'cvttss2si edx, dword ptr [rdi + 0x30]',
        '0x2e2b966': 'call 0x2e2bd70',
        '0x2e2b9c0': 'mov eax, dword ptr [rdi + 0x2c]',
        '0x2e25e84': 'call qword ptr [r9 + 0x20]',
        '0x2e25e90': 'mov r9d, eax',
        '0x2e25e96': 'call 0x2e254b0',
        '0x2e25eaa': 'call 0x2e4d2d0',
        '0x2e25eec': 'call qword ptr [rax + 8]',
        '0x2e25658': 'mov qword ptr [r15], rax',
        '0x2e2566d': 'mov dword ptr [r15 + 8], eax',
        '0x2e25688': 'mov dword ptr [r15 + 0x10], eax',
        '0x2e25690': 'mov dword ptr [r15 + 0x14], eax',
        '0x2e25697': 'mov dword ptr [r15 + 0xc], eax',
        '0x2e254b6': 'mov r10, qword ptr [rcx + 0x10]',
        '0x2e254c5': 'cmp r8d, 0x7f',
        '0x2e2555c': 'call 0xa68dd0',
        '0x2e222e7': 'mov eax, dword ptr [rsp + 0x40]',
        '0x2e222eb': 'mov dword ptr [rsi], eax',
        '0x36dd0eb': 'mov dword ptr [rbx + 0x10], 1',
        '0x36dd2b3': 'mov dword ptr [rbx + 0x10], edi',
        '0x36dd2b9': 'cmp eax, 5',
        '0x36dd2be': 'mov dword ptr [rbx + 0x10], 3',
        '0x36dd2c7': 'cmp eax, 4',
        '0x36dd2cc': 'mov dword ptr [rbx + 0x10], 2',
        '0x36dd2d5': 'cmp eax, 3',
        '0x36dd2da': 'mov dword ptr [rbx + 0x10], 1',
        '0x36dd2e3': 'cmp eax, 6',
        '0x36dd2e8': 'mov dword ptr [rbx + 0x10], 5',
        '0x2e239af': 'cmp byte ptr [rdx + 0x68], r13b',
        '0x2e239b9': 'cmp byte ptr [rdx + 0x69], r13b',
    }
    for address, expected in checks.items():
        if instructions[address] != expected:
            raise ValueError((address, expected, instructions[address]))
    plane_enum = next(f for f in functions if f['query'] == '0x489f140')
    plane_types = {}
    for index, row in enumerate(plane_enum['instructions']):
        if not row['asm'].startswith('lea r8, [rip'):
            continue
        ins = next(native.MD.disasm(bytes.fromhex(row['bytes']), int(row['address'], 16)))
        address = ins.address+ins.size+ins.operands[1].mem.disp
        name = native.string(address)
        if not name.startswith('PLANE_'):
            raise ValueError(('unexpected plane name', name))
        assignment = plane_enum['instructions'][index+1]['asm']
        value = 0 if assignment == 'xor edx, edx' else int(assignment.removeprefix('mov edx, '), 0)
        plane_types[name] = value
    if plane_types != dict(PLANE_NONE=0, PLANE_FLOOR=1, PLANE_WALL=2,
                           PLANE_ROOF=3, PLANE_CELLA=4, PLANE_WATER=5):
        raise ValueError(('attachment plane enum', plane_types))
    vtables = [current_vtable_evidence(0x56B8B70, 3), current_vtable_evidence(0x56B8900, 2)]
    if vtables[0]['entries'][1] != '0x2e25e50' or vtables[1]['entries'][1] != '0x2e25ee0':
        raise ValueError('neighbor provider slots changed')
    probes = []
    directions = {1: (1, 0), 2: (1, 1), 4: (0, 1), 8: (-1, 1),
                  16: (-1, 0), 32: (-1, -1), 64: (0, -1), 128: (1, -1)}
    for record in dimensions:
        step = record['cached_step']
        for x, y in ((20, -30), (-20, 30), (0, 0)):
            for direction, (dx, dy) in directions.items():
                cpu = CPU(b'')
                source, target = OUTPUT+0x100, OUTPUT+0x200
                original = struct.pack('<Q4i', 1234, record['entity'], 7, x, y)
                for index, value in enumerate(original):
                    cpu.write(source+index, value, 1)
                cpu.reg.update(rcx=source, rdx=target, r8=direction, r9=step)
                cpu.run(0x2E254B0)
                expected = (1234, record['entity'], 7, x+dx*step, y+dy*step)
                actual = struct.unpack('<Q4i', cpu.bytes(target, 24))
                if actual != expected or cpu.bytes(source, 24) != original:
                    raise ValueError(('original neighbor code', expected, actual))
                probes.append(dict(entity=record['entity'], step=step, direction=direction,
                    input=[x, y], output=list(actual[3:]), immutable_key_namespace=True,
                    source_unchanged=True, interpreted_instructions=cpu.steps))
    members = {name: {key: value for key, value in row.items() if key != 'raw'}
               for name, row in members.items()}
    report = dict(schema='villa-merge-neighbors-contract-v1', as_of='2026-12-01',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        previous_goal_turn_classification='progress',
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            dump_map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        sources=dict(archive_index_sha256=sha256(index_bytes).hexdigest(), members=members,
            original_lua_report=str(lua_path), original_lua_sha256=lua_record['decoded_sha256']),
        instruction_checks=checks, functions=functions, current_pe_vtables=vtables,
        layout_table_binding=table_binding,
        attachment_plane_types=plane_types, raw_query_to_attachment_plane={3: 1, 4: 2, 5: 3, 6: 5},
        original_layout_count=len(layout_rows), original_brush_count=len(brushes), dimensions=dimensions,
        offline_neighbor_probes=dict(count=len(probes), entry='0x2e254b0',
            method='Existing bounded CPU interpreter runs retained instructions including the original pair-copy helper; no native process execution or patched target bytes.',
            records=probes),
        observations=[
            '36d9550将墙交点策略接到PlaceObjectMerger主接口，将地砖边缘策略接到同一对象+8的次接口。次接口2e25ee0仍调用主接口邻居查询。',
            '36d9eb0的分段初始化遍历有笔刷的BuildingEntity；2e2c180经iLayoutId读取Home2家具布局尺寸，将第一维整数写入+108尺寸缓存。不是直接使用笔刷Radius。',
            '2e2b950先转换逻辑家具类型，再返回尺寸缓存；2e25e50将物件步长传入2e254b0，生成邻居键后查找合并池。',
            '24字节邻居键的前16字节保持不变，后8字节为局部整数X/Y；方向只按各类型步长增减坐标。',
            '2e220c0将射线结果+0x10复制到附着网格首字段，再由2e25610放入邻居键+0xc；原AttachPlaneType注册明确FLOOR1、WALL2、ROOF3、CELLA4、WATER5。射线结果标志分支直接赋地板1，其他命中种类经3/4/5/6到1/2/3/5映射。',
            '新增合并动作2e23970另要求动作+0x68和+0x69两个标志均非零；邻居坐标命中本身不足以证明允许合并。',
            '原表四种墙体mSizeX均为2，13种地面基型的mSizeX由各布局行确定；投影距离列以已记录50.0除数为条件，不把它当作运行时测量。'],
        unknowns=[
            '世界坐标到整数索引的间接取整目标4eb1f08仍未恢复；不能凭邻居键计算代替对齐判定。',
            '邻居键+0xc已确认是AttachPlaneType；动作的可合并标志及对齐判定来源仍需恢复。',
            '共建根之间的附着网格规范化与转换仍需补证，不能只按世界坐标距离合并。',
            '水池逻辑类型1/2走独立体素网格，不把布局尺寸或普通邻居键直接套到水池位图。',
            '历史代码与当前PE逐段独立留hash，静态资源和离线解释均不构成客户端画面验收。'],
        production_behavior_changed=False, game_client_started=False,
        official_services_contacted=False, production_role_saves_modified=False)
    OUTPUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    reread = json.loads(OUTPUT_PATH.read_bytes())
    if reread['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('producer identity check failed')
    print(json.dumps(dict(report=str(OUTPUT_PATH), instruction_checks=len(checks),
        neighbor_probes=len(probes), mergeable_types=len(dimensions),
        steps={str(row['entity']): row['cached_step'] for row in dimensions},
        production_behavior_changed=False), ensure_ascii=False))
