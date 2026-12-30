"""原独立修边发送器的上下文与零字段；不调用网络发送或启动客户端。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
from static.mall.inspect_villa_entity_create_transform_20261130 import native


def sender_probe(land, width, height, *, matched=True):
    cpu = CPU(b'')
    manager, voxel, styles = (OUTPUT+n for n in (0x100000, 0x110000, 0x120000))
    cpu.write(voxel+0xF8, width, 4); cpu.write(voxel+0xFC, height, 4)
    cpu.write(voxel+0x68, styles, 8)
    cpu.reg.update(rdx=land, rax=0x20CB0)
    # 原stack-probe只验证已分配栈页；从其返回点执行栈分配及后续原发送器。
    start = 0x2E3249C
    modeled = [dict(site='0x2e32497', operation='stack-probe return; RAX remains0x20CB0')]
    lookup = None
    sent = None
    while True:
        site = run_window(cpu, start, {0x2E324AD, 0x2E32506, 0x2E32511, 0x2E324DA, 0x2E324E7})
        if site == 0x2E324E7:
            break
        if site == 0x2E324AD:
            address, size = cpu.get('rcx'), cpu.get('r8')
            for i in range(size): cpu.write(address+i, 0, 1)
            modeled.append(dict(site=hex(site), operation='memset zero full outgoing native message', size=size))
        elif site == 0x2E32506:
            cpu.put('rax', manager)
            modeled.append(dict(site=hex(site), operation='voxel-manager singleton fixture'))
        elif site == 0x2E32511:
            lookup = cpu.get('rdx')
            cpu.put('rax', voxel if matched else 0)
            modeled.append(dict(site=hex(site), operation='voxel lookup fixture', key=lookup, matched=matched))
        else:
            message = cpu.get('r8')
            sent = dict(mid=cpu.get('edx'), native_size=cpu.get('r9d'),
                land_count=cpu.read(message,4), land=cpu.read(message+4,8),
                dirty=cpu.read(message+0xC,4), operation=cpu.read(message+0x10,4),
                version=cpu.read(message+0x14,4), cube_type=cpu.read(message+0x18,1),
                cubes=cpu.read(message+0x19,4), pools=cpu.read(message+0x11D,2),
                borders=cpu.read(message+0x2AF,4))
            modeled.append(dict(site=hex(site), operation='capture outbound message at network boundary; do not send'))
        start = site+5
    if lookup != land:
        raise ValueError('original repair lookup did not use incoming land')
    if matched:
        expected = dict(mid=0x71B9,native_size=0x20C89,land_count=1,land=0,dirty=1,
                        operation=0,version=0,cube_type=0,cubes=0,pools=0,borders=0)
        if sent != expected:
            raise ValueError(('original repair message fields',sent,expected))
    elif sent is not None:
        raise ValueError('missing voxel still sent repair')
    return dict(input_land=land, dimensions=[width,height], matched=matched, lookup=lookup,
                sent=sent, instructions=cpu.steps, modeled=modeled)


if __name__ == '__main__':
    probes = [sender_probe(land,width,height,matched=matched)
              for land,width,height in ((0x7300000000000001,47,47),(0x7300000000000021,47,1),
                                       (0x7300000000000022,1,47),(0x7300000000000039,1,1))
              for matched in (True,False)]
    output = Path(__file__).with_name('villa_dirty_repair_contract_20261202.json')
    report = dict(schema='villa-dirty-repair-contract-v1',as_of='2026-12-02',
        producer=dict(path=str(Path(__file__)),sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        identity=dict(exe=str(native.EXE_PATH),exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
                      dump_sha256=sha256(native.DUMP).hexdigest(),map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        windows=[window(a,b) for a,b in ((0x2E2A8B0,0x2E2A92C),(0x2E32490,0x2E324E8),(0x2E324F0,0x2E329F0))],
        sender_probes=probes,
        observed=['原71BF处理器先应用完整水体；其dirty非零才按该通知RID调用2e32490。',
                  '原发送器用传入RID查voxel，但清零后的发送消息未填土地RID/操作/版本，匹配空水体时发单行dirty1零字段请求。',
                  '未找到voxel时不发送；窄公摊和普通私地的零字段结论相同。'],
        implications=['零RID不含足够信息标识所有可能目标，不能作为当前地块的通用别名或绕过版本。',
                      '本地目前完整水体通知dirty始终0；原服如何关联这条服务端触发的后续请求仍未恢复。'],
        limitations=['仅空水格fixture；没有执行有包边删除/重建的整条发送循环。',
                     '在网络边界截获消息，未调用发送函数；未启动游戏或改角色档。'],
        scope=dict(offline_only=True,game_started=False,network_send_executed=False,production_saves_modified=False))
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+chr(10),encoding='utf-8')
    print(json.dumps(dict(output=str(output),sender_probes=len(probes)),ensure_ascii=False))
