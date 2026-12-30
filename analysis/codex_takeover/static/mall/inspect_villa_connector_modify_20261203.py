"""保留连接件首次Modify与基本墙参考的分歧，不改原输出或伪装为通过。"""
from hashlib import sha256
import json
from pathlib import Path

from static.mall import inspect_villa_wall_edit_sequence_20261203 as sequence


HERE = Path(__file__).resolve().parent
REPORT = HERE/'villa_connector_modify_observation_20261203.json'


def probe(family, input_tid):
    session = sequence.EditSession(family=family,input_tid=input_tid,height=50117.375)
    initial = session.scene_summary()
    captured = []
    apply = session.apply
    def observe(actions):
        captured.extend(actions)
        apply(actions)
    session.apply = observe
    reference_mismatch = None
    try:
        session.run(1,(sequence.add.RID+2,),move_x=100.)
    except ValueError as error:
        if (not error.args or not isinstance(error.args[0],tuple)
                or error.args[0][0] not in ('retained scene effective quaternion differs',
                                           'retained scene merged template differs from Lua-grid reference')):
            raise
        reference_mismatch = error.args[0]
    if not captured:
        raise ValueError('Modify did not finish dispatcher and cleanup before scene reference check')
    return dict(family=family,input_tid=input_tid,height=50117.375,initial_scene=initial,
        actions=captured,reference_mismatch=reference_mismatch,
        dispatcher_and_cleanup_completed=True,
        conditional_math=[r for r in session.boundaries if r['kind']=='conditional-math'],
        related_entities=[r for r in session.boundaries if r['kind']=='related-entities'])


def main():
    decoder,rows,adapter = (sequence.interpreter.instruction,sequence.world.ROWS,
                            sequence.add.interpreted)
    cases = [probe(family,tid) for family,tids in sequence.add.REAL_TIDS.items() for tid in tids]
    for normal,connector in zip(cases[::2],cases[1::2]):
        if normal['reference_mismatch'] is not None or connector['reference_mismatch'] is None:
            raise ValueError('connector divergence changed; investigate current outputs')
        wanted = normal['family']+1
        normal_actions = [(a['rid']-sequence.add.RID,a['kind'],a['template'],a['changed'])
                          for a in normal['actions']]
        connector_actions = [(a['rid']-sequence.add.RID,a['kind'],a['template'],a['changed'])
                             for a in connector['actions']]
        if normal_actions != [(2,1,0,True),(1,4,wanted,True)] or connector_actions != [(2,1,wanted,False)]:
            raise ValueError(('unexpected first-Modify divergence',normal_actions,connector_actions))
    restored = (sequence.interpreter.instruction is decoder and sequence.world.ROWS is rows
                and sequence.add.interpreted is adapter)
    if not restored:
        raise ValueError('connector observation changed shared interpreter adapters')
    parent_path = HERE/'villa_wall_edit_sequence_contract_20261203.json'
    parent = json.loads(parent_path.read_bytes())
    paths = sorted({str(Path(__file__).resolve()),str(parent_path),
                    *(row['path'] for row in parent['sources'])})
    report = dict(schema='villa-connector-modify-observation-v1',as_of='2026-12-03',
        classification='unresolved-model-divergence',goal_status='active',case_count=len(cases),
        sources=[dict(path=p,sha256=sha256(Path(p).read_bytes()).hexdigest()) for p in paths],
        cases=cases,adapters_restored=restored,
        observation='四个连接件首次Modify保留主动作旧融合值且changed=false，没有基本墙的相邻kind4；完整分派和清理已返回。',
        interpretation='基本墙邻接参考不适用于当前连接件输入fixture；原因尚未确定，不报告游戏或服务端缺陷。',
        next_check='对照Modify旧/新节点与dirty key构造，核实实际模板方向、网格和归一化边界；保留现有输出。',
        boundaries=parent['explicit_boundaries'],
        scope=dict(production_changed=False,game_started=False,production_role_saves_modified=False))
    REPORT.write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+chr(10)).encode('utf-8'))
    if json.loads(REPORT.read_bytes()) != json.loads(json.dumps(report)):
        raise ValueError('connector report readback differs')
    print(json.dumps(dict(path=str(REPORT),cases=len(cases),classification=report['classification'],
                          adapters_restored=restored),ensure_ascii=False))


if __name__ == '__main__':
    main()
