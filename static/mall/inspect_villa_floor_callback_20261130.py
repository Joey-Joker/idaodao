"""离线核对建造管理器的工具初始化、事件注册及平面模式回调。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static import current_listen_static as native


def function_evidence(address, exceptions):
    start, end, unwind = next(row for row in exceptions if row[0] <= address < row[1])
    code = native.rd(start, end-start)
    rows = [dict(address=hex(row.address), bytes=row.bytes.hex(),
                 asm=(row.mnemonic+' '+row.op_str).rstrip())
            for row in native.MD.disasm(code, start)]
    assert len(code) == end-start == sum(len(bytes.fromhex(row['bytes'])) for row in rows)
    assert rows[-1]['asm'] == 'ret'
    current = native.PE.get_data(start-native.IB, end-start)
    return dict(queried_address=hex(address), range_from_current_pe_exception_table=[hex(start), hex(end)],
        unwind_info_rva=hex(unwind), historical_sha256=sha256(code).hexdigest(),
        current_pe_sha256=sha256(current).hexdigest(), historical_equals_current_pe=code == current,
        instructions=rows)


def vtable_evidence(address, count):
    raw = native.PE.get_data(address-native.IB, count*8)
    col_pointer, = struct.unpack('<Q', native.PE.get_data(address-native.IB-8, 8))
    col = native.PE.get_data(col_pointer-native.IB, 24)
    signature, offset, cd_offset, type_rva, hierarchy_rva, self_rva = struct.unpack('<6I', col)
    assert signature == 1 and self_rva+native.IB == col_pointer
    name = native.PE.get_data(type_rva+16, 200).split(b'\0')[0].decode('ascii')
    return dict(address=hex(address), source='current PE; not historical code or live memory',
        bytes=raw.hex(), sha256=sha256(raw).hexdigest(), type_name=name,
        col=dict(address=hex(col_pointer), bytes=col.hex(), offset=offset, cd_offset=cd_offset,
                 hierarchy_rva=hex(hierarchy_rva), type_rva=hex(type_rva)),
        entries=[dict(offset=hex(index*8), target=hex(value))
                 for index, value in enumerate(struct.unpack(f'<{count}Q', raw))])


if __name__ == '__main__':
    prior_path = Path(__file__).with_name('villa_floor_tool_contract_20261130.json')
    prior_raw = prior_path.read_bytes()
    prior = json.loads(prior_raw)
    assert prior['identity']['historical_dump_sha256'] == sha256(native.DUMP).hexdigest()
    reused = []
    for address in ('0x36e3fa0', '0x14af070', '0x36deaa0'):
        row = next(row for row in prior['round3']['new_functions'] if row['queried_address'] == address)
        start, end = map(lambda value: int(value, 16), row['range_from_current_pe_exception_table'])
        assert sha256(native.rd(start, end-start)).hexdigest() == row['historical_dump_sha256']
        reused.append(dict(address=address, sha256=row['historical_dump_sha256']))
    directory = native.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    exceptions = [(native.IB+start, native.IB+end, unwind) for start, end, unwind in
                  struct.iter_unpack('<III', native.PE.get_data(directory.VirtualAddress, directory.Size))]
    targets = (0x2992A04, 0x368451B, 0x2E356C0, 0x36DFD80, 0x36E00C0, 0x36E4A40)
    functions = [function_evidence(address, exceptions) for address in targets]
    asm = {row['address']: row['asm'] for function in functions for row in function['instructions']}
    checks = {
        '0x29929fc': 'call 0x1a6a180',
        '0x2992a01': 'mov rcx, rax',
        '0x2992a04': 'call 0x36e3fa0',
        '0x3684513': 'call 0x1a6a180',
        '0x3684518': 'mov rcx, rax',
        '0x368451b': 'call 0x36e3fa0',
        '0x2e356eb': 'call 0x36dfd80',
        '0x2e356f8': 'mov qword ptr [rbx], rax',
        '0x36dfdb6': 'mov qword ptr [rcx], rax',
        '0x36dfe59': 'call 0x714ca0',
        '0x36dfe5e': 'mov qword ptr [rsp + 0x30], rax',
        '0x36dfe6a': 'mov qword ptr [rsp + 0x38], rax',
        '0x36dfe6f': 'mov qword ptr [rsp + 0x40], rbx',
        '0x36dfe74': 'lea rax, [rsp + 0x38]',
        '0x36dfe79': 'mov qword ptr [rsp + 0x70], rax',
        '0x36dfee6': 'lea rcx, [rbx + 0x30]',
        '0x36dfeea': 'call 0x2e4eb30',
        '0x36e018f': 'call 0x2749d90',
        '0x36e01d7': 'call 0x36cc3d0',
        '0x36e02b6': 'call 0x36e4a40',
        '0x36e02cd': 'mov rcx, qword ptr [r15]',
        '0x36e02d0': 'add rcx, 8',
        '0x36e02d9': 'call 0x14af070',
        '0x36e031b': 'mov rcx, qword ptr [rax + 8]',
        '0x36e0322': 'call qword ptr [rax + 0x60]',
        '0x36e0332': 'call qword ptr [rax + 0x18]',
        '0x36e4a6c': 'call 0x36dfd80',
    }
    for address, expected in checks.items():
        assert asm[address] == expected, (address, asm[address], expected)
    assert native.rd(0x36611E2, 7) == bytes.fromhex('488d1557a41202')
    assert native.string(0x578B640) == 'SWITCH_2_PLANE_MODEL'
    assert native.string(0x5575AF8) == 'SWITCH_2_PLANE_MODEL_AND_MOVE'
    assert native.string(0x5791948) == 'SWITCH_2_BRUSH'
    leaf = native.rd(0x37037B0, 9)
    assert leaf == bytes.fromhex('4883c108e907c9fdff')
    leaf_rows = [dict(address=hex(row.address), bytes=row.bytes.hex(),
                      asm=(row.mnemonic+' '+row.op_str).rstrip())
                 for row in native.MD.disasm(leaf, 0x37037B0)]
    assert [row['asm'] for row in leaf_rows] == ['add rcx, 8', 'jmp 0x36e00c0']
    tables = [vtable_evidence(address, count) for address, count in
              ((0x5793138, 3), (0x57943A8, 13), (0x5794458, 4))]
    assert tables[0]['entries'][2]['target'] == '0x37037b0'
    assert tables[1]['type_name'] == '.?AVPlacePlaneModel@@'
    assert tables[1]['entries'][3]['target'] == '0x36e5400'
    assert tables[1]['entries'][12]['target'] == '0x36e5550'
    assert tables[2]['type_name'] == '.?AVPlaceOperation@@'
    report = dict(schema='villa-floor-callback-contract-v1', as_of='2026-11-30',
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            dump=str(native.DUMP_PATH), dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        reused=dict(path=str(prior_path), sha256=sha256(prior_raw).hexdigest(), functions=reused),
        functions=functions, wrapper=dict(range=['0x37037b0', '0x37037b9'],
            bytes=leaf.hex(), sha256=sha256(leaf).hexdigest(), instructions=leaf_rows),
        vtables=tables, instruction_checks=checks,
        observations=[
            '0x29929fc与0x3684513两处连续call单例访问器、mov rcx,rax、call0x36e3fa0，确认该初始化函数的this来自PlaceOperationManager单例。',
            '结合前轮0x36e3fa0和0x14af070，PlaceSelectObject共享引用确实写入管理器+0xc0/+0xc8。',
            '原0x36611e2和基础构造0x36dfe52指向同一个SWITCH_2_PLANE_MODEL字符串；基础工具构造将此事件键与0x5793138回调包装器放入0x48字节记录，再传给this+0x30事件表。',
            '该回调vtable+0x10为0x37037b0，历史包装器add rcx,8后尾跳0x36e00c0。',
            '0x36e00c0处理原参数描述，经0x36cc3d0后构造PlacePlaneModel，并将其共享引用写入所捕获操作对象+8，随后调用新模式vtable+0x60和+0x18。',
            '当前PE的PlacePlaneModel+0x60指向0x36e5550、+0x18指向0x36e5400。以上是模式切换路径，尚未取得普通底板根实体或绝对变换。'
        ],
        next_boundary=dict(input_handler='0x36e5400', initializer='0x36e5550',
            selection_update='0x36cc3d0', root_rid=None, root_transform=None),
        limits=[
            '函数范围采用当前PE异常表作为取字节窗口；完整线性解码及ret不等于证明控制流全部可达。每段历史代码与当前PE分别留hash，未声称当前执行等价。',
            'RTTI/vtable来自当前磁盘PE；与历史代码的关联属于跨来源静态关联。',
            '本脚本只读原始资源和历史代码，不启动客户端，不修改角色存档。'
        ],
        validation=dict(function_ranges=len(functions), complete_leaf_wrappers=1,
            instruction_checks=len(checks), vtables=len(tables)))
    output = Path(__file__).with_name('villa_floor_callback_contract_20261130.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), **report['validation']), ensure_ascii=False))
