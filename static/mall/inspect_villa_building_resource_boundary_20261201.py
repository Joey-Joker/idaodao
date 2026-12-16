"""保存原71B6水池字段与动态布局资源边界，不把计数或预览RID当作底板。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.inspect_villa_entity_create_transform_20261130 import (
    current_vtable_evidence, function_evidence, native)
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM


def window(start, end):
    raw = native.rd(start, end-start)
    rows = [dict(address=hex(row.address), bytes=row.bytes.hex(),
                 asm=(row.mnemonic+' '+row.op_str).rstrip())
            for row in native.MD.disasm(raw, start)]
    if sum(len(bytes.fromhex(row['bytes'])) for row in rows) != end-start:
        raise ValueError(f'显式字节窗口未完整解码: {start:#x}..{end:#x}')
    current = native.PE.get_data(start-native.IB, end-start)
    return dict(range=[hex(start), hex(end)], historical_sha256=sha256(raw).hexdigest(),
                current_pe_sha256=sha256(current).hexdigest(),
                historical_equals_current_pe=raw == current, instructions=rows)


if __name__ == '__main__':
    functions = [function_evidence(address) for address in (
        0x1745270, 0x140A300, 0x2E1B590, 0x3677450, 0x174C170,
        0x6FE7A0, 0x6FFCF0, 0x716C60, 0x7163F0, 0x716340, 0x715AC0, 0x742550,
        0x2E30C60, 0x2E329F0)]
    windows = [window(start, end) for start, end in (
        (0x3BB27D0, 0x3BB2B80), (0x3BB2E2A, 0x3BB2EF5),
        (0x2E27070, 0x2E27230), (0x6FFBF0, 0x6FFCF0), (0x715860, 0x715874))]
    asm = {row['address']: row['asm'] for item in functions+windows for row in item['instructions']}
    checks = {
        '0x3bb2a0f': 'lea rdx, [rdi + 0x1224]',
        '0x3bb2a26': 'movzx eax, word ptr [rdi + 0x1224]',
        '0x3bb2a54': 'lea rcx, [rdi + 0x1226]',
        '0x3bb2e2a': 'movzx eax, word ptr [rbx + 0x1224]',
        '0x3bb2e31': 'lea r9, [rip + 0x1c302a8]',
        '0x3bb2ec3': 'lea rcx, [rbx + 0x1226]',
        '0x3bb2eec': 'cmp bp, word ptr [rbx + 0x1224]',
        '0x2e271d5': 'movzx r11d, word ptr [rsi + 0x1224]',
        '0x2e271dd': 'lea rbx, [rsi + 0x1226]',
        '0x2e2720c': 'call 0x2e30c60',
        '0x2e30dd1': 'call 0x2e329f0',
        '0x2e32a1b': 'movzx edi, r9w',
        '0x2e32a73': 'movzx r8d, word ptr [r15]',
        '0x2e32a77': 'movzx edx, word ptr [r15 - 2]',
        '0x2e32be1': 'add r15, 8',
        '0x36774d2': 'movabs rsi, 0xabcdefcc00000001',
        '0x36774f7': 'call 0x140a300',
        '0x174c358': 'lea r15, [r13 + 0x18]',
        '0x174c394': 'call 0x6fe7a0',
        '0x174c399': 'mov qword ptr [r13 + 0x28], rax',
        '0x6fe975': 'call 0x6ffbf0',
        '0x6ffcbd': 'call 0x6ff2b0',
        '0x716cc6': 'xor edx, edx',
        '0x716ccb': 'call 0x716f90',
        '0x715e14': 'call 0x742550',
        '0x715e42': 'cmp edi, 1',
        '0x715867': 'cmp edx, 1',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError(f'原指令变化: {address}: {asm[address]}')
    names = {0x57E30E0: '[wPool_count]', 0x57E30F0: '[astPool_arr]'}
    for address, expected in names.items():
        if native.string(address) != expected:
            raise ValueError(f'原字段名变化: {address:#x}')
    tables = [current_vtable_evidence(address, slots) for address, slots in (
        (0x547EBB8, 6), (0x535D368, 10), (0x535D4B0, 4))]
    if [table['complete_object_locator']['type_name'] for table in tables] != [
            '.?AVQSDynamicLayout@@', '.?AVQSPkgDiskFilePolicy@@', '.?AVQSGameObjPolicy@@']:
        raise ValueError('当前PE原生布局/资源策略类型变化')
    probes = []
    for count in (0, 1, 51):
        row = struct.pack('>4H', 7, 1, 2, 3)
        payload = (struct.pack('>QQ5i', 0x7300000000000001, 0x10000034FA031, 2, 260007, 1, 0, 277)
                   +bytes(277)+struct.pack('>H', count)+row*count+struct.pack('>fi', 50117.375, 0))
        cpu = CPU(payload)
        cpu.reg.update(rdx=0x71B6, r8=STREAM)
        result = cpu.run(0x3BB73C0)
        if count <= 50:
            if result != (0, len(payload)) or cpu.read(OUTPUT+0x1224, 2) != count:
                raise ValueError('原水池数组计数解码未完整成功')
            if count and cpu.read(OUTPUT+0x1226, 2) != 7:
                raise ValueError('原水池首条记录未保留')
        elif result[0] == 0:
            raise ValueError('原水池数组超过50条未拒绝')
        probes.append(dict(pool_count=count, body_bytes=len(payload), decoder_result=result,
                           native_pool_count=cpu.read(OUTPUT+0x1224, 2)))
    output = Path(__file__).with_name('villa_building_resource_boundary_contract_20261201.json')
    index = output.with_name('villa_floor_resource_index_contract_20261201.json')
    index_report = json.loads(index.read_bytes())
    report = dict(schema='villa-building-resource-boundary-v1', as_of='2026-12-01',
        scope=dict(offline_only=True, game_started=False, production_role_saves_modified=False),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        functions=functions, explicit_windows=windows, instruction_checks=checks, vtables=tables,
        original_field_names={hex(address): value for address, value in names.items()}, decoder_probes=probes,
        observations=[
            '71B6在池塘位图后发送的是wPool_count及8字节astPool_arr记录，不是家具或底板模板ID；不能将0计数改为501。',
            '原生处理器将消息+0x1224计数和+0x1226条目交给池塘网格处理路径；坐标字段按u16读取，条目步长8。',
            'QSDynamicLayout的资源名保存在对象+0x18；渲染管理器经6fe7a0/6ffbf0加载并将资源指针存到+0x28。',
            '资源策略注册kind0为QSGameObjPolicy；其路径构造器拆分点号/斜杠并支持Cache前缀，扩展名getter按格式参数选择bin或xml。',
            '3677450创建局部动态布局时使用abcdefcc00000001；没有网络权威土地根RID的证据。',
        ],
        prior_index_probe=dict(path=str(index), sha256=sha256(index.read_bytes()).hexdigest(),
            archive_count=index_report['archive_count'], index_records=index_report['index_records'],
            hits=index_report['hits']),
        limits=[
            '历史解密代码与当前PE元数据分开留hash；这不是本轮执行游戏或实时字节等价验证。',
            '显式窗口可跨PE异常表片段，不把单个片段误称完整逻辑函数。',
            'V2记录已步进至EOF，但V2/V4文件名哈希相同尚无独立证据，有限路径阴性不能证明资源不存在。',
            '这些路径未提供501/509/510初始XYZ、四元数、父节点或默认模板1/5/6/7实体清单。',
        ], producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), instruction_checks=len(checks), decoder_probes=probes), ensure_ascii=False))
