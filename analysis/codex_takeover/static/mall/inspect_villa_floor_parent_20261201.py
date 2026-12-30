"""核对地皮类型白名单、命中实体RID与编辑记录父字段的直接关联。"""
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.decode_common_reward_ptt_20261112 import path_hash
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native


if __name__ == '__main__':
    archive = native.ROOT / 'SFC/TableBin.sfc'
    member = 'Data/ClientTable/PlaceObjectConfig.xml'
    with archive.open('rb') as stream:
        header = stream.read(24)
        index = stream.read(struct.unpack_from('<I', header, 8)[0] * 12)
        entries = list(struct.iter_unpack('<QI', index))
        ordinal, offset = next((i, offset) for i, (key, offset) in enumerate(entries)
                               if key == path_hash(member))
        stream.seek(offset)
        packed = stream.read(struct.unpack('<I', stream.read(4))[0])
    raw = zstd.decompress(packed)
    source = raw.decode('utf8')
    floor_tids = [int(tid) for tid in re.findall(r'<floorTids v="(\d+)"/>', source)]
    if floor_tids != [501, 509, 510]:
        raise ValueError('原始地皮实体类型白名单变化')

    targets = (0x2E19B10, 0x36D9550, 0x36D91A0, 0x36DCEA0, 0x36E57B0, 0x36CE3B0)
    functions = [function_evidence(target) for target in targets]
    asm = {row['address']: row['asm'] for function in functions for row in function['instructions']}
    checks = {
        '0x2e19c4a': 'lea rdx, [rip + 0x289b867]',
        '0x2e19c61': 'mov edx, 0x30',
        '0x2e19c6e': 'call 0x76bac0',
        '0x36d9769': 'lea rdx, [rip + 0x1fdbbc8]',
        '0x36d9770': 'call 0x714ca0',
        '0x36d982e': 'call qword ptr [rax + 0x30]',
        '0x36d9831': 'mov qword ptr [rip + 0x3117318], rdi',
        '0x36d91ce': 'mov rax, qword ptr [rcx + 0x50]',
        '0x36d927a': 'mov eax, dword ptr [rbp + 8]',
        '0x36d9284': 'mov rcx, qword ptr [rip + 0x31178c5]',
        '0x36d928b': 'add rcx, 0x30',
        '0x36d9297': 'call 0x780650',
        '0x36d92a4': 'mov rcx, qword ptr [r15 + 0x68]',
        '0x36d92dd': 'movss xmm5, dword ptr [r12 + 4]',
        '0x36d92e4': 'movss xmm4, dword ptr [r12]',
        '0x36d92f0': 'mov ecx, dword ptr [r8 + 8]',
        '0x36d9304': 'mov eax, dword ptr [r8 + 0x10]',
        '0x36d9314': 'jbe 0x36d93e2',
        '0x36d9344': 'movss xmm2, dword ptr [rbp + 0x30]',
        '0x36d9349': 'movss xmm3, dword ptr [rbp + 0x2c]',
        '0x36d938d': 'movaps xmm0, xmm4',
        '0x36d9390': 'subss xmm0, xmm3',
        '0x36d93a7': 'sar eax, 1',
        '0x36d93b3': 'jbe 0x36d93e2',
        '0x36d93b8': 'subss xmm0, xmm2',
        '0x36d93d0': 'sar eax, 1',
        '0x36d93dc': 'ja 0x36d947c',
        '0x36d947c': 'mov rdi, qword ptr [rdi]',
        '0x36d94af': 'mov rax, rdi',
        '0x36dd0e3': 'call 0x36d91a0',
        '0x36dd0e8': 'mov qword ptr [rbx], rax',
        '0x36e590f': 'lea r9, [rsp + 0x50]',
        '0x36e591c': 'call 0x36dcea0',
        '0x36e5992': 'mov rax, qword ptr [rsp + 0x50]',
        '0x36e5997': 'cmp rax, qword ptr [rcx]',
        '0x36e599a': 'je 0x36e59a9',
        '0x36e599c': 'mov qword ptr [rcx + 0x20], rax',
        '0x36e59a0': 'movzx eax, word ptr [rsp + 0x58]',
        '0x36e59a5': 'mov word ptr [rcx + 0x28], ax',
        '0x36ce8d6': 'mov rax, qword ptr [rsp + 0x78]',
        '0x36ce8db': 'mov qword ptr [rdi + 0x20], rax',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError(f'地皮父字段数据流变化: {address}: {asm[address]}')
    strings = {}
    for address, expected in ((0x56B54B8, 'floorTids'), (0x56B5338, 'PlaceObjectConfig'),
                              (0x56B53C8, member)):
        value = native.rd(address, 100).split(b'\0', 1)[0].decode('ascii')
        if value != expected:
            raise ValueError(f'原生配置名称变化: {address:#x}')
        strings[hex(address)] = value
    if 0x36D9838 + 0x3117318 != 0x67F0B50 or 0x36D928B + 0x31178C5 != 0x67F0B50:
        raise ValueError('配置对象全局地址不一致')

    previous = Path(__file__).with_name('villa_entity_create_transform_contract_20261130.json')
    report = dict(schema='villa-floor-parent-contract-v1', as_of='2026-12-01',
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            historical_map=str(native.MAP_PATH), historical_map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest(),
            script_sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        resource=dict(archive=str(archive), member=member, path_hash=hex(path_hash(member)),
            index_sha256=sha256(index).hexdigest(), ordinal=ordinal, entry_offset=offset,
            compressed_bytes=len(packed), compressed_sha256=sha256(packed).hexdigest(),
            decoded_bytes=len(raw), decoded_sha256=sha256(raw).hexdigest(), source=source, floor_tids=floor_tids),
        strings=strings, functions=functions, instruction_checks=len(checks),
        prior_sender_contract=dict(path=str(previous), sha256=sha256(previous.read_bytes()).hexdigest()),
        observed=[
            '原表PlaceObjectConfig.floorTids包含501、509、510；0x2e19c61的属性注册偏移为0x30。',
            '0x36d9550按PlaceObjectConfig名称加载配置并把对象存入0x67f0b50；地皮命中选择器读取同一对象+0x30。',
            '0x36d91a0只遍历已存在的实体和土地缓存：实体模板须在floorTids中，命中XY和实体XY须位于同一土地矩形，且XY差绝对值小于土地半宽/半高；匹配后返回实体表键RID。',
            '0x36dcea0的地皮分支将该已有实体RID写入命中记录首QWORD；0x36e57b0把命中记录首QWORD直接写入编辑component+0x20，排除自身RID，并把命中附着索引写入+0x28。',
            '既有发送链已证明component+0x20经快照row+0x28进入CREATE_ROW.parent；因此本次直接补齐父RID的一个上游写入点。',
        ],
        unresolved=[
            '此链没有创建地皮实体，不证明实体RID等于土地RID。',
            '尚未取得地皮实体的初始XYZ/quat、资源局部枢轴或原服务端分配规则；不据此生成底板。',
            '0x36ce3b0的另一个写入点已记录，但其输入来源尚未完整追踪。',
        ],
        scope='只读原SFC成员和历史代码；每个函数保留当前PE对比哈希，不声称实时字节等价；未启动游戏、未修改正式角色档。')
    output = Path(__file__).with_name('villa_floor_parent_contract_20261201.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), functions=len(functions), instruction_checks=len(checks),
                         floor_tids=floor_tids, decoded_sha256=sha256(raw).hexdigest()), ensure_ascii=False))
