"""Build fixed requests from preserved original definitions, never a process."""
from pathlib import Path
import hashlib,json
CORE=Path(__file__).resolve().parents[2]
SOURCES=('static/learning/5aa04bf06ca9409c98864b9e1849ac20_joint_learning.json',
 'static/learning/5aa04bf06ca9409c98864b9e1849ac20_common_client_roots.json',
 'static/movement/97ee5dbdee424130bfc03c0e3d2b8a7d_buff_jumps.json',
 'static/gifts/item_gift_rows.json','static/feature_resources/runtime_20261029_082307/skills.json')


def build():
    docs={s:json.loads((CORE/s).read_bytes())for s in SOURCES};rows={}
    for s in SOURCES[:2]:rows.update({r['id']:r for r in docs[s]['conditions']['rows']})
    rows.update({r['id']:r for r in docs[SOURCES[2]]['conditions']['jump_resources']['rows']})
    roots=[1101000,1105001];todo=roots[:];seen=set();edges=[]
    while todo:
        sid=todo.pop(0)
        if sid in seen:continue
        seen.add(sid);row=rows.get(sid)
        if not row:continue
        outgoing=[(v,'declared_child')for v in row.get('subSkills',{}).get('values',[])]
        for name,fn in row['functions'].items():
            for frame in fn['frames']:
                for op in frame['operations']:
                    args=[v['value']for v in op['arguments']]
                    if op['operation_name']=='CastSkill'and len(args)>2 and args[2].isdigit():
                        outgoing.append((int(args[2]),'CastSkill:'+name))
        for target,kind in sorted(set(outgoing)):
            edges.append(dict(source=sid,target=target,kind=kind,source_raw_sha256=row['raw_sha256']));todo.append(target)
    producer=rows[1101021];leaves=[];bindings=[]
    for frame in producer['functions']['LogicFunc']['frames']:
        career=next((int(o['arguments'][1]['value'])for o in frame['conditions']if o['operation_name']=='IsCareer'),None)
        if career is None:continue
        marker=next(int(o['arguments'][1]['value'])for o in frame['conditions']if o['operation_name']=='IsActorLearnSpell')
        leaf=next(int(o['arguments'][2]['value'])for o in frame['operations']if o['operation_name']=='CastSkill')
        leaves.append(leaf);bindings.append(dict(career=career,marker=marker,producer_leaf=leaf))
    if len(bindings)!=14 or {b['career']for b in bindings}!=set(range(14)):raise ValueError('Exact14 original producer branches')
    career_ids=sorted({1200000,*leaves,*(b['marker']for b in bindings)})
    jump_ids=sorted(seen-set(leaves));all_ids=set(career_ids+jump_ids)
    if len(career_ids)!=29 or len(jump_ids)!=35 or len(all_ids)!=64 or 1101092 in all_ids:raise ValueError('Exact source-bound64 scope')
    if not {1101091,1101291,1101391}<=all_ids:raise ValueError('Original ordinary/ascent third-stage definitions')
    old={r['id']:r for r in docs[SOURCES[4]]['rows']};expected={}
    for sid in sorted(all_ids):
        row=rows.get(sid,old.get(sid))
        if row:expected[str(sid)]=dict(group=row['group_at8'],rank=row['byte_at28'],flags_word15=row['words'][15]&0xffffff)
    return dict(schema='fixed-special-jump-resource-requests-v1',read_only=True,
        batches=[dict(name='career_skills',skill_ids=career_ids,buff_ids=[]),
                 dict(name='jump_sources',skill_ids=jump_ids,buff_ids=[]),
                 dict(name='switch_buffs',skill_ids=[],buff_ids=[19014,19015])],
        roots=roots,career_bindings=sorted(bindings,key=lambda b:b['career']),original_edges=edges,
        expected_prefix=expected,no_guessed_1101092=True,
        runtime_recursion=False,new_outgoing_policy='record deferred only; never look up a new ID',
        limits=dict(bytes_per_batch=1048576,seconds_per_batch=10,batches=3,aggregate_max_bytes=3145728),
        buff_source='1200000 AddBuff19014;1101021 original IsHaveBuff19014/19015',
        sources=[dict(path=s,sha256=hashlib.sha256((CORE/s).read_bytes()).hexdigest())for s in SOURCES])


if __name__=='__main__':
    out=Path(__file__).with_name('special_jump_resource_request.json')
    out.write_text(json.dumps(build(),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(hashlib.sha256(out.read_bytes()).hexdigest())
