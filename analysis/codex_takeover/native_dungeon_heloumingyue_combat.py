"""贺楼明月原Store事务；真实职业来源单独验证，机关不发行战斗权限。"""
from dataclasses import dataclass,replace
import copy,hashlib,json,math,time

from native_dungeon_damage import damage_events
_SEAL=object()


def _hash(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def _state(m):return dict(token=m.token,serial=m.serial,state=copy.deepcopy(m.state),ground=copy.deepcopy(m.ground))


@dataclass(frozen=True)
class Transition:
    seal:object
    mechanic:object
    store_before:object
    scope:tuple
    before:dict
    targets:tuple
    payload:dict
    proofs:tuple
    sha256:str
    def __deepcopy__(self,memo):return self


class Combat:
    def __init__(self,m,draft):
        self.m=m;self.store_before=m.r.store.state;self.scope=m.bound_scope;self.before=_state(m)
        actor=m.boss['actor'];self.actors=(actor,);self.targets=((actor,m.boss,tuple(m.boss['hp']),tuple(m.boss['dingli'])),)
        self.state=copy.deepcopy(m.state);self.gate_state=copy.deepcopy(m.state)
        self.hp={str(actor):list(draft.travel['instance']['hp'][str(actor)])};self.dp={str(actor):list(m.boss['dingli'])}
        self.created={};self.retired=set();self.healed=set();self.impacts=[];self.controls=[];self.anchors={}
        self.pool_changed=False;self.new_ground=None;self.position=None;self.deadline=None;self.proofs=[]
        self.incoming_hit=None;self.execution=None;self.execution_used=False;self.sealed=False

    def __deepcopy__(self,memo):
        result=copy.copy(self)
        for key in('before','state','gate_state','hp','dp','created','retired','healed','impacts','controls','anchors','new_ground','execution'):
            setattr(result,key,copy.deepcopy(getattr(self,key),memo))
        result.proofs=list(self.proofs)
        return result

    def fingerprint(self):
        return _hash(dict(scope=self.scope,before=self.before,state=self.state,gate_state=self.gate_state,hp=self.hp,dp=self.dp,
            impacts=self.impacts,controls=self.controls,anchors=self.anchors,ground=self.new_ground,position=self.position,
            deadline=self.deadline,proofs=[(kind,facts)for kind,proof,facts in self.proofs],
            incoming=self.incoming_hit.receipt if self.incoming_hit else None,execution=self.execution,execution_used=self.execution_used))

    def validate_base(self):
        m=self.m
        if self.sealed or m.r.store.state is not self.store_before or _state(m)!=self.before or m.r.document_mechanics is not m or m.scope()!=self.scope or m.r.boss is not m.boss:
            raise ValueError('贺楼攻击暂存已换代或被封存')

    def staged_hp(self,actor):return tuple(self.hp[str(actor)])
    def staged_dingli(self,actor):return tuple(self.dp[str(actor)])
    def project(self,npc):return self.m.project(npc,combat=self)

    def _deadline(self):
        value=self.m.check_deadline(self.before['state'],incoming=self.incoming_hit is not None)
        if value is not None:self.deadline=value if self.deadline is None else min(self.deadline,value)

    def authorize_incoming(self,hit):
        self.validate_base()
        from native_dungeon_heloumingyue import HeloumingyueHit
        if type(hit)is not HeloumingyueHit or hit.controller is not self.m:raise ValueError('贺楼反击缺少当前真实来袭')
        hit.validate();self.incoming_hit=hit;self.position=tuple(hit.position);self._deadline()

    def record_guard(self,draft,proof):
        self.validate_base();self._deadline()
        from native_dungeon_heloumingyue_source import validate_guard
        facts=validate_guard(proof,self.m,draft);job=self.state['job']
        if job is None or facts['attack_id']!=job['id']or self.m.r.clock()>=job['due']:raise ValueError('贺楼付费防御没有当前未到时来袭')
        if self.state['guard']and self.state['guard']['receipt']==facts['receipt']:return False
        self.state['guard']=dict(facts,started=None);self.anchors['guard.started']=0
        self.proofs.append(('guard',proof,copy.deepcopy(facts)));self.controls.append('guard');self.position=self.m.position()
        return True

    def authorize_execute(self,proof,draft):
        self.validate_base();self._deadline()
        from native_dungeon_heloumingyue_source import validate_execute
        facts=validate_execute(proof,self.m,draft)
        if(self.state['mode']!='execute'or facts['root']!=16107001 or facts['target']!=self.m.boss['actor']
            or facts['profile']!=self.state['execute_profile']):raise ValueError('贺楼风雷执行凭据不属于当前窗口')
        self.execution=copy.deepcopy(facts);self.proofs.append(('execute',proof,copy.deepcopy(facts)))
        return True

    def execution_plan(self,plan):
        self.validate_base();self._deadline()
        if self.execution is None or self.execution_used:return plan
        if(plan['target']!=self.m.boss['actor']or plan['skill_id']!=self.execution['skill']or plan['damage']<=0
            or plan.get('derived_event')or plan.get('hp_only')or plan.get('periodic')):return plan
        result=copy.deepcopy(plan);hp=result['expected_hp'];result.update(new_hp=(0,hp[1]),damage=hp[0],killed=True,
            heloumingyue_execution=self.execution['receipt'])
        last=next(hit for hit in reversed(result['hits'])if hit['damage']>0)
        last['direct_damage']=last['damage']
        last['damage']+=plan['new_hp'][0];last['incoming_damage']+=plan['new_hp'][0]
        remaining=hp[0]
        for hit in result['hits']:
            remaining-=hit['damage'];hit['new_hp']=remaining
        result['incoming_damage']=sum(hit['incoming_damage']for hit in result['hits'])
        result['feedback']['event37']=damage_events(result['target'],result['hits'])
        result['feedback']['power_sync']['powers'][0]=result['new_hp'];result['feedback']['unit_dead_actor']=result['target']
        self.execution_used=True
        return result

    def _phase(self):
        state=self.state;hp=self.hp[str(self.m.boss['actor'])];phase=state['phase'];next_phase=None
        if phase==1 and hp[0]==math.ceil(hp[1]*.89):next_phase=2
        elif phase==2 and hp[0]==math.ceil(hp[1]*.59)and state['p2_zangjian']and state['p2_circles']==4:next_phase=3
        elif phase==3 and state['mode']=='weak'and hp[0]==math.ceil(hp[1]*.19):next_phase=4
        if next_phase is None:return
        state.update(phase=next_phase,job=None,guard=None,f_attempt=None,weak_until=None,execute_until=None)
        self.dp[str(self.m.boss['actor'])]=[self.m.spec['max_dp']]*2;self.anchors['next_at']=0
        if next_phase==2:state['mode']='mechanics'
        elif next_phase==3:state.update(mode='counter',counters=[])
        else:
            profile=self.m.r.c.profile;roots=self.m.proposal['duel']['accepted_guard_roots']
            taibai=profile['id']==1 and 16107001 in profile['skills']and any(root in profile['skills']for root in roots)
            state.update(mode='duel-ground'if taibai else'finish',duel_done=not taibai,multiplier=1. if taibai else 1.5)

    def advance(self,draft,receipt,plans,rng):
        self.validate_base();self._deadline()
        if not self.state['ready']:raise ValueError('贺楼本图地面尚未提交')
        if type(receipt)is not str or not receipt or any(row['receipt']==receipt for row in self.impacts):raise ValueError('贺楼要求不重复的原攻击批次')
        if len({p['target']for p in plans})!=len(plans):raise ValueError('贺楼同批需合并目标终值')
        from native_dungeon_damage import npc_from_content
        for plan in plans:
            actor=plan['target'];key=str(actor)
            if actor!=self.m.boss['actor']:raise ValueError('贺楼报价不是原本体')
            if tuple(plan['expected_hp'])!=tuple(self.hp[key])or tuple(plan['expected_dingli'])!=tuple(self.dp[key]):raise ValueError('贺楼HP/DP报价不连续')
            if list(plan['new_hp'])!=draft.travel['instance']['hp'][key]:raise ValueError('贺楼报价和Store不一致')
            npc=self.project(npc_from_content(self.m.boss['row'],actor,hp=self.hp[key],dingli=self.dp[key],
                position=self.m.boss['physical'],cannot_block_until=self.m.boss.get('cannot_block_until',0.)))
            executed=self.execution_used and plan.get('heloumingyue_execution')==self.execution['receipt']
            if plan['new_hp'][0]<npc.hp_floor and not executed:raise ValueError('贺楼报价穿过本批血量门槛')
            if npc.dingli_locked and not executed and tuple(plan['new_dingli'])!=tuple(plan['expected_dingli']):raise ValueError('贺楼锁血期间报价不能改定力')
            if plan.get('hp_only')and tuple(plan['expected_dingli'])!=tuple(plan['new_dingli']):raise ValueError('贺楼HP镜像不能改定力')
            if self.gate_state['mode']=='weak'and plan['new_dingli'][0]!=0:raise ValueError('贺楼机制虚弱期间必须保持零定力')
        for plan in plans:
            key=str(plan['target']);self.pool_changed=self.pool_changed or self.hp[key]!=list(plan['new_hp'])or self.dp[key]!=list(plan['new_dingli'])
            self.hp[key]=list(plan['new_hp']);self.dp[key]=list(plan['new_dingli'])
        self.impacts.append(dict(receipt=receipt,plans=copy.deepcopy(plans)))
        if self.incoming_hit is None:
            self._phase()
            if self.hp[str(self.m.boss['actor'])][0]==0:self._close('success')

    def _close(self,reason):
        self.state.update(closed=True,mode='closed',reason=reason,job=None,guard=None,f_attempt=None,weak_until=None,execute_until=None)
        self.anchors={}

    def control(self,draft,kind,rng,*,ground=None,command=None):
        self.validate_base();state=self.state;now=self.m.r.clock();job=state['job'];actor=str(self.m.boss['actor'])
        if self.impacts or self.controls:raise ValueError('贺楼控制不能混入独立攻击批次')
        if kind=='layout':
            if state['ready']or ground is None:raise ValueError('贺楼地面布局状态不符')
            state['ready']=True;self.new_ground=copy.deepcopy(ground)
        elif kind=='start':
            self._deadline()
            if job or now<state['next_at']or state['mode']=='execute':raise ValueError('贺楼当前不能发布新来袭')
            self.position=tuple(command['position'])if command['kind']in('zangjian','huifeng')else None
            state['attack_seq']+=1
            state['job']=dict(command,id=f'{self.m.token}:{state["epoch"]}:{state["attack_seq"]}',epoch=state['epoch'],
                source=self.m.boss['actor'],started=None,due=None)
            if command['kind']=='duel':state['mode']='duel-charge'
            state.update(guard=None,f_attempt=None);self.anchors.update({'job.started':0,'job.due':command['seconds']})
            if command['kind']=='huifeng'and command['number']==1:self.anchors['p2_cycle_until']=16
        elif kind=='f':
            self._deadline()
            if job is None or job['kind']not in('zangjian','circle')or command['attack_id']!=job['id']:raise ValueError('F仅用于当前葬剑或圆月')
            if state['f_attempt']is not None:return False
            state['f_attempt']=dict(receipt=command['receipt'],at=None);self.anchors['f_attempt.at']=0;self.position=self.m.position()
        elif kind=='interrupt-basic':
            from native_zhenwu_visual_resources import npc_shangshan_cast_until
            if job is None or job['kind']!='basic' or now>=npc_shangshan_cast_until(self.m.boss):
                raise ValueError('贺楼普攻打断缺少原受控来源')
            self._incoming(draft,job,False,False,None)
        elif kind=='miss':
            if job is None or now<job['due']or self.m.contacts(job['id'],command['position']):raise ValueError('贺楼来袭尚未真实脱离')
            self.position=tuple(command['position']);self._incoming(draft,job,False,False,None)
        elif kind=='due':
            if state['weak_until']is not None and now>=state['weak_until']:
                state.update(mode='counter',counters=[],weak_until=None);self.dp[actor]=[self.m.spec['max_dp']]*2;self.anchors['next_at']=0
            elif state['execute_until']is not None and now>=state['execute_until']:state.update(mode='finish',execute_until=None,multiplier=1.5)
            else:return False
        elif kind=='reset':
            if self.m.boss['actor']in draft.travel['instance']['dead']:raise ValueError('已结算贺楼不能在原实例重开')
            self.state=self.m.initial(state['epoch']+1);self.new_ground={};self.hp[actor]=[self.hp[actor][1]]*2
            self.dp[actor]=[self.m.spec['max_dp']]*2;draft.travel['instance']['hp'][actor]=list(self.hp[actor])
        elif kind in('player-death','exit','revive','restart'):
            state['epoch']+=1;self._close(kind)
        else:raise ValueError('未知贺楼控制事务')
        self.controls.append(kind);return True

    def _incoming(self,draft,job,contact,paid_success,profile):
        state=self.state;defended=contact and(self.m.f_success(job,state=self.before['state'])or paid_success)
        if job['id']in state['resolved']:raise ValueError('贺楼来袭已结算')
        if job['kind']=='zangjian':
            state.update(p2_zangjian=True,p2_next='huifeng',p2_circles=0)
            if contact and not defended:state['injuries']+=1
        elif job['kind']=='huifeng':
            state['p2_circles']=job['number']
            if job['number']==4:state['p2_next']='zangjian'
        elif job['kind']=='circle'and defended:
            state['counters'].append(job['id'])
            if len(state['counters'])==15:
                state.update(mode='weak',weak_until=None);self.dp[str(self.m.boss['actor'])]=[0,self.m.spec['max_dp']];self.anchors['weak_until']=15
        elif job['kind']=='duel':
            state['duel_done']=True
            if contact and paid_success:state.update(mode='execute',execute_profile=profile);self.anchors['execute_until']=10
            else:state.update(mode='finish',multiplier=1.5)
        state['resolved'].append(job['id']);state.update(job=None,guard=None,f_attempt=None)
        if job['kind']=='basic':state['next_at']=job['started']+2.5
        elif job['kind']=='circle':state['next_at']=job['started']+3
        elif job['kind']=='huifeng'and job['number']==4:state['next_at']=max(job['started'],state['p2_cycle_until'])
        else:self.anchors['next_at']=0
        if state['injuries']>=3:draft.powers[0]=(0,draft.powers[0][1])
        if draft.powers[0][0]<=0:
            actor,node,hp,dp=self.targets[0];self.hp[str(actor)]=list(hp);self.dp[str(actor)]=list(dp)
            draft.travel['instance']['hp'][str(actor)]=list(hp);self.pool_changed=False
            self._close('three-injuries'if state['injuries']>=3 else'player-death')
        else:
            self._phase()
            if self.hp[str(self.m.boss['actor'])][0]==0:self._close('success')

    def incoming(self,draft,hit,proof):
        self.validate_base();hit.validate();job=self.before['state']['job']
        contact=bool(self.m.contacts(hit.job_id,hit.position));paid=False;profile=None
        if proof is not None:
            from native_dungeon_heloumingyue_source import validate_incoming
            facts=validate_incoming(proof,self.m,hit);guard=self.before['state']['guard']
            if facts['attack_id']!=job['id']or facts['contact']!=contact:raise ValueError('贺楼防御结果与实际来袭不符')
            paid=facts['paid_success']is True
            if paid:
                if(guard is None or facts['guard_receipt']!=guard['receipt']or facts['guard_root']!=guard['root']
                    or facts['guard_flow']!=guard['flow']or facts['guard_generation']!=guard['generation']
                    or facts['profile']!=guard['profile']):raise ValueError('贺楼成功防御缺少同次已提交付费记录')
                paid=job['due']-.3<=guard['started']<job['due'];profile=facts['profile']
                if job['kind']=='duel':paid=paid and self.m.r.c.profile['id']==1 and facts['guard_root']in(16102001,16130002)
            self.proofs.append(('incoming',proof,copy.deepcopy(facts)))
        self.incoming_hit=hit;self.position=tuple(hit.position);self._deadline()
        self._incoming(draft,job,contact,paid,profile);self.controls.append('incoming')

    def seal(self,draft):
        self.validate_base()
        if not self.impacts and not self.controls and draft.powers[0][0]>0:return None
        if draft.powers[0][0]<=0 and not self.state['closed']:self._close('player-death')
        actor=str(self.m.boss['actor'])
        if draft.travel['instance']['hp'][actor]!=self.hp[actor]:raise ValueError('贺楼最终HP包含未结算修改')
        marker=f'heloumingyue:{self.m.token}:{self.before["state"]["epoch"]}:store:{self.m.serial}'
        mode=self.controls[0]if self.controls else'attack'if self.pool_changed else'attack-noop'
        context=draft.travel['instance'];context['casts']=(context['casts']+[marker,marker+':'+mode])[-256:]
        payload=dict(marker=marker,mode_marker=marker+':'+mode,state=copy.deepcopy(self.state),gate_state=copy.deepcopy(self.gate_state),
            hp=copy.deepcopy(self.hp),dp=copy.deepcopy(self.dp),impacts=copy.deepcopy(self.impacts),controls=list(self.controls),
            anchors=copy.deepcopy(self.anchors),ground=copy.deepcopy(self.new_ground),position=self.position,deadline=self.deadline,
            pool_changed=self.pool_changed,player_dead=draft.powers[0][0]<=0,created={},retired=[],healed=[],
            incoming_receipt=self.incoming_hit.receipt if self.incoming_hit else None,
            execution=copy.deepcopy(self.execution),execution_used=self.execution_used,
            source_facts=[(kind,copy.deepcopy(facts))for kind,proof,facts in self.proofs])
        self.sealed=True
        return Transition(_SEAL,self.m,self.store_before,self.scope,copy.deepcopy(self.before),self.targets,payload,tuple(self.proofs),
            _hash(dict(scope=self.scope,before=self.before,payload=payload)))


def begin(owner,draft):
    from native_dungeon_heloumingyue import Heloumingyue
    m=getattr(owner,'document_mechanics',None)
    return Combat(m,draft)if type(m)is Heloumingyue and m.active()and draft.powers[0][0]>0 else None


def validate(t,draft,*,after_store=False):
    if t is None:return
    if type(t)is not Transition or t.seal is not _SEAL or _hash(dict(scope=t.scope,before=t.before,payload=t.payload))!=t.sha256:raise ValueError('贺楼封存事务变化')
    m=t.mechanic
    if m.r.document_mechanics is not m or m.scope()!=t.scope or m.r.boss is not m.boss or _state(m)!=t.before:raise ValueError('贺楼事务已经换代或安装')
    if not after_store:
        if m.r.store.state is not t.store_before:raise ValueError('贺楼原Store已变化')
        for actor,node,hp,dp in t.targets:
            if node is not m.boss or tuple(node['hp'])!=hp or tuple(node['dingli'])!=dp:raise ValueError('贺楼原HP/DP在提交前变化')
        if t.payload['deadline']is not None and m.r.clock()>=t.payload['deadline']:raise ValueError('贺楼事务已跨截止')
        if t.payload['position']is not None and m.position()!=tuple(t.payload['position']):raise ValueError('贺楼实际角色位置变化')
        for kind,proof,facts in t.proofs:
            import native_dungeon_heloumingyue_source as source
            actual=source.validate_incoming(proof,m,proof.hit)if kind=='incoming'else getattr(source,'validate_'+kind)(proof,m,draft)
            if actual!=facts:raise ValueError('贺楼真实职业来源事实变化')
    context=draft.travel['instance'];payload=t.payload
    if any(context['hp'].get(k)!=v for k,v in payload['hp'].items()):raise ValueError('贺楼最终HP与Store不符')
    if payload['marker']not in context['casts']or payload['mode_marker']not in context['casts']:raise ValueError('贺楼缺少同Store封存凭据')
    if payload['player_dead']and draft.powers[0][0]>0:raise ValueError('贺楼硬死与实际HP不符')


def compose_incoming(owner,t,draft,hit,proof):
    m=hit.controller
    if owner is not m.r:raise ValueError('贺楼来袭运行时不符')
    combat=Combat(m,owner.store.state)
    if t is not None:
        validate(t,draft);p=t.payload
        for name in('state','gate_state','hp','dp','impacts','controls','anchors'):
            setattr(combat,name,copy.deepcopy(p[name]))
        combat.pool_changed=p['pool_changed'];combat.deadline=p['deadline'];combat.proofs=list(t.proofs)
        combat.execution=copy.deepcopy(p['execution']);combat.execution_used=p['execution_used']
        draft.travel['instance']['casts']=[v for v in draft.travel['instance']['casts']if v not in(p['marker'],p['mode_marker'])]
    combat.incoming(draft,hit,proof)
    return combat.seal(draft),draft


def finish_incoming(owner,t,draft):
    from native_dungeon_heloumingyue import Heloumingyue
    m=getattr(owner,'document_mechanics',None)
    if type(m)is not Heloumingyue or draft.powers[0][0]>0:return t
    if t is None:return Combat(m,owner.store.state).seal(draft)
    validate(t,draft)
    if t.payload['player_dead']:return t
    payload=copy.deepcopy(t.payload);payload['player_dead']=True
    payload['state'].update(closed=True,mode='closed',reason='player-death',job=None,guard=None,f_attempt=None,weak_until=None,execute_until=None)
    payload['anchors']={}
    return replace(t,payload=payload,sha256=_hash(dict(scope=t.scope,before=t.before,payload=payload)))


def installed(t):
    if t is None:return []
    m=t.mechanic;r=m.r;validate(t,r.store.state,after_store=True);stored,now=r._heloumingyue_committed_store
    if stored is not r.store.state:raise ValueError('贺楼缺少本次成功Store时间')
    m.target_transition=t;m.state=copy.deepcopy(t.payload['state']);m.serial+=1
    if t.payload['ground']is not None:m.ground=copy.deepcopy(t.payload['ground'])
    for path,seconds in t.payload['anchors'].items():
        if '.'in path:key,field=path.split('.');m.state[key][field]=now+seconds
        else:m.state[path]=now+seconds
    return m.after_transition(t,now)


def finish_targets(t):
    if t is None:return []
    m=t.mechanic
    if m.finished_serial>=t.before['serial']:return []
    if m.target_transition is not t or m.serial!=t.before['serial']+1:raise ValueError('贺楼目标收尾事务不符')
    m.boss['hp']=tuple(m.r.context['hp'][str(m.boss['actor'])]);m.boss['dingli']=tuple(t.payload['dp'][str(m.boss['actor'])])
    m.boss['visible']=True;m.boss['enemy']=not m.closed
    m.finished_serial=t.before['serial'];m.target_transition=None
    from native_dungeon_packets import build_unit_powers,build_unit_dead
    packets=[build_unit_powers(m.boss['actor'],hp=m.boss['hp'],dingli=m.boss['dingli'])]
    if m.boss['hp'][0]<=0:m.r.next_stage=m.r.clock()+3;packets.append(build_unit_dead(m.boss['actor'],timestamp=int(time.time())))
    return packets


def final_quoted_hp(action,actor):
    t=action.jiuchi
    if type(t)is Transition:
        validate(t,action.after_store_state);return tuple(t.payload['hp'][str(actor)])
    return tuple(action.after_store_state.travel['instance']['hp'][str(actor)])


def dingli_effect(registry,context,root,target,current,amount):
    from native_dungeon_heloumingyue import Heloumingyue
    m=getattr(registry.owner,'document_mechanics',None)
    if type(m)is not Heloumingyue or target.node is not m.boss:return None
    staged=context.get('_jiuchi_combat');combat=staged if type(staged)is Combat and staged.m is m else None
    m.check_deadline(incoming=combat is not None and combat.incoming_hit is not None)
    npc=m.project(replace(registry.owner._npc(target.node),dingli=current[0],max_dingli=current[1]),combat=combat)
    loss=0 if npc.hp_floor==npc.hp or npc.dingli==0 else min(current[0],amount);after=(current[0]-loss,current[1])
    return dict(caster=registry.controller.actor,target=target.actor,skill_id=root,expected_hp=tuple(target.before['hp']),
        new_hp=tuple(target.before['hp']),expected_dingli=tuple(current),new_dingli=after,dingli_damage=loss,damage=0,killed=False,
        dingli_broken=current[0]>0 and after[0]==0,hits=[dict(hit=True,damage=0,dingli_damage=loss)],dingli_only_effect=True)
