"""受方持有的五毒真人噬魂；标记只在受方Store成功后安装。"""
from dataclasses import replace
import copy
import json

from native_player_combat_skills import LEAVES,WUDU_BASIC,WUDU_BAOHUN,WUDU_PHOENIX,WUDU_KUANGFENG,WUDU_BLACK,WUDU_FEIQUE,WUDU_ATTACK_ROOTS

KEY='player_wudu_soul_vulnerability'
MARKS='player_wudu_soul_marks'
SHADOW_DEFENSE='player_wudu_shadow_defense'
GROUP=19004200
FACTOR=1.05
DURATION=10.
BAOHUN_SECOND=17101201
PHOENIX_LAST=17102601
POLICY='Game description: owned Soul Gu lasts 10s and raises all damage received by 5%; LOCAL duel receiver state'
CONTROL_POLICY='LOCAL player control lease follows the exact Wudu hit action; 2s from existing offline effect rule'
CONTROL_SECONDS=2.


def request_facts(relation,source_facts):
    from native_player_combat_wudu_soul import BURST,request_facts as soul_facts
    if source_facts is not None and BURST in source_facts:return soul_facts(relation,source_facts)
    request=relation.service._reservation(relation).request
    if (relation.root not in WUDU_ATTACK_ROOTS or source_facts is None
        or request.payload['source']['facts']!=source_facts
        or request.payload['source_snapshot']!=relation.source_snapshot.signature
        or source_facts['root']!=relation.root
        or source_facts['phase'] not in LEAVES[relation.root]
        or source_facts['flow']!=relation.flow
        or source_facts['generation']!=relation.source_snapshot.generation
        or source_facts['target']!=relation.target.actor):
        raise ValueError('五毒真人效果必须来自原已付款且签名的主击请求')
    return source_facts


def control_kind(relation,facts,plan=None):
    from native_player_combat_wudu_soul import BURST
    if BURST in facts:return None
    if (facts['root']!=relation.root
        or plan is not None and (plan['killed'] or plan['duel_defeat'])
        or facts.get('effect_owners',{}).get('wudu_player_control')!='receiver'):
        return None
    if relation.root==WUDU_BLACK:
        current,maximum=plan['new_dingli'] if plan is not None else facts['target_powers'][3]
        return 'knockdown' if maximum>0 and current==0 else None
    if relation.root==WUDU_FEIQUE and relation.zhenwu_area is not None:return 'hit_stun'
    if relation.root==WUDU_PHOENIX:return 'suppression'
    if relation.root==WUDU_KUANGFENG and facts['distance']<=300:return 'knockdown'
    return None


def plants_soul(root,phase):
    return (root==WUDU_BASIC and phase in LEAVES[root]
        or root==WUDU_BAOHUN and phase==BAOHUN_SECOND
        or root==WUDU_PHOENIX and phase==PHOENIX_LAST
        or root==WUDU_KUANGFENG and phase==WUDU_KUANGFENG)


def drinking_qualified(progress,decorators,snapshot,now):
    from native_shenbing_passives import original_drinking_quote
    actor=snapshot.lease.actor
    buffs=[b for b in snapshot.state.get('buffs',{}).get(str(actor),{}).values() if b['until']>now]
    gate=original_drinking_quote(progress,root_skill=WUDU_KUANGFENG,learned_skills=(WUDU_KUANGFENG,),
        target=actor,target_hp=snapshot.context['powers'][0],owned_decorators=decorators,
        target_buff_ids=[b['id'] for b in buffs],
        target_buff_groups=[b['group'] for b in buffs if b.get('definition_captured') and type(b.get('group')) is int])
    return bool(gate['precast_operations'])


def allowed_source_action(action,root,facts):
    if (facts is None or facts.get('effect_owners',{}).get('wudu_player_control')!='receiver'
        or facts.get('root')!=root or facts.get('target_is_player') is not True):return False
    if root==WUDU_BASIC and facts.get('wudu_pojun_shadow')==17109010:
        if action==dict(kind='stealth',active=False,reason='accepted_martial_cast',source_root=root):return True
        if action==dict(kind='cooldown',skill=17102001,reset=True,source_root=root,trigger_root=root):return True
        if facts['phase']==17100301 and action==dict(kind='cooldown',skill=17105001,reset=True,source_root=root,trigger_root=root):return True
    if root in (WUDU_BASIC,WUDU_BLACK) and action==dict(kind='attack_shape_from_original_selection',skill=facts['effective_row']['id'],
        selection=facts['effective_row']['selection'],replace_single_target_selection=True,no_extra_damage=True,
        no_extra_charge=True,require_native_aim_and_trusted_targets=True,source_root=root):return True
    if root==WUDU_KUANGFENG and facts.get('wudu_50604') is True:
        if facts['wudu_drinking_qualified'] and action==dict(kind='stat_lease',feature='knack.50604',target=facts['scope'][0],
            seconds=20,external_attack_multiplier=1.1,source_root=root):return True
    if plants_soul(root,facts['phase']):
        receipt=json.dumps(['hit',root,facts['flow'],facts['generation'],facts['ordinal'],facts['target'],facts['event_id']],
            ensure_ascii=False,separators=(',',':'),allow_nan=False)
        implant=dict(kind='delegate',owner='native_wudu_dungeon',operation='implant_owned_mark',receipt=receipt,
            scope=list(facts['scope']),target=facts['target'],seconds=10,resource_recovery_owner_only=True,
            source_root=root)
        if action==implant:return True
        from native_wudu_mechanics import SOUL
        reason=action.get('reason')
        if reason in('reimplant','expiry'):
            consume=dict(kind='delegate',owner='native_wudu_dungeon',operation='prepare_consume',
                receipt=receipt,scope=list(facts['scope']),target=facts['target'],
                source_actor=facts['scope'][0],reason=reason,commit_consume_after_same_store=True,
                cancel_expiry=True,no_resource_credit_here=True,
                target_is_boss=facts.get('target_is_boss')if type(facts.get('target_is_boss'))is bool else None,
                target_is_player=True,
                extra_recovery_policy='LOCAL ordinary target20%, verified boss or signed player30%; sole Tracking owner; no independent bonus here',
                source_root=SOUL,trigger_root=root)
            burst=dict(kind='soul_damage',target=facts['target'],flat=4,attack_factor=.216,
                attack_type='KNIFE',multiplier=1,reason=reason,original_description_operands=True,
                requires_tracking_owned_mark=True,consume_receipt=receipt,source_actor=facts['scope'][0],
                source_root=SOUL,trigger_root=root)
            if action==consume or action==burst:return True
        vulnerability=dict(kind='target_debuff',target=facts['target'],seconds=10,
            status='wudu_soul_vulnerability',source_root=SOUL,incoming_damage_multiplier=FACTOR)
        if facts.get('wudu_50803')is True and action==vulnerability:return True
    common=dict(kind='control',target=facts['target'],seconds=2.,radius_cm=500,
        require_trusted_hostile=True,require_not_control_immune=True,native_animation_verified=False,
        source_root=root)
    if root==WUDU_PHOENIX:
        common['control']='suppress'
    elif root==WUDU_KUANGFENG and facts['distance']<=300:
        common['control']='knockdown'
    else:return False
    return action==common


def _plant(relation,request,draft):
    facts=request.payload['source']['facts']
    if relation.root==WUDU_BAOHUN and relation.zhenwu_area is not None:
        return facts['baohun_wire_skill']==BAOHUN_SECOND
    return plants_soul(relation.root,facts['phase'])


def _bound_mark(mark,source,target):
    return (mark['source_binding_token']==source.token
        and mark['target_binding_token']==target.token)


def prepare_target(entry,relation,request,draft):
    from native_player_combat_wudu_soul import BURST,READY,prepare_consume,owned_mark
    if BURST in request.payload['source']['facts']:
        return prepare_consume(entry,relation,request,draft)
    from native_career_mechanic_state import selected_knack
    source=relation.source_snapshot
    if(source.profile.get('_description_semantics_enabled')is not True or source.profile['id']!=5
       or not _plant(relation,request,draft) or not draft.value['hit']
       or draft.value['plan']['killed']
       or draft.value['plan']['duel_defeat']):return draft
    original_install=draft.install
    until=draft.value['plan']['quoted_at']+DURATION
    # 公共Entry的scope末位可为0；投影另存Binding的真实战场实例。
    mark=dict(id=request.token,source_actor=relation.source.actor,source_entry_id=source.entry_id,
        source_lease=relation.source.token,target_actor=relation.target.actor,
        source_scope=tuple(source.context['scope']),source_binding_scope=request.source.scope,
        source_binding_token=request.source.token,target_binding_token=request.target.token,
        target_lease=relation.target.token,source_snapshot=source.signature,
        target_entry_id=relation.target_snapshot.entry_id,
        target_generation=relation.target_snapshot.generation,
        scope=tuple(relation.target_snapshot.context['scope']),until=until,
        duel=relation.duel,battlefield=relation.battlefield_facts,
        root=relation.root,phase=request.payload['source']['facts']['phase'],policy=POLICY)
    if relation.root==WUDU_BASIC:
        paid=request_facts(relation,request.payload['source']['facts'])
        if paid['wudu_pojun_shadow']!=17109010:raise ValueError('影刺减外防需要本次已命中的破军替换招')
        defense=dict(mark,until=draft.value['plan']['quoted_at']+15,factor=.9,policy='影刺·破军命中玩家，外功防御降低10%，持续15秒')
        install_before_shadow=original_install
        def install_shadow():
            install_before_shadow()
            entry.state['status'].setdefault(SHADOW_DEFENSE,{})[str(relation.source.actor)]=defense
        draft=replace(draft,install=install_shadow)
        original_install=install_shadow
    if 17131101 not in source.profile['skills'] or (relation.root not in (WUDU_BASIC,WUDU_BAOHUN) and draft.value['plan']['damage']<=0):return draft
    vulnerable=selected_knack(source.profile,GROUP)
    row=dict(mark,factor=FACTOR)if vulnerable else None
    old=entry.state['status'].get(MARKS,{}).get(str(relation.source.actor))
    displaced=None
    if old is not None and _bound_mark(old,request.source,request.target) and owned_mark(old,relation):
        displaced=dict(mark=copy.deepcopy(old),cause='reimplant'if draft.value['plan']['quoted_at']<old['until']else'expiry',
            due=draft.value['plan']['quoted_at'])
    value=dict(draft.value,wudu_soul_planted=copy.deepcopy(mark),
        wudu_soul_ready=copy.deepcopy(displaced))

    def install():
        original_install()
        state=entry.state
        ready=state['status'].get(READY,{})
        for key,item in tuple(ready.items()):
            if item['mark']['source_actor']==relation.source.actor and (
                not _bound_mark(item['mark'],request.source,request.target) or not owned_mark(item['mark'],relation)):
                ready.pop(key)
        if displaced is not None:state['status'].setdefault(READY,{})[old['id']]=copy.deepcopy(displaced)
        state['status'].setdefault(MARKS,{})[str(relation.source.actor)]=mark
        rows=state['status'].setdefault(KEY,{})
        if vulnerable:rows[str(relation.source.actor)]=row
        else:rows.pop(str(relation.source.actor),None)

    return replace(draft,install=install,value=value)


def project(entry,combatant,*,context=None):
    if combatant.actor_id!=entry.actor:return combatant
    from native_career_event_read import values
    state,now,scope=values(entry,context or{})
    status=(state or{}).get('status',{})
    marks=status.get(MARKS,{})
    defenses=status.get(SHADOW_DEFENSE,{})
    live=[row for row in (*marks.values(),*defenses.values()) if row['target_actor']==entry.actor
        and row['target_entry_id']==id(entry)
        and tuple(row['scope'])==scope and now<row['until']]
    if not live:return combatant
    from native_career_tick_owner import _owner
    owner=_owner(entry)
    if owner is None or owner.c.player_combat is None:return combatant
    player=owner.c.player_combat
    from native_player_combat_relation import battlefield_side_facts
    from native_player_combat_transfer import TransferRejected
    from native_raid_team import TeamRejected
    with player.manager.relations.registry.lock:
        relations=player.manager.relations
        bindings=player.manager.transfers.bindings
        current=[]
        for row in live:
            source=bindings.get(row['source_lease'])
            if(row['target_lease']!=player.lease.token or source is None
                or not _bound_mark(row,source,player.tx.binding)
                or source.entry_id!=row['source_entry_id']
                or source.scope!=tuple(row['source_binding_scope'])):continue
            try:
                peer=player.manager.transfers._live(source)
                player.manager.transfers._live(player.tx.binding)
            except (TransferRejected,TeamRejected):continue
            if peer.lease.actor!=row['source_actor']:continue
            if row['duel'] is not None:
                duel=relations.duels.get(row['duel'])
                if(duel is None or not duel.accepted
                    or duel.started!={peer.lease.token,player.lease.token}
                    or relations.members.get(peer.lease.token)!=duel.token
                    or relations.members.get(player.lease.token)!=duel.token):continue
            elif row['battlefield'][0][0]=='family_free_war':
                from native_social import free_war_combat_sides
                source_store=relations.stores[peer.lease.token]
                target_store=relations.stores[player.lease.token]
                if source_store.path.parent!=target_store.path.parent:continue
                battlefield=free_war_combat_sides(target_store.path.parent,peer.lease.actor,
                    player.lease.actor,source.scope[1],target_store.wall_clock)
                if battlefield is None or tuple(battlefield_side_facts(side)for side in battlefield)!=row['battlefield']:continue
            else:
                battlefield=relations.structured_battlefield(source,player.tx.binding,player.host.store.wall_clock())
                if battlefield is None:continue
                sides,members=battlefield
                if tuple(battlefield_side_facts(side,member)for side,member in zip(sides,members))!=row['battlefield']:continue
            current.append(row)
        live=current
    if not live:return combatant
    if any(defenses.get(str(row['source_actor'])) is row for row in live):
        combatant=replace(combatant,stats=replace(combatant.stats,external_defense=combatant.stats.external_defense*.9))
    rows=status.get(KEY,{})
    live=[rows[str(mark['source_actor'])]for mark in live if marks.get(str(mark['source_actor'])) is mark and str(mark['source_actor']) in rows
        and now<rows[str(mark['source_actor'])]['until']
        and rows[str(mark['source_actor'])]['target_actor']==entry.actor
        and rows[str(mark['source_actor'])]['target_entry_id']==id(entry)
        and tuple(rows[str(mark['source_actor'])]['scope'])==scope]
    if not live:return combatant
    return replace(combatant,hp_damage_multiplier=combatant.hp_damage_multiplier*
        max(row['factor']for row in live))
