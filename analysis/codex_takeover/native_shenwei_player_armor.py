"""Receiver-owned player armor from the Shenwei description contract."""
TIGER=15305001
ARROW=15308001
POJUN=15308300
STACKS=5
DURATION=30
DEFENSE=.9
FEATURE='shenwei.armor.5'
POLICY='LOCAL rule: five 2% layers produce external defense x0.90 for 30 seconds'
POJUN_DAMAGE=3
POJUN_CONTROL_SECONDS=2
POJUN_POLICY='LOCAL rule: five current armor layers triple Arrow damage, then clear the armor lease and request 2s knockup on hit'


def tag(actor):return str(actor)+':'+str(TIGER)+':'+FEATURE


def active_pojun_armor(relation,skill,state,at):
    from native_career_mechanic_state import selected_knack
    if (relation.root!=ARROW or skill!=ARROW or relation.source_snapshot.profile['id']!=2
        or ARROW not in relation.source_snapshot.profile['skills']
        or not selected_knack(relation.source_snapshot.profile,POJUN)):
        return None
    actor=relation.target.actor;scope=tuple(relation.target_snapshot.context['scope'])
    lease=state.get('status',{}).get('career_effect_leases',{}).get(tag(actor))
    if (lease is None or lease['target']!=actor or lease['source']!=TIGER
        or tuple(lease['scope'])!=scope or lease['generation']is not None
        or lease['policy']!=POLICY or lease['kind']!='stats'
        or lease['modifiers']!={'external_defense_multiplier':DEFENSE}
        or at>=lease['until'] or lease['stacks']<STACKS):
        return None
    return lease


def apply_pojun_damage(relation,skill,state,at,modifiers):
    if active_pojun_armor(relation,skill,state,at) is None:return modifiers
    if modifiers is None:raise ValueError('贯甲箭破军真人伤害缺少原技能伤害修正')
    from dataclasses import replace
    return replace(modifiers,damage_factor=modifiers.damage_factor*POJUN_DAMAGE)


def consume_pojun_armor(relation,skill,target_state,state,at,*,hit):
    if not hit:return False
    lease=active_pojun_armor(relation,skill,target_state,at)
    if lease is None:return False
    actor=relation.target.actor;leases=state.get('status',{}).get('career_effect_leases',{})
    if leases.get(tag(actor))!=lease:raise ValueError('贯甲箭破军目标破甲租约在受方草稿中改变')
    del leases[tag(actor)]
    return True


def update_receiver_state(source,context,state,at):
    relation=source.relation;root=relation.root
    if (root!=TIGER or source.skill!=root
        or relation.source_snapshot.profile['id']!=2
        or root not in relation.source_snapshot.profile['skills']):
        raise ValueError('Shenwei player armor requires its authorized original root')
    if not context['hit']:return
    actor=relation.target.actor;scope=context['scope']
    status=state.setdefault('status',{}).setdefault('career_effect_leases',{})
    status[tag(actor)]=dict(target=actor,until=at+DURATION,source=TIGER,scope=scope,generation=None,
        modifiers={'external_defense_multiplier':DEFENSE},kind='stats',policy=POLICY,stacks=STACKS)
