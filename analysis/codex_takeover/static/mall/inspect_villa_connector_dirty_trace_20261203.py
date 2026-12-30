"""只读记录连接件首次Modify的门槛、旧新key和池节点。"""
from hashlib import sha256
import json
from pathlib import Path
import struct

from static.mall import inspect_villa_wall_edit_sequence_20261203 as sequence


HERE = Path(__file__).resolve().parent
REPORT = HERE/'villa_connector_dirty_trace_20261203.json'


def probe(family,input_tid):
    session = sequence.EditSession(family=family,input_tid=input_tid,height=50117.375)
    cpu = session.cpu
    records, actions = [], []
    original = sequence.interpreter.instruction
    apply = session.apply
    def observe_actions(rows):
        actions.extend(rows)
        apply(rows)
    session.apply = observe_actions
    def trace(address):
        if address in (0x2E24520,0x2E249D0,0x2E22820):
            pointer = cpu.get('rdx')+(8 if address==0x2E24520 else 0)
            records.append(dict(site=hex(address),kind='input',rid=cpu.read(pointer,8),
                template=cpu.read(pointer+8,4),position=struct.unpack('<3f',cpu.bytes(pointer+0x2C,12)),
                quaternion=struct.unpack('<4f',cpu.bytes(pointer+0x3C,16))))
        elif address in (0x2E2457D,0x2E24A13,0x2E24E1F):
            records.append(dict(site=hex(address),kind='eligibility-return',al=cpu.get('al')))
        elif address in (0x2E24785,0x2E24AB7,0x2E2482B):
            records.append(dict(site=hex(address),kind='dirty-key',
                key=struct.unpack('<Q4i',cpu.bytes(cpu.get('rdx'),24))))
        elif address in (0x2E24760,0x2E248EE,0x2E2500C):
            node = cpu.get('rdx')
            records.append(dict(site=hex(address),kind='pool-node',
                key=struct.unpack('<Q4i',cpu.bytes(node+8,24)),
                orientation=cpu.read(node+0x20,4),step=cpu.read(node+0x24,4)))
        return original(address)
    mismatch = None
    sequence.interpreter.instruction = trace
    try:
        session.run(1,(sequence.add.RID+2,),move_x=100.)
    except ValueError as error:
        if (not error.args or not isinstance(error.args[0],tuple) or error.args[0][0] not in (
                'retained scene effective quaternion differs',
                'retained scene merged template differs from Lua-grid reference')):
            raise
        mismatch = error.args[0]
    finally:
        sequence.interpreter.instruction = original
    if not actions:
        raise ValueError('trace did not reach post-dispatcher action application')
    return dict(family=family,input_tid=input_tid,trace=records,reference_mismatch=mismatch,
        actions=[dict(rid_offset=a['rid']-sequence.add.RID,kind=a['kind'],template=a['template'],
                      changed=a['changed']) for a in actions],
        related_entities=[r for r in session.boundaries if r['kind']=='related-entities'])


def main():
    decoder,rows,adapter = sequence.interpreter.instruction,sequence.world.ROWS,sequence.add.interpreted
    cases = [probe(f,t) for f,tids in sequence.add.REAL_TIDS.items() for t in tids]
    restored = (sequence.interpreter.instruction is decoder and sequence.world.ROWS is rows
                and sequence.add.interpreted is adapter)
    if not restored:
        raise ValueError('connector trace leaked shared adapters')
    parent = HERE/'villa_connector_modify_observation_20261203.json'
    paths = {str(Path(__file__).resolve()),str(parent),
             *(s['path'] for s in json.loads(parent.read_bytes())['sources'])}
    report = dict(schema='villa-connector-dirty-trace-v1',as_of='2026-12-03',goal_status='active',
        cases=cases,adapters_restored=restored,
        sources=[dict(path=p,sha256=sha256(Path(p).read_bytes()).hexdigest()) for p in sorted(paths)],
        boundaries=['历史指令的只读解释器观察；输入、资源与场景fixture不变，非当前游戏结果。',
                    '只观察首次Modify；不得将基本墙参考分歧直接归因于生产故障。'])
    REPORT.write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+chr(10)).encode('utf-8'))
    if json.loads(REPORT.read_bytes()) != json.loads(json.dumps(report)):
        raise ValueError('dirty trace readback differs')
    print(json.dumps(dict(path=str(REPORT),case_count=len(cases),adapters_restored=restored,
        first_pair=[dict(input_tid=c['input_tid'],trace=c['trace']) for c in cases[:2]]),ensure_ascii=False))


if __name__ == '__main__':
    main()
