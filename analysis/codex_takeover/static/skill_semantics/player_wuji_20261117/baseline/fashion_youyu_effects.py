"""有鱼原QS的双方Buff草稿；各owner取快照/验证，尚不提交双方状态。

原Needs/PreCast/Logic与SkillOut沿Entry解释器，不重新编写条件表达式。
远端只消费已发布的副本；AddBuff使用该接收者已捕获serial，保留原source。
FollowLink明确输出为待提交关系，不能把behavior0的161当作已执行跟随。
"""
from dataclasses import dataclass,replace
from functools import lru_cache
import copy,hashlib,pickle,math
from native_entry_skills import EntrySkills
from native_career_speed_owner import _hash
from fashion_youyu_peers import Buff,JOIN,FRESH_SECONDS,sources
from native_follow_mode_fact import selection as follow_selection

SOLO=20201198
LEAVE=20201200
BUFFS=(401273,401274,401276,401277,401279,401280)
_SEAL=object()
PERMISSION_SOURCE_SHA='5ce166300fd34f5f132061fec929a46bdb3e323b802d11f119244fbc83b25be7'


def _profile_hash(profile):
    # 原成长profile的_rating_basis含Decimal；保留其精度，不转换为float。
    return hashlib.sha256(pickle.dumps(profile,protocol=5)).hexdigest()


@lru_cache(maxsize=1)
def material():
    from pathlib import Path
    import json
    from literal_skill_books import material as books,buff_material
    sources();folder=Path(__file__).resolve().parent/'static/mall/fashion_resources'
    if hashlib.sha256((folder/'youyu_solo_dynamic_permission_facts_20261112.json').read_bytes()).hexdigest()!=PERMISSION_SOURCE_SHA:
        raise ValueError('Original Youyu effective permission source changed')
    data=json.loads((folder/'youyu_duet_follow_native_facts_20261112.json').read_bytes())
    actual=books()
    if actual['books'][2020049]!=data['raw_book']:raise ValueError('Original Youyu book changed')
    for sid in(SOLO,JOIN,LEAVE):
        if actual['rows'][sid]!=data['raw_skills'][str(sid)]:raise ValueError('Original Youyu skill changed')
    for bid in BUFFS:
        if buff_material()[bid]!=data['raw_buffs'][str(bid)]:raise ValueError('Original Youyu Buff changed')
    return data


@dataclass(frozen=True)
class Snapshot:
    seal:object
    service:object
    lease:object
    entry_id:int
    generation:int
    cancellation:int
    serial:int
    profile:dict
    profile_sha:str
    effective:tuple
    entry_scope:tuple|None
    before:dict|None
    state:dict
    context:dict
    view_key:tuple
    observed_at:float
    signature:str


def _snapshot_hash(s):
    return _hash((id(s.service),s.lease.actor,s.lease.token,s.lease.owner_thread,s.entry_id,s.generation,
                  s.cancellation,s.serial,_profile_hash(s.profile),s.profile_sha,s.effective,s.entry_scope,
                  s.before,s.state,s.context,repr(s.view_key),s.observed_at))


def _rows(state,actor):return state.get('buffs',{}).get(str(actor),{})


def _view_buffs(state,actor):
    from native_buff_protocol import build_buff_add
    buffs=[]
    for row in _rows(state,actor).values():
        packet=None;anchor=row.get('literal_book_anchor',0)
        if row['id']in BUFFS and row.get('native')and anchor in(SOLO,JOIN):
            packet=bytes.fromhex(row['literal_native_add'])
            if packet!=build_buff_add(actor,row['id'],row['source'],row['serial'],0,run_forever=True):
                raise ValueError('Actual Youyu native Buff wire differs from original zero lifetime pose')
        buffs.append(Buff(row['id'],row['source'],row['serial'],anchor,row['until'],packet))
    return tuple(sorted(buffs,key=lambda row:row.id))


def permissions(entry,state):
    """原有效group map的本地权威：实际187投影及已有源绑定临时学习。

    DynamicSkill只添加UI，不在这里授予新技能；原199/200 NeedNotLearn=0。
    """
    from fashion_temporary_skills import grants
    return frozenset(row['skill_id']for row in entry.profile['skill_entries'])|frozenset(grants(entry,state))


def capture(service,lease,entry,context):
    """必须在实际socket owner执行；不读其他Entry或其他角色的TerrainBridge。"""
    material()
    with service.registry.lock:
        view=service._view(lease,owner=True)
        if(type(entry)is not EntrySkills or entry.actor!=lease.actor or id(entry)!=view.generation
           or tuple(context['scope'])!=view.scope or entry.scope not in(None,view.scope)):
            raise ValueError('Actual Youyu owner Entry/view/context required')
        state=entry.fresh_state(view.scope)
        if(permissions(entry,state)!=view.learned
           or tuple(context['position'])!=view.physical or tuple(context['wire_position'])!=view.position
           or tuple(context['powers'][0])!=dict(view.powers)[0]):
            raise ValueError('Actual Youyu owner Entry/view/context required')
        if _view_buffs(state,entry.actor)!=tuple(sorted(view.buffs,key=lambda row:row.id)):
            raise ValueError('Youyu published Buffs changed before owner capture')
        profile=pickle.dumps(entry.profile,protocol=5)
        snapshot=Snapshot(_SEAL,service,lease,id(entry),entry.generation,entry.cancellation_serial,entry.serial,
            pickle.loads(profile),hashlib.sha256(profile).hexdigest(),tuple(sorted(view.learned)),entry.scope,copy.deepcopy(entry.state),state,
            {key:copy.deepcopy(context[key])for key in('scope','position','wire_position','powers','battle',
                'native_status','native_grounded','native_height','original_native_is_air','equipment',
                'original_native_facing_radians','native_position_sequence','original_native_follow_mode')if key in context},
            view.key(lease),service.registry.clock(),'')
        return replace(snapshot,signature=_snapshot_hash(snapshot))


def _check(snapshot):
    if(type(snapshot)is not Snapshot or snapshot.seal is not _SEAL or snapshot.signature!=_snapshot_hash(snapshot)):
        raise ValueError('Sealed Youyu owner snapshot required')
    view=snapshot.service._view(snapshot.lease)
    if(view.key(snapshot.lease)!=snapshot.view_key or view.physical!=tuple(snapshot.context['position'])
       or view.position!=tuple(snapshot.context['wire_position'])
       or _view_buffs(snapshot.state,snapshot.lease.actor)!=tuple(sorted(view.buffs,key=lambda row:row.id))
       or not 0<=snapshot.service.registry.clock()-snapshot.observed_at<=FRESH_SECONDS):
        raise ValueError('Youyu owner snapshot retired')


def validate_owner(snapshot,entry,context,*,allow_motion=False):
    with snapshot.service.registry.lock:
        snapshot.service.registry._peer(snapshot.lease,owner=True);_check(snapshot)
        if(id(entry)!=snapshot.entry_id or entry.actor!=snapshot.lease.actor
           or entry.scope!=snapshot.entry_scope
           or entry.generation!=snapshot.generation or entry.cancellation_serial!=snapshot.cancellation
           or entry.serial!=snapshot.serial or entry.state!=snapshot.before
           or _profile_hash(entry.profile)!=snapshot.profile_sha
           or tuple(context['scope'])!=tuple(snapshot.context['scope'])
           or(not allow_motion and(tuple(context['position'])!=tuple(snapshot.context['position'])
                                   or tuple(context['wire_position'])!=tuple(snapshot.context['wire_position'])))
           or follow_selection(context)!=follow_selection(snapshot.context)
           or context['powers']!=snapshot.context['powers']):
            raise ValueError('Youyu owner changed before effects commit')
        return True


@dataclass(frozen=True)
class Side:
    snapshot:Snapshot
    state:dict
    serial:int
    packets:tuple


@dataclass(frozen=True)
class Effects:
    seal:object
    skill:int
    source:Snapshot
    target:Snapshot|None
    approval:object
    sides:tuple
    shared_packets:tuple
    follow:tuple
    common:dict
    signature:str
    relation:tuple=()


def _effects_hash(value):
    return _hash((value.skill,value.source.signature,None if value.target is None else value.target.signature,
                  id(value.approval),[(s.snapshot.signature,s.state,s.serial,tuple(p.hex()for p in s.packets))for s in value.sides],
                  tuple(p.hex()for p in value.shared_packets),value.follow,
                  {k:v for k,v in value.common.items()if k!='packets'},
                  tuple(p.hex()for p in value.common['packets']),value.relation))


def _worker(snapshot,now):
    # 只持副本，没有远端controller/callback/Store/terrain/socket引用。
    worker=EntrySkills(snapshot.lease.actor,copy.deepcopy(snapshot.profile),clock=lambda:now)
    worker.serial=snapshot.serial
    return worker


def _cast_context(source,target,skill,context):
    current=dict(copy.deepcopy(context),literal_book_root=skill,
        target=target.lease.actor if target is not None else source.lease.actor,target_is_player=True)
    if target is not None:
        current['target_powers']=copy.deepcopy(target.context['powers'])
        current['distance']=math.dist(current['position'][:3],target.context['position'][:3])
    return current


def _common_quote(entry,row,state,prior,context,serial):
    worker=copy.copy(entry);worker.serial=serial;state=copy.deepcopy(state);packets=[]
    from native_common_skills import apply_skill_out
    apply_skill_out(worker,row,state,context,packets,prior_state=prior,recipient=entry)
    return state,worker.serial,tuple(packets)


def validate_source(value,entry,context):
    """本方原生事实若改变，重算纯common草稿，比较效果而非继承无关状态门禁。"""
    # 退组按已绑定的Buff实例清理；跟随中的坐标变化仍须通过原common重算。
    validate_owner(value.source,entry,context,allow_motion=value.skill==LEAVE)
    current=_cast_context(value.source,value.target,value.skill,context)
    row=dict(copy.deepcopy(material()['raw_skills'][str(value.skill)]),literal_book_source=True)
    reason=entry.range_reason(value.skill,row,current)
    if reason is not None:raise ValueError(reason)
    common=value.common
    after,serial,packets=_common_quote(entry,row,common['input'],common['prior'],current,common['serial_before'])
    if after!=common['state']or serial!=common['serial_after']or packets!=common['packets']:
        raise ValueError('Youyu original common SkillOut changed before commit')


def quote(source,target=None,*,skill=JOIN,entry):
    """脚本草稿，不付款、不消耗同意、不install；common中断/速度/172仍由完整事务负责。"""
    data=material();service=source.service
    with service.registry.lock:
        service.registry._peer(source.lease,owner=True);_check(source)
        if skill==JOIN:
            if target is None or target.service is not service or target.lease.actor==source.lease.actor:
                raise ValueError('Original Youyu join needs another actual owner')
            _check(target);approval=service.approval(source.lease,target.lease.actor)
            snapshots=(source,target)
        elif skill==LEAVE and target is None:
            approval=None;snapshots=(source,)
        else:raise ValueError('Exact original Youyu join/leave required')
        if skill not in source.effective:raise ValueError('Original Youyu skill not effectively learned')
        validate_owner(source,entry,source.context)
        now=service.registry.clock();workers={s.lease.actor:_worker(s,now)for s in snapshots}
        worker=workers[source.lease.actor];state=copy.deepcopy(source.state);packets=[]
        if target is not None:state['buffs'][str(target.lease.actor)]=copy.deepcopy(_rows(target.state,target.lease.actor))
        from native_basic_attacks import interrupt
        interrupt(state);prior=copy.deepcopy(state)
        context=_cast_context(source,target,skill,source.context)
        row=dict(copy.deepcopy(data['raw_skills'][str(skill)]),literal_book_source=True)
        reason=entry.range_reason(skill,row,context)
        if reason is not None:raise ValueError(reason)
        worker.check(row,state,context)
        # 原Entry先检查PreCast阻断；401513不能在四个AddBuff后才失败并泄漏。
        for frame in row['functions']['PreCastFunc']['frames']:
            if(worker.condition(frame['conditions'],state,context)
               and any(op['operation_name']=='BlockEvent'for op in frame['operations'])):
                raise ValueError('original_cosmetic_PreCastFunc_blocked')
        from literal_skill_books import before_cast,outgoing
        before_cast(worker,row,state,context)
        follow=[];created={}
        def add_buff(current,actor,buff,milliseconds,out,**arguments):
            recipient=workers[actor]
            EntrySkills.add_buff(recipient,current,actor,buff,milliseconds,out,**arguments)
            from fashion_speed_skills import YOUYU_BUFFS
            if buff in YOUYU_BUFFS:created[(actor,buff)]=current['buffs'][str(actor)][str(buff)]
            if buff==401279:
                actual=current['buffs'][str(actor)][str(buff)]
                follow.append((actual['source'],actor,actual['serial']))
        worker.add_buff=add_buff
        for callback in('PreCastFunc','LogicFunc'):
            casts,costs=worker.operations(row,callback,state,context,packets)
            if casts or costs:raise ValueError('Original Youyu Buff-only script changed')
        outgoing(worker,row,state,context,packets,prior)
        common_input=copy.deepcopy(state);serial_before=workers[source.lease.actor].serial
        state,serial_after,common_packets=_common_quote(entry,row,state,prior,context,serial_before)
        workers[source.lease.actor].serial=serial_after;packets.extend(common_packets)
        common=dict(input=common_input,prior=prior,serial_before=serial_before,
            state=copy.deepcopy(state),serial_after=serial_after,packets=common_packets)
        sides=[]
        for snapshot in snapshots:
            actor=snapshot.lease.actor;after=copy.deepcopy(state if snapshot is source else snapshot.state)
            if snapshot is source and target is not None:
                peer=str(target.lease.actor)
                if peer in snapshot.state['buffs']:after['buffs'][peer]=copy.deepcopy(snapshot.state['buffs'][peer])
                else:after['buffs'].pop(peer,None)
            after['buffs'][str(actor)]=copy.deepcopy(_rows(state,actor));after['version']=snapshot.state['version']+1
            from fashion_speed_skills import YOUYU_CAUSES
            causes={bid:cause for bid,cause in after['status'].get(YOUYU_CAUSES,{}).items()
                    if cause['buff']==_rows(after,actor).get(bid)}
            for (recipient,bid),buff in created.items():
                if recipient==actor and _rows(after,actor).get(str(bid))==buff:
                    causes[str(bid)]=dict(entry=snapshot.entry_id,scope=snapshot.context['scope'],
                        skill=skill,creator=source.lease.actor,creator_lease=source.lease.token,
                        source_snapshot=source.signature,buff=copy.deepcopy(buff))
            if causes:after['status'][YOUYU_CAUSES]=causes
            else:after['status'].pop(YOUYU_CAUSES,None)
            from fashion_temporary_skills import changes
            owned=tuple(p for p in packets if int.from_bytes(p[12:20],'big')==actor)
            owned+=tuple(changes(workers[actor],snapshot.state,after))
            sides.append(Side(snapshot,after,workers[actor].serial,owned))
        value=Effects(_SEAL,skill,source,target,approval,tuple(sides),tuple(packets),tuple(follow),common,'')
        return replace(value,signature=_effects_hash(value))


def validate_effects(value,lease):
    if(type(value)is not Effects or value.seal is not _SEAL or value.signature!=_effects_hash(value)):
        raise ValueError('Sealed original Youyu effects required')
    with value.source.service.registry.lock:
        snapshots=tuple(side.snapshot for side in value.sides)
        if(len({s.lease.token for s in snapshots})!=len(snapshots)
           or not snapshots or snapshots[0]is not value.source):raise ValueError('Youyu participant snapshots changed')
        if value.relation:
            if(value.skill!=LEAVE or value.target is not None or len(value.relation)!=5
               or value.relation[0]!='tail_leave' or len(snapshots)!=2
               or snapshots[1].lease.token!=value.relation[4]):
                raise ValueError('Youyu tail compensation participants changed')
        else:
            expected=(value.source,)if value.target is None else(value.source,value.target)
            if len(snapshots)!=len(expected)or any(a is not b for a,b in zip(snapshots,expected)):
                raise ValueError('Original Youyu participants changed')
        if not any(snapshot.lease is lease for snapshot in snapshots):raise ValueError('Youyu effects do not belong to this owner')
        value.source.service.registry._peer(lease,owner=True)
        for snapshot in snapshots:_check(snapshot)
        if value.target is not None:
            value.source.service.validate_approval(lease,value.approval)
    return True


def prepare_side(value,lease,entry,context):
    """各owner验证完整同意/草稿与自己的真实Entry，再取独立的本方草稿。"""
    with value.source.service.registry.lock:
        validate_effects(value,lease)
        side=next(side for side in value.sides if side.snapshot.lease is lease)
        if lease is value.source.lease:validate_source(value,entry,context)
        else:validate_owner(side.snapshot,entry,context,allow_motion=value.skill==LEAVE)
        # 每个客户端都要看见双方Buff；临时学习/遗忘只发给自己的角色。
        private=tuple(p for p in side.packets if int.from_bytes(p[4:8],'big')not in(0x161,0x162))
        return replace(side,state=copy.deepcopy(side.state),packets=value.shared_packets+private)
