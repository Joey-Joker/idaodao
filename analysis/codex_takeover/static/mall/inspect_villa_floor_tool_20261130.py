"""Reconstruct the bounded PlaceFurniture operation-manager dispatch path.

This reads the retained historical code dump and current PE exception table;
it never launches the client or writes outside its adjacent JSON report.
"""
from bisect import bisect_right
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static import current_listen_static as native

ENTRY = 0x36611C0
FOLLOWUP_TARGETS = (0x36E3430, 0x36E4910, 0x36E3F10)
ACCESSOR = 0x1A6A180
POP_ACTIVE = 0x36E4910
MANAGER_VTABLE = 0x5794448
FUNCTIONS = (ENTRY, ACCESSOR, *FOLLOWUP_TARGETS)
ROUND2_TARGETS = (0x36E46B0, 0x36DBFB0, 0x36E2850)
ROUND3_TARGETS = (0x36E3FA0, 0x14AF070, 0x36DEAA0)
PRIOR_POP_CALL_SITES = (
    0x223EBCE, 0x223ECF4, 0x256122A, 0x2562104, 0x35BF2F8,
    0x366134A, 0x36619F6, 0x36655AB, 0x36DC530, 0x36E3F33, 0x36E4876,
)

native.PE.parse_data_directories(directories=[3])
exceptions = sorted(
    (native.IB + row.struct.BeginAddress,
     native.IB + row.struct.EndAddress,
     row.struct.UnwindData)
    for row in native.PE.DIRECTORY_ENTRY_EXCEPTION
)
starts = [row[0] for row in exceptions]


def function_row(address):
    index = bisect_right(starts, address) - 1
    if index < 0 or not exceptions[index][0] <= address < exceptions[index][1]:
        raise ValueError(f'address is absent from current PE exception table: {address:#x}')
    return exceptions[index]


def instructions(address, code):
    rows = [
        {'address': hex(row.address), 'bytes': row.bytes.hex(),
         'asm': f'{row.mnemonic} {row.op_str}'.rstrip()}
        for row in native.MD.disasm(code, address)
    ]
    if sum(len(bytes.fromhex(row['bytes'])) for row in rows) != len(code):
        raise ValueError(f'instruction decode did not cover {address:#x} function bytes')
    return rows


def current_bytes(address, size):
    data = native.PE.get_data(address - native.IB, size)
    if len(data) != size:
        raise ValueError(f'current PE bytes are incomplete at {address:#x}')
    return data


def function_evidence(address):
    start, end, unwind_rva = function_row(address)
    historical = native.rd(start, end - start)
    if len(historical) != end - start:
        raise ValueError(f'historical dump is incomplete for {start:#x}..{end:#x}')
    current = current_bytes(start, end - start)
    return {
        'queried_address': hex(address),
        'range_from_current_pe_exception_table': [hex(start), hex(end)],
        'size': end - start,
        'unwind_info_rva': hex(unwind_rva),
        'historical_dump_sha256': sha256(historical).hexdigest(),
        'current_pe_sha256': sha256(current).hexdigest(),
        'historical_equals_current_pe': historical == current,
        'historical_instructions': instructions(start, historical),
    }


def vtable_evidence(address, slots):
    size = slots * 8
    current = current_bytes(address, size)
    entries = struct.unpack(f'<{slots}Q', current)
    col_pointer = struct.unpack('<Q', current_bytes(address - 8, 8))[0]
    col = current_bytes(col_pointer, 24)
    signature, offset, cd_offset, type_rva, hierarchy_rva, self_rva = struct.unpack('<6I', col)
    type_descriptor = current_bytes(native.IB + type_rva + 16, 256).split(b'\0', 1)[0].decode('ascii')
    assert signature == 1 and native.IB + self_rva == col_pointer
    return {
        'address': hex(address),
        'source': 'current PE raw data; this address is outside the historical dump regions',
        'bounded_slots': slots,
        'bytes': current.hex(),
        'current_pe_sha256': sha256(current).hexdigest(),
        'entries': [{'slot_offset': hex(index * 8), 'target': hex(value)}
                    for index, value in enumerate(entries)],
        'complete_object_locator': {
            'address': hex(col_pointer),
            'bytes': col.hex(),
            'sha256': sha256(col).hexdigest(),
            'fields': {'signature': signature, 'offset': offset, 'cd_offset': cd_offset,
                       'type_descriptor_rva': hex(type_rva),
                       'class_hierarchy_rva': hex(hierarchy_rva), 'self_rva': hex(self_rva)},
            'type_name': type_descriptor,
        },
    }


functions = [function_evidence(address) for address in FUNCTIONS]
asm = {row['address']: row['asm'] for function in functions
       for row in function['historical_instructions']}
for address, expected in {
    '0x1a6a1a9': 'lea rax, [rip + 0x554bc90]',
    '0x36e3463': 'lea rax, [rip + 0x20b0fde]',
    '0x36e353b': 'movdqa xmmword ptr [rip + 0x38d29bd], xmm0',
    '0x366134a': 'call 0x36e4910',
    '0x366134f': 'mov rcx, qword ptr [rdi + 0xc0]',
    '0x3661363': 'lea r8, [r14 + 8]',
    '0x3661367': 'lea rdx, [rsp + 0x60]',
    '0x366136c': 'call qword ptr [rax + 0x10]',
    '0x36e4941': 'mov rbx, qword ptr [rax + 0x10]',
    '0x36e4952': 'mov rdi, qword ptr [rax + 8]',
    '0x36e498a': 'test rdi, rdi',
    '0x36e49b8': 'mov qword ptr [rbp + 0xc0], rcx',
    '0x36e49c6': 'mov qword ptr [rbp + 0xc8], rbx',
    '0x36e3f33': 'call 0x36e4910',
    '0x36e3f63': 'call qword ptr [r8 + 0x20]',
}.items():
    if asm[address] != expected:
        raise ValueError(f'dataflow check failed at {address}: {asm[address]}')
call_sites = []
for site in PRIOR_POP_CALL_SITES:
    code = native.rd(site, 5)
    expected = b'\xe8' + struct.pack('<i', POP_ACTIVE - site - 5)
    if code != expected:
        raise ValueError(f'previously verified call-site bytes changed at {site:#x}')
    start, end, _ = function_row(site)
    call_sites.append({'site': hex(site), 'caller_range': [hex(start), hex(end)],
                       'bytes': code.hex(), 'instruction': f'call {POP_ACTIVE:#x}'})

exe_bytes = native.EXE_PATH.read_bytes()
dump_bytes = native.DUMP_PATH.read_bytes()
map_bytes = native.MAP_PATH.read_bytes()
report = {
    'schema': 'villa-floor-tool-contract-v3',
    'as_of': '2026-11-30',
    'scope': '离线底板工具调查。第三轮仅展开0x36e3fa0、0x14af070、0x36deaa0；复用前两轮证据。仅扩充指定脚本及JSON。',
    'identity': {
        'exe': str(native.EXE_PATH),
        'exe_size': len(exe_bytes),
        'exe_sha256': sha256(exe_bytes).hexdigest(),
        'historical_dump': str(native.DUMP_PATH),
        'historical_dump_sha256': sha256(dump_bytes).hexdigest(),
        'dump_map': str(native.MAP_PATH),
        'dump_map_sha256': sha256(map_bytes).hexdigest(),
        'historical_map': native.MAP,
        'current_pe_exception_function_count': len(exceptions),
    },
    'entry_function': functions[0],
    'singleton_accessor_context': functions[1],
    'followup_function_count': len(FOLLOWUP_TARGETS),
    'followup_functions': functions[2:],
    'manager_vtable': vtable_evidence(MANAGER_VTABLE, 1),
    'call_site_search_boundary': {
        'source': 'historical dump first mapped executable region',
        'range': [hex(native.MAP['regions'][0]['va']),
                  hex(native.MAP['regions'][0]['va'] + native.MAP['regions'][0]['size'])],
        'method': '第一轮E8 rel32与指令起点校验所得11处固定调用点；第二轮只核对这11处既有5字节，不重扫调用者。',
        'limits': '不包含间接调用；异常表边界和线性反汇编不证明控制流可达。',
    },
    'verified_historical_direct_callers_of_pop_active': call_sites,
    'observations': [
        '0x1a6a180经TLS初始化检查返回静态单例0x6fb5e40；其+0xc0、+0xc8分别位于0x6fb5f00和0x6fb5f08。',
        '0x36e3430在0x36e346a把0x5794448写入单例首字段；当前PE的RTTI类型为.?AVPlaceOperationManager@@。0x36e353b把单例+0xc0与+0xc8一起清零；构造函数未在此装入具体活动工具。',
        '0x36e4910先读current=[manager+0xc0]，再读current+0x08的对象指针与current+0x10的引用控制块。前序对象非空才在0x36e49b8/0x36e49c6替换manager+0xc0/+0xc8，并释放被替换控制块；前序对象为空则保持当前对象。',
        '0x366134a先调用0x36e4910，然后0x366134f重新读manager+0xc0。0x366136c以该对象为RCX，RDX=&临时8字节标识，R8=入口参数+0x08，调用该对象vtable+0x10。',
        '0x36e3f10也先调用0x36e4910；活动对象非空且manager+0xd0为0时，0x36e3f63调用活动对象vtable+0x20；RDX来自0xa28380的返回值，该辅助函数未展开。',
        '管理器自己的vtable与活动对象的vtable是两条不同的数据流；仅读取管理器vtable首槽，未把相邻RTTI或其他vtable当成活动工具槽。',
    ],
    'interpretation': '活动对象包含指向前序对象的共享引用；0x36e4910表现为有前序对象才退栈。PlaceFurniture最终+0x10接收者是退栈后重新读取的活动对象，不能直接等同于进入该函数前的对象或PlaceOperationManager本身。',
    'remaining_indirect_calls': [
        {'site': '0x366136c', 'target_expression': '*(*(*(0x6fb5e40+0xc0))+0x10)',
         'receiver': '退栈后[manager+0xc0]', 'status': '具体工具构造与vtable尚未确定'},
        {'site': '0x36e3f63', 'target_expression': '*(*(*(manager+0xc0))+0x20)',
         'receiver': '退栈后[manager+0xc0]', 'status': '具体实现未确定；不推断为底板根实体创建'},
    ],
    'unresolved': [
        '未取得普通底板根实体RID、父关系或XYZ/quat；当前证据停在具体活动工具的间接调用。',
        '下一轮优先检查0x36e46b0（其0x36e4876调用退栈函数），识别活动对象入栈/构造与manager+0xc0赋值；确认具体vtable后才展开+0x10。此函数本轮仅登记调用边。',
    ],
    'limitations': [
        '所列五段函数使用当前PE异常表的完整半开区间逐字节计算历史转储hash，并完整解码；五段历史字节均不同于当前PE磁盘字节，未证明实时或当前执行代码等价。',
        'RTTI/vtable数据直接读取当前PE；历史代码指向该地址的关联是跨来源静态关联，未在运行时验证。',
        '未启动游戏；未修改正式存档或生产代码。仅扩充本调查脚本及JSON，没有尝试不可用的REA IDA fetch。',
    ],
    'reproduce': '在接管工作区运行 E:/Python315/python.exe -B static/mall/inspect_villa_floor_tool_20261130.py；依赖既有pefile、capstone、监听脚本及其指定的历史dump/map与当前PE。',
}

round2_functions = [function_evidence(address) for address in ROUND2_TARGETS]
round2_asm = {row['address']: row['asm'] for function in round2_functions
              for row in function['historical_instructions']}
round2_checks = {
    '0x36e46dc': 'mov r15, rcx',
    '0x36e487b': 'mov rcx, qword ptr [r15 + 0xc0]',
    '0x36e48e4': 'call qword ptr [rax + 0x38]',
    '0x36dc535': 'mov rcx, qword ptr [rdi + 0xc0]',
    '0x36dc550': 'call qword ptr [rax + 0x10]',
    '0x36e286d': 'mov rsi, rcx',
    '0x36e2870': 'cmp byte ptr [rdx + 0xf], 8',
    '0x36e288b': 'cmp eax, 5',
    '0x36e28c8': 'call 0x2749d90',
    '0x36e28d4': 'mov r14, qword ptr [rcx + 0x1d60]',
    '0x36e2a91': 'mov r14, rax',
    '0x36e2aba': 'call 0x2e170f0',
    '0x36e2acc': 'mov qword ptr [r14 + 0xc0], rdi',
    '0x36e2ade': 'mov qword ptr [rsi + 0x70], rax',
    '0x36e2ae6': 'mov qword ptr [rsi + 0x78], r14',
    '0x36e2f9f': 'call qword ptr [rax]',
    '0x36e2fad': 'call qword ptr [rax + 8]',
    '0x36e2fba': 'call qword ptr [rax + 0x10]',
}
for address, expected in round2_checks.items():
    if round2_asm[address] != expected:
        raise ValueError(f'round-two dataflow check failed at {address}: {round2_asm[address]}')

brush_vtable = vtable_evidence(0x57944D0, 4)
assert brush_vtable['complete_object_locator']['type_name'] == '.?AVPlaceObjectByBrush@@'
assert brush_vtable['entries'][2]['target'] == '0x36deaa0'
assert brush_vtable['entries'][3]['target'] == '0x36e2850'

brushes = []
for vtable, site, name in (
    (0x56B8FE0, 0x36E2A11, 'PlaceObjectFenceBrush'),
    (0x56B8E80, 0x36E2AC6, 'PlaceObjectRoundBrush'),
    (0x56B8E10, 0x36E2B76, 'PlaceObjectSquareBrush'),
    (0x56B8630, 0x36E2C4C, 'PlaceObjectWaterBrush'),
    (0x56B8768, 0x36E2D3C, 'PlaceObjectWaterEraser'),
    (0x56B8BC0, 0x36E2E18, 'PlaceObjectGrassBrush'),
    (0x56B8DA0, 0x36E2F04, 'PlaceObjectTerrainMatBrush'),
):
    evidence = vtable_evidence(vtable, 3)
    assert evidence['complete_object_locator']['type_name'] == f'.?AV{name}@@'
    instruction = next(row for row in round2_functions[2]['historical_instructions']
                       if row['address'] == hex(site))
    lea = next(native.MD.disasm(native.rd(site - 7, 7), site - 7))
    assert lea.mnemonic == 'lea' and lea.address + lea.size + lea.operands[1].mem.disp == vtable
    brushes.append({'vtable_install_site': instruction, 'vtable_load_site': hex(site - 7),
                    'receiver': 'new allocation+0x10; stored at PlaceObjectByBrush.this+0x70',
                    'vtable': evidence})

fragment_start, fragment_end = 0x36E4019, 0x36E402A
fragment = native.rd(fragment_start, fragment_end - fragment_start)
fragment_rows = instructions(fragment_start, fragment)
assert [row['asm'] for row in fragment_rows] == [
    'lea rcx, [rsi + 0xc0]', 'lea rdx, [rsp + 0x28]', 'call 0x14af070']
candidate_start, candidate_end, _ = function_row(fragment_start)

report['round1_unresolved_at_handoff'] = report.pop('unresolved')
report['round2'] = {
    'new_function_count': len(ROUND2_TARGETS),
    'new_functions': round2_functions,
    'evidence_checks': round2_checks,
    'method': '从0x36e46b0开始，第二个目标采用第一轮已有调用点0x36dc530；最后以邻近代码+0xc0写入索引选出0x36e2850。未重扫全部调用者，未重新调查已确证退栈逻辑。',
    'shallow_reference_index_boundary': {
        'range': ['0x36de000', '0x36e6000'],
        'selection': '当前PE异常表内完整落于范围的函数；仅索引目的内存操作数+0xc0/+0xc8及相关LEA，不遍历调用图。',
        'limitation': '偏移相同不等于manager同一对象；下面第三目标证明了分配对象别名造成的误命中。该索引不构成所有赋值入口已穷尽的证明。',
    },
    'concrete_brush_operation_vtable': brush_vtable,
    'concrete_subbrush_vtables': brushes,
    'observations': [
        {'id': 'R2-1', 'finding': '0x36e46b0无直接写入manager+0xc0。0x36e46dc保留输入管理器到R15；0x36e487b和0x36e48da读取该字段，0x36e48e4调用活动对象vtable+0x38。',
         'sites': ['0x36e46dc', '0x36e487b', '0x36e48da', '0x36e48e4']},
        {'id': 'R2-2', 'finding': '0x36dbfb0末尾取原SWITCH_2_PLANE_MODEL标识、已有manager+0xb8记录，随后读取manager+0xc0并在0x36dc550转发活动对象+0x10；没有提供具体工具构造或活动字段新赋值。',
         'sites': ['0x36dc4cd', '0x36dc516', '0x36dc535', '0x36dc550']},
        {'id': 'R2-3', 'finding': '当前PE数据0x57944d0的RTTI为PlaceObjectByBrush；其+0x10是0x36deaa0，+0x18是本轮函数0x36e2850。类型槽位已定位，但尚无数据流证明manager+0xc0此时一定持有该类型。',
         'sites': ['0x57944d0', '0x57944e0', '0x57944e8']},
        {'id': 'R2-4', 'finding': '0x36e2850的输入this保存在RSI；其+0x70/+0x78保存新构造子笔刷与引用控制块。命中+0xc0写入的R14已经由分配器结果覆盖，例如0x36e2a91；0x36e2acc是新分配对象字段清零，不能当manager+0xc0赋值。',
         'sites': ['0x36e286d', '0x36e2a8e', '0x36e2a91', '0x36e2acc', '0x36e2ade', '0x36e2ae6']},
        {'id': 'R2-5', 'finding': '0x36e2850要求输入tag=8且数组至少五个16字节元素；构造并保存七种已确定RTTI的子笔刷分支。末尾按顺序调用子笔刷vtable+0、+8、+0x10；最后RDX是匹配到的0x30字节配置行。',
         'sites': ['0x36e2870', '0x36e288b', '0x36e2903', '0x36e2908', '0x36e2f9f', '0x36e2fad', '0x36e2fba']},
    ],
    'next_assignment_candidate': {
        'entry_range_from_current_pe_exception_table': [hex(candidate_start), hex(candidate_end)],
        'fragment_range': [hex(fragment_start), hex(fragment_end)],
        'fragment_historical_sha256': sha256(fragment).hexdigest(),
        'fragment_instructions': fragment_rows,
        'call_target': '0x14af070',
        'arguments': {'RCX': 'RSI+0xc0', 'RDX': 'RSP+0x28'},
        'status': '下一待验证赋值入口0x36e3fa0；只保存定点片段，未展开函数。RSI的接收者类型、栈记录来源、0x14af070赋值语义仍未验证。不能据此宣称已找到manager写入。',
    },
    'not_reached': '普通土地根实体RID、父RID、XYZ/quat未到达；没有据笔刷名称或同偏移零初始化推造底板。',
}
report['unresolved'] = [
    '下一轮首先展开0x36e3fa0：验证0x36e4019的RSI是否为PlaceOperationManager，追0x36e4025传给0x14af070的栈记录来源及具体对象vtable。',
    '若活动对象确为PlaceObjectByBrush，其vtable+0x10的当前PE目标已定位到0x36deaa0；该函数本轮未展开。需要验证它如何调用具体+0x18以及与manager活动字段的关联。',
    '仍未取得普通土地根实体/变换。七种子笔刷的构造数据流仅到this+0x70，不等于manager+0xc0。',
]
report['remaining_indirect_calls'][0]['status'] = 'manager+0xc0的具体类型仍未验证；PlaceObjectByBrush候选+0x10=0x36deaa0仅有当前PE类型槽位证据'
report['remaining_indirect_calls'].extend([
    {'site': '0x36dc550', 'target_expression': '*(*active+0x10)',
     'receiver': '[PlaceOperationManager+0xc0]', 'status': '与原入口相同的具体类型缺口'},
    {'site': '0x36e48e4', 'target_expression': '*(*active+0x38)',
     'receiver': '[PlaceOperationManager+0xc0]', 'status': '逐次更新活动对象，目标类型尚未确证'},
    {'site': '0x36e2fba', 'target_expression': '*(*(*(PlaceObjectByBrush.this+0x70))+0x10)',
     'receiver': '新构造子笔刷；具体分支及槽位见concrete_subbrush_vtables',
     'status': '七种分支静态槽位已给出；未展开这些目标，未确证土地根实体变换'},
])
report['limitations'][0] = '累计八段函数使用当前PE异常表完整半开区间计算历史转储hash并完整解码；当前磁盘PE与历史代码差异逐段记录，未证明实时执行等价。第二轮只展开三段新函数，其余为第一轮保留证据。'
report['validation'] = {
    'round1_target_count': len(FOLLOWUP_TARGETS),
    'round2_target_count': len(ROUND2_TARGETS),
    'all_complete_function_count': len(functions) + len(round2_functions),
    'no_global_caller_rescan': True,
    'historical_dataflow_checks': len(round2_checks),
    'next_candidate_fragment_only': True,
}

round3_functions = [function_evidence(address) for address in ROUND3_TARGETS]
round3_asm = {row['address']: row['asm'] for function in round3_functions
              for row in function['historical_instructions']}
round3_checks = {
    '0x36e3fbe': 'mov rsi, rcx',
    '0x36e3fcb': 'mov edx, 0xa8',
    '0x36e3ff4': 'lea rax, [rip + 0x1fd3715]',
    '0x36e3ffe': 'lea rcx, [rbx + 0x10]',
    '0x36e4002': 'call 0x2e356c0',
    '0x36e400b': 'lea rax, [rbx + 0x10]',
    '0x36e400f': 'mov qword ptr [rsp + 0x28], rax',
    '0x36e4014': 'mov qword ptr [rsp + 0x30], rbx',
    '0x36e4019': 'lea rcx, [rsi + 0xc0]',
    '0x36e4020': 'lea rdx, [rsp + 0x28]',
    '0x36e4025': 'call 0x14af070',
    '0x14af089': 'mov rdi, rcx',
    '0x14af08c': 'mov rax, qword ptr [rdx]',
    '0x14af08f': 'mov r8, qword ptr [rdx + 8]',
    '0x14af095': 'mov qword ptr [rdx], rcx',
    '0x14af098': 'mov qword ptr [rdx + 8], rcx',
    '0x14af09c': 'mov qword ptr [rdi], rax',
    '0x14af0a4': 'mov rbx, qword ptr [rdi + 8]',
    '0x14af0a8': 'mov qword ptr [rdi + 8], r8',
    '0x36deaa4': 'mov rax, qword ptr [rcx + 0x30]',
    '0x36deaa8': 'mov r9, qword ptr [rcx + 0x38]',
    '0x36deab4': 'cmp qword ptr [rax], r10',
    '0x36deab9': 'add rax, 0x48',
    '0x36deac2': 'mov rax, qword ptr [rcx + 0x18]',
    '0x36dead2': 'cmp qword ptr [rax], rdx',
    '0x36dead7': 'add rax, 0x48',
    '0x36deae5': 'mov rcx, qword ptr [rax + 0x40]',
    '0x36deaee': 'mov rax, qword ptr [rcx]',
    '0x36deaf1': 'mov rdx, r8',
    '0x36deaf8': 'jmp qword ptr [rax + 0x10]',
}
for address, expected in round3_checks.items():
    if round3_asm[address] != expected:
        raise ValueError(f'round-three dataflow check failed at {address}: {round3_asm[address]}')

select_control_vtable = vtable_evidence(0x56B7710, 1)
assert select_control_vtable['complete_object_locator']['type_name'] == '.?AV?$_Ref_count_obj@VPlaceSelectObject@@@std@@'
select_vtable = vtable_evidence(0x56B8350, 4)
assert select_vtable['complete_object_locator']['type_name'] == '.?AVPlaceSelectObject@@'
assert select_vtable['entries'][2]['target'] == '0x36deaa0'
brush_vtable_start = report['round2']['concrete_brush_operation_vtable']
assert brush_vtable_start['complete_object_locator']['type_name'] == '.?AVPlaceObjectByBrush@@'
assert brush_vtable_start['entries'][2]['target'] == '0x36deaa0'

report['round3'] = {
    'new_function_count': len(ROUND3_TARGETS),
    'new_functions': round3_functions,
    'evidence_checks': round3_checks,
    'place_select_object_ref_control_vtable': select_control_vtable,
    'place_select_object_vtable': select_vtable,
    'relationship_to_place_object_by_brush': {
        'place_object_by_brush_vtable': brush_vtable_start,
        'shared_slot_offset': '0x10',
        'shared_target': '0x36deaa0',
        'conclusion': '当前PE静态vtable证据证明两种类的+0x10槽均指向共同事件表分发器；没有证明36e3fa0的RSI就是全局PlaceOperationManager，也没有证明该管理器当时保存的是哪一种类。',
    },
    'creation_and_move_dataflow': [
        '0x36e3fa0将RCX保存为RSI；从堆分配0xa8字节，写入0x56b7710控制块vptr。控制块RTTI为std::_Ref_count_obj<PlaceSelectObject>。',
        '0x36e3ffe以分配块+0x10为this调用0x2e356c0；结合控制块RTTI，推断内嵌对象为PlaceSelectObject。0x2e356c0未展开。',
        '0x36e400f/0x36e4014构造源shared_ptr pair=(对象地址块+0x10, 控制块地址块)，0x36e4019/0x36e4020把目标和源记录分别传为RSI+0xc0及RSP+0x28。',
        '0x14af070把源pair两个QWORD读出并清零源记录，再写到目标+0x00/+0x08；其后释放旧目标控制块。因此该函数确定执行shared_ptr移动赋值。',
        '赋值的接收者只可确定为36e3fa0入口this(RSI)。缺少可验证的调用上下文将RSI与0x6fb5e40全局单例连接，故不把该写入称为manager+0xc0写入。',
    ],
    'shared_event_dispatch_dataflow': [
        '0x36deaa0以RCX为两类vtable共用对象，RDX指向事件键；先扫描[this+0x30, this+0x38)，再扫描[this+0x18, this+0x20)，记录stride=0x48并比较记录首QWORD。',
        '命中时从记录+0x40读取回调对象；非空则取其vtable，令RDX=原始R8载荷并尾调用回调对象vtable+0x10(0x36deaf8)。',
        '因此PlaceSelectObject/PlaceObjectByBrush的第一层vtable+0x10已经闭合到0x36deaa0；下一层间接边是匹配事件记录+0x40对象的vtable+0x10。事件键对应哪条记录及该回调具体类型仍未知。',
    ],
    'assignment_receiver_status': {
        'receiver_expression': 'RSI = 0x36e3fa0入口RCX',
        'written_fields': ['this+0xc0', 'this+0xc8'],
        'type_identity': 'PlaceOperationManager关系未证；新值本身由RTTI确认为PlaceSelectObject',
        'direct_caller_context': '未在本轮搜索；用户要求保留该缺口，不推断',
    },
    'no_root_transform_evidence': '0x36deaa0只执行事件键查找和回调分派；0x36e3fa0构造PlaceSelectObject并登记管理器型字段候选。二者均未提供普通土地根实体RID、父RID、XYZ或quat。',
}

report['unresolved'] = [
    'RSI/this身份：最小下一证据是36e3fa0的一个可信直接调用上下文，证明入口RCX来自0x6fb5e40所代表的PlaceOperationManager对象；本轮不展开其他函数。',
    '回调实现：以0x36deaa0输入事件键对应的0x48字节记录为准，取得匹配记录+0x40对象的动态vtable，闭合其+0x10目标。',
    '土地根实体/变换：在回调目标及其实际数据流中仍未观察到，不能给出RID、父关系、XYZ或quat。',
]
report['remaining_indirect_calls'] = [
    {'site': '0x36deaf8',
     'target_expression': '*(*(*(matched_event_record+0x40))+0x10)',
     'record_stride': '0x48',
     'record_collections': ['[this+0x30, this+0x38)', '[this+0x18, this+0x20)'],
     'status': '第一层工具vtable+0x10已经解析为0x36deaa0；仍需对应事件记录的+0x40回调对象与vtable。'},
]
report['limitations'][0] = '累计十一段函数使用当前PE异常表完整半开区间计算历史转储hash并完整解码；当前PE磁盘字节与历史函数hash差异逐段保留，未证明实时执行等价。第三轮只展开三个新函数。'
report['validation'] = {
    'round1_target_count': len(FOLLOWUP_TARGETS),
    'round2_target_count': len(ROUND2_TARGETS),
    'round3_target_count': len(ROUND3_TARGETS),
    'all_complete_function_count': len(functions) + len(round2_functions) + len(round3_functions),
    'round3_historical_dataflow_checks': len(round3_checks),
    'round3_vtable_type_checks': 3,
    'python_executable': sys.executable,
    'assertions_enabled': __debug__,
    'no_game_launch': True,
    'only_existing_script_and_report_written': True,
}

output = Path(__file__).with_name('villa_floor_tool_contract_20261130.json')
output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({
    'output': str(output),
    'functions_total': report['validation']['all_complete_function_count'],
    'followup_functions': len(FOLLOWUP_TARGETS),
    'verified_pop_callers': len(call_sites),
    'new_functions_round2': len(round2_functions),
    'new_functions_round3': len(round3_functions),
    'next_assignment_candidate': hex(candidate_start),
    'exe_sha256': report['identity']['exe_sha256'],
}, ensure_ascii=True))
