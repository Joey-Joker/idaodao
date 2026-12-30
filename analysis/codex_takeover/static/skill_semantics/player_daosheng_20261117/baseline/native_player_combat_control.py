"""冲盈和光末段的受方控制：原来袭唯一 Store 后安装，LOCAL 持续 2 秒。

1004 仅采用已捕获 StatusBind 标记；不声称复原垂直击飞动画。
"""
from dataclasses import dataclass,replace
import copy,hashlib,pickle
from native_career_mechanic_state import profile_fingerprint
from native_career_state_patch import make,apply,validate_native_instances

ROOT=18108001;BUFF=1004;SECONDS=2.;_SEAL=object()
POLICY='LOCAL authenticated Chongying Heguang last-hit knockup lock2s from committed installation;native1004 StatusBind;no verified vertical animation'
ATTR='_player_heguang_control'


def _sha(value):return hashlib.sha256(pickle.dumps(value,protocol=5)).hexdigest()


@dataclass(frozen=True)
class Control:
    seal:object;token:object;owner:object;entry:object;relation:object;transition:object;incoming:object
    original:dict;plan:dict;facts:dict;store:object;store_snapshot:object;before_store:object
    before_state:object;before_scope:object;generation:int;before_serial:int;allocator:int;after_serial:int
    state_base:dict;state_after:dict;scope:tuple;profile:str;nonce:object;at:float
    active:bool;resisted:bool;packets:tuple;signature:str
    def __deepcopy__(self,memo):return self


@dataclass(frozen=True)
class Lease:
    seal:object;owner:object;entry:object;scope:tuple;profile:str;nonce:object
    row:dict;buff:dict;wire_position:tuple;signature:str
    def __deepcopy__(self,memo):return self


def _lease_signature(p):
    return _sha((id(p.owner),id(p.entry),p.scope,p.profile,p.nonce,p.row,p.buff,p.wire_position,POLICY))


def _signature(p):
    return _sha((id(p.token),id(p.owner),id(p.entry),id(p.relation),p.relation.token,
        id(p.transition),p.transition.payload_sha256,id(p.incoming),p.original,p.plan,p.facts,
        id(p.store),p.store_snapshot,id(p.before_store),p.before_state,p.before_scope,p.generation,
        p.before_serial,p.allocator,p.after_serial,p.state_base,p.state_after,p.scope,p.profile,p.nonce,
        p.at,p.active,p.resisted,p.packets,POLICY))


def _sealed(p):
    if type(p)is not Control or p.seal is not _SEAL or p.signature!=_signature(p):
        raise ValueError('玩家末段控制提案封印改变')


def _resisted(e,transition,incoming,at):
    from native_career_sequence_immunity import active as sequence_active
    for stage in incoming.stages:
        modifiers=getattr(stage.transition,'modifiers',{})
        if modifiers.get('immune_control')or modifiers.get('immune_all'):return True
    if any(a['kind']in('prevent_control','cancel_incoming_control')for a in transition.batch.actions):return True
    for lease in transition.effects.state.get('status',{}).get('career_effect_leases',{}).values():
        if (lease['target']!=e.actor or tuple(lease['scope'])!=incoming.scope
            or not lease.get('modifiers',{}).get('immune_control')):continue
        if lease.get('sequence_owner'):
            if sequence_active(e,lease,at):return True
        elif at<lease['until']:return True
    return False


def prepare(owner,e,relation,transition,incoming,original,plan,proposed,source_facts,event_id):
    from native_player_combat_heguang import request_facts
    facts=request_facts(relation,source_facts)
    if facts is None or facts['zhenwu_empowered_heguang']is not True or facts['last_phase']is not True:return None
    from native_career_incoming import Controller,Transition,_SEAL as incoming_seal,_fingerprint
    from native_career_action_owner import ActionsProposal
    if (facts['ordinal']!=3 or facts['root']!=ROOT or facts['phase']!=ROOT
        or type(transition)is not Transition or transition.seal is not incoming_seal
        or transition.payload_sha256!=_fingerprint(transition)or type(transition.effects)is not ActionsProposal
        or type(transition.controller)is not Controller or transition.controller.owner is not owner
        or transition.controller.entry is not e or transition.controller.player_source.relation is not relation
        or not any(s.controller is transition.controller and s.transition is transition for s in incoming.stages)
        or incoming.scope!=transition.scope or incoming.event_id!=event_id or relation.request_token!=event_id
        or original!=transition.controller.attack_quote or original.get('incoming_complete')is not True
        or original['caster']!=relation.source.actor or original['target']!=e.actor or original['skill_id']!=ROOT
        or len(original['hits'])!=1 or type(original['hits'][0]['hit'])is not bool
        or plan['hits']!=original['hits']or plan['caster']!=original['caster']or plan['target']!=e.actor
        or plan['skill_id']!=ROOT or tuple(plan['new_hp'])!=incoming.hp_after
        or tuple(proposed.powers[0])!=incoming.hp_after):
        raise ValueError('冲盈和光控制必须绑定本次受方原来袭与最终同一 Store')
    at=original['quoted_at'];resisted=_resisted(e,transition,incoming,at)
    active=original['hits'][0]['hit']and not resisted
    base=copy.deepcopy(transition.effects.state);state=copy.deepcopy(base);packets=[]
    allocator=transition.effects.primitive.after_serial;clone=copy.copy(e);clone.serial=allocator
    if active:
        clone.add_buff(state,e.actor,BUFF,2000,packets,source=relation.source.actor,at=at)
        floating=state['buffs'][str(e.actor)].get(str(BUFF))
        if (floating is None or floating.get('native')is not True or floating['source']!=relation.source.actor
            or floating['serial']!=clone.serial or floating['until']!=at+SECONDS):
            raise ValueError('玩家击飞要求本次准确的原1004实例')
        from native_career_enhancements import buff_material
        from native_buff_protocol import build_buff_add
        from literal_skill_books import NATIVE_STATUSES
        definition=buff_material(BUFF)['definition'];frames=definition['functions']['PersistFunc']['frames']
        if (any(definition[k]!=v for k,v in(('id',BUFF),('group',BUFF),('behavior',0),('param',0)))
            or len(frames)!=1 or frames[0]['conditions']
            or [(op['operation_name'],[a['value']for a in op['arguments']])for op in frames[0]['operations']]
                !=[('ModifyStatus',['StatusBind','1']),('ModifyProperty',['EvadeRate','Add','-1000'])]):
            raise ValueError('原1004常驻 StatusBind 定义改变')
        expected=build_buff_add(e.actor,BUFF,relation.source.actor,floating['serial'],2000)
        if not packets or packets[-1]!=expected:raise ValueError('原1004发包与本次分配器不符')
        packets[-1]=build_buff_add(e.actor,BUFF,relation.source.actor,floating['serial'],2000,
            statuses=((NATIVE_STATUSES['StatusBind'],1),))
        cap=event_id+':heguang-control'
        floating.update(career_effect_source=ROOT,career_effect_scope=incoming.scope,player_control_cap=cap)
        state.setdefault('status',{}).setdefault('career_controls',{})[str(e.actor)]=dict(
            control='knockup',until=at+SECONDS,source=ROOT,scope=incoming.scope,generation=id(e),
            source_actor=relation.source.actor,source_flow=relation.flow,source_event=event_id,
            buff_serial=floating['serial'],cap=cap,native_animation_verified=False,policy=POLICY)
        from native_raid_actor_protocol import build_stop
        position=transition.controller.context['wire_position']
        packets.append(build_stop(e.actor,tuple(round(v)for v in position[:3])+(position[3],),0.))
        validate_native_instances(state,e.actor)
    p=Control(_SEAL,object(),owner,e,relation,transition,incoming,copy.deepcopy(original),copy.deepcopy(plan),facts,
        proposed,copy.deepcopy(proposed),owner.store.state,copy.deepcopy(e.state),e.scope,e.generation,e.serial,
        allocator,clone.serial,base,state,tuple(incoming.scope),profile_fingerprint(e.profile),owner.c.session_nonce,
        at,active,resisted,tuple(packets),'')
    p=replace(p,signature=_signature(p));validate(p);return p


def validate(p):
    if p is None:return True
    _sealed(p);e=p.entry
    if (p.owner.store.state is not p.before_store or p.store!=p.store_snapshot
        or e.state!=p.before_state or e.scope!=p.before_scope or e.serial!=p.before_serial
        or e.generation!=p.generation or profile_fingerprint(e.profile)!=p.profile
        or p.owner.c.active[0].entry_skills is not e or p.owner.c.session_nonce!=p.nonce):
        raise ValueError('玩家控制受方准备态改变')
    from native_player_combat_heguang import request_facts
    if request_facts(p.relation,p.facts)!=p.facts:raise ValueError('玩家控制原Request改变')
    return True


def installed(p,*,committed_store):
    if p is None:return False
    _sealed(p);e=p.entry;t=p.transition
    receipt=getattr(e,'_career_incoming_receipts',{}).get(t.receipt)
    if (committed_store is not p.store or p.owner.store.state is not p.store or p.store!=p.store_snapshot
        or e.scope!=p.scope or e.generation!=p.generation or profile_fingerprint(e.profile)!=p.profile
        or p.owner.c.active[0].entry_skills is not e or p.owner.c.session_nonce!=p.nonce
        or not receipt or receipt['token']is not t.token or receipt.get('installed')is not True
        or t.effects.token not in getattr(e,'_career_action_installed',{})
        or receipt.get('player_control_installed')):raise ValueError('玩家控制须在准确唯一 Store 与职业效果安装之后')
    if not p.active:
        receipt['player_control_installed']=True
        return False
    if e.serial!=p.allocator:raise ValueError('玩家控制原1004分配器续号改变')
    # 慢 Store 不消耗控制时长。唯一提交后的安装时点同时确定两份瞬时状态；
    # 预编码161的2000ms、免控ACK和Store草稿均保持本次原报价。
    state=copy.deepcopy(p.state_after);until=e.clock()+SECONDS
    row=state['status']['career_controls'][str(e.actor)];floating=state['buffs'][str(e.actor)][str(BUFF)]
    row['until']=until;floating['until']=until
    lease=Lease(_SEAL,p.owner,e,p.scope,p.profile,p.nonce,copy.deepcopy(row),copy.deepcopy(floating),
        tuple(t.controller.context['wire_position']),'')
    lease=replace(lease,signature=_lease_signature(lease))
    e.state=apply(e.state,make(p.state_base,state));e.serial=p.after_serial
    setattr(e,ATTR,lease);receipt['player_control_installed']=True
    e.cancel('player_heguang_knockup')
    return True


def _live(e,state,scope,now):
    row=(state or{}).get('status',{}).get('career_controls',{}).get(str(e.actor))
    p=getattr(e,ATTR,None)
    if not row or row.get('policy')!=POLICY or tuple(row['scope'])!=scope or now>=row['until']:
        if state is e.state and p is not None:delattr(e,ATTR)
        return None
    if (type(p)is not Lease or p.seal is not _SEAL or p.signature!=_lease_signature(p)or p.entry is not e
        or p.scope!=scope or e.scope!=p.scope or p.profile!=profile_fingerprint(e.profile)
        or p.owner.c.active[0].entry_skills is not e or p.owner.c.session_nonce!=p.nonce
        or not p.owner.c.scene_ready or not p.owner.active()or p.owner.store.state.powers[0][0]<=0):
        return None
    floating=(state or{}).get('buffs',{}).get(str(e.actor),{}).get(str(BUFF))
    if row!=p.row or floating!=p.buff:
        if state is e.state:delattr(e,ATTR)
        return None
    return p,row


def controlled(e,*,state,scope,now):return _live(e,state,scope,now)is not None


def prepare_revoke(e,state,scope):
    """原生命周期草稿内清理已安装来源，不要求死亡/换诀要后的角色仍活跃。"""
    lease=getattr(e,ATTR,None)
    if lease is None:return state,(),None
    if (type(lease)is not Lease or lease.seal is not _SEAL or lease.signature!=_lease_signature(lease)
        or lease.entry is not e or lease.scope!=scope):
        raise ValueError('生命周期玩家控制须有本Entry原作用域的已安装凭据')
    out=copy.deepcopy(state);packets=[]
    rows=out.get('status',{}).get('career_controls',{})
    if rows.get(str(e.actor))==lease.row:rows.pop(str(e.actor))
    buffs=out.get('buffs',{}).get(str(e.actor),{})
    if buffs.get(str(BUFF))==lease.buff:
        from native_buff_protocol import build_buff_remove
        packets.append(build_buff_remove(e.actor,BUFF,lease.buff['serial']))
        buffs.pop(str(BUFF))
    return out,tuple(packets),lease


def revoked(e,lease):
    if lease is None:return False
    if (type(lease)is not Lease or lease.seal is not _SEAL or lease.signature!=_lease_signature(lease)
        or lease.entry is not e or getattr(e,ATTR,None)is not lease
        or (e.state or{}).get('status',{}).get('career_controls',{}).get(str(e.actor))==lease.row
        or (e.state or{}).get('buffs',{}).get(str(e.actor),{}).get(str(BUFF))==lease.buff):
        raise ValueError('原玩家控制生命周期草稿须先安装再回收凭据')
    delattr(e,ATTR);return True


def _covers(action,control):
    kinds=action.get('states',action.get('kinds'))
    if kinds is not None:return control in kinds or control in('knockup','launch')and 'airborne'in kinds
    if action['kind']=='cleanse':return action.get('control')is True and action.get('usable_while_launched')is True
    return action['kind']in('clear_control','cleanse_control_request','cleanse_self_control')


def clear_action(e,action,state,context,packets):
    row=state.get('status',{}).get('career_controls',{}).get(str(e.actor))
    if row is None or row.get('policy')!=POLICY:return None
    owned=_live(e,state,tuple(context['scope']),context.get('now',e.clock()))
    if owned is None or not _covers(action,row['control']):return False
    from native_buff_protocol import build_buff_remove
    floating=state['buffs'][str(e.actor)][str(BUFF)]
    packets.append(build_buff_remove(e.actor,BUFF,floating['serial']))
    state['buffs'][str(e.actor)].pop(str(BUFF));state['status']['career_controls'].pop(str(e.actor))
    return True


def cast_request(c,mid,inner):
    if mid!=0x172 or not c.active:return None
    e=c.active[0].entry_skills
    if e is None:return None
    owned=_live(e,e.state,e.scope,e.clock())
    if owned is None:return None
    if int.from_bytes(inner[16:24],'big')!=e.actor:return []
    from skill_protocol import decode_cast_request
    from skill_support import build_cast_failure
    request=decode_cast_request(inner);root=request['spell_id'];flow=request['request_flow']
    from native_career_mechanic_dispatch import Builder,module
    if root not in module(e.profile['id']).ROOTS or root not in e.profile['skills']:
        return [build_cast_failure(root,flow)]
    try:
        from native_entry_world import snapshot
        from native_career_mechanic_facts import augment
        from native_career_cast_bridge import _resource_facts
        owner=owned[0].owner
        facts=snapshot(owner,dict(spell=root,flow=flow,target=0,observe_only=True))
        facts=augment(owner,e,facts,root=root,flow=flow,generation=e.generation+1,phase=root)
        facts=_resource_facts(e,e.fresh_state(facts['scope']),facts,root)
        builder=Builder(e.profile,e.fresh_state(facts['scope']),facts);builder.add('cast')
        for action in builder.finish().actions:
            if action.get('target','self')not in('self',e.actor):continue
            if action['kind']=='allow_controlled_cast'and _covers(action,owned[1]['control']):return None
            if action['kind']in('clear_control','cleanse_control_request','cleanse_self_control','cleanse')and _covers(action,owned[1]['control']):return None
    except ValueError as error:
        e.emit('player_control_cast_rejected',spell=root,flow=flow,reason=str(error))
    return [build_cast_failure(root,flow)]


def movement_request(c,mid,inner):
    if mid!=4 or not c.active:return None
    e=c.active[0].entry_skills
    if e is None:return None
    owned=_live(e,e.state,e.scope,e.clock())
    if owned is None:return None
    if int.from_bytes(inner[16:24],'big')!=e.actor:return []
    # 只读解析合法移动格式；不让受控请求改变真实 MovementState。
    clone=copy.copy(c.movement);clone.observe(mid,inner)
    from native_raid_actor_protocol import build_stop
    position=owned[0].wire_position
    return [build_stop(e.actor,tuple(round(v)for v in position[:3])+(position[3],),0.)]
