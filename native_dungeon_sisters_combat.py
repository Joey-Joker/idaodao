"""双姝同场攻击与机关事务：同批锁血、失败回血、配对进度共用原Store。"""
from dataclasses import dataclass,replace
from types import SimpleNamespace
import copy
import hashlib
import json
import math
import time

import dungeon_journal

_SEAL=object()


def _hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def _state(m):
    return dict(token=m.token,serial=m.serial,state=copy.deepcopy(m.state),ground=copy.deepcopy(m.ground))


@dataclass(frozen=True)
class Transition:
    seal:object
    mechanic:object
    store_before:object
    scope:tuple
    before:dict
    targets:tuple
    payload:dict
    sha256:str

    def __deepcopy__(self,memo):return self


class Combat:
    def __init__(self,m,draft):
        self.m=m;self.store_before=m.r.store.state;self.scope=m.bound_scope;self.before=_state(m)
        self.state=copy.deepcopy(m.state);self.actors=tuple((m.boss['actor'],*m.nodes))
        self.hp={str(a):list(draft.travel['instance']['hp'][str(a)])for a in self.actors}
        self.dp={str(a):list((m.boss if a==m.boss['actor']else m.nodes[a])['dingli'])for a in self.actors}
        self.targets=tuple((a,m.boss if a==m.boss['actor']else m.nodes[a],
            tuple((m.boss if a==m.boss['actor']else m.nodes[a])['hp']),tuple(self.dp[str(a)]))for a in self.actors)
        self.created={};self.retired=set();self.impacts=[];self.controls=[];self.healed=set()
        self.pool_changed=False;self.timers=None;self.new_ground=None;self.geometry_actor=None
        self.command_receipt=None;self.sealed=False

    def __deepcopy__(self,memo):
        result=copy.copy(self)
        for key in ('before','state','hp','dp','created','retired','impacts','controls','healed','new_ground'):
            setattr(result,key,copy.deepcopy(getattr(self,key),memo))
        return result

    def fingerprint(self):
        return _hash(dict(scope=self.scope,before=self.before,state=self.state,hp=self.hp,dp=self.dp,
            created=self.created,retired=sorted(self.retired),impacts=self.impacts,controls=self.controls,
            pool_changed=self.pool_changed,timers=self.timers,ground=self.new_ground,
            geometry_actor=self.geometry_actor,command_receipt=self.command_receipt))

    def validate_base(self):
        m=self.m
        if self.sealed or m.r.store.state is not self.store_before or _state(m)!=self.before or m.r.document_mechanics is not m or m.scope()!=self.scope or m.r.boss is not m.boss:
            raise ValueError('双姝攻击暂存已换代或被封存')

    def staged_hp(self,actor):return tuple(self.hp[str(actor)])
    def staged_dingli(self,actor):return tuple(self.dp[str(actor)])
    def project(self,npc):return self.m.project(npc,combat=self)

    def _bridge(self,draft,rng):
        nodes={a:copy.deepcopy(n)for a,n in self.m.nodes.items()if a not in self.retired}
        nodes.update(copy.deepcopy(self.created))
        for a,n in nodes.items():n.update(hp=tuple(self.hp[str(a)]),dingli=tuple(self.dp[str(a)]))
        return SimpleNamespace(state=copy.deepcopy(self.state),nodes=nodes,draft=draft,rng=rng,
            ground=copy.deepcopy(self.m.ground if self.new_ground is None else self.new_ground),timers=self.timers)

    def _absorb(self,tx):
        body=self.m.boss['actor'];present={body,*tx.nodes}
        self.retired.update(int(a)for a in self.hp if int(a)not in present)
        self.created={a:copy.deepcopy(n)for a,n in tx.nodes.items()if a not in self.actors}
        self.state=copy.deepcopy(tx.state);self.timers=tx.timers
        self.hp[str(body)]=list(tx.draft.travel['instance']['hp'][str(body)])
        for a,node in tx.nodes.items():
            self.hp[str(a)]=list(tx.draft.travel['instance']['hp'][str(a)])
            self.dp[str(a)]=list(node['dingli'])

    def _finish_pair(self,draft,rng):
        from native_dungeon_runtime import actor_id
        m=self.m;context=draft.travel['instance'];mid=int(m.mid)
        journal=dungeon_journal.journal(draft);run=journal['runs'].get(str(m.r.instance))
        if run is not None and 4 in run['dead']:
            raise ValueError('双姝配对完成已存在')
        loot=m.r.reward_provider(mid,4,rng)
        dungeon_journal.death(draft,m.r.instance,mid,4,loot,final=False)
        run=journal['runs'][str(m.r.instance)]
        if 3 not in run['dead']:
            run['dead'].append(3)
            record=journal['records'][str(mid)];record['kills']['3']=record['kills'].get('3',0)+1
        for bid in(3,4):
            actor=actor_id(m.r.instance,bid)
            if actor not in context['dead']:context['dead'].append(actor)
        self.state.update(mode='closed',closed=True,reason='success',deadline=None)
        dungeon_journal.validate(journal)

    def advance(self,draft,receipt,plans,rng):
        self.validate_base()
        if not self.state['ready']:raise ValueError('双姝本图机关地面尚未提交')
        if type(receipt)is not str or not receipt or any(v['receipt']==receipt for v in self.impacts):
            raise ValueError('双姝要求不重复的真实攻击批次')
        if len({p['target']for p in plans})!=len(plans):raise ValueError('双姝同批必须合并真实目标终值')
        before_hp=copy.deepcopy(self.hp);before_dp=copy.deepcopy(self.dp);mode=self.state['mode']
        changed=False;body=self.m.boss['actor']
        from native_dungeon_damage import npc_from_content
        # 本批所有报价先按批次开始状态校验，再推进机关，目标遍历顺序不解锁本批。
        for p in plans:
            a=p['target'];key=str(a)
            if a not in self.actors:raise ValueError('双姝攻击目标不是当前已生成实体')
            if tuple(p['expected_hp'])!=tuple(self.hp[key])or tuple(p['expected_dingli'])!=tuple(self.dp[key]):
                raise ValueError('双姝同批HP/DP报价不连续')
            if list(p['new_hp'])!=draft.travel['instance']['hp'][key]:raise ValueError('双姝实际Store与报价HP不一致')
            node=self.m.boss if a==body else self.m.nodes[a]
            npc=self.project(npc_from_content(node['row'],a,hp=self.hp[key],dingli=self.dp[key],
                position=node['physical'],cannot_block_until=node.get('cannot_block_until',0.)))
            hp_changed=tuple(p['expected_hp'])!=tuple(p['new_hp'])
            dp_changed=tuple(p['expected_dingli'])!=tuple(p['new_dingli'])
            if (hp_changed or dp_changed)and not npc.enemy:raise ValueError('双姝当前目标被机关门禁锁定')
            if p['new_hp'][0]<npc.hp_floor:raise ValueError('双姝报价未应用当前血量下限')
            if p.get('hp_only',False)and dp_changed:raise ValueError('双姝HP-only镜像不得修改定力')
            changed=changed or hp_changed or dp_changed
        for p in plans:self.hp[str(p['target'])]=list(p['new_hp']);self.dp[str(p['target'])]=list(p['new_dingli'])
        if changed:
            tx=self._bridge(draft,rng)
            if mode=='body':
                hp=self.hp[str(body)];threshold=self.m.proposal['phase_plan']['thresholds_percent'][self.state['step']]
                if hp[0]==math.ceil(hp[1]*threshold/100):
                    if self.state['step']==3:tx.state['mode']='finish'
                    else:tx.state['successes']=0;self.m._start_round(tx)
            elif mode=='companion':
                companion=next(n for n in tx.nodes.values()if n['kind']=='companion')
                if companion['hp'][0]==0:
                    self.m._clear_nodes(tx);tx.state['completed'].append(self.m._kind(tx.state))
                    tx.state.update(mode='body',step=tx.state['step']+1,successes=0)
            self._absorb(tx)
            if mode=='finish'and self.hp[str(body)][0]==0:self._finish_pair(draft,rng)
        self.pool_changed=self.pool_changed or changed
        self.impacts.append(dict(receipt=receipt,plans=copy.deepcopy(plans),before_hp=before_hp,before_dp=before_dp,
            after_hp=copy.deepcopy(self.hp),after_dp=copy.deepcopy(self.dp)))

    def control(self,draft,kind,rng,*,ground=None,command=None):
        self.validate_base()
        if self.impacts or self.controls:raise ValueError('双姝机关控制不能混入独立攻击批次')
        tx=self._bridge(draft,rng);state=tx.state;now=self.m.r.clock()
        if kind=='layout':
            if state['ready']or ground is None:raise ValueError('双姝地面布局状态不符')
            self.new_ground=copy.deepcopy(ground);tx.ground=copy.deepcopy(ground);state['ready']=True
        elif kind=='flip':
            if state['mode']!='reveal'or now<state['reveal_until']:raise ValueError('双姝尚未到翻转时刻')
            state.update(mode='select',reveal_until=None);tx.timers='select'
        elif kind=='timeout':
            if state['mode']!='select'or now<state['deadline']:raise ValueError('双姝选择尚未截止')
            self.m._fail(tx,'timeout')
        elif kind=='restart-round':
            if state['mode']!='restart'or now<state['restart_at']:raise ValueError('双姝本轮尚未到重开时刻')
            self.m._start_round(tx)
        elif kind=='command':
            if state['mode']!='select':raise ValueError('双姝当前未翻转到可选择窗口')
            self.command_receipt=self.m._receipt('command:'+command['command_id'])
            if self.command_receipt in draft.travel['instance']['casts']:return False
            if now>=state['deadline']:self.m._fail(tx,'timeout')
            else:
                board=self.m._kind(state);operation=command['operation']
                if operation=='open':
                    actor=command['actor'];node=tx.nodes.get(actor)
                    if node is None or node['kind']!=board:raise ValueError('双姝交互对象不是当前轮机关')
                    self.m._geometry(actor);self.geometry_actor=actor;slot=node['slot']
                    if slot in state['opened']:return False
                    state['opened'].append(slot)
                    if board=='grid'and len(state['opened'])>4:self.m._fail(tx,'too-many')
                    elif board=='seals':
                        if slot!=(1 if state['successes']==0 else 2):self.m._fail(tx,'wrong-seal')
                        else:self.m._success(tx)
                    elif slot not in state['red']:self.m._fail(tx,'wrong-cell')
                    elif board=='six'and len(state['opened'])==2:self.m._success(tx)
                elif operation=='confirm'and board=='grid':
                    if len(state['opened'])!=4:raise ValueError('九格确认必须恰好四个不同格子')
                    self.m._success(tx)
                else:raise ValueError('双姝当前轮不支持此操作')
        elif kind=='reset':
            self.m._clear_nodes(tx);body=str(self.m.boss['actor']);hp=self.hp[body]
            draft.travel['instance']['hp'][body]=[hp[1],hp[1]];self.dp[body]=[self.dp[body][1]]*2
            state.update(epoch=state['epoch']+1,round=0,ready=False,mode='body',closed=False,step=0,successes=0,
                failures=0,completed=[],opened=[],red=[],patterns={},deadline=None,reveal_until=None,restart_at=None,reason=None)
            self.new_ground={}
        elif kind in('player-death','exit','revive','restart'):
            self.m._clear_nodes(tx)
            state.update(epoch=state['epoch']+1,mode='closed',closed=True,ready=False,deadline=None,
                reveal_until=None,restart_at=None,red=[],opened=[],reason=kind)
            self.new_ground={}
        else:raise ValueError('未知双姝控制事务')
        self._absorb(tx);self.controls.append(kind)
        return True

    def seal(self,draft):
        self.validate_base()
        if not self.impacts and not self.controls and draft.powers[0][0]>0:return None
        if draft.powers[0][0]<=0:
            self.retired.update((*self.m.nodes,*self.created));self.created={}
            self.state.update(mode='closed',closed=True,ready=False,deadline=None,reveal_until=None,restart_at=None,red=[],opened=[])
        values=draft.travel['instance']['hp']
        if any(values.get(k)!=v for k,v in self.hp.items()if int(k)not in self.retired):
            raise ValueError('双姝最终HP包含未经结算的修改')
        marker=f'sisters:{self.m.token}:{self.before["state"]["epoch"]}:store:{self.m.serial}'
        mode=('attack'if self.pool_changed else'attack-noop')if self.impacts else(self.controls[0]if self.controls else'player-death')
        mode_marker=f'{marker}:{mode}';context=draft.travel['instance']
        if marker in context['casts']:raise ValueError('双姝重复封存')
        extra=[marker,mode_marker]+([self.command_receipt]if self.command_receipt else[])
        context['casts']=(context['casts']+extra)[-256:]
        for a in self.retired:values.pop(str(a),None)
        context['dead']=[a for a in context['dead']if a not in self.retired]
        payload=dict(marker=marker,mode_marker=mode_marker,hp=copy.deepcopy(self.hp),dp=copy.deepcopy(self.dp),
            state=copy.deepcopy(self.state),created=copy.deepcopy(self.created),retired=sorted(self.retired),
            impacts=copy.deepcopy(self.impacts),controls=list(self.controls),ground=copy.deepcopy(self.new_ground),
            player_dead=draft.powers[0][0]<=0,healed=[],pool_changed=self.pool_changed,timers=self.timers,
            geometry_actor=self.geometry_actor,command_receipt=self.command_receipt)
        self.sealed=True
        return Transition(_SEAL,self.m,self.store_before,self.scope,copy.deepcopy(self.before),self.targets,payload,
            _hash(dict(scope=self.scope,before=self.before,payload=payload)))


def begin(owner,draft):
    from native_dungeon_sisters import Sisters
    m=getattr(owner,'document_mechanics',None)
    return Combat(m,draft)if type(m)is Sisters and m.active()and draft.powers[0][0]>0 else None


def validate(t,draft,*,after_store=False):
    if t is None:return
    if type(t)is not Transition or t.seal is not _SEAL or _hash(dict(scope=t.scope,before=t.before,payload=t.payload))!=t.sha256:
        raise ValueError('双姝封存内容变化')
    m=t.mechanic
    if m.r.document_mechanics is not m or m.scope()!=t.scope or m.r.boss is not m.boss or _state(m)!=t.before:
        raise ValueError('双姝事务已经换代或安装')
    if not after_store:
        if m.r.store.state is not t.store_before:raise ValueError('双姝原Store变化')
        for a,node,hp,dp in t.targets:
            live=m.boss if a==m.boss['actor']else m.nodes.get(a)
            if live is not node or tuple(node['hp'])!=hp or tuple(node['dingli'])!=dp:
                raise ValueError('双姝原目标HP/DP在提交前改变')
        if (t.payload['pool_changed']or 'command'in t.payload['controls'])and t.before['state']['mode']=='select'and m.r.clock()>=t.before['state']['deadline']:
            if t.payload['state']['reason']!='timeout':raise ValueError('双姝选择窗口截止前报价已过期')
        if t.payload['geometry_actor']is not None:m._geometry(t.payload['geometry_actor'])
    context=draft.travel['instance'];retired=t.payload['retired']
    if any(context['hp'].get(k)!=v for k,v in t.payload['hp'].items()if int(k)not in retired):
        raise ValueError('双姝最终HP与Store不符')
    if any(str(a)in context['hp']for a in retired)or t.payload['marker']not in context['casts']or t.payload['mode_marker']not in context['casts']:
        raise ValueError('双姝退休实体或提交凭据与Store不符')
    if t.payload['command_receipt']and t.payload['command_receipt']not in context['casts']:
        raise ValueError('双姝交互命令缺少同Store凭据')
    if t.payload['player_dead']and draft.powers[0][0]>0:raise ValueError('双姝硬失败与玩家HP不符')


def finish_incoming(owner,t,draft):
    from native_dungeon_sisters import Sisters
    m=getattr(owner,'document_mechanics',None)
    if type(m)is not Sisters or not m.active()or draft.powers[0][0]>0:return t
    if t is None:return Combat(m,owner.store.state).seal(draft)
    validate(t,draft);payload=copy.deepcopy(t.payload)
    payload['player_dead']=True;payload['retired']=sorted(set(payload['retired'])|set(m.nodes)|set(payload['created']))
    payload['created']={};payload['timers']=None
    payload['state'].update(mode='closed',closed=True,ready=False,deadline=None,reveal_until=None,restart_at=None,red=[],opened=[])
    for actor in payload['retired']:draft.travel['instance']['hp'].pop(str(actor),None)
    return replace(t,payload=payload,sha256=_hash(dict(scope=t.scope,before=t.before,payload=payload)))


def installed(t):
    if t is None:return []
    m=t.mechanic;r=m.r;validate(t,r.store.state,after_store=True)
    stored,now=r._sisters_committed_store
    if stored is not r.store.state:raise ValueError('双姝缺少当前成功Store时间')
    m.target_transition=t;m.state=copy.deepcopy(t.payload['state']);m.serial+=1
    if t.payload['ground']is not None:m.ground=copy.deepcopy(t.payload['ground'])
    for a in t.payload['retired']:
        node=m.nodes.pop(a,None)
        if node is not None:m.terminal_retired[a]=dict(node=node,hp=tuple(t.payload['hp'][str(a)]),dp=tuple(t.payload['dp'][str(a)]))
    packets=[]
    for a,packed in t.payload['created'].items():
        node=copy.deepcopy(packed);m.nodes[a]=node;r.dungeon_units[a]=node
        packets.extend(m.spawn_packets(node))
    packets.extend(m.after_transition(t,now))
    return packets


def finish_targets(t):
    if t is None:return []
    from npc_protocol import build_npc_leave
    m=t.mechanic;packets=[]
    if m.finished_serial>=t.before['serial']:return []
    if m.target_transition is not t or m.serial!=t.before['serial']+1:raise ValueError('双姝目标收尾所属事务已变化')
    m.boss['hp']=tuple(m.r.context['hp'][str(m.boss['actor'])]);m.boss['dingli']=tuple(t.payload['dp'][str(m.boss['actor'])])
    m.boss['visible']=True;m.boss['enemy']=m.state['ready']and m.state['mode']in('body','finish')and not m.state['closed']
    for a,node in m.nodes.items():
        node['hp']=tuple(m.r.context['hp'][str(a)]);node['dingli']=tuple(t.payload['dp'][str(a)])
        node['enemy']=m.state['mode']=='companion'and node['kind']=='companion'and not m.state['closed']
    for a in t.payload['retired']:
        terminal=m.terminal_retired.pop(a,None)
        if terminal is not None:
            if m.r.dungeon_units.get(a)is not terminal['node']:raise ValueError('双姝旧目标被提前删除')
            m.r.dungeon_units.pop(a);packets.append(build_npc_leave(a))
    if m.boss['hp'][0]<=0:
        from native_dungeon_packets import build_unit_powers,build_unit_dead
        m.r.next_stage=m.r.clock()+3
        packets.extend((build_unit_powers(m.boss['actor'],hp=m.boss['hp']),build_unit_dead(m.boss['actor'],timestamp=int(time.time()))))
    m.finished_serial=t.before['serial'];m.target_transition=None
    return packets


def committed_hp(owner,node,plan):
    terminal=owner.document_mechanics.terminal_retired.get(node['actor'])
    return terminal['hp']if terminal is not None else tuple(owner.context['hp'][str(node['actor'])])


def final_quoted_hp(action,actor):
    t=action.jiuchi
    if t is not None and actor in t.payload['retired']:
        validate(t,action.after_store_state)
        return tuple(t.payload['hp'][str(actor)])
    return tuple(action.after_store_state.travel['instance']['hp'][str(actor)])


def dingli_effect(registry,context,root,target,current,amount):
    from native_dungeon_sisters import Sisters
    m=getattr(registry.owner,'document_mechanics',None)
    if type(m)is not Sisters:return None
    if target.actor in m.terminal_retired:raise ValueError('双姝退休目标不能接受定力效果')
    if target.node is not m.boss and m.nodes.get(target.actor)is not target.node:return None
    staged=context.get('_jiuchi_combat')
    npc=replace(registry.owner._npc(target.node),dingli=current[0],max_dingli=current[1],position=target.physical)
    npc=m.project(npc,combat=staged if type(staged)is Combat and staged.m is m else None)
    if not m.active()or not npc.visible or not npc.enemy:raise ValueError('双姝机关门禁中不能削定')
    loss=min(current[0],amount);after=(current[0]-loss,current[1])
    return dict(caster=registry.controller.actor,target=target.actor,skill_id=root,
        expected_hp=tuple(target.before['hp']),new_hp=tuple(target.before['hp']),expected_dingli=tuple(current),new_dingli=after,
        dingli_damage=loss,damage=0,killed=False,dingli_broken=current[0]>0 and after[0]==0,
        hits=[dict(hit=True,damage=0,dingli_damage=loss)],dingli_only_effect=True)
