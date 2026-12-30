"""核对方案封面的原始消费链与7290客户端后续查询，避免把照片或槽位当布局。"""
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
from static.mall.inspect_villa_scheme_orientation_20261201 import ARCHIVE, path_hash, abc, dis
from static.mall import emulate_empty_actor as emulator


def save_ack_probe(pid, cached):
    land = 0x7300000000000001
    payload = struct.pack('>iiiiQQ', 0, 0, pid, 1, land, pid)
    cpu = emulator.CPU(payload)
    cpu.reg.update(rdx=0x7290, r8=emulator.STREAM)
    if cpu.run(0x3BAC610) != (0, len(payload)):
        raise ValueError('原7290解码失败')
    cache, rows = emulator.OUTPUT+0x1f0000, emulator.OUTPUT+0x30000
    cpu.write(cache, rows, 8)
    cpu.write(cache+8, rows+len(cached)*0x20000, 8)
    for index, saved_pid in enumerate(cached):
        cpu.write(rows+index*0x20000, saved_pid, 8)
        cpu.write(rows+index*0x20000+8, index, 4)
    cpu.reg.update(rcx=emulator.OUTPUT-4, rsp=emulator.STACK+0x80000)
    cpu.write(cpu.reg['rsp'], 0, 8)
    sent = []
    original = emulator.instruction

    def instruction(address):
        if address == 0x2E26C10:
            cpu.reg['rax'] = cache
            return next(native.MD.disasm(b'\xc3', address))
        if address == 0x1D4F150:
            sent.append(dict(mid=hex(cpu.get('rdx')), native_body=cpu.bytes(cpu.get('r8'), cpu.get('r9')).hex()))
            return next(native.MD.disasm(b'\xc3', address))
        return original(address)

    with patch.object(emulator, 'instruction', side_effect=instruction):
        cpu.run(0x2E289D0)
    expected = dict(mid='0x728d', native_body=(struct.pack('<iiQ', 0, 1, pid)+bytes(72)).hex()) if pid in cached else dict(
        mid='0x7289', native_body=bytes(4).hex())
    if sent != [expected]:
        raise ValueError(f'原7290处理器的后续查询变化: {pid}: {sent}')
    wire = struct.pack('>iiQ', 0, 1, pid) if pid in cached else bytes(4)
    query = emulator.CPU(wire)
    query.reg.update(rdx=int(sent[0]['mid'], 16), r8=emulator.STREAM)
    if (query.run(0x3BAC610) != (0, len(wire))
            or query.bytes(emulator.OUTPUT, len(bytes.fromhex(sent[0]['native_body']))).hex() != sent[0]['native_body']):
        raise ValueError('原后续查询解码结果与发送结构不一致')
    sent[0]['matching_wire_body'] = wire.hex()
    return dict(pid=pid, cached_pids=list(cached), wire=payload.hex(), consumed=len(payload),
                decoded_handler='0x2e289d0', sent=sent, interpreted_instructions=cpu.steps)


def original_scheme_image_ui():
    member = 'Data/UI/VillaSchemePanel.swf'
    with ARCHIVE.open('rb') as stream:
        header = stream.read(24)
        index_raw = stream.read(struct.unpack_from('<I', header, 8)[0]*12)
        index = dict(struct.iter_unpack('<QI', index_raw))
        member_offset = index[path_hash(member)]
        stream.seek(member_offset)
        packed = stream.read(struct.unpack('<I', stream.read(4))[0])
    raw = zstd.decompress(packed)
    pos = 8+(5+4*(raw[8] >> 3)+7)//8+4
    blocks = []
    while pos+2 <= len(raw):
        tag, = struct.unpack_from('<H', raw, pos)
        pos += 2
        kind, size = tag >> 6, tag & 63
        if size == 63:
            size, = struct.unpack_from('<I', raw, pos)
            pos += 4
        start = pos
        pos += size
        if kind == 82:
            begin = raw.index(0, start+4)+1
            source = raw[begin:pos]
            decoded = abc(source)
            methods = []
            for mid in (134, 304, 335):
                body = next(row for row in decoded['bodies'] if row['method'] == mid)
                methods.append(dict(method=mid, traits=decoded['methods'][mid]['traits'],
                    sha256=sha256(bytes.fromhex(body['code'])).hexdigest(), code=body['code'],
                    instructions=dis(decoded, mid).splitlines()))
            blocks.append(dict(abc_offset=begin, sha256=sha256(source).hexdigest(), methods=methods))
        if kind == 0:
            break
    if len(blocks) != 1:
        raise ValueError('原方案面板ABC数量变化')
    checks = []
    for mid, offset, symbol in ((134, 0x69, 'image'), (134, 0x81, 'flash.net::URLRequest'),
                                (134, 0xc1, '::load'), (335, 0x4, '::image_path'),
                                (335, 0x9, '::image_engine_path'), (335, 0x18, 'Load')):
        method = next(row for row in blocks[0]['methods'] if row['method'] == mid)
        instruction, = [line for line in method['instructions'] if line.startswith(f'{offset:04x} ')]
        if not instruction.rstrip().endswith(symbol):
            raise ValueError(f'原封面图片消费变化: method{mid} {offset:#x}')
        checks.append(dict(method=mid, offset=hex(offset), symbol=symbol))
    return dict(member=member, archive=str(ARCHIVE), index_offset=member_offset,
        archive_index_sha256=sha256(index_raw).hexdigest(), compressed_sha256=sha256(packed).hexdigest(),
        decoded_sha256=sha256(raw).hexdigest(), abc=blocks[0], checks=checks)


if __name__ == '__main__':
    windows = [function_evidence(address) for address in (
        0x3688230, 0x2E354B0, 0x3687C40, 0x3687D80, 0x3687F30,
        0x29A85C0, 0x36BD7D0, 0x36BDC90, 0x3687EC0)]
    start, end = 0x2E289D0, 0x2E28AAE
    code = native.rd(start, end-start)
    instructions = [dict(address=hex(row.address), bytes=row.bytes.hex(),
        asm=(row.mnemonic+' '+row.op_str).rstrip()) for row in native.MD.disasm(code, start)]
    if sum(len(bytes.fromhex(row['bytes'])) for row in instructions) != end-start:
        raise ValueError('7290热/冷处理窗口解码不完整')
    handler = dict(range=[hex(start), hex(end)], sha256=sha256(code).hexdigest(), instructions=instructions)
    asm = {row['address']: row['asm'] for window in [*windows, handler] for row in window['instructions']}
    checks = {
        '0x36882b6': 'call 0x2e354b0',
        '0x36882ca': 'mov dword ptr [rsp + 0x84], eax',
        '0x2e355c5': 'cmp rbx, 0x1dfb0',
        '0x2e355d9': 'call 0x72af00',
        '0x368811c': 'call 0x3687c40',
        '0x3688129': 'call 0x3687d80',
        '0x368812f': 'movsxd r8, dword ptr [r14 + 0x78]',
        '0x3688133': 'lea rdx, [r14 + 0x7c]',
        '0x368813b': 'call 0x29a85c0',
        '0x3688169': 'lea rcx, [rbx + 0x30]',
        '0x3688172': 'lea rcx, [rbx + 0x48]',
        '0x29a8635': 'call 0x72af00',
        '0x36bd90d': 'lea rdx, [r14 + 0x30]',
        '0x36bd91b': 'call 0x6a85e0',
        '0x36bd952': 'call 0x750db0',
        '0x36be030': 'lea rdx, [rip + 0x1f41799]',
        '0x36be037': 'call 0x2f86010',
        '0x2e289fb': 'movsxd rbx, dword ptr [rcx + 8]',
        '0x2e28a10': 'cmp qword ptr [rcx], rbx',
        '0x2e28a15': 'add rcx, 0x20000',
        '0x2e28a40': 'mov edx, 0x7289',
        '0x2e28a60': 'jmp 0x3687ec0',
        '0x3687f0f': 'mov edx, 0x728d',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError(f'原封面/保存刷新链变化: {address}: {asm[address]}')
    literals = {hex(address): native.string(address) for address in (
        0x56B6398, 0x56B6330, 0x578C490, 0x55FF7D0, 0x535B778)}
    if literals['0x578c490'] != 'cover_%d.jpg' or literals['0x55ff7d0'] != 'SnapShotFinish':
        raise ValueError('原封面/截图名字变化')
    ui = original_scheme_image_ui()
    probes = [save_ack_probe(pid, cached) for pid in range(1, 10) for cached in (tuple(range(1, 10)), (0,)*9)]
    # 控制组表明若把保存槽下标3误当PID返回，原客户端会查询PID3，而非目标PID4。
    control = save_ack_probe(3, tuple(range(1, 10)))
    map_archive = native.ROOT / 'SFC/TableBin.sfc'
    map_member = 'Cache/Data/Table/MapConfig.bin'
    with map_archive.open('rb') as stream:
        header = stream.read(12)
        index_raw = stream.read(struct.unpack_from('<I', header, 8)[0]*12)
        index = dict(struct.iter_unpack('<QI', index_raw))
        map_offset = index[path_hash(map_member)]
        stream.seek(map_offset)
        packed_map = stream.read(struct.unpack('<I', stream.read(4))[0])
    raw_map = zstd.decompress(packed_map)
    if (sha256(packed_map).hexdigest() != 'c6a201d1325189af3fa94b3267c699678423bee897a4f8df11932609f2124106'
            or sha256(raw_map).hexdigest() != '717a88868180791b6171a74f55166a353ce5df1993640c9c79dbc8a537217e1f'
            or raw_map[:15] != bytes((14,))+b'MapConfigTable'):
        raise ValueError('原编译地图配置成员变化')
    map_source = dict(archive=str(map_archive), member=map_member, offset=map_offset,
        index_sha256=sha256(index_raw).hexdigest(), compressed_bytes=len(packed_map),
        compressed_sha256=sha256(packed_map).hexdigest(), decoded_bytes=len(raw_map),
        decoded_sha256=sha256(raw_map).hexdigest(), prefix_hex=raw_map[:47].hex(),
        parse_status='only class-name prefix identified; remaining body not interpreted; no map/root transforms inferred')
    report = dict(schema='villa-photo-and-save-ack-contract-v1', as_of='2026-12-01',
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            historical_map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest(),
            script_sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        functions=windows, ack_handler=handler, instruction_checks=len(checks), literals=literals,
        original_image_ui=ui, save_ack_probes=probes, non_target_slot_control=control,
        compiled_map_source=map_source,
        observed=[
            '原保存发送者从截图图片路径读取最多122800字节，长度及原字节作为stPhoto发送。',
            '收到ptype0详情后，原处理器把stPhoto原字节写到temp/villa_temp/<角色>/cover_<槽位>.jpg；缓存保留对应图片路径。',
            '原详情转换把该路径写到image字段；原SWF SchemeItem.SetData用URLRequest及Loader.load显示该图片，截图完成也进入图片预览。',
            '原7290成功处理器把body+8的int32与缓存行PID比较；找到则发728D查询该PID，找不到则发7289刷新列表。当前本地回包使用PID符合此消费链，不能改为简单回显零基保存下标。',
        ],
        scope=dict(game_started=False, official_services_contacted=False, production_save_modified=False,
            native_execution=False, production_code_changed=False,
            replay='actual decoded instructions; cache getter and packet send are bounded stubs; no GUI/runtime acceptance'),
        unresolved=[
            '本报告确认已追踪的封面消费路径，不宣称穷尽所有客户端代码；该路径未给出默认模板家具XYZ/quat或底板根变换。',
            'detail_array各QWORD的完整业务语义、模板1/5/6/7实体清单及底板原始创建数据仍未恢复。',
            'REA/IDA可识别当前EXE，但反编译上游fetch failed；本轮已关闭目标，使用现有历史指令与当前PE分别保留校验。',
            '用户本轮确认只有当前客户端；原MapConfig.bin成员已定位并核对压缩/解压SHA256，正文尚未解析，不能据其前缀构造地图路径或底板。',
        ])
    output = Path(__file__).with_name('villa_photo_and_save_ack_contract_20261201.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf8')
    print(json.dumps(dict(output=str(output), instruction_checks=len(checks), ui_checks=len(ui['checks']),
        save_ack_probes=len(probes), controls=1), ensure_ascii=False))
