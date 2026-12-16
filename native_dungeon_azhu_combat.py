"""阿筑禁用生产输出事务；单Store与原HP/奖励链，未授予历史来袭权限。"""
from dataclasses import dataclass,replace
import copy,hashlib,json,math,time,uuid
from native_dungeon_azhu import close,initial

_SEAL=object()


def _hash(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class Transition:
    seal:object
    mechanic:object
    store_before:object
    scope:tuple
    before:dict
    target:object
    payload:dict
    sha256:str
    def __deepcopy__(self,memo):return self


class Combat:
    def __init__(self,m,draft):
        self.m=m;self.store_before=m.r.store.state;self.scope=m.bound_scope;self.before=copy.deepcopy(m.state)
        self.state=copy.deepcopy(m.state);self.gate_state=self.state;actor=str(m.boss['actor'])
        self.hp={actor:list(draft.travel['instance']['hp'][actor])};self.dp={actor:[self.state['dp'],m.spec['max_dp']]}
        self.created={};self.retired=set();self.healed=set();self.impacts=[];self.controls=[];self.pool_changed=False;self.sealed=False

    def __deepcopy__(self,memo):
        result=copy.copy(self)
        for name in('before','state','hp','dp','impacts','controls'):setattr(result,name,copy.deepcopy(getattr(self,name),memo))
        result.gate_state=result.state;return result

    def validate_base(self):
        m=self.m
        if(self.sealed or m.r.store.state is not self.store_before or m.state!=self.before or m.r.document_mechanics is not m
           or m.scope()!=self.scope or m.r.boss is not m.boss):raise ValueError('阿筑原Store或遭遇代际已变化')

    def fingerprint(self):return _hash(dict(scope=self.scope,before=self.before,state=self.state,hp=self.hp,dp=self.dp,impacts=self.impacts,controls=self.controls))
    def staged_hp(self,actor):return tuple(self.hp[str(actor)])
    def staged_dingli(self,actor):return tuple(self.dp[str(actor)])
    def project(self,npc):return self.m.project(npc,combat=self)

    def advance(self,draft,receipt,plans,rng):
        self.validate_base();self.m.check_time()
        if self.state['closed']or self.state['paused']:raise ValueError('阿筑输出所属遭遇已结束或暂停')
        if type(receipt)is not str or not receipt or any(v['receipt']==receipt for v in self.impacts):raise ValueError('阿筑输出批次凭据重复或无效')
        if len({p['target']for p in plans})!=len(plans):raise ValueError('阿筑同批须合并同目标连续报价')
        for plan in plans:
            key=str(plan['target'])
            if plan['target']!=self.m.boss['actor']:raise ValueError('阿筑输出只接受本场原首领')
            if tuple(plan['expected_hp'])!=tuple(self.hp[key])or tuple(plan['expected_dingli'])!=tuple(self.dp[key]):raise ValueError('阿筑HP/定力报价不连续')
            if list(plan['new_hp'])!=draft.travel['instance']['hp'][key]:raise ValueError('阿筑报价与原Store HP池不符')
            if(plan['new_hp'][1]!=self.hp[key][1]or not 0<=plan['new_hp'][0]<=self.hp[key][0]
               or plan['new_dingli'][1]!=self.m.spec['max_dp']or not 0<=plan['new_dingli'][0]<=self.m.spec['max_dp']):raise ValueError('阿筑输出篡改原HP/定力上限')
            if plan.get('hp_only')and tuple(plan['new_dingli'])!=tuple(plan['expected_dingli']):raise ValueError('阿筑HP镜像不得改定力')
            if plan['expected_dingli'][0]>0 and plan['new_dingli'][0]==0:self.state['broken_until']=self.state['elapsed']+self.m.spec['original_break_weak_ms']
            elif plan['new_dingli'][0]>0:self.state['broken_until']=0
            self.pool_changed=self.pool_changed or self.hp[key]!=list(plan['new_hp'])or self.dp[key]!=list(plan['new_dingli'])
            self.hp[key]=list(plan['new_hp']);self.dp[key]=list(plan['new_dingli']);self.state['dp']=plan['new_dingli'][0]
        self.impacts.append(dict(receipt=receipt,plans=copy.deepcopy(plans)))
        if plans:self.state['started']=True
        if self.hp[str(self.m.boss['actor'])][0]==0:close(self.state,'boss-death')

    def control(self,draft,kind,*,command=None):
        self.validate_base();s=self.state
        if self.impacts or self.controls:raise ValueError('阿筑控制不能混入独立输出批次')
        if kind=='engage':
            self.m.check_time()
            if s['closed']or s['paused']or draft.powers[0][0]<=0:raise ValueError('阿筑开战须原活体在线边界')
            if s['started']:return False
            s['started']=True
        elif kind in('pickup','throw'):
            self.m.check_time()
            if s['closed']or s['paused']or draft.powers[0][0]<=0:raise ValueError('阿筑交互须活着且在线')
            if command['epoch']!=s['epoch']or command['generation']!=s['generation']:raise ValueError('阿筑交互不属于当前遭遇代际')
            nonce=command['nonce']
            if type(nonce)is not str or not 1<=len(nonce)<=160:raise ValueError('阿筑交互nonce无效')
            if nonce in s['receipts']:return False
            if command['serial']!=s['serial']:raise ValueError('阿筑交互状态序号已变化')
            collection='gold'if kind=='pickup'else'tokens';item=next((v for v in s[collection]if v['id']==command['object_id']),None)
            if item is None or item['cycle']!=s['cycle']:raise ValueError('阿筑缺少本轮唯一金扇实体/token')
            point=s['position']
            if kind=='pickup':
                if len(s['tokens'])>=4 or point[3]!=item['position'][3]or math.dist(point[:3],item['position'][:3])>180:raise ValueError('阿筑须实际抵达180cm内且持有少于4把')
                s['gold'].remove(item);s['tokens'].append(item)
            else:
                center=s['ground']['center']
                if command['target']!=self.m.boss['actor']or point[3]!=center[3]or math.dist(point[:3],center[:3])>4000:raise ValueError('阿筑投扇目标或范围不符')
                if s['elapsed']<s['use_after']:raise ValueError('阿筑投扇2秒冷却未到')
                s['tokens'].remove(item);s['flights'].append(dict(id=item['id'],due=s['elapsed']+1000));s['use_after']=s['elapsed']+2000
            s['receipts']=(s['receipts']+[nonce])[-256:]
        elif kind=='pause':
            self.m.check_time()
            if s['closed']:raise ValueError('已终止阿筑不能暂停')
            s['paused']=True;s['marks']=[]
        elif kind=='resume':
            if s['closed']:raise ValueError('已终止阿筑不能重登复开')
            s['epoch']+=1;s['paused']=False;s['marks']=[]
        elif kind=='restart':
            if self.m.boss['actor']in draft.travel['instance']['dead']or self.hp[str(self.m.boss['actor'])][0]==0:raise ValueError('已结算阿筑不能原场复活')
            if draft.powers[0][0]!=draft.powers[0][1]:raise ValueError('阿筑重开须与原复活满HP同事务')
            fresh=initial(s['ground'],command['position'],generation=uuid.uuid4().hex)['state'];fresh['epoch']=s['epoch']+1;fresh['serial']=s['serial']
            self.state=fresh;self.gate_state=self.state;actor=str(self.m.boss['actor']);self.hp[actor]=[self.m.spec['max_hp']]*2;self.dp[actor]=[self.m.spec['max_dp']]*2
            draft.travel['instance']['hp'][actor]=self.hp[actor][:]
        elif kind=='player-death':
            if draft.powers[0][0]!=0:raise ValueError('阿筑死亡清理缺少原HP事实')
            close(s,'player-death')
        elif kind=='exit':close(s,'exit')
        else:raise ValueError('未知阿筑控制事务')
        self.controls.append(kind);return True

    def seal(self,draft):
        self.validate_base()
        if not self.impacts and not self.controls and draft.powers[0][0]>0:return None
        if draft.powers[0][0]<=0 and not self.state['closed']:close(self.state,'player-death')
        actor=str(self.m.boss['actor']);context=draft.travel['instance']
        if context['hp'][actor]!=self.hp[actor]:raise ValueError('阿筑原HP池含未结算修改')
        self.state['serial']=self.before['serial']+1;self.state['dp']=self.dp[actor][0]
        context['mechanics']['state']=copy.deepcopy(self.state)
        payload=dict(state=copy.deepcopy(self.state),hp=copy.deepcopy(self.hp),dp=copy.deepcopy(self.dp),
            impacts=copy.deepcopy(self.impacts),controls=list(self.controls),retired=[],created={},healed=[],
            player_hp=list(draft.powers[0]),pool_changed=self.pool_changed)
        self.sealed=True
        return Transition(_SEAL,self.m,self.store_before,self.scope,copy.deepcopy(self.before),self.m.boss,payload,
            _hash(dict(scope=self.scope,before=self.before,payload=payload)))


def member_control(m,draft,kind):
    from native_azhu_party_receiver import Receiver
    if type(m)is not Receiver or kind not in('pickup','throw','player-death'):
        raise ValueError('共享阿筑成员控制类型不符')
    m.validate_source();m.check_time()
    state=draft.travel['instance']['mechanics']['state']
    if kind=='player-death':
        if draft.powers[0][0]!=0:raise ValueError('阿筑普通来袭缺少实际死亡')
        state['serial']+=1
        state.update(closed=True,reason=kind,stacks=0,stacks_until=0,fan_hits={})
    if state['serial']!=m.serial+1:
        raise ValueError('成员金扇控制必须接续原状态序号')
    payload=dict(state=copy.deepcopy(state),hp={},dp={},impacts=[],controls=[kind],retired=[],
        created={},healed=[],player_hp=list(draft.powers[0]),pool_changed=False)
    return Transition(_SEAL,m,m.r.store.state,m.bound_scope,copy.deepcopy(m.state),m.boss,payload,
        _hash(dict(scope=m.bound_scope,before=m.state,payload=payload)))


def begin(owner,draft):
    from native_dungeon_azhu import Azhu
    m=getattr(owner,'document_mechanics',None)
    return Combat(m,draft)if type(m)is Azhu and m.active()and draft.powers[0][0]>0 else None


def validate(t,draft,*,after_store=False):
    if t is None:return
    if type(t)is not Transition or t.seal is not _SEAL or _hash(dict(scope=t.scope,before=t.before,payload=t.payload))!=t.sha256:raise ValueError('阿筑封存事务被修改')
    m=t.mechanic
    from native_azhu_party_receiver import Receiver
    receiver=type(m)is Receiver
    if receiver:m.validate_source()
    if m.r.document_mechanics is not m or m.scope()!=t.scope or (m.boss if receiver else m.r.boss)is not t.target:raise ValueError('阿筑事务场景或首领已换代')
    if after_store:
        if m.r.store.state is not draft or m.state!=t.payload['state']:raise ValueError('阿筑尚未提交本次唯一Store状态')
    elif m.r.store.state is not t.store_before or m.state!=t.before:raise ValueError('阿筑事务原Store已变化')
    if 'history'in t.payload:
        window=m._history_transitions.get(t.sha256)
        if window is None or window.sealed!=t.payload['history']or window.fingerprint()!=window.sealed:
            raise ValueError('阿筑历史事务缺少原完整窗口')
        if not after_store:window.validate()
    elif t.payload['impacts']or any(k in('pickup','throw','pause','engage')for k in t.payload['controls']):
        if not after_store:m.check_time(t.before['elapsed'])
    context=draft.travel['instance'];s=context['mechanics']['state'];actor=str(m.boss['actor'])
    if s!=t.payload['state']or not receiver and context['hp'][actor]!=t.payload['hp'][actor]or list(draft.powers[0])!=t.payload['player_hp']:raise ValueError('阿筑机制/HP与同Store提案不一致')
    if receiver and(context['hp']!=t.store_before.travel['instance']['hp']or t.payload['hp']or t.payload['dp']or t.payload['pool_changed']):
        raise ValueError('共享阿筑受方不得写首领HP池')
    if s['reason']=='boss-death'and(context['hp'][actor][0]!=0 or m.boss['actor']not in context['dead']):raise ValueError('阿筑终杀缺少原HP/dead结算')
    if s['reason']=='player-death'and draft.powers[0][0]!=0:raise ValueError('阿筑终止原因与角色原HP不符')


def installed(t):
    if t is None:return []
    validate(t,t.mechanic.r.store.state,after_store=True);t.mechanic.target_transition=t;return []


def finish_targets(t):
    if t is None:return []
    m=t.mechanic
    if m.finished_serial>=t.payload['state']['serial']:return []
    if m.target_transition is not t:raise ValueError('阿筑目标收尾没有本次成功Store')
    validate(t,m.r.store.state,after_store=True)
    from native_azhu_party_receiver import Receiver
    if type(m)is Receiver:
        m.finished_serial=m.serial;m.target_transition=None
        return []
    m.boss['hp']=tuple(m.r.context['hp'][str(m.boss['actor'])]);m.boss['dingli']=(m.state['dp'],m.spec['max_dp'])
    m.boss['visible']=True;m.boss['enemy']=not m.closed;m.finished_serial=m.serial;m.target_transition=None
    from native_dungeon_packets import build_unit_powers,build_unit_dead
    packets=[build_unit_powers(m.boss['actor'],hp=m.boss['hp'],dingli=m.boss['dingli'])]
    if m.boss['hp'][0]<=0:
        m.r.next_stage=m.r.clock()+3
        # 普通伤害由原攻击owner反馈，历史金扇由本窗口反馈。
        if 'history'in t.payload:
            packets.append(build_unit_dead(m.boss['actor'],timestamp=int(time.time())))
    return packets


def final_quoted_hp(action,actor):
    t=action.jiuchi
    if type(t)is Transition:validate(t,action.after_store_state)
    return tuple(action.after_store_state.travel['instance']['hp'][str(actor)])


def finish_incoming(owner,t,draft):
    from native_dungeon_azhu import Azhu
    m=getattr(owner,'document_mechanics',None)
    if type(m)is not Azhu or not m.active():return t
    if t is None:return Combat(m,owner.store.state).seal(draft)
    if type(t)is not Transition or t.mechanic is not m:raise ValueError('阿筑普通招式终死缺少原事务')
    before=copy.deepcopy(draft);before.powers[0]=tuple(t.payload['player_hp']);validate(t,before)
    payload=copy.deepcopy(t.payload)
    if draft.powers[0][0]<=0:close(payload['state'],'player-death')
    payload['player_hp']=list(draft.powers[0])
    draft.travel['instance']['mechanics']['state']=copy.deepcopy(payload['state'])
    result=replace(t,payload=payload,sha256=_hash(dict(scope=t.scope,before=t.before,payload=payload)))
    validate(result,draft);return result


def from_history(window,draft):
    from native_dungeon_azhu_window import Window
    if type(window)is not Window or window.proposed is not None or window.fingerprint()!=window.sealed:
        raise ValueError('阿筑机制事务须由已完整回放的原历史窗口签发')
    window.validate();m=window.mechanic;state=draft.travel['instance']['mechanics']['state'];actor=str(m.boss['actor'])
    from native_azhu_party_receiver import Receiver
    receiver=type(m)is Receiver
    payload=dict(state=copy.deepcopy(state),hp={}if receiver else{actor:list(draft.travel['instance']['hp'][actor])},
        dp={}if receiver else{actor:[state['dp'],m.spec['max_dp']]},impacts=[],controls=[],retired=[],created={},healed=[],
        player_hp=list(draft.powers[0]),pool_changed=bool(window.read.gold),history=window.sealed)
    transition=Transition(_SEAL,m,window.read.before_store,window.scope,copy.deepcopy(window.before),m.boss,payload,
        _hash(dict(scope=window.scope,before=window.before,payload=payload)))
    m._history_transitions={transition.sha256:window};validate(transition,draft);return transition
