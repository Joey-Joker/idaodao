"""离线核对平面模式、编辑记录与别业创建/移动发送边界。"""
from bisect import bisect_right
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static import current_listen_static as native
from static.mall.inspect_villa_floor_callback_20261130 import vtable_evidence


if __name__ == '__main__':
    prior_path = Path(__file__).with_name('villa_floor_callback_contract_20261130.json')
    prior_bytes = prior_path.read_bytes()
    prior = json.loads(prior_bytes)
    assert prior['identity']['dump_sha256'] == sha256(native.DUMP).hexdigest()
    directory = native.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    exceptions = sorted((native.IB+start, native.IB+end, unwind) for start, end, unwind in
                  struct.iter_unpack('<III', native.PE.get_data(directory.VirtualAddress, directory.Size)))
    starts = [row[0] for row in exceptions]

    def direct_call_sites(target):
        result = []
        for region in native.MAP['regions']:
            data = native.DUMP[region['off']:region['off']+region['size']]
            offset = 0
            while True:
                offset = data.find(b'\xe8', offset)
                if offset < 0:
                    break
                site = region['va'] + offset
                if offset + 5 <= len(data) and site + 5 + struct.unpack_from('<i', data, offset + 1)[0] == target:
                    index = bisect_right(starts, site) - 1
                    if index >= 0 and exceptions[index][0] <= site < exceptions[index][1]:
                        start, end, _ = exceptions[index]
                        decoded = next((row for row in native.MD.disasm(native.rd(start, end-start), start)
                                        if row.address == site), None)
                        if decoded is not None and decoded.mnemonic == 'call' and decoded.op_str == hex(target):
                            result.append(dict(site=hex(site), caller_range=[hex(start), hex(end)],
                                               bytes=decoded.bytes.hex()))
                offset += 1
        return result
    functions = []
    for target in (0x36E5400, 0x36E55B0, 0x36E6220, 0x36E5C70, 0x36DF9B0,
                   0x36CD810, 0x36CDAC0, 0x2E26110, 0x36DAE10,
                   0x36D0450, 0x36D0E80, 0x36CC610, 0x2E256F0,
                   0x36D2E5E, 0x36D2FC5):
        start, end, unwind = next(row for row in exceptions if row[0] <= target < row[1])
        code = native.rd(start, end-start)
        instructions = [dict(address=hex(row.address), bytes=row.bytes.hex(),
            asm=(row.mnemonic+' '+row.op_str).rstrip()) for row in native.MD.disasm(code, start)]
        assert sum(len(bytes.fromhex(row['bytes'])) for row in instructions) == len(code)
        current = native.PE.get_data(start-native.IB, end-start)
        functions.append(dict(queried_address=hex(target),
            range_from_current_pe_exception_table=[hex(start), hex(end)], unwind_info_rva=hex(unwind),
            historical_sha256=sha256(code).hexdigest(), current_pe_sha256=sha256(current).hexdigest(),
            historical_equals_current_pe=code == current, instructions=instructions))
    asm = {row['address']: row['asm'] for function in functions for row in function['instructions']}
    checks = {
        '0x36e548e': 'cmp byte ptr [r14 + 0x98], 0',
        '0x36e54f6': 'call 0x36e6e60',
        '0x36e5500': 'movzx ecx, byte ptr [rax + 0x180]',
        '0x36e550d': 'mov byte ptr [r14 + 0x70], cl',
        '0x36e5514': 'call 0x36e55b0',
        '0x36e5519': 'mov rcx, qword ptr [r14 + 0x78]',
        '0x36e5520': 'xor edx, edx',
        '0x36e5522': 'call qword ptr [rax + 8]',
        '0x36e552b': 'call qword ptr [rax + 0x38]',
        '0x36e55d5': 'cmp byte ptr [rcx + 0x70], 0',
        '0x36e565c': 'lea rax, [rip + 0x20addad]',
        '0x36e5670': 'mov qword ptr [rsi + 0x78], rax',
        '0x36e572c': 'lea rax, [rip + 0x20aeced]',
        '0x36e5740': 'mov qword ptr [rsi + 0x78], rax',
        '0x36e578f': 'mov byte ptr [rcx + 0x2b], al',
        '0x36e63ff': 'call 0x36cd810',
        '0x36cd932': 'call 0x36cdac0',
        '0x36cdb2a': 'movss dword ptr [r8 + 0x3c], xmm0',
        '0x36cdb3b': 'movss dword ptr [r8 + 0x40], xmm1',
        '0x36cdb4c': 'movss dword ptr [r8 + 0x44], xmm0',
        '0x2e26201': 'lea rax, [rip + 0x2892898]',
        '0x2e262e6': 'lea rax, [rip + 0x28927e3]',
        '0x2e263fa': 'lea rax, [rip + 0x289278f]',
        '0x36db137': 'lea rdx, [rbp - 0x60]',
        '0x36db13f': 'call 0x36d0e80',
        '0x36d0ec2': 'call 0x36d0450',
        '0x36d068c': 'call 0x2e256f0',
        '0x36cc690': 'call 0x2e256f0',
        '0x36cc6fa': 'call 0x36d2e10',
        '0x36cc690': 'call 0x2e256f0',
        '0x36cc6e0': 'add r14, 0xa8',
        '0x2e25773': 'mov rax, qword ptr [rsi + 0x20]',
        '0x2e25777': 'mov qword ptr [rdi + 0x20], rax',
        '0x2e25783': 'mov eax, dword ptr [rsi + 0x2c]',
        '0x2e25792': 'mov dword ptr [rdi + 0x34], eax',
        '0x2e257ab': 'mov dword ptr [rdi + 0x44], eax',
        '0x36d2ed1': 'mov qword ptr [rax + 0x20], rcx',
        '0x36d2f6e': 'call 0x733fc0',
        '0x36d2f73': 'inc dword ptr [rbp + 0x20]',
        '0x36d2f8b': 'mov rax, qword ptr [rsi + 0xb0]',
        '0x36db265': 'lea rdx, [rbp - 0x60]',
        '0x36db269': 'call 0x2e26110',
        '0x36db27c': 'mov rbx, qword ptr [rbp - 0x60]',
        '0x36db340': 'imul r14, rax, 0xa8',
        '0x36db369': 'mov rax, qword ptr [r10 + 0x28]',
        '0x36db372': 'movss xmm2, dword ptr [r10 + 0x38]',
        '0x36db378': 'movss xmm0, dword ptr [r10 + 0x3c]',
        '0x36db384': 'movss xmm1, dword ptr [r10 + 0x34]',
        '0x36db39b': 'movups xmm0, xmmword ptr [r10 + 0x44]',
        '0x36db4ad': 'call 0x2962730',
        '0x36db4cc': 'add r11, 0x3a',
        '0x36db5d2': 'mov edx, 0x71ad',
        '0x36db68d': 'mov rax, qword ptr [r8 + rbx + 0x28]',
        '0x36db766': 'add r14, 0x35',
        '0x36db8ca': 'mov edx, 0x71af',
        '0x36dba9d': 'mov edx, 0x71b1',
        '0x36dbc5c': 'call 0x1d4f150',
    }
    for address, expected in checks.items():
        assert asm[address] == expected, (address, asm[address], expected)
    selection_record_callers = direct_call_sites(0x36CC610)
    assert len(selection_record_callers) == 8, selection_record_callers
    leaf = native.rd(0x36E5550, 8)
    assert leaf == bytes.fromhex('c6819800000001c3')
    tables = [vtable_evidence(address, count) for address, count in (
        (0x5793410, 2), (0x5794420, 2), (0x5795738, 2),
        (0x56B8AA0, 5), (0x56B8AD0, 5), (0x56B8B90, 5))]
    assert tables[0]['type_name'] == '.?AVAlignMove@PlacePlaneModel@@'
    assert tables[0]['entries'][1]['target'] == '0x36e6220'
    assert tables[1]['type_name'] == '.?AVFreeMove@PlacePlaneModel@@'
    assert tables[1]['entries'][1]['target'] == '0x36e5c70'
    assert tables[2]['type_name'] == '.?AVMove@PlacePlaneModel@@'
    assert [row['type_name'] for row in tables[3:]] == [
        '.?AVAddMergeDataBuilder@PlaceObjectMergeDetail@@',
        '.?AVDeleteMergeDataBuilder@PlaceObjectMergeDetail@@',
        '.?AVModifyMergeDataBuilder@PlaceObjectMergeDetail@@']
    report = dict(schema='villa-plane-transform-contract-v1', as_of='2026-11-30',
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            dump=str(native.DUMP_PATH), dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        reused=dict(path=str(prior_path), sha256=sha256(prior_bytes).hexdigest()),
        functions=functions, leaf=dict(range=['0x36e5550', '0x36e5558'], bytes=leaf.hex(),
            sha256=sha256(leaf).hexdigest(), asm=['mov byte ptr [rcx + 0x98], 1', 'ret']),
        vtables=tables, instruction_checks=checks,
        observations=[
            '前轮所谓初始化目标0x36e5550只有设置this+0x98为1和ret，不构造根实体或变换。',
            '0x36e5400读取单例+0x180的模式标记，经0x36e55b0切换AlignMove/FreeMove，再以RDX=0调用helper+8并调用自身+0x38刷新。不是已证实的71AD载荷解析。',
            'AlignMove在0x36e63ff调用0x36cd810，其在0x36cd932调用0x36cdac0；后者更新选中记录位置并发送内部通知，不能将通知函数等同网络发送。',
            '0x36dae10在0x36db13f通过0x36d0e80取得编辑记录；后者调用0x36d0450从已有记录复制并筛选。发送前0x36db269调用0x2e26110处理合并信息；遍历记录步长0xa8。创建分支将记录+0x28、+0x34/38/3c、+0x44复制到请求的父RID、XYZ及四元数字段，创建内存行步长0x3a。',
            '0x2e26110内创建的三种构造器vtable分别为56b8aa0/56b8ad0/56b8b90，当前PE的RTTI明确属于PlaceObjectMergeDetail的Add/Delete/ModifyMergeDataBuilder；这里的间接调用不可直接当作普通底板生成路径。',
            '0x36cc610逐条复制步长0xa8的既有记录，并由0x2e256f0保留嵌套对象+0x20至+0x68字段；随后0x36d2e10及相邻异常表代码以记录键维护索引容器。这个路径证明原记录被复制和索引，不证明其中字段的坐标语义、土地根RID或世界变换。',
            '同一函数构造移动内存行步长0x35，并分别选择71AD、71AF、71B1，汇合到0x1d4f150发送边界。现有CREATE_ROW和MOVE_ROW的字段顺序及大小与此一致。',
            '当前证据没有确定这些XYZ相对父节点还是世界坐标，也没有取得土地根RID/变换；不改变现有坐标校验，不合成501/509底板或模板。'
        ],
        selection_record_callers=dict(target='0x36cc610', direct_call_sites=selection_record_callers,
            scan_scope='mapped historical dump regions; E8 rel32 sites validated by decoding from current PE exception ranges; indirect calls excluded'),
        next_boundary=dict(edit_record_merge_processing='0x2e26110; PlaceObjectMergeDetail',
            record_snapshot='0x36d0450 -> 0x36d0e80',
            selection_record_creation='0x36cc610 -> 0x36d2e10; selection index expanded; caller supplying source records remains unresolved',
            actual_request_builder='0x36dae10', root_rid=None, root_transform=None,
            entity_xyz_local_or_world=None),
        limits=[
            '当前PE异常表只用于指定半开取字节窗口；部分窗口包含ret之后的其他分支或int3，完整线性解码不证明单一函数或全部路径可达。',
            '原始历史代码与当前PE逐段分别留hash，未证明实时等价；RTTI/vtable读取当前磁盘PE。',
            '只读本地历史资源；未启动游戏、发送请求或修改角色存档。'
        ],
        validation=dict(complete_byte_windows=len(functions), leaf_ranges=1,
            instruction_checks=len(checks), vtables=len(tables), client_launched=False))
    output = Path(__file__).with_name('villa_plane_transform_contract_20261130.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), **report['validation']), ensure_ascii=False))
