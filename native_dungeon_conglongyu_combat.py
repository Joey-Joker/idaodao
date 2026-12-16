"""从龙宇逐次真实攻击事务：报价前门禁、同批破定、三梦转场及唯一奖励。

调用方先把同一实际攻击批次的HP写入draft，再传实际HP/DP计划及同一报价rng。
新旧实体的持久HP变动在seal内完成，installed只安装成功Store的封存结果。
"""
from dataclasses import dataclass, replace
import copy
import hashlib
import json
import time

from native_dungeon_units import prepare_death

_SEAL = object()


def _hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def _state(m):
    return dict(token=m.token,serial=m.serial,state=copy.deepcopy(m.state),ground=copy.deepcopy(m.ground))


def _pack(node):
    return {k:copy.deepcopy(node[k]) for k in ('actor','kind','stage','epoch','hp','dingli','physical','wire')}


@dataclass(frozen=True)
class Transition:
    seal: object
    mechanic: object
    store_before: object
    scope: tuple
    before: dict
    targets: tuple
    payload: dict
    sha256: str

    def __deepcopy__(self,memo):
        return self


class Combat:
    def __init__(self,m,draft):
        self.m=m
        self.store_before=m.r.store.state
        self.scope=m.bound_scope
        self.before=_state(m)
        self.state=copy.deepcopy(m.state)
        self.actors=tuple((m.boss['actor'],*m.nodes))
        self.hp={str(a):list(draft.travel['instance']['hp'][str(a)]) for a in self.actors}
        self.dp={str(a):list((m.boss if a==m.boss['actor'] else m.nodes[a])['dingli']) for a in self.actors}
        self.targets=tuple((a,m.boss if a==m.boss['actor'] else m.nodes[a],
                            tuple((m.boss if a==m.boss['actor'] else m.nodes[a])['hp']),tuple(self.dp[str(a)])) for a in self.actors)
        self.created={}
        self.retired=set()
        self.impacts=[]
        self.pool_changed=False
        self.healed=set()
        self.controls=[]
        self.enter_stage=False
        self.new_ground=None
        self.sealed=False

    def __deepcopy__(self,memo):
        result=copy.copy(self)
        for key in ('before','state','hp','dp','created','retired','impacts','healed','controls','new_ground'):
            setattr(result,key,copy.deepcopy(getattr(self,key),memo))
        return result

    def fingerprint(self):
        return _hash(dict(scope=self.scope,before=self.before,state=self.state,hp=self.hp,dp=self.dp,
                          created=self.created,retired=sorted(self.retired),impacts=self.impacts,
                          controls=self.controls,enter_stage=self.enter_stage,new_ground=self.new_ground,pool_changed=self.pool_changed))

    def validate_base(self):
        m=self.m
        if self.sealed or m.r.store.state is not self.store_before or _state(m)!=self.before or m.r.document_mechanics is not m or m.scope()!=self.scope or m.r.boss is not m.boss:
            raise ValueError('从龙宇攻击暂存已换代或被封存')

    def staged_hp(self,actor):
        return tuple(self.hp[str(actor)])

    def staged_dingli(self,actor):
        return tuple(self.dp[str(actor)])

    def project(self,npc):
        return self.m.project(npc,combat=self)

    def _enter(self,draft,stage):
        self.retired.update(self.m.nodes)
        self.state.update(stage=stage,epoch=self.before['state']['epoch']+1,started=None,deadline=None,
                          dialogue_until=None,blade_deadline=None,blade_status='pending')
        for kind in ('dream','blade'):
            node=self.m.make_node(kind,stage,self.state['epoch'])
            self.created[node['actor']]=_pack(node)
            self.hp[str(node['actor'])]=list(node['hp'])
            self.dp[str(node['actor'])]=list(node['dingli'])
            draft.travel['instance']['hp'][str(node['actor'])]=list(node['hp'])
        self.enter_stage=True

    def _deadline(self):
        state=self.before['state'];now=self.m.r.clock()
        if state['stage'] and now>=state['deadline']:
            raise ValueError('从龙宇梦境已截止，须先重置当前梦境')
        if state['blade_status']=='pending' and now>=state['blade_deadline']:
            raise ValueError('从龙宇巨刃已截止，须先结算当前巨刃')

    def advance(self,draft,receipt,plans,rng):
        self.validate_base()
        pool_changed=any(tuple(p['expected_hp'])!=tuple(p['new_hp']) or tuple(p['expected_dingli'])!=tuple(p['new_dingli']) for p in plans)
        if pool_changed:self._deadline()
        if type(receipt)is not str or not receipt or any(p['receipt']==receipt for p in self.impacts):
            raise ValueError('从龙宇要求不重复的真实攻击批次')
        if not self.state['ready']:
            raise ValueError('从龙宇七个落点地面尚未成功提交')
        if len({p['target'] for p in plans})!=len(plans):
            raise ValueError('从龙宇同批目标需合并为真实HP/DP终值')
        before_hp=copy.deepcopy(self.hp);before_dp=copy.deepcopy(self.dp)
        body=self.m.boss['actor'];phase=self.state['stage'];gate=self.state['blade_status']
        for plan in plans:
            actor=plan['target'];key=str(actor)
            if actor not in self.actors:
                raise ValueError('从龙宇攻击目标不属于当前已生成实体')
            if tuple(plan['expected_hp'])!=tuple(self.hp[key]) or tuple(plan['expected_dingli'])!=tuple(self.dp[key]):
                raise ValueError('从龙宇同批HP/DP报价不连续')
            if list(plan['new_hp'])!=draft.travel['instance']['hp'][key]:
                raise ValueError('从龙宇实际Store与报价HP不一致')
            node=self.m.boss if actor==body else self.m.nodes[actor]
            if actor in self.retired:
                floor=self.hp[key][0]
            elif actor==body:
                floor=self.hp[key][1]*90//100 if phase==0 else self.hp[key][0]
            elif node['kind']=='blade':
                floor=1
                if plan.get('hp_only',False) and tuple(plan['new_dingli'])!=tuple(self.dp[key]):
                    raise ValueError('从龙宇HP-only镜像不能降低巨刃DP')
            else:
                if self.state['dialogue_until'] is None or self.m.r.clock()<self.state['dialogue_until']:
                    floor=self.hp[key][0]
                else:
                    floor=1 if gate=='pending' else 0
            if plan['new_hp'][0]<floor:
                raise ValueError('从龙宇报价前未应用当前project血量下限')
            self.hp[key]=list(plan['new_hp']);self.dp[key]=list(plan['new_dingli'])
        # 同一实际批次的梦靶下限固定；此处DP0只能影响下一真实批次。
        for plan in plans if pool_changed else ():
            actor=plan['target']
            if actor!=body and actor not in self.retired and self.m.nodes[actor]['kind']=='blade' and plan['new_dingli'][0]==0:
                self.state['blade_status']='success';self.retired.add(actor)
        if pool_changed and phase==0 and self.hp[str(body)][0]*100<=self.hp[str(body)][1]*90:
            self._enter(draft,1)
        elif pool_changed and phase and any(p['target']!=body and p['target']not in self.retired and self.m.nodes[p['target']]['kind']=='dream' and p['new_hp'][0]<=0 for p in plans):
            self.state['completed'].append(phase)
            if phase<3:
                self._enter(draft,phase+1)
            else:
                self.retired.update(self.m.nodes)
                self.hp[str(body)][0]=0;draft.travel['instance']['hp'][str(body)][0]=0
                self.state.update(closed=True,cracks=[],deadline=None,blade_deadline=None)
                # 与本次实际职业伤害共享同一rng；调用者统一保存最终rng，不另立奖励流。
                prepare_death(self.m.r,draft,self.m.boss,rng)
        self.pool_changed=self.pool_changed or pool_changed
        self.impacts.append(dict(receipt=receipt,before_hp=before_hp,before_dp=before_dp,
            after_hp=copy.deepcopy(self.hp),after_dp=copy.deepcopy(self.dp),plans=copy.deepcopy(plans)))

    def control(self,draft,kind,*,ground=None):
        self.validate_base()
        if self.impacts or self.controls:
            raise ValueError('从龙宇控制事务不能混入独立攻击批次')
        now=self.m.r.clock()
        if kind=='layout':
            if self.state['ready'] or ground is None:raise ValueError('从龙宇地面布局状态不符')
            self.state['ready']=True;self.new_ground=copy.deepcopy(ground)
        elif kind=='dream-timeout':
            if not self.state['stage'] or now<self.state['deadline']:raise ValueError('从龙宇当前梦尚未截止')
            if self.state['blade_status']=='pending' and self.state['stage']not in self.state['cracks']:
                self.state['cracks'].append(self.state['stage'])
            self._enter(draft,self.state['stage'])
        elif kind=='blade-timeout':
            if self.state['blade_status']!='pending' or now<self.state['blade_deadline']:raise ValueError('从龙宇巨刃尚未截止')
            self.state['blade_status']='failed'
            if self.state['stage']not in self.state['cracks']:self.state['cracks'].append(self.state['stage'])
            self.retired.update(a for a,n in self.m.nodes.items() if n['kind']=='blade')
        elif kind=='reset':
            self.retired.update(self.m.nodes)
            body=str(self.m.boss['actor'])
            self.hp[body]=[self.hp[body][1],self.hp[body][1]]
            self.dp[body]=[self.dp[body][1],self.dp[body][1]]
            draft.travel['instance']['hp'][body]=list(self.hp[body])
            self.state.update(stage=0,epoch=self.state['epoch']+1,started=None,deadline=None,
                dialogue_until=None,blade_deadline=None,blade_status=None,completed=[],cracks=[],closed=False)
        elif kind in ('player-death','exit','revive','restart'):
            self.retired.update(self.m.nodes)
            self.state.update(closed=True,cracks=[],started=None,deadline=None,dialogue_until=None,
                              blade_deadline=None,blade_status=None,ready=False,epoch=self.state['epoch']+1)
        else:
            raise ValueError('未知从龙宇控制事务')
        self.controls.append(kind)

    def seal(self,draft):
        self.validate_base()
        if not self.impacts and not self.controls and draft.powers[0][0]>0:
            return None
        if draft.powers[0][0]<=0:
            self.retired.update(self.m.nodes)
            self.state.update(closed=True,cracks=[],deadline=None,blade_deadline=None,dialogue_until=None)
        values=draft.travel['instance']['hp']
        if any(values[k]!=v for k,v in self.hp.items()):
            raise ValueError('从龙宇最终HP包含未经advance结算的修改')
        marker=f'cly:{self.m.token}:{self.before["state"]["epoch"]}:store:{self.m.serial}'
        mode=('attack' if self.pool_changed else 'attack-noop') if self.impacts else (self.controls[0] if self.controls else 'player-death')
        mode_marker=f'{marker}:{mode}'
        context=draft.travel['instance']
        if marker in context['casts']:raise ValueError('从龙宇重复封存')
        context['casts']=(context['casts']+[marker,mode_marker])[-256:]
        for actor in self.retired:values.pop(str(actor))
        context['dead']=[actor for actor in context['dead'] if actor not in self.retired]
        payload=dict(marker=marker,mode_marker=mode_marker,actors=self.actors,hp=copy.deepcopy(self.hp),dp=copy.deepcopy(self.dp),
            state=copy.deepcopy(self.state),created=copy.deepcopy(self.created),retired=sorted(self.retired),
            impacts=copy.deepcopy(self.impacts),controls=list(self.controls),enter_stage=self.enter_stage,
            ground=copy.deepcopy(self.new_ground),player_dead=draft.powers[0][0]<=0,healed=[],pool_changed=self.pool_changed)
        self.sealed=True
        return Transition(_SEAL,self.m,self.store_before,self.scope,copy.deepcopy(self.before),self.targets,payload,
                          _hash(dict(scope=self.scope,before=self.before,payload=payload)))


def begin(owner,draft):
    from native_dungeon_conglongyu import Conglongyu
    m=getattr(owner,'document_mechanics',None)
    return Combat(m,draft) if type(m)is Conglongyu and m.active() and draft.powers[0][0]>0 else None


def validate(t,draft,*,after_store=False):
    if t is None:return
    if type(t)is not Transition or t.seal is not _SEAL or _hash(dict(scope=t.scope,before=t.before,payload=t.payload))!=t.sha256:
        raise ValueError('从龙宇攻击封存内容变化')
    m=t.mechanic
    if m.r.document_mechanics is not m or m.scope()!=t.scope or m.r.boss is not m.boss or _state(m)!=t.before:
        raise ValueError('从龙宇攻击已经换代或安装')
    if not after_store:
        if m.r.store.state is not t.store_before:raise ValueError('从龙宇攻击原Store变化')
        for actor,node,hp,dp in t.targets:
            live=m.boss if actor==m.boss['actor'] else m.nodes.get(actor)
            if live is not node or tuple(node['hp'])!=hp or tuple(node['dingli'])!=dp:
                raise ValueError('从龙宇原目标HP/DP在提交前改变')
        state=t.before['state'];now=m.r.clock()
        if t.payload['pool_changed'] and state['stage'] and now>=state['deadline']:
            raise ValueError('从龙宇梦境截止前报价已过期')
        if t.payload['pool_changed'] and state['blade_status']=='pending' and now>=state['blade_deadline']:
            raise ValueError('从龙宇巨刃截止前报价已过期')
    context=draft.travel['instance'];retired=t.payload['retired']
    if any(context['hp'].get(k)!=v for k,v in t.payload['hp'].items() if int(k)not in retired):
        raise ValueError('从龙宇最终HP与Store不符')
    if any(str(a)in context['hp'] for a in retired) or t.payload['marker']not in context['casts'] or t.payload['mode_marker']not in context['casts']:
        raise ValueError('从龙宇退休HP或提交凭据与Store不符')
    if t.payload['player_dead'] and draft.powers[0][0]>0:
        raise ValueError('从龙宇死亡清理与玩家HP不符')


def finish_incoming(owner,t,draft):
    from native_dungeon_conglongyu import Conglongyu
    m=getattr(owner,'document_mechanics',None)
    if type(m)is not Conglongyu or not m.active() or draft.powers[0][0]>0:return t
    if t is None:return Combat(m,owner.store.state).seal(draft)
    validate(t,draft)
    payload=copy.deepcopy(t.payload)
    payload['player_dead']=True
    payload['retired']=sorted(set(payload['retired'])|set(m.nodes)|set(map(int,payload['created'])))
    payload['created']={};payload['enter_stage']=False
    payload['state'].update(closed=True,cracks=[],deadline=None,blade_deadline=None,dialogue_until=None)
    for actor in payload['retired']:draft.travel['instance']['hp'].pop(str(actor),None)
    return replace(t,payload=payload,sha256=_hash(dict(scope=t.scope,before=t.before,payload=payload)))


def installed(t):
    if t is None:return []
    m=t.mechanic;r=m.r;validate(t,r.store.state,after_store=True)
    stored,now=r._conglongyu_committed_store
    if stored is not r.store.state:raise ValueError('从龙宇缺少当前成功Store时间')
    m.target_transition=t
    m.state=copy.deepcopy(t.payload['state']);m.serial+=1
    if t.payload['enter_stage']:
        m.state.update(started=now,deadline=now+m.rules['dream_durations'][m.state['stage']-1],
                       dialogue_until=now+m.rules['dialogue_seconds'],blade_deadline=now+m.rules['blade_window_seconds'])
    if t.payload['ground'] is not None:
        m.ground=copy.deepcopy(t.payload['ground']);m.pending=None
        m.boss['physical'],m.boss['wire']=m.ground['body']
        m.boss['spawn_physical'],m.boss['spawn_wire']=m.ground['body']
        m.next_basic=now+m.rules['basic_cadence_seconds']
    for actor in t.payload['retired']:
        node=m.nodes.pop(actor,None)
        if node is not None:m.terminal_retired[actor]=dict(node=node,hp=tuple(t.payload['hp'][str(actor)]),dp=tuple(t.payload['dp'][str(actor)]))
    packets=[]
    for actor,packed in t.payload['created'].items():
        actor=int(actor)
        node=m.make_node(packed['kind'],packed['stage'],packed['epoch'],ground=(tuple(packed['physical']),tuple(packed['wire'])))
        if node['actor']!=actor:raise ValueError('从龙宇封存实体ID变化')
        node['hp']=tuple(packed['hp']);node['dingli']=tuple(packed['dingli'])
        m.nodes[actor]=node;r.dungeon_units[actor]=node
        packets+=m.spawn_packets(node)
    if t.payload['enter_stage'] or m.state['closed'] or 'reset' in t.payload['controls']:
        packets.extend(m.cancel_attacks(r.context['casts']));m.pending=None;m.move_pending=None
    if 'reset' in t.payload['controls']:
        m.basic_count=0;m.hazard_serial+=1;m.hit_receipts.clear();m.last_player_point=None
        m.next_basic=now+m.rules['basic_cadence_seconds']
        m.boss.update(aggro=False,step=None,next_attack=m.next_basic,skill_index=0,skill_ready={})
        if m.state['ready']:
            m.boss['physical'],m.boss['wire']=m.ground['body']
    if m.state['closed']:
        m.ground={}
    m.history.append(dict(kind='combat-store',at=now,stage=m.state['stage'],epoch=m.state['epoch'],
        batches=[v['receipt']for v in t.payload['impacts']],controls=list(t.payload['controls'])))
    if t.payload['enter_stage']:
        if t.before['state']['stage']==0:
            from npc_protocol import build_npc_leave
            packets.append(build_npc_leave(m.boss['actor']))
        packets+=r._notice(f'第{m.state["stage"]}层噩梦：{m.rules["dream_durations"][m.state["stage"]-1]}秒；训话5秒计时，破定锁链巨刃。')
    return packets


def finish_targets(t):
    if t is None:return []
    from npc_protocol import build_npc_leave
    m=t.mechanic;packets=[]
    if m.finished_serial>=t.before['serial']:return []
    if m.target_transition is not t:raise ValueError('从龙宇收尾不是当前成功Store的Transition')
    if m.serial!=t.before['serial']+1:raise ValueError('从龙宇目标安装所属事务已变化')
    m.boss['hp']=tuple(m.r.context['hp'][str(m.boss['actor'])])
    m.boss['dingli']=tuple(t.payload['dp'][str(m.boss['actor'])])
    m.boss['visible']=m.boss['enemy']=m.phase==0 and not m.closed
    for actor,node in m.nodes.items():
        node['hp']=tuple(m.r.context['hp'][str(actor)])
        node['dingli']=tuple(t.payload['dp'][str(actor)])
    for actor in t.payload['retired']:
        terminal=m.terminal_retired.pop(actor,None)
        if terminal is not None:
            if m.r.dungeon_units.get(actor)is not terminal['node']:raise ValueError('从龙宇旧目标被提前删除')
            m.r.dungeon_units.pop(actor);packets.append(build_npc_leave(actor))
    if m.boss['hp'][0]<=0:
        from native_dungeon_packets import build_unit_powers,build_unit_dead
        m.r.next_stage=m.r.clock()+3
        packets.extend((build_unit_powers(m.boss['actor'],hp=m.boss['hp']),build_unit_dead(m.boss['actor'],timestamp=int(time.time()))))
    m.finished_serial=t.before['serial']
    m.target_transition=None
    return packets


def committed_hp(owner,node,plan):
    m=owner.document_mechanics
    terminal=m.terminal_retired.get(node['actor'])
    return terminal['hp'] if terminal is not None else tuple(owner.context['hp'][str(node['actor'])])


def final_quoted_hp(action,actor):
    t=action.jiuchi
    if t is not None and actor in t.payload['retired']:
        validate(t,action.after_store_state)
        return tuple(t.payload['hp'][str(actor)])
    return tuple(action.after_store_state.travel['instance']['hp'][str(actor)])


def action_group(action,index,controller,context):
    from native_dungeon_jiuchi_combat import action_group as authenticated_group
    return authenticated_group(action,index,controller,context)


def dingli_effect(registry,context,root,target,current,amount):
    from native_dungeon_conglongyu import Conglongyu
    m=getattr(registry.owner,'document_mechanics',None)
    if type(m)is not Conglongyu:return None
    if target.actor in m.terminal_retired:raise ValueError('从龙宇退休目标不能接受定力效果')
    if target.node is not m.boss and m.nodes.get(target.actor)is not target.node:return None
    staged=context.get('_jiuchi_combat')
    npc=replace(registry.owner._npc(target.node),dingli=current[0],max_dingli=current[1],position=target.physical)
    npc=m.project(npc,combat=staged if type(staged)is Combat and staged.m is m else None)
    if not m.active() or not npc.visible or not npc.enemy:
        raise ValueError('从龙宇隐藏、训话、截止或退休目标不能接受定力效果')
    loss=min(current[0],amount);after=(current[0]-loss,current[1])
    return dict(caster=registry.controller.actor,target=target.actor,skill_id=root,
        expected_hp=tuple(target.before['hp']),new_hp=tuple(target.before['hp']),
        expected_dingli=tuple(current),new_dingli=after,dingli_damage=loss,
        damage=0,killed=False,dingli_broken=current[0]>0 and after[0]==0,
        hits=[dict(hit=True,damage=0,dingli_damage=loss)],dingli_only_effect=True)
