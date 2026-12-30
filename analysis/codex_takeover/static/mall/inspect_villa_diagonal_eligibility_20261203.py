"""用四墙族真实模板映射解释单位姿态连接件的Modify门槛差异。"""
from hashlib import sha256
import json
from math import cos,pi,sin
from pathlib import Path
import struct

from static.mall import inspect_villa_wall_edit_sequence_20261203 as sequence


HERE = Path(__file__).resolve().parent
REPORT = HERE/'villa_diagonal_eligibility_contract_20261203.json'
math = sequence.add.mathematics


def probe(family,template,angle,has_frame=True):
    frame,info,manager = (sequence.OUTPUT+x for x in (0x10000,0x20000,0x30000))
    rotation = (0.,0.,sin(angle*pi/360),cos(angle*pi/360))
    def prepare(cpu):
        sequence.put_bytes(cpu,frame,struct.pack('<i3f4f',2,1000.,2000.,3000.,0.,0.,0.,1.))
        sequence.put_bytes(cpu,info,sequence.add.info_bytes(sequence.add.entity(
            sequence.add.RID,template=template,parent=sequence.add.ROOT,rotation=rotation)))
        cpu.reg.update(rcx=manager,rdx=info)
        def logical():
            if cpu.get('edx') != template:
                raise ValueError('eligibility queried a different input template')
            cpu.put('eax',family)
        return {0x2E22835:lambda:cpu.put('rax',manager),
                0x2E22840:lambda:cpu.put('rax',sequence.add.ROOT),
                0x2E2284C:lambda:cpu.put('rax',frame if has_frame else 0),
                0x2E228F4:lambda:cpu.put('rax',manager),0x2E228FC:logical}
    cpu,calls,sites = math.run(0x2E22820,historical=False,prepare=prepare)
    expected = has_frame and int(angle/45)%2 == int(template!=family)
    actual = bool(cpu.get('al'))
    if actual != expected:
        raise ValueError(('original wall orientation parity differs',family,template,angle,actual))
    return dict(family=family,template=template,degrees=angle,frame_available=has_frame,
        eligible=actual,expected=expected,calls=calls,modeled_sites=sites,steps=cpu.steps)


def main():
    decoder,rows,adapter = sequence.interpreter.instruction,sequence.world.ROWS,sequence.add.interpreted
    cases = [probe(f,t,a) for f,tids in sequence.add.REAL_TIDS.items() for t in tids
             for a in (0.,45.,90.,135.)]
    cases += [probe(f,t,0.,False) for f,tids in sequence.add.REAL_TIDS.items() for t in tids]
    trace_path = HERE/'villa_connector_dirty_trace_20261203.json'
    trace = json.loads(trace_path.read_bytes())
    for normal,diagonal in zip(trace['cases'][::2],trace['cases'][1::2]):
        for case,wanted in ((normal,1),(diagonal,0)):
            gates = [r for r in case['trace'] if r['kind']=='eligibility-return']
            dirty = [r for r in case['trace'] if r['kind']=='dirty-key']
            if not gates or any(r['al']!=wanted for r in gates) or bool(dirty)!=bool(wanted):
                raise ValueError('full-dispatcher gate/dirty trace no longer matches unit-pose parity')
    restored = (sequence.interpreter.instruction is decoder and sequence.world.ROWS is rows
                and sequence.add.interpreted is adapter)
    if not restored:
        raise ValueError('eligibility analysis leaked shared adapters')
    paths = {str(Path(__file__).resolve()),str(trace_path),str(Path(math.__file__).resolve()),
             *(s['path'] for s in trace['sources'])}
    paths.update(str(Path(math.BINDING['identity'][key])) for key in ('snapshot','crt'))
    paths.add(str(math.BINDING_PATH))
    report = dict(schema='villa-diagonal-eligibility-contract-v1',as_of='2026-12-03',
        goal_status='active',classification='invalid-unit-orientation-fixture-explains-divergence',
        case_count=len(cases),cases=cases,adapters_restored=restored,
        sources=[dict(path=p,sha256=sha256(Path(p).read_bytes()).hexdigest()) for p in sorted(paths)],
        functions=math.ELIGIBILITY_EVIDENCE,
        findings=['四墙族基本模板在0/90度通过，第二真实模板在45/135度通过；对应另一组角度拒绝。',
                  '首次Modify原姿态门槛的返回值完整解释旧单位姿态fixture没有脏key与邻接kind4。',
                  '不需要据此修改服务端或原客户端；旧分歧报告保留为当时观察。'],
        next_check='用合法斜向姿态和对角网格构造Add/Modify/Delete连续序列；尚未完成该连续验证。',
        boundaries=['仅解释历史原门槛与先前完整dispatcher观察，不代表当前游戏执行。',
                    '真实模板映射来自保留Lua，根/帧/逻辑查询为明确fixture。',
                    '继承显式跨版本CRT绑定边界；当前DX12直接IAT未恢复。',
                    '旧隐藏输入模板的单位姿态Add结果不可提升为合法斜向连续融合验收。'],
        scope=dict(production_changed=False,game_started=False,production_role_saves_modified=False))
    REPORT.write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+chr(10)).encode('utf-8'))
    if json.loads(REPORT.read_bytes()) != json.loads(json.dumps(report)):
        raise ValueError('eligibility report readback differs')
    print(json.dumps(dict(path=str(REPORT),cases=len(cases),classification=report['classification'],
        adapters_restored=restored),ensure_ascii=False))


if __name__ == '__main__':
    main()
