"""离线核对普通水体编辑版本来源，与独立修边发送链对照。"""
from hashlib import sha256
import json
from pathlib import Path

from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native


def probe(land, expected):
    cpu = CPU(b'')
    cache, buckets, sentinel, first, second = (OUTPUT+n for n in (0x1000, 0x2000, 0x3000, 0x4000, 0x5000))
    primary = 0x7300000000000001
    cpu.write(cache+8, buckets, 8)
    cpu.write(cache+0x10, 3, 4)
    cpu.write(buckets+(primary % 3)*8, first, 8)
    cpu.write(buckets+3*8, sentinel, 8)
    for node, key, version, following in ((first, primary, 19, second), (second, primary+3, 31, 0)):
        cpu.write(node, key, 8)
        cpu.write(node+8, version, 4)
        cpu.write(node+0x10, following, 8)
    before = [(address, cpu.bytes(address, size)) for address, size in
              ((cache, 0x18), (buckets, 32), (first, 24), (second, 24))]
    cpu.reg.update(rcx=cache, rdx=land)
    at, lookups = 0x36D7E10, []
    while True:
        site = run_window(cpu, at, {0x36D7E32, 0x36D7E49, 0x36D7E8D, 0x36D7EA8})
        if site in (0x36D7E8D, 0x36D7EA8):
            break
        if site == 0x36D7E32:
            quotient, remainder = divmod(cpu.get('rdx')*2**64+cpu.get('rax'), cpu.get('r8'))
            cpu.put('rax', quotient)
            cpu.put('rdx', remainder)
            at = site+3
        else:
            # 叶函数7a05a0无unwind记录；其16字节原窗口完整执行至RET。
            pointer = cpu.get('rdx')
            lookups.append(pointer)
            run_window(cpu, 0x7A05A0, {0x7A05AF})
            if cpu.get('rax') != pointer:
                raise ValueError('原版本表键访问器输出不一致')
            at = site+5
    actual = cpu.get('eax')
    if actual != expected or any(cpu.bytes(address, len(raw)) != raw for address, raw in before):
        raise ValueError(('原版本查询或只读约束不一致', land, actual, expected))
    return dict(land=land, expected=expected, actual=actual, traversed_nodes=len(lookups),
                cache_unchanged=True, interpreted_steps=cpu.steps)


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    water_path = Path(__file__).with_name('villa_water_edit_contract_20261201.json')
    dirty_path = Path(__file__).with_name('villa_dirty_send_boundary_20261204')/'contract.json'
    water = json.loads(water_path.read_text(encoding='utf-8'))
    dirty = json.loads(dirty_path.read_text(encoding='utf-8'))
    ordinary = next(row for row in water['windows'] if int(row['range'][0], 16) == 0x36DBAA7)
    instructions = {row['address']: row['asm'] for row in ordinary['instructions']}
    expected = {'0x36dbba1': 'mov qword ptr [rbp + rdx + 0x1fb4], r10',
                '0x36dbc23': 'mov rdx, qword ptr [rbx - 0x10]',
                '0x36dbc27': 'mov rcx, qword ptr [r14 + 0x18]',
                '0x36dbc2b': 'call 0x36d7e10',
                '0x36dbc30': 'mov dword ptr [rbx], eax'}
    for address, assembly in expected.items():
        if instructions[address] != assembly:
            raise ValueError(('普通水体编辑头指令不一致', address))
    leaf = native.rd(0x7A05A0, 16)
    if leaf.hex() != '488954241048894c2408488b442410c3':
        raise ValueError('原叶函数字节不一致')
    primary = 0x7300000000000001
    cases = [probe(land, value) for land, value in ((primary, 19), (primary+3, 31), (primary+6, 0), (0, 0))]
    report = dict(schema='villa-dirty-version-source-v1', as_of='2026-12-04', goal_status='active',
        producer=dict(path=str(Path(__file__)), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        identity=dict(historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
                      map_path=str(native.MAP_PATH), map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        evidence=dict(ordinary_report=str(water_path), ordinary_sha256=sha256(water_path.read_bytes()).hexdigest(),
                      dirty_report=str(dirty_path), dirty_sha256=sha256(dirty_path.read_bytes()).hexdigest()),
        getter=function_evidence(0x36D7E10),
        leaf=dict(start='0x7a05a0', end='0x7a05b0', historical_bytes=leaf.hex(),
                  historical_sha256=sha256(leaf).hexdigest(), unwind_record=False),
        checked_header_instructions=expected, cases=cases,
        findings=['普通编辑明确写入动作记录中的土地RID，再按同RID查询本场景版本表填入请求版本。',
                  '原版本查询只读；同桶两土地分别返回19/31，不存在的土地及零RID返回0，不选择当前土地。',
                  '既有独立修边发送器没有上述写土地和版本查询步骤；本次没有找到可替代的修边关联来源。'],
        decision='不把普通编辑的有效版本表猜接到零土地修边；保留现有服务端完整水体重建及dirty0发送。',
        boundaries=['历史指令窗口；并非当前进程执行。', '版本表内存为明确输入，除法ABI建模；键访问叶函数原指令执行。',
                    '原服独立修边如何关联触发通知仍无证据；未猜测或实现新的待发关联规则。'],
        scope=dict(game_started=False, production_modified=False, role_saves_changed=False,
                   network_send_executed=False, full_game_acceptance=False))
    output = Path(__file__).with_name('villa_dirty_version_source_20261204.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    if json.loads(output.read_text(encoding='utf-8')) != json.loads(json.dumps(report)):
        raise ValueError('版本来源证据读回不一致')
    print(json.dumps(dict(path=str(output), cases=len(cases), production_modified=False), ensure_ascii=False))
