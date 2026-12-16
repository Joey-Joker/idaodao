"""7304可编辑土地缓存与36d5540权限判定的有界离线证据。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall import emulate_empty_actor as interpreter
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
from static.mall.inspect_villa_entity_create_transform_20261130 import native


class Boundary(Exception):
    pass


def permission_probe(land, owner, actor, allowed):
    # 仅提供当前角色接口和7304已登记缓存；判定/哈希碰撞遍历解释原指令。
    base = interpreter.OUTPUT+0x100000
    global_context, player, vtable, descriptor, manager, buckets = (base+n for n in
        (0, 0x1000, 0x2000, 0x3000, 0x4000, 0x5000))
    class ProbeCPU(interpreter.CPU):
        def bytes(self, address, size):
            if address == 0x6EE5058 and size == 8:
                return struct.pack('<Q', global_context)
            return super().bytes(address, size)
    cpu = ProbeCPU(b'')
    cpu.write(global_context+0x130, player, 8)
    cpu.write(player+0x20, vtable, 8)
    cpu.write(descriptor+0x10, owner, 8)
    cpu.write(descriptor+0x20, land, 8)
    cpu.write(manager+0x38, buckets, 8)
    cpu.write(manager+0x40, 4, 4)
    sentinel = base+0x6000
    cpu.write(buckets+32, sentinel, 8)
    for index, rid in enumerate(allowed):
        node = base+0x6100+index*0x40
        bucket = buckets+(rid%4)*8
        cpu.write(node, rid, 8)
        cpu.write(node+0x30, cpu.read(bucket, 8), 8)
        cpu.write(bucket, node, 8)
    cpu.reg.update(rcx=base+0x7000, rdx=descriptor)
    original = interpreter.instruction
    calls = []
    def instruction(address):
        if address in (0x36D5569, 0x36D557D, 0x36D558F):
            raise Boundary(address)
        return original(address)
    interpreter.instruction = instruction
    start = 0x36D5540
    try:
        while True:
            try:
                value, _ = cpu.run(start)
                break
            except Boundary as stop:
                site = stop.args[0]
                calls.append(hex(site))
                if site == 0x36D5569:
                    cpu.put('rax', actor)
                    start = 0x36D556F
                elif site == 0x36D557D:
                    cpu.put('rax', manager)
                    start = 0x36D5582
                else:
                    quotient, remainder = divmod((cpu.get('rdx') << 64) | cpu.get('rax'), cpu.get('r8'))
                    cpu.put('rax', quotient)
                    cpu.put('rdx', remainder)
                    start = 0x36D5592
    finally:
        interpreter.instruction = original
    expected = owner == actor or land in allowed
    if bool(value & 255) != expected:
        raise ValueError(('native edit permission mismatch', land, owner, actor, allowed, value))
    return dict(land=land, owner=owner, actor=actor, allowed=list(allowed),
        permitted=bool(value & 255), instructions=cpu.steps, stubbed_calls=calls)


def decode_rows(body):
    cpu = interpreter.CPU(body)
    cpu.reg.update(rdx=0x7304, r8=interpreter.STREAM, r9=1)
    status, consumed = cpu.run(0x3BAC610)
    status = status-2**32 if status >= 2**31 else status
    rows = []
    if status == 0:
        rows = [struct.unpack('<QQ6i', cpu.bytes(interpreter.OUTPUT+4+40*i, 40))
                for i in range(cpu.read(interpreter.OUTPUT, 4))]
    return status, consumed, rows


def cache_copy_probe(row):
    cpu = interpreter.CPU(b'')
    source, target = interpreter.OUTPUT+0x10000, interpreter.OUTPUT+0x20000
    raw = struct.pack('<QQ6i', *row)
    cpu.write(source, int.from_bytes(raw, 'little'), len(raw))
    cpu.write(cpu.get('rsp')+0x38, target, 8)
    cpu.put('r14', source)
    run_window(cpu, 0x2E2B1F8, {0x2E2B219})
    actual = cpu.bytes(target+8, 40)
    if actual != raw:
        raise ValueError('7304缓存拷贝改变了原字段')
    return dict(row=list(row), copied_bytes=actual.hex(), instructions=cpu.steps,
        boundary='hash node insertion/allocation provided; only original 40-byte copy executed')


def scene_copy_probe(attributes, owner):
    cpu = interpreter.CPU(b'')
    source, incoming, node = (interpreter.OUTPUT+n for n in (0x10000, 0x20000, 0x30000))
    rectangle = tuple(int(attributes[k]) for k in ('iPosX', 'iPosY', 'iLengthX', 'iLengthY'))
    land = 0x7400000000000000 | int(attributes['iLandID'])
    slot, district = int(attributes['iSlotID']), int(attributes['iDistrictID'])
    height = 50117.375
    cpu.write(source+8, slot, 4)
    cpu.write(source+0x20, district, 4)
    for i, value in enumerate(rectangle):
        cpu.write(source+0x34+i*4, value, 4)
    cpu.write(incoming, land, 8)
    cpu.write(incoming+8, slot, 4)
    cpu.write(incoming+12, owner, 8)
    cpu.write(incoming+20, int.from_bytes(struct.pack('<f', height), 'little'), 4)
    cpu.reg.update(rbx=source, rbp=incoming+20, r13=interpreter.OUTPUT+0x40000)
    start = 0x2E2AA8F
    modeled = []
    while True:
        site = run_window(cpu, start, {0x2E2AAEA, 0x2E2AB02, 0x2E2AB06, 0x2E2AB0A, 0x2E2AB23})
        if site == 0x2E2AB23:
            break
        if site == 0x2E2AAEA:
            if cpu.get('rdx') != cpu.get('rsp')+0x48 or cpu.get('r9') != incoming:
                raise ValueError('72F6矩形哈希插入键或返回位置变化')
            cpu.write(cpu.get('rsp')+0x48, node, 8)
            start = 0x2E2AAEF
        elif site == 0x2E2AB06:
            # SSE MOVSS reg,reg preserves destination bits 127:32.
            cpu.put('xmm1', (cpu.get('xmm1') & ~0xFFFFFFFF) | (cpu.get('xmm6') & 0xFFFFFFFF))
            modeled.append(dict(site=hex(site), operation='MOVSS register low lane; preserve upper lanes'))
            start = 0x2E2AB0A
        else:
            imm = 0xD2 if site == 0x2E2AB02 else 0xC9
            before = cpu.get('xmm1')
            lanes = [(before >> (32*i)) & 0xFFFFFFFF for i in range(4)]
            cpu.put('xmm1', sum(lanes[(imm >> (2*i)) & 3] << (32*i) for i in range(4)))
            modeled.append(dict(site=hex(site), operation='SHUFPS xmm1,xmm1', immediate=imm))
            start = 0x2E2AB06 if site == 0x2E2AB02 else 0x2E2AB0E
    got = struct.unpack('<4iQf4xQ2i', cpu.bytes(node+8, 48))
    if got != (*rectangle, owner, height, land, slot, district):
        raise ValueError(('72F6场景缓存字段变化', got, rectangle, owner, land, slot, district))
    return dict(slot=slot, shared=attributes.get('bIsShared') == 'TRUE', rectangle=list(rectangle),
        owner=owner, land=land, height=height, instructions=cpu.steps, modeled_instructions=modeled,
        boundary='table row and hash insertion fixture; original 72F6 field-copy window otherwise interpreted')


if __name__ == '__main__':
    windows = [window(a, b) for a, b in (
        (0x1D5202B, 0x1D5203F), (0x2E2B170, 0x2E2B47E),
        (0x36D5540, 0x36D55E6), (0x36D5430, 0x36D5533),
        (0x3BA9850, 0x3BA9928), (0x3BA1AC0, 0x3BA1CFC),
        (0x2E2AA8F, 0x2E2AB23), (0x2E2D2F0, 0x2E2D513))]
    asm = {i['address']: i['asm'] for w in windows for i in w['instructions']}
    checks = {
        '0x1d52032': 'mov edx, 0x7304',
        '0x2e2b1a7': 'lea rsi, [rax + 0x30]',
        '0x2e2b1b6': 'call 0x19b5810',
        '0x2e2b1be': 'call 0x100f6a0',
        '0x2e2b1d6': 'cmp rbp, 0xb',
        '0x2e2b1f3': 'call 0x35b36e0',
        '0x2e2b201': 'movups xmmword ptr [rax + 8], xmm0',
        '0x2e2b20a': 'movups xmmword ptr [rax + 0x18], xmm1',
        '0x2e2b214': 'movsd qword ptr [rax + 0x28], xmm0',
        '0x2e2b39b': 'mov qword ptr [rcx + 0x18], rax',
        '0x3ba98c9': 'cmp eax, 0xb',
        '0x3ba98fa': 'call 0x3ba1ac0',
        '0x36d5496': 'call 0x36d5540',
        '0x36d5573': 'cmp qword ptr [rbx + 0x10], rax',
        '0x36d5579': 'mov rbx, qword ptr [rbx + 0x20]',
        '0x36d5584': 'mov r9, qword ptr [rax + 0x38]',
        '0x36d55a1': 'cmp rbx, qword ptr [rax]',
        '0x36d55d4': 'jne 0x36d55de',
        '0x2e2aaab': 'mov rax, qword ptr [rbp - 8]',
        '0x2e2ab13': 'movups xmmword ptr [rax + 0x18], xmm1',
        '0x2e2d47b': 'call 0x36d5540',
        '0x2e2d482': 'je 0x2e2d48e',
        '0x2e2d4cf': 'je 0x2e2d4d5',
        '0x2e2d4d9': 'mov qword ptr [r14 + 0xb8], rbx',
        '0x2e2d4eb': 'call 0x2e252f0',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError((address, expected, asm[address]))
    registration = next(native.MD.disasm(native.rd(0x1D5202B, 7), 0x1D5202B))
    if registration.address+registration.size+registration.operands[1].mem.disp != 0x2E2B170:
        raise ValueError('7304 handler changed')
    names = {0x57E15D0:'[iLand_cnt]', 0x57B3000:'[ullLand_rid]', 0x57B2DC8:'[ullOwner_rid]',
        0x57B3990:'[iGrand_inst]', 0x57B39B8:'[iSub_inst]', 0x57B37D8:'[iServer_id]',
        0x57B3968:'[iDistrict_id]', 0x57E1460:'[iLand_name]', 0x57B37E8:'[iLand_id]'}
    for address, expected in names.items():
        if native.string(address) != expected:
            raise ValueError(('field label changed', hex(address), expected))
    actor, partner = 0x10000034FA031, 0x10000034FA032
    private, shared = 0x7300000000000001, 0x7400000000000021
    cases = [(private, actor, ()), (private, partner, ()), (private, partner, (private,)),
        (shared, 0, ()), (shared, 0, (shared,)), (shared, partner, (private,)),
        (shared, 0, (shared, shared+4)), (shared, 0, (shared+4,))]
    probes = [permission_probe(land, owner, actor, allowed) for land, owner, allowed in cases]
    decoder_probes, copies = [], []
    for count in (0, 1, 5, 11):
        rows = [(shared+i, 0 if i%2 else partner, 2, 1, 0, 1, 0, 33+i) for i in range(count)]
        body = struct.pack('>i', count)+b''.join(struct.pack('>QQ6i', *row) for row in rows)
        got = decode_rows(body)
        if got != (0, len(body), rows):
            raise ValueError(('7304 decode', got, rows))
        decoder_probes.append(dict(count=count, body_hex=body.hex(), status=got[0], consumed=got[1]))
        copies.extend(cache_copy_probe(row) for row in rows)
    for body, status in ((struct.pack('>i', -1), -6), (struct.pack('>i', 12), -7),
                         (struct.pack('>i', 1)+bytes(39), -2)):
        got = decode_rows(body)
        if got[0] != status:
            raise ValueError(('7304 malformed body', got, status))
        decoder_probes.append(dict(body_hex=body.hex(), status=got[0], consumed=got[1]))
    from static.mall.inspect_villa_public_neighbors_20261201 import resources
    areas = resources()['LandResTable']['rows']
    scene_probes = [scene_copy_probe(row, owner) for row in areas for owner in (0, actor, partner)]
    table = Path(__file__).resolve().parents[4]/'analysis/server_build/out/tablebin_decomp.bin'
    rules = []
    with table.open('rb') as stream:
        stream.seek(13427846)
        raw = stream.read(890)
    if not raw.startswith(b'HOME_LAND_COWORK_PLUS_DETAIL'):
        raise ValueError('原共建规则文本位置变化')
    for phrase in ('地皮之间的公共区域', '属于所有共建少侠', '所有物件'):
        if phrase.encode('utf8') not in raw:
            raise ValueError(('原共建规则文字变化', phrase))
    rules.append(dict(source=str(table), offset=13427846, length=len(raw),
                      sha256=sha256(raw).hexdigest(), text=raw.decode('utf8', 'replace')))
    report = dict(schema='villa-edit-access-contract-v1', as_of='2026-12-02',
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        windows=windows, instruction_checks=checks, labels={hex(a):v for a,v in names.items()},
        decoder_probes=decoder_probes, cache_copy_probes=copies, permission_probes=probes,
        scene_copy_probes=scene_probes, original_rules=rules,
        confirmed=['7304独立登记最多11条QQ6i土地记录；72F6矩形登记不会填充此缓存。',
            '36d5540先比较场景owner与当前actor，否则按land RID查询7304缓存；不是按owner查询。',
            '公摊fixture owner0不自动放行；RID在允许缓存时放行，缺席时拒绝。',
            '7304处理器清空旧缓存，再复制每条40字节记录，并更新已登记矩形的owner字段。',
            '原地形工具2e2d2f0按鼠标位置取矩形，调用同一36d5540权限函数；通过后才按RID取voxel。',
            '72F6按原表拷贝所有58种私地/公摊矩形、slot/district，owner与surface高度经SSE重排后分别保存，三种owner逐项核对。',
            '原HOME_LAND_COWORK_PLUS_DETAIL明确融合包含地皮之间的公共区域、属于所有共建成员、均可同时搭建；未描述公摊水体退出/转让后的持久清理规则。'],
        limitations=['仅解释历史代码，未运行游戏或完成界面验收。',
            '当前角色接口、singleton及哈希节点分配为显式fixture；0x36d558f的无符号div按RDX:RAX/R8建模；未执行整个UI消息处理器。',
            '72F6字段窗口的SHUFPS两条与MOVSS寄存器保留高位一条显式按SSE通道语义建模，未改共享解释器或声称运行整个处理器。',
            'owner0探针证明客户端允许此表达，不证明原服务端采用此公摊归属或其持久生命周期。',
            '0x7400公摊RID仅用于fixture，尚未分配正式公摊RID。'],
        producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    output = Path(__file__).with_name('villa_edit_access_contract_20261202.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf8')
    print(json.dumps(dict(output=str(output), instructions=len(checks), decoders=len(decoder_probes),
        cache_copies=len(copies), permissions=len(probes), scene_copies=len(scene_probes)), ensure_ascii=False))
