"""原暗器独立阶段的镜像ACK收益；伤害仍来自原已付款阶段。"""
from dataclasses import replace
import copy

ROOTS=frozenset((14101001,14114001,14119001))


def hit(e,record,ack,state,powers):
    from native_career_mechanic_dispatch import Builder
    row=record.row;plan=ack['plan']
    facts=dict(record.facts,powers=dict(powers),now=e.clock(),event_id=row['key'],
        hit=plan['damage']>0,damage=plan['damage'],killed=plan['killed'],target_new_hp=tuple(plan['new_hp']))
    drinking=None
    if record.drinking:
        import native_career_drinking_owner as original
        drinking=replace(record.drinking[-1],result=copy.deepcopy(plan),signature='')
        drinking=replace(drinking,signature=original._hit_hash(drinking))
        facts=original.hit_facts(drinking,facts)
    builder=Builder(e.profile,state,facts);builder.add('hit');batch=builder.finish()
    state=batch.apply_to_state(state);changes=batch.power_changes();powers=dict(powers);powers.update(changes)
    actions=list(batch.actions)
    if drinking is not None:
        context=dict(facts,powers=powers)
        reward=original.prepare_rewards(e,drinking,state,context)
        state=original.materialize_reward(reward,state,context);changes.update(dict(reward.power_changes))
        actions.extend(reward.actions)
    # 镜像仅共受HP；其本体控制/内伤等不由原暗器转移。自身调息仍按原命中结算。
    self_actions=[a for a in actions if a['kind']=='cooldown']
    deferred=[dict(a,executed=False,reason='Remote mirror transfers HP only;original target effect not reflected')
              for a in actions if a['kind']!='cooldown']
    return state,changes,self_actions,deferred
