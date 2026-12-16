"""核验7278提示接收器、仓库锁定目录及已有仓库行的真实字段更新。"""
from hashlib import sha256
import json
from pathlib import Path
import struct

from housing_furniture import warehouse_packet
from static.mall.emulate_empty_actor import CPU, OUTPUT, STACK, STREAM
from static.mall.inspect_villa_owned_level_flow_20261202 import run
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native


MANAGER = OUTPUT+0x100000
RESOURCE = OUTPUT+0x110000
STORAGE = OUTPUT+0x120000
NODE = OUTPUT+0x130000
MESSAGE = OUTPUT+0x140000
TEXT = OUTPUT+0x150000
REPORT = Path(__file__).with_name('villa_unlock_receivers_contract_20261203.json')


def decoder(mid, body):
    cpu = CPU(body)
    cpu.reg.update(rdx=mid, r8=STREAM, r9=1)
    status, consumed = cpu.run(0x3BAC610)
    status = status-2**32 if status & 0x80000000 else status
    return cpu, dict(mid=hex(mid), body=body.hex(), status=status, consumed=consumed,
                     calls=cpu.calls, steps=cpu.steps)


def prompt_probe(label, ids, *, error=0, known=(), table=True):
    body = struct.pack('>iI', error, len(ids))+b''.join(struct.pack('>I', tid) for tid in ids)
    decoded, proof = decoder(0x7278, body)
    assert proof['status'] == 0 and proof['consumed'] == len(body)
    cpu = CPU(b'')
    for i, byte in enumerate(decoded.bytes(OUTPUT, len(body))):
        cpu.write(MESSAGE+4+i, byte, 1)
    cpu.write(MANAGER+0x1d58, RESOURCE if table else 0, 8)
    cpu.write(RESOURCE+0x18, int.from_bytes(b'wall\0', 'little'), 8)
    cpu.write(RESOURCE+0x27, 15, 1)
    cpu.write(TEXT, int.from_bytes(b'unlocked\0', 'little'), 16)
    for i in range(0xb0):
        cpu.write(STORAGE+i, 0xa5, 1)
    before = cpu.bytes(STORAGE, 0xb0)
    queries, posts, errors, formats, external_writes = [], [], [], [], []
    original_write = cpu.write

    def tracked_write(address, value, size):
        if not STACK <= address < STACK+0x100000:
            external_writes.append([hex(address), size])
        original_write(address, value, size)

    cpu.write = tracked_write
    current = []

    def query():
        tid = cpu.get('edx')
        queries.append(tid)
        current[:] = [tid]
        cpu.put('rax', RESOURCE if tid in known else 0)

    def localize():
        assert cpu.get('rcx') == 0x56b5f30
        formats.append(current[0])
        cpu.put('rax', TEXT)

    def chat_constructor():
        assert [cpu.get('edx'), cpu.get('r8d')] == [5, 26]
        cpu.put('rax', cpu.get('rcx'))

    cpu.put('rcx', MESSAGE)
    _, modeled = run(cpu, 0x2E2A0E0, fixtures={
        0x2E2A113: lambda: errors.append(cpu.get('ecx')),
        0x2E2A142: lambda: cpu.put('rax', MANAGER),
        0x2E2A159: query,
        0x2E2A180: localize,
        0x2E2A18B: lambda: cpu.put('rax', TEXT),
        0x2E2A1B8: lambda: None,
        0x2E2A1D9: chat_constructor,
        0x2E2A1E2: lambda: cpu.put('rcx', MANAGER),
        0x2E2A1E9: lambda: posts.append(current[0]),
        0x2E2A27B: lambda: None,
    })
    expected = [tid for tid in ids if tid in known] if not error and table else []
    assert posts == formats == expected
    assert queries == (list(ids) if not error and table else [])
    assert errors == ([error & 0xffffffff] if error else [])
    assert cpu.bytes(STORAGE, 0xb0) == before and not external_writes
    assert not cpu.calls
    return dict(label=label, decoder=proof, ids=ids, error=error, known=list(known),
                table_available=table, queried=queries, formatted= formats, posted=posts,
                error_callbacks=errors, warehouse_sentinel_unchanged=True,
                original_writes_outside_stack=external_writes, native_steps=cpu.steps,
                modeled_sites=[hex(at) for at in modeled])


def locked_probe(visible):
    cpu = CPU(b'')
    tid = 801
    cpu.write(STORAGE+0x30+0x10, NODE, 8)
    cpu.write(NODE+0x20, tid, 4)
    for i in range(0x28, 0x50):
        cpu.write(NODE+i, 0xa5, 1)
    cpu.write(RESOURCE, tid, 4)
    cpu.write(RESOURCE+0xc0, 123, 4)
    cpu.write(RESOURCE+0x130, int(visible), 1)
    cpu.write(MANAGER+0x1d58, RESOURCE, 8)
    before = cpu.bytes(NODE+0x28, 0x28)
    cpu.reg.update(rcx=STORAGE, rdx=RESOURCE)
    _, modeled = run(cpu, 0x27483B0, fixtures={
        0x274872F: lambda: cpu.put('rax', MANAGER),
        0x2748748: lambda: cpu.put('rax', RESOURCE),
    })
    after = cpu.bytes(NODE+0x28, 0x28)
    if visible:
        assert cpu.read(NODE+0x28, 4) == tid
        assert cpu.read(NODE+0x2c, 4) == 123
        assert cpu.read(NODE+0x40, 4) == 2
        assert all(cpu.read(NODE+offset, 4) == 0 for offset in (0x30, 0x34, 0x38))
        assert cpu.read(NODE+0x3c, 1) == 1
        assert cpu.read(NODE+0x48, 8) == RESOURCE
    else:
        assert after == before
    assert not cpu.calls
    return dict(visible=visible, preexisting_catalog_node=True, insertion_exercised=False,
                before=before.hex(), after=after.hex(), state_at_node40=cpu.read(NODE+0x40, 4),
                native_steps=cpu.steps, modeled_sites=[hex(at) for at in modeled])


def warehouse_row_probe(quantity):
    tid = 801
    packet = warehouse_packet({tid: quantity}, full=False, land_placements={tid: 2})
    decoded, proof = decoder(0x72C1, packet[12:])
    assert proof['status'] == 0 and proof['consumed'] == len(packet)-12
    assert decoded.read(OUTPUT, 1) == 0 and decoded.read(OUTPUT+1, 4) == 1
    cpu = CPU(b'')
    for i, byte in enumerate(decoded.bytes(OUTPUT+5, 11)):
        cpu.write(MESSAGE+i, byte, 1)
    cpu.write(STORAGE+8+0x10, NODE, 8)
    cpu.write(NODE+0x20, tid << 16, 4)
    cpu.write(MANAGER+0x1d58, RESOURCE, 8)
    cpu.reg.update(rcx=STORAGE, rdx=MESSAGE)
    _, modeled = run(cpu, 0x2747EA0, fixtures={
        0x274825B: lambda: cpu.put('rax', MANAGER),
        0x2748274: lambda: cpu.put('rax', RESOURCE),
    })
    assert cpu.read(NODE+0x28, 4) == tid
    assert cpu.read(NODE+0x34, 4) == quantity
    assert cpu.read(NODE+0x40, 4) == 0
    assert cpu.read(NODE+0x48, 8) == RESOURCE
    assert not cpu.calls
    return dict(quantity=quantity, decoder=proof, decoded_row=cpu.bytes(MESSAGE, 11).hex(),
                preexisting_warehouse_node=True, insertion_exercised=False,
                locked_catalog_absent=True, removal_exercised=False,
                key=cpu.read(NODE+0x20, 4), stored_quantity=cpu.read(NODE+0x34, 4),
                state_at_node40=cpu.read(NODE+0x40, 4), payload=cpu.bytes(NODE+0x28, 0x28).hex(),
                native_steps=cpu.steps, modeled_sites=[hex(at) for at in modeled])


def main():
    registration = window(0x1D525B7, 0x1D525CB)
    assert [row['asm'] for row in registration['instructions']] == [
        'lea r8, [rip + 0x10d7b22]', 'mov edx, 0x7278', 'mov rcx, rsi', 'call 0x1d507e0']
    assert native.string(0x56b5f30) == 'VILLA_UNLOCK_BUILDING_ENTITY_SYS_PROMPT'
    prompts = [prompt_probe('empty', []), prompt_probe('error', [801], error=-1, known=(801,)),
        prompt_probe('known', [801], known=(801,)), prompt_probe('missing', [65535]),
        prompt_probe('mixed', [801, 65535, 815], known=(801, 815)),
        prompt_probe('duplicates', [801, 801], known=(801,)),
        prompt_probe('no-resource-table', [801], known=(801,), table=False)]
    invalid = []
    for label, body, expected in [('truncated', struct.pack('>iI', 0, 1), -2),
        ('negative-count', struct.pack('>ii', 0, -1), -6),
        ('over-limit', struct.pack('>iI', 0, 4001), -7)]:
        _, proof = decoder(0x7278, body)
        assert proof['status'] == expected
        invalid.append(dict(label=label, **proof))
    locked = [locked_probe(visible) for visible in (False, True)]
    warehouse = [warehouse_row_probe(quantity) for quantity in (0, 1, 65535)]
    decoder_prefix = list(native.MD.disasm(native.rd(0x3B9E0B0, 0x80), 0x3B9E0B0, count=16))
    decoder_end = decoder_prefix[-1].address+decoder_prefix[-1].size
    sources = [Path(__file__), Path('housing_furniture.py'),
        Path('static/mall/inspect_villa_owned_level_flow_20261202.py'), native.EXE_PATH,
        native.DUMP_PATH, native.MAP_PATH]
    report = dict(schema='villa-unlock-receivers-v1', as_of='2026-12-03', goal_status='active',
        registration=registration, receiver=function_evidence(0x2E2A0E0),
        decoder_entry_window=window(0x3B9E0B0, decoder_end),
        warehouse_windows=[window(0x2747CE0, 0x2747E19), window(0x2747EA0, 0x27483AE),
                           window(0x27483B0, 0x27487C2)],
        prompt_key=dict(address='0x56b5f30', value=native.string(0x56b5f30)),
        prompt_cases=prompts, invalid_decoders=invalid, locked_catalog_cases=locked,
        warehouse_row_cases=warehouse, cases=len(prompts)+len(invalid)+len(locked)+len(warehouse),
        findings=['7278原接收器本体根据错误码退出或逐ID查询资源并走解锁系统提示链，没有直接更新仓库/等级字段。',
            '7278缺失资源行会跳过提示，重复ID会重复提示；它不提供服务器何时授予等级家具的规则。',
            '可见资源锁定目录构造在catalog树上写状态2；已解码的仓库行在另一棵warehouse树上写状态0。',
            '已有仓库节点数量0、1、65535均经过原字段更新路径，数量0不等于锁定目录状态2。'],
        boundaries=['7278资源定位、名称格式化、字符串/聊天对象构造、UI投递/销毁和错误提示为显式fixture，未执行完整UI。',
            '仓库两项探针预置单个匹配树节点，仅全程执行原查找及字段写入；未执行树插入或锁定目录删除。',
            '使用历史保存指令及当前PE元数据，不当作同版本实时运行或服务端解锁规则。'],
        sources=[dict(path=str(p.resolve()), sha256=sha256(p.read_bytes()).hexdigest()) for p in sources],
        scope=dict(production_changed=[], game_started=False, production_role_saves_modified=False),
        next_action='仓库通知与提示链已区分；继续原等级/资材的服务端获取依据，不把7277测试入口或7278提示当成授予契约。')
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    assert json.loads(REPORT.read_bytes())['cases'] == 15
    print(json.dumps(dict(report=str(REPORT), cases=report['cases'],
                         production_changed=False, game_started=False), ensure_ascii=False))


if __name__ == '__main__':
    main()
