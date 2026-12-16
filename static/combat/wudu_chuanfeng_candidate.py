"""Detached original171084 SkillOut behavior projection; no buff grants.

Caller supplies the owned pre-Logic ledger: original roll Logic clears171084,
so checking the post-consumption ledger would lose the legitimate override.
The missing server-side melee-hit producer is deliberately not fabricated here.
"""
import copy
from native_shared_buff_resources import definition

PASSIVE=17130801;MARKER=171084
BEHAVIORS={1107002:171191,1107005:171191,1107001:171192,1107006:171192,
    1107003:171193,1107007:171193,1107004:171194,1107008:171194}

def original_mapping():
    row=definition(MARKER)
    if row is None:raise ValueError('Original Chuanfeng marker not captured')
    mapping={}
    frames=row['functions']['SkillOutFunc'].get('frames',[])
    for frame in frames:
        conditions=frame['conditions'];ops=frame['operations']
        if len(conditions)!=3 or len(ops)!=1:raise ValueError('Original Chuanfeng SkillOut shape changed')
        if [x['operation_name']for x in conditions]!=['IsEventSkillAttrib','IsEventSkillAttrib','Or']:
            raise ValueError('Original Chuanfeng predicate changed')
        ids=[]
        for cell in conditions[:2]:
            args=[a['value']for a in cell['arguments']]
            if len(args)!=2 or args[0]!='ID':raise ValueError('Original Chuanfeng event ID changed')
            ids.append(int(args[1]))
        op=ops[0];args=[a['value']for a in op['arguments']]
        if op['operation_name']!='ChangeSkillBehavior' or len(args)!=2 or args[1]!='ST_DEFAULT':
            raise ValueError('Original Chuanfeng behavior operation changed')
        for sid in ids:
            if sid in mapping:raise ValueError('Duplicate Chuanfeng roll producer')
            mapping[sid]=int(args[0])
    if mapping!=BEHAVIORS:raise ValueError('Original Chuanfeng mapping changed')
    return mapping

def prepare_fast_roll(e,plan,prior_state):
    """Return detached plan with exact original override, or unchanged copy.

    Does not add171083/171084, charge/refundMana, alter duration/distance,
    change skill permissions or modify caller's plan/state.
    """
    proposed=copy.deepcopy(plan);root=plan['spell']
    if e.profile['id']!=5 or PASSIVE not in e.profile.get('skills',())or root not in BEHAVIORS:
        return proposed
    marker=prior_state.get('buffs',{}).get(str(e.actor),{}).get(str(MARKER))
    if not marker or marker['until']<=e.clock():return proposed
    if marker['id']!=MARKER or marker['group']!=MARKER:raise ValueError('Foreign Chuanfeng marker')
    mapping=original_mapping()
    for stage in proposed['stages']:
        if stage['skill']==root:stage.update(override=mapping[root],strike_type=0)
    return proposed
