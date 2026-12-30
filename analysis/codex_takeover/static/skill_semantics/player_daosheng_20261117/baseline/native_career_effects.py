"""Detached materialization of common career effect primitives.

The combat owner must validate before its single Store write and install only
after success. Sequence, movement, area damage and specialized pet/image
requests remain explicit deferred actions for their corresponding owners.
No request is silently reported as implemented. Native control animations are
not guessed: local action locks use the established NPC Stop packet.
"""
from dataclasses import dataclass,replace
import copy,math,hashlib,json
from collections import OrderedDict
from native_dungeon_packets import build_npc_stop
from native_skill_cooldowns import binding,build_skill_cooldown
from native_career_target_registry import selected,within,validate as validate_target
from native_career_mechanic_state import profile_fingerprint

_SEAL=object()
POLICY='offline-career-effects-transaction-v1'
STATS=frozenset(('external_attack_multiplier','internal_attack_multiplier','external_defense_multiplier',
    'internal_defense_multiplier','external_defense_add','internal_defense_add','crit_add','crit_damage_add','hit_add','hit_rate_add','evasion_add',
    'tenacity_add','tenacity_multiplier','speed_multiplier','speed_walk_add','speed_back_add','dingli_absorb_add','block_rate_add'))


def _number(value,name,minimum=0,maximum=86400):
    if type(value)not in(int,float)or not math.isfinite(value)or not minimum<=value<=maximum:
        raise ValueError('Invalid career effect '+name)
    return value


def _seconds(action,default=None):
    value=action.get('seconds',action.get('duration_seconds',action.get('duration',default)))
    milliseconds=action.get('milliseconds',action.get('duration_ms'))
    if milliseconds is not None:
        milliseconds=_number(milliseconds,'milliseconds',1,86400000)
        explicit=any(k in action for k in('seconds','duration_seconds','duration'))
        if explicit and value!=milliseconds/1000:raise ValueError('Conflicting career effect lifetime units')
        value=milliseconds/1000
    return _number(value,'duration',.001,86400)


@dataclass(frozen=True)
class TargetPatch:
    target:object
    changes:dict


@dataclass(frozen=True)
class Effects:
    seal:object
    token:object
    controller:object
    scope:tuple
    before_state:object
    before_scope:object
    before_generation:int
    before_serial:int
    after_serial:int
    state:dict
    packets:tuple
    targets:tuple
    cooldown_before:tuple
    cooldown_after:tuple
    deferred:tuple
    applied:tuple
    profile_sha256:str
    payload_sha256:str
    policy:str=POLICY


def _actors(action,controller,context,registry):
    target=action.get('target','self')
    if target in('self','source','EventSource',controller.actor):return (controller.actor,)
    if target in('nearby','area'):
        if registry is None:raise ValueError('Career area effect requires owned target registry')
        return tuple(t.actor for t in within(registry,action.get('origin',context['position']),
            _number(action.get('radius_cm',500),'local control radius',0,10000)))
    if target in('hit','selected','EventTarget',None):target=context.get('target')
    if type(target)is not int or target<=0:raise ValueError('Career effect target required')
    if target!=controller.actor:
        if registry is None:raise ValueError('Career effect requires owned target registry')
        selected(registry,target)
    return (target,)


def prepare(controller,actions,state,context,*,registry=None,cooldowns=None,allocator_start=None,cooldown_base=None):
    scope=context.get('scope');now=context.get('now',controller.clock())
    if type(scope)is not tuple or len(scope)!=4 or scope[0]!=controller.actor:raise ValueError('Career effects owned scope required')
    _number(now,'clock',0,2**53)
    if not isinstance(actions,(tuple,list))or len(actions)>512:raise ValueError('Bounded career actions required')
    out=copy.deepcopy(state);status=out.setdefault('status',{})
    leases=status.setdefault('career_effect_leases',{})
    controls=status.setdefault('career_controls',{})
    packets=[];patches={};deferred=[];applied=[];cd_before={};cd_after={}
    clone=copy.copy(controller);clone.serial=controller.serial
    if allocator_start is not None:
        if type(allocator_start)is not int or not controller.serial<=allocator_start<=controller.serial+8192:
            raise ValueError('Career original PreCast allocator continuation invalid')
        clone.serial=allocator_start
    action_queue=list(actions)
    for action in action_queue:
        if type(action)is not dict or type(action.get('kind'))is not str:raise ValueError('Typed career action required')
        kind=action['kind'];root=action.get('source_root',context.get('root'))
        from native_shendao_fusion import effect as tianya_effect
        ended=tianya_effect(controller,action,out,context)
        if ended is not None:
            applied.append(ended);continue
        from native_tianxiang_fusion import effect as tianxiang_fusion_effect
        follow=tianxiang_fusion_effect(controller,action,out,context)
        if follow is not None:
            applied.append(follow);continue
        if type(root)is not int or root<=0:raise ValueError('Career effect source root required')
        from native_zhenwu_fusion import effect as zhenwu_fusion_effect
        fusion_effect=zhenwu_fusion_effect(controller,action,out,context)
        if fusion_effect is not None:
            applied.append(fusion_effect);continue
        from native_conglong_description_source import effect as conglong_description_effect
        conglong=conglong_description_effect(controller,action,out,context)
        if conglong is not None:
            applied.append(conglong);continue
        from native_tianxiang_current_source import effect as tianxiang_current_effect
        tx_effect=tianxiang_current_effect(controller,action,out,context)
        if tx_effect is not None:
            applied.append(tx_effect);continue
        from native_tianxiang_team_source import effect as tianxiang_team_effect
        tx_team=tianxiang_team_effect(controller,action,out,context)
        if tx_team is not None:
            applied.append(tx_team);continue
        from native_wanxiang_team_source import effect as wanxiang_team_effect
        wx_team=wanxiang_team_effect(controller,action,out,context)
        if wx_team is not None:
            applied.append(wx_team);continue
        from native_zhenwu_visual_resources import materialize as zhenwu_visual
        if zhenwu_visual(clone,action,out,context,packets):
            applied.append(dict(kind=kind,source_root=root));continue
        if kind=='stance':
            buff=action.get('native_buff');operation=action.get('operation')
            allowed={6:(110100,{11015001,11010000}),7:(121180,{12118001}),13:(150011,{11170060})}
            expected=allowed.get(controller.profile['id'])
            if not expected or buff!=expected[0]or root not in expected[1]or root not in controller.profile.get('skills',()):
                raise ValueError('Exact learned career native stance source required')
            if operation not in('set','remove'):raise ValueError('Known career stance transition required')
            rows=out.setdefault('buffs',{}).setdefault(str(controller.actor),{})
            old=rows.get(str(buff))
            if old and(old.get('source')!=controller.actor or old.get('career_effect_source',root)!=root):
                raise ValueError('Foreign original stance marker collision')
            if operation=='remove':
                if old:
                    if old.get('native'):
                        from native_buff_protocol import build_buff_remove
                        packets.append(build_buff_remove(controller.actor,buff,old['serial']))
                    rows.pop(str(buff))
            else:
                if old is None or now>=old.get('until',0):clone.add_buff(out,controller.actor,buff,0,packets,lifetime='scene',at=now)
                mark=out['buffs'][str(controller.actor)][str(buff)]
                if mark.get('definition_captured')is not True:raise ValueError('Original stance definition unavailable')
                mark.update(career_effect_source=root,career_effect_scope=scope,career_effect_policy=POLICY)
        elif kind in('cooldown','set_cooldown'):
            skill=action.get('skill',action.get('root'))
            if type(skill)is not int or skill not in controller.profile.get('skills',()):raise ValueError('Career cooldown root must be learned')
            if cooldowns is None:raise ValueError('Career cooldown owner required')
            bind=binding(skill);key=bind['cd_id']if bind else skill
            before=cooldowns.get(key,0);cd_before.setdefault(key,before)
            _number(before,'existing cooldown',0,2**53)
            initial=(cooldown_base or{}).get(key,before)
            _number(initial,'initial quoted cooldown',0,2**53)
            previous=cd_after.get(key,initial)
            after=(now+_number(action.get('total_ms'),'cooldown length',0,86400000)/1000 if kind=='set_cooldown'
                   else now if action.get('reset')is True else max(now,previous+_number(action.get('delta_ms'),'cooldown delta',-86400000,86400000)/1000))
            cd_after[key]=after
            if bind:
                remaining=max(0,math.ceil((after-now)*1000))
                packets.append(build_skill_cooldown(bind,total_ms=max(remaining,bind['native_cd_ms'])if remaining else 0,remaining_ms=remaining))
        elif kind in('control','control_request','control_area'):
            control=action.get('control',action.get('effect'))
            if type(control)is not str or not control:raise ValueError('Career control kind required')
            seconds=_seconds(action,2);controlled_actors=[]
            for actor in _actors(dict(action,target=action.get('target','nearby'if kind=='control_area'else'hit')),controller,context,registry):
                if actor==controller.actor:
                    deferred.append(dict(action,reason='self control requires original incoming control owner'));continue
                target=selected(registry,actor);node=target.before
                if(node.get('control_immune')is True or node.get('super_armor')is True
                    or node.get('superarmor')is True or now<node.get('super_armor_until',0)):
                    applied.append(dict(kind='control_resisted',target=actor,source_root=root));continue
                if controller.profile['id']==0 and root==18106001 and action.get('feature')in('liyuan.control','liyuan.finish'):
                    # 离渊没有伤害报价；仅真实范围控制命中刷新菜单珑铸减益。
                    leases[str(actor)+':zhenwu.longzhu.external_defense']=dict(target=actor,until=now+6,
                        source=root,scope=scope,generation=target.generation,
                        modifiers={'external_defense_multiplier':.91},kind='stats',policy=POLICY)
                # Existing offline NPC policy has no implicit immunity. Only
                # explicit owner immunity/armor can resist this local lock.
                until=max(now+seconds,controls.get(str(actor),{}).get('until',0))
                controls[str(actor)]=dict(control=control,until=until,source=root,scope=scope,
                    generation=target.generation,native_animation_verified=False,policy=POLICY)
                if action.get('disable_qinggong')is True:
                    from native_career_target_conditions import materialize as target_condition
                    target_condition(controller,dict(kind='debuff',source_root=root,target=actor,
                        status='liyuan_seal',disable_qinggong=True,seconds=seconds),out,context,registry)
                if control in('knockup','launch'):
                    # 原始1004“浮空”是无迹等追空入口检查的Group。
                    clone.add_buff(out,actor,1004,math.ceil((until-now)*1000),packets,at=now)
                    out['buffs'][str(actor)]['1004'].update(career_effect_source=root,career_effect_scope=scope)
                patch=patches.setdefault(actor,[target,{}])[1]
                patch['career_control_until']=until
                if registry.private and node.get('step'):
                    patch.update(physical=target.physical,wire=target.wire)
                if 'step'in node:patch['step']=None
                if 'next_attack'in node:patch['next_attack']=max(patch.get('next_attack',node['next_attack']),until)
                packets.append(build_npc_stop(actor,tuple(round(v)for v in target.wire[:3])+(target.wire[3],),0.))
                controlled_actors.append(actor)
            from native_shenwei_description_source import after_control as shenwei_control_result
            action_queue.extend(shenwei_control_result(controller,action,out,context,controlled_actors))
        elif kind in('clear_control','cleanse_control_request','cleanse_self_control','cleanse'):
            for actor in _actors(dict(action,target=action.get('target','self')),controller,context,registry):
                if controller.profile['id']==0 and actor==controller.actor and (root,action.get('feature'))in(
                    (18109501,'shouzhong.start'),(18105001,'daosheng.pojun'),
                    (18110001,'shangshan.ruoshui'),(18110001,'shangshan.pursuit')):
                    # 破定由实际定力恢复解除；动愈只额外解除原入梦引束缚，不能清掉压制或浮空。
                    control=controls.get(str(actor))
                    if(root==18109501 and control and control['source']==20011001 and control['control']=='bind'
                       and tuple(control['scope'])==scope):controls.pop(str(actor))
                    deferred.append(dict(action,target=actor,reason='native source-bound broken-determination/Rumeng Buff consumer unavailable'))
                    continue
                from native_player_combat_control import clear_action as player_control_clear
                player_clear=player_control_clear(controller,action,out,context,packets)if actor==controller.actor else None
                yanhui=actor==controller.actor and ((controller.profile['id']==1 and root==16112001)
                    or (controller.profile['id']==0 and root in(18150001,18150010)))
                jiandang=actor==controller.actor and(controller.profile['id']==1 and root in(16130001,16130002)
                    or controller.profile['id']==3 and root in(13130001,13130003)
                    or controller.profile['id']==9 and root in(20013011,20013016))
                control=controls.get(str(actor))
                clear_owned=player_clear is not False and(not (yanhui or jiandang)or bool(control and tuple(control['scope'])==scope
                    and control['control']in(('suppression',)if jiandang else('suppression','airborne','knockup','launch'))))
                if clear_owned:controls.pop(str(actor),None)
                floating=out.get('buffs',{}).get(str(actor),{}).get('1004')
                if (floating and not floating.get('player_control_cap')and floating.get('career_effect_source')and tuple(floating.get('career_effect_scope',()))==scope
                    and(not (yanhui or jiandang)or clear_owned and control and control['control']in('airborne','knockup','launch')
                        and floating['career_effect_source']==control['source'])):
                    from native_buff_protocol import build_buff_remove
                    packets.append(build_buff_remove(actor,1004,floating['serial']))
                    del out['buffs'][str(actor)]['1004']
                if actor!=controller.actor:
                    from native_career_tangmen_channels import bind_cleanup as tangmen_bind_cleanup
                    release=tangmen_bind_cleanup(controller,action,context,registry,actor)
                    if release:
                        target=selected(registry,actor)
                        patches.setdefault(actor,[target,{}])[1].update(release)
                if actor==controller.actor:
                    from native_career_target_conditions import clear_supported_negative
                    cleared=clear_supported_negative(controller,action,out,context)
                    if cleared is not None:applied.append(dict(kind='supported_negative_cleanse',source_root=root,**cleared))
                    from native_career_self_conditions import consume_clear as clear_self_break
                    self_clear=clear_self_break(controller,action,out,context)
                    if self_clear:applied.append(dict(kind='source_self_break_cleanse',source_root=root,**self_clear))
                    from native_career_known_self_buffs import clear_known as clear_known_self_buffs
                    known_clear=clear_known_self_buffs(controller,action,out,context,packets)
                    if known_clear:applied.append(dict(kind='known_self_buff_cleanse',source_root=root,**known_clear))
                    if not (yanhui or jiandang)and status.get('control_actor')==actor:
                        status.pop('control_actor',None);status.pop('control_until',None)
                    # Native Buff removal requires an exact source/template;
                    # it stays an explicit request, never delete every Buff.
                    if player_clear is True:applied.append(dict(kind='player_control_cleared',source_root=root))
                    else:deferred.append(dict(action,target=actor,reason='native control-source cleanse owner required'))
        elif kind in('control_immunity','control_immunity_request','superarmor_request'):
            if action.get('_sequence_immunity_unresolved'):
                deferred.append(dict(action,reason=action['_sequence_immunity_unresolved']));continue
            seconds=_seconds(action,2)
            tag='immunity:'+str(root)+':'+str(context.get('flow',0))
            leases[tag]=dict(target=controller.actor,until=now+seconds,source=root,scope=scope,
                modifiers={'immune_control':1},kind='superarmor'if kind=='superarmor_request'else'immunity',policy=POLICY)
            if action.get('_sequence_immunity'):
                leases[tag].update(sequence_owner=copy.deepcopy(action['_sequence_immunity']),cast_key=action['cast_key'])
        elif kind=='dingli_damage_request':
            amount=action.get('amount')
            if type(amount)is not int or not 0<amount<2**31:raise ValueError('Positive described Dingli-only amount required')
            from native_dungeon_packets import build_unit_powers
            for actor in _actors(dict(action,target=action.get('target','hit')),controller,context,registry):
                if actor==controller.actor:raise ValueError('Hostile Dingli-only target required')
                target=selected(registry,actor);before=target.before.get('dingli')
                if type(before)not in(tuple,list)or len(before)!=2:raise ValueError('Actual target Dingli snapshot required')
                staged=context.get('_career_primary_dingli_after',{}).get(actor,before)
                if(type(staged)not in(tuple,list)or len(staged)!=2 or staged[1]!=before[1]or not 0<=staged[0]<=before[0]):raise ValueError('Actual primary Dingli continuation required')
                patch=patches.setdefault(actor,[target,{}])[1];current=patch.get('dingli',staged)
                from native_dungeon_jiaowang_combat import dingli_effect as jiaowang_dingli
                guarded=jiaowang_dingli(registry,context,root,target,current,amount)
                if guarded is None:
                    from native_dungeon_conglongyu_combat import dingli_effect
                    guarded=dingli_effect(registry,context,root,target,current,amount)
                if guarded is None:
                    from native_dungeon_sisters_combat import dingli_effect as sisters_dingli
                    guarded=sisters_dingli(registry,context,root,target,current,amount)
                if guarded is None:
                    from native_dungeon_heloumingyue_combat import dingli_effect as heloumingyue_dingli
                    guarded=heloumingyue_dingli(registry,context,root,target,current,amount)
                after=guarded['new_dingli']if guarded is not None else(max(0,current[0]-amount),current[1]);patch['dingli']=after
                if guarded is not None:applied.append(dict(kind='jiaowang_dingli_result',plan=guarded))
                packets.append(build_unit_powers(actor,dingli=after))
        elif kind in('target_status','remove_parasite_status'):
            from native_wudu_parasite_owner import materialize as wudu_parasite
            target=wudu_parasite(controller,action,out,context,registry,clone,packets)
            if target is None:
                deferred.append(copy.deepcopy(action));continue
            patches.setdefault(target.actor,[target,{}])
        elif kind in('target_status_request','target_status_change','target_debuff','debuff'):
            from native_career_target_conditions import materialize as target_condition
            target=target_condition(controller,action,out,context,registry)
            if target is None:
                deferred.append(copy.deepcopy(action));continue
            patches.setdefault(target.actor,[target,{}])
        elif kind=='end_sequence_control_immunity':
            from native_career_sequence_immunity import end as end_sequence_immunity
            end_sequence_immunity(leases,action,scope)
        elif kind=='internal_injury':
            from native_career_internal_injury import materialize as injury_materialize
            target=injury_materialize(controller,action,context,registry,leases)
            patches.setdefault(target.actor,[target,{}])
        elif kind=='reverse_internal_injury':
            from native_career_internal_injury import reverse as injury_reverse
            injury_reverse(controller,action,out,context,leases)
        elif kind in('stat_lease','combat_stat_modifier','target_stat_modifier','target_stat'):
            values=copy.deepcopy(action.get('modifiers',action.get('stats',{})))
            values.update({k:v for k,v in action.items()if k in STATS})
            if 'movement_speed_multiplier'in values:
                if 'speed_multiplier'in values:raise ValueError('Duplicate movement speed multiplier aliases')
                values['speed_multiplier']=values.pop('movement_speed_multiplier')
            if kind=='target_stat':
                field=action.get('field');value=action.get('multiplier')
                if field not in('external_defense','internal_defense','external_attack','internal_attack'):raise ValueError('Unknown career target stat')
                values[field+'_multiplier']=value
            if not values or any(key not in STATS for key in values):raise ValueError('Known career stat modifiers required')
            for key,value in values.items():
                if key in('external_defense_add','internal_defense_add'):_number(value,key,-2**31+1,2**31-1)
                else:_number(value,key,-10000 if key in('speed_walk_add','speed_back_add')else-10 if key.endswith('_add')else 0,10000 if key in('speed_walk_add','speed_back_add')else 100)
            seconds=_seconds(action)
            for actor in _actors(action,controller,context,registry):
                target=selected(registry,actor)if actor!=controller.actor else None
                generation=target.generation if target is not None else None
                if target is not None:patches.setdefault(actor,[target,{}])
                tag=str(actor)+':'+str(root)+':'+str(action.get('feature',action.get('tag',kind)))
                if controller.profile['id']==0 and root in(18101001,18112101)and action.get('feature')=='longzhu.external_defense':
                    # 相同9%条款刷新六秒，不把三个招式叠乘为额外减防。
                    tag=str(actor)+':zhenwu.longzhu.external_defense'
                if controller.profile['id']==3 and (root,action.get('feature'))in(
                    (13112001,'gaibang.jiujin'),(13110001,'gaibang.jiujin'),
                    (13106001,'gaibang.sprint'),(13110001,'gaibang.sprint')):
                    # 同一酒劲层数/疾奔状态只有一个有效值；切换来源刷新而非叠乘。
                    tag=str(actor)+':'+action['feature']
                leases[tag]=dict(target=actor,until=now+seconds,source=root,scope=scope,generation=generation,
                    modifiers=copy.deepcopy(values),kind='stats',policy=POLICY)
                if any(k in values for k in('speed_multiplier','speed_walk_add','speed_back_add')):
                    deferred.append(dict(kind='movement_speed_lease',lease=tag,target=actor,
                        modifiers={k:v for k,v in values.items()if k in('speed_multiplier','speed_walk_add','speed_back_add')},until=now+seconds,source_root=root))
        elif kind=='buff_lease_request':
            buff=action.get('buff_id',action.get('buff'))
            if type(buff)is not int or buff<=0:raise ValueError('Original Buff ID required')
            for actor in _actors(action,controller,context,registry):
                old=out.get('buffs',{}).get(str(actor),{}).get(str(buff))
                if old and now<old.get('until',0)and(old.get('source')!=controller.actor
                    or old.get('career_effect_source',root)!=root):raise ValueError('Foreign career Buff collision')
                clone.add_buff(out,actor,buff,math.ceil(_seconds(action)*1000),packets,at=now)
                row=out['buffs'][str(actor)][str(buff)]
                if row.get('definition_captured')is not True:raise ValueError('Original career Buff definition unavailable')
                row.update(career_effect_source=root,career_effect_scope=scope,career_effect_policy=POLICY)
        else:
            deferred.append(copy.deepcopy(action));continue
        applied.append(dict(kind=kind,source_root=root))
    from native_career_sequence_immunity import active as sequence_lease_active
    status['career_effect_leases']={k:v for k,v in leases.items()if now<v['until']
        or v.get('sequence_owner')and sequence_lease_active(controller,v,now)}
    status['career_controls']={k:v for k,v in controls.items()if now<v['until']}
    prepared=Effects(_SEAL,object(),controller,scope,copy.deepcopy(controller.state),controller.scope,
        controller.generation,controller.serial,clone.serial,out,tuple(packets),
        tuple(TargetPatch(*v)for _,v in sorted(patches.items())),tuple(sorted(cd_before.items())),
        tuple(sorted(cd_after.items())),tuple(deferred),tuple(applied),profile_fingerprint(controller.profile),'')
    return replace(prepared,payload_sha256=_fingerprint(prepared))


def _fingerprint(proposal):
    value=dict(scope=proposal.scope,serial=proposal.after_serial,state=proposal.state,
        packets=[p.hex()for p in proposal.packets],targets=[dict(actor=p.target.actor,
            generation=p.target.generation,changes=p.changes)for p in proposal.targets],
        cooldown_after=proposal.cooldown_after,deferred=proposal.deferred,applied=proposal.applied)
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf8')).hexdigest()


def _validate_ledger(proposal,*,merge_state=False):
    if type(proposal)is not Effects or proposal.seal is not _SEAL:raise ValueError('Sealed career effects required')
    e=proposal.controller
    if proposal.token in getattr(e,'_career_effect_receipts',{}):raise ValueError('Career effects already installed')
    serial_changed=e.serial!=proposal.before_serial
    if merge_state and proposal.after_serial==proposal.before_serial:serial_changed=False
    scope_changed=e.scope!=proposal.before_scope
    if merge_state and proposal.before_scope is None and e.scope==proposal.scope:scope_changed=False
    if((not merge_state and e.state!=proposal.before_state)or scope_changed
       or e.generation!=proposal.before_generation or serial_changed
       or profile_fingerprint(e.profile)!=proposal.profile_sha256):
        raise ValueError('Career effects ledger changed')
    if _fingerprint(proposal)!=proposal.payload_sha256:raise ValueError('Career effect proposal payload changed')


def validate(proposal,*,cooldowns=None):
    _validate_ledger(proposal)
    for patch in proposal.targets:validate_target(patch.target)
    if proposal.cooldown_before:
        if cooldowns is None:raise ValueError('Career cooldown owner required')
        if any(cooldowns.get(k,0)!=v for k,v in proposal.cooldown_before):raise ValueError('Career cooldown changed')
    return True


def install(proposal,*,cooldowns=None,target_nodes=None,merge_state=False):
    """After successful owner Store; targets may be its new damage-state copy.

    validate() must run before Store and before the owner replaces its target
    graph. Install only explicit effect fields so damage HP and spawn metadata
    from that same transaction remain intact.
    """
    _validate_ledger(proposal,merge_state=merge_state)
    if proposal.cooldown_after and cooldowns is None:raise ValueError('Career cooldown owner required')
    nodes={}
    for patch in proposal.targets:
        node=patch.target.node if target_nodes is None else target_nodes.get(patch.target.actor)
        if type(node)is not dict or node.get('actor')!=patch.target.actor:
            raise ValueError('Career effect committed target unavailable')
        if not patch.target.registry.private and node.get('generation')!=patch.target.generation:
            raise ValueError('Career effect committed target lifetime changed')
        nodes[patch.target.actor]=node
    e=proposal.controller;after=copy.deepcopy(proposal.state)
    if merge_state:
        from native_career_state_patch import make,apply,validate_native_instances
        after=apply(e.state,make(proposal.before_state,proposal.state))
        validate_native_instances(after,e.actor)
    e.state=after;e.scope=proposal.scope
    e.serial=max(e.serial,proposal.after_serial)
    for patch in proposal.targets:
        node=nodes[patch.target.actor]
        for key,value in patch.changes.items():node[key]=copy.deepcopy(value)
        refs=getattr(e,'_career_control_registries',None)
        if refs is None:refs={};e._career_control_registries=refs
        refs[patch.target.actor]=patch.target.registry
        refs=getattr(e,'_career_effect_target_registries',None)
        if refs is None:refs={};e._career_effect_target_registries=refs
        refs[patch.target.actor]=patch.target.registry
    if proposal.cooldown_after:
        cooldowns.update(dict(proposal.cooldown_after))
    receipts=getattr(e,'_career_effect_receipts',None)
    if receipts is None:receipts=OrderedDict();e._career_effect_receipts=receipts
    receipts[proposal.token]=True
    while len(receipts)>512:receipts.popitem(last=False)
    return proposal.packets


def controlled(controller,actor,*,context=None):
    from native_career_event_read import values,get
    state,now,scope=values(controller,context or{})
    if actor==controller.actor:
        from native_player_combat_control import controlled as player_controlled
        if player_controlled(controller,state=state,scope=scope,now=now):return True
    row=(state or{}).get('status',{}).get('career_controls',{}).get(str(actor))
    if not(row and tuple(row.get('scope',()))==scope and now<row['until']):return False
    registry=getattr(controller,'_career_control_registries',{}).get(actor)
    view=get(controller,context or{})
    if view is not None:
        from native_career_target_registry import bind
        registry=bind(view.window.owner,controller,context)
    if registry is None:return False
    try:return selected(registry,actor).generation==row.get('generation')
    except ValueError:return False


def modify_combatant(controller,combatant,*,context=None):
    """Owned transient stat leases, with no permanent profile mutation."""
    from native_career_event_read import values as event_values,get
    state,now,scope=event_values(controller,context or{});stats=combatant.stats;values={}
    for lease in(state or{}).get('status',{}).get('career_effect_leases',{}).values():
        if lease['target']!=combatant.actor_id or tuple(lease.get('scope',()))!=scope or now>=lease['until']:continue
        from native_wudu_description_source import shaqi_lease_active
        if not shaqi_lease_active(controller,lease,context):continue
        if lease.get('generation')is not None:
            registry=getattr(controller,'_career_effect_target_registries',{}).get(combatant.actor_id)
            view=get(controller,context or{})
            if view is not None:
                from native_career_target_registry import bind
                registry=bind(view.window.owner,controller,context)
            if registry is None:continue
            try:
                if selected(registry,combatant.actor_id).generation!=lease['generation']:continue
            except ValueError:continue
        for key,value in lease.get('modifiers',{}).items():
            if key not in STATS:continue
            values[key]=(values.get(key,1)*value)if key.endswith('_multiplier')else values.get(key,0)+value
    from native_career_target_conditions import values as target_conditions
    registry=None
    if get(controller,context or{})is not None:
        from native_career_target_registry import bind
        registry=bind(controller._career_cast_owner,controller,context)
    condition_values=target_conditions(controller,combatant.actor_id,registry=registry)
    for key in('external_defense_multiplier','internal_defense_multiplier'):
        if key in condition_values:values[key]=values.get(key,1)*condition_values[key]
    for field in('external_attack','internal_attack'):
        if field+'_multiplier'in values:stats=replace(stats,**{field:tuple(min(2**31-1,v*values[field+'_multiplier'])for v in getattr(stats,field))})
    for field in('external_defense','internal_defense','tenacity'):
        if field+'_multiplier'in values:stats=replace(stats,**{field:min(2**31-1,getattr(stats,field)*values[field+'_multiplier'])})
    for key,field in(('crit_add','crit_rate'),('crit_damage_add','crit_damage'),('hit_add','hit_rate'),
                      ('hit_rate_add','hit_rate'),('evasion_add','evasion_rate'),('block_rate_add','block_rate'),('tenacity_add','tenacity'),('dingli_absorb_add','dingli_absorb'),
                      ('external_defense_add','external_defense'),('internal_defense_add','internal_defense')):
        if key in values:stats=replace(stats,**{field:max(0,min(1 if field=='dingli_absorb'else 2**31-1,getattr(stats,field)+values[key]))})
    from native_changsheng_current_source import block_denied as changsheng_block_denied
    if changsheng_block_denied(controller,combatant.actor_id,context):stats=replace(stats,block_rate=0)
    from native_dungeon_mechanics import project
    return project(getattr(controller,'_career_cast_owner',None),replace(combatant,stats=stats))
