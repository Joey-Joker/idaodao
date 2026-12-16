"""久蚩逐次攻击的暂存状态；回血在下一次报价前生效，Store后才安装。"""
from dataclasses import dataclass,replace
import copy,hashlib,json

_SEAL=object()


def _state(m):
    return dict(token=m.token,epoch=m.epoch,serial=m.transaction_serial,round=m.round,
        opening_started=m.opening_started,opening_done=m.opening_done,opening_ids=m.opening_ids,
        revive_at=m.revive_at,ice=m.ice,world=copy.deepcopy(m.world),world_clear=m.world_clear,
        final_started=m.final_started,final_deadline=m.final_deadline,closed=m.closed)


def _hp(draft,actors):
    values=draft.travel['instance']['hp']
    return {str(a):list(values[str(a)])for a in actors}


def _hash(payload):
    return hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class Transition:
    seal:object
    mechanic:object
    store_before:object
    scope:tuple
    before:dict
    payload:dict
    sha256:str

    def __deepcopy__(self,memo):return self


class Combat:
    def __init__(self,m,draft):
        self.m=m;self.store_before=m.r.store.state;self.scope=m.bound_scope;self.before=_state(m)
        self.actors=tuple(dict.fromkeys((m.boss['actor'],*m.nodes)))
        self.hp=_hp(draft,self.actors);self.opening_done=m.opening_done;self.failed=m.revive_at is not None
        self.ice=m.ice;self.world_clear=m.world_clear;self.final=m.final_started is not None
        self.changes={};self.healed=set();self.impacts=[]

    def __deepcopy__(self,memo):
        result=copy.copy(self)
        for key in('hp','changes','healed','impacts'):setattr(result,key,copy.deepcopy(getattr(self,key),memo))
        return result

    def fingerprint(self):
        return _hash(dict(scope=self.scope,before=self.before,hp=self.hp,opening_done=self.opening_done,
            failed=self.failed,ice=self.ice,world_clear=self.world_clear,final=self.final,changes=self.changes,
            healed=sorted(self.healed),impacts=self.impacts))

    def validate_base(self):
        m=self.m
        if m.r.store.state is not self.store_before or _state(m)!=self.before or m.r.document_mechanics is not m or m.scope()!=self.scope or m.r.boss is not m.boss:raise ValueError('久蚩暂存攻击所属战斗已变化')

    def staged_hp(self,actor):return tuple(self.hp[str(actor)])

    def project(self,npc):
        # 原NPC基础下限为0；撤除本机制旧投影后按本次impact状态重新投影。
        if 'jiuchi-mechanic-protected'in npc.adapter_notes:
            npc=replace(npc,hp_floor=0,adapter_notes=tuple(v for v in npc.adapter_notes if v!='jiuchi-mechanic-protected'))
        return self.m.project(npc,combat=self)

    def advance(self,draft,receipt):
        m=self.m
        if type(receipt)is not str or not receipt or any(v['receipt']==receipt for v in self.impacts):raise ValueError('久蚩需要不重复的真实攻击批次')
        self.validate_base()
        values=draft.travel['instance']['hp'];boss=str(m.boss['actor']);after=_hp(draft,self.actors)
        if not self.opening_done and after[boss]!=self.hp[boss]:raise ValueError('久蚩开场法相未同时击杀，本体生命受保护')
        if m.final_deadline is not None and m.r.clock()>m.final_deadline and after[boss]!=self.hp[boss]:raise ValueError('虚无末法已截止，必须先重置整场战斗')
        changes={};healed=[]
        if m.opening_started and not self.opening_done:
            old=[self.hp[str(a)][0]for a in m.opening_ids];new=[after[str(a)][0]for a in m.opening_ids]
            if any(a>0 and b<=0 for a,b in zip(old,new)):
                if not self.failed and all(v>0 for v in old)and all(v<=0 for v in new):
                    self.opening_done=True;changes['opening_done']=True
                else:
                    self.failed=True;changes['opening_failed']=True
                    for actor,hp in zip(m.opening_ids,new):
                        if hp>0:
                            key=str(actor);values[key][0]=values[key][1];after[key]=list(values[key]);healed.append(actor)
        if self.ice is not None and self.hp[str(self.ice)][0]>0 and after[str(self.ice)][0]<=0:
            changes['ice_broken']=self.ice;self.ice=None
        if m.world is not None and not self.world_clear and all(after[str(a)][0]<=0 for a in m.world['keys']):
            changes['world_clear']=True;self.world_clear=True
        current,maximum=after[boss]
        if current<=0 and self.hp[boss][0]>0:changes['boss_dead']=True
        elif self.opening_done and not self.final and current*100<=maximum*m.rules['final']['threshold']:
            self.final=True;changes['final']=True
        self.impacts.append(dict(receipt=receipt,before=self.hp,after=copy.deepcopy(after),changes=changes,healed=healed))
        self.hp=after;self.changes.update(changes);self.healed.update(healed)
        return tuple(healed)

    def seal(self,draft):
        terminal=draft.powers[0][0]<=0 or self.hp[str(self.m.boss['actor'])][0]<=0
        if not self.impacts and not terminal:return None
        if _hp(draft,self.actors)!=self.hp:raise ValueError('久蚩最终生命包含未经逐次结算的攻击')
        m=self.m;marker=f'jiuchi:{m.token}:{m.epoch}:store:{m.transaction_serial}'
        context=draft.travel['instance']
        if marker in context['casts']:raise ValueError('久蚩攻击事务重复封存')
        context['casts']=(context['casts']+[marker])[-256:]
        payload=dict(marker=marker,actors=self.actors,hp=copy.deepcopy(self.hp),changes=copy.deepcopy(self.changes),
            healed=sorted(self.healed),impacts=copy.deepcopy(self.impacts),retired=tuple(m.nodes)if terminal else(),player_dead=draft.powers[0][0]<=0)
        for actor in payload['retired']:context['hp'].pop(str(actor))
        before=copy.deepcopy(self.before)
        return Transition(_SEAL,m,self.store_before,self.scope,before,payload,_hash(dict(scope=self.scope,before=before,payload=payload)))


def begin(owner,draft):
    from native_dungeon_jiuchi import Jiuchi
    m=getattr(owner,'document_mechanics',None)
    return Combat(m,draft)if type(m)is Jiuchi and m.active()and draft.powers[0][0]>0 else None


def validate(t,draft,*,after_store=False):
    if t is None:return
    if type(t)is not Transition or t.seal is not _SEAL or _hash(dict(scope=t.scope,before=t.before,payload=t.payload))!=t.sha256:raise ValueError('久蚩攻击事务封存内容已变化')
    m=t.mechanic;r=m.r
    if r.document_mechanics is not m or m.scope()!=t.scope or r.boss is not m.boss or _state(m)!=t.before:raise ValueError('久蚩攻击事务已换代或已安装')
    if not after_store and r.store.state is not t.store_before:raise ValueError('久蚩攻击事务原Store已变化')
    retired=t.payload['retired'];live=tuple(a for a in t.payload['actors']if a not in retired)
    if (_hp(draft,live)!={str(a):t.payload['hp'][str(a)]for a in live}
        or any(str(a)in draft.travel['instance']['hp']for a in retired)
        or t.payload['marker']not in draft.travel['instance']['casts']
        or t.payload['player_dead']and draft.powers[0][0]>0):raise ValueError('久蚩攻击最终生命或回执与Store不符')
    boss=str(m.boss['actor'])
    if not after_store and m.final_deadline is not None and r.clock()>m.final_deadline and t.payload['impacts']and t.payload['hp'][boss]!=t.payload['impacts'][0]['before'][boss]:raise ValueError('虚无末法已截止，必须先重置整场战斗')


def finish_incoming(owner,t,draft):
    """最终来袭HP确认后封存退场；不得在职业安装后删除已封存HP。"""
    from native_dungeon_jiuchi import Jiuchi
    m=getattr(owner,'document_mechanics',None)
    if type(m)is not Jiuchi or not m.active():return t
    if draft.powers[0][0]>0:return t
    if t is None:return Combat(m,owner.store.state).seal(draft)
    validate(t,draft)
    payload=copy.deepcopy(t.payload);payload.update(retired=tuple(m.nodes),player_dead=True)
    for actor in payload['retired']:draft.travel['instance']['hp'].pop(str(actor),None)
    return replace(t,payload=payload,sha256=_hash(dict(scope=t.scope,before=t.before,payload=payload)))


def installed(t):
    if t is None:return []
    m=t.mechanic;r=m.r;validate(t,r.store.state,after_store=True)
    stored,now=r._jiuchi_committed_store
    if stored is not r.store.state:raise ValueError('久蚩缺少本次成功Store的提交时刻')
    change=t.payload['changes'];m.transaction_serial+=1;m.round+=1
    retired=t.payload['retired']
    for actor,n in m.nodes.items():n['hp']=(0,n['hp'][1])if actor in retired else tuple(r.context['hp'][str(actor)])
    if change.get('opening_done'):
        m.opening_done=True;m.phase=1;m.strengthened.clear();m.next_negatives=now+m.rules['negatives']['first_after_opening'];m.next_basic=now+m.rules['basic']['first']
    if change.get('opening_failed'):
        m.strengthened.update(t.payload['healed'])
        if m.revive_at is None:m.revive_at=now+m.rules['opening']['revive_after_failure_seconds']
    if 'ice_broken'in change:m.ice=None
    if change.get('world_clear'):m.world_clear=True
    if change.get('boss_dead'):m.death_at=now
    if change.get('final'):
        m.final_started=now;m.final_deadline=now+m.rules['final']['deadline_seconds'];m.phase=3
    if t.payload['player_dead']or t.payload['hp'][str(m.boss['actor'])][0]<=0:
        m.terminal_retired=retired;m.pending=None;m.jobs.clear();m.bind=False;m.ice=None;m.channel=None;m.world=None;m.water_mark=None;m.water_inside=False
    m.history.append(dict(kind='combat-store',at=now,epoch=m.epoch,batch=[v['receipt']for v in t.payload['impacts']],changes=copy.deepcopy(change),healed=list(t.payload['healed'])))
    from native_dungeon_packets import build_unit_powers
    from npc_protocol import build_npc_leave
    return [build_unit_powers(a,hp=r.context['hp'][str(a)])for a in t.payload['healed']if a not in retired]+[build_npc_leave(a)for a in retired]


def action_group(action,index,controller,context):
    # 只合并真实来源验证过的同一次范围命中；tick时刻不是分组凭证。
    from native_shaolin_array_owner import CAP as ARRAY
    from native_yihua_dayin_owner import CAP as DAYIN
    from native_career_tianxiang_explosions import CAP as EXPLOSION
    for field,pulse in((ARRAY,'array_pulse'),(DAYIN,'dayin_pulse'),(EXPLOSION,'pulse_index')):
        if field in action:return(field,action[field],action[pulse])
    if 'shouzhong_cast'in action:
        from native_zhenwu_array_damage import _array
        area=_array(controller,action,context)
        return('shouzhong',action['shouzhong_cast'],area['next_tick'])
    if action['kind']=='soul_damage'and 'tracking_receipt'in action:
        from native_career_wudu_tracking import coefficient
        coefficient(controller,action,context,action['source_root'])
        return('soul',action['tracking_receipt'],action['consume_receipt'])
    from native_tangmen_followups import CAP as TANGMEN,_attack
    if TANGMEN in action:
        attack=_attack(controller,action,context)
        return('tangmen',attack.source.key,attack.event,attack.root,attack.index,
            attack.phase.issued['ordinal']if attack.phase is not None else None)
    # 普通DoT、跟随、反击各保留独立动作；同tick时间戳不授予同时击杀。
    return ('action',index)


def healed_hp(action,actor,hp):
    t=action.jiuchi
    if t is None or actor not in t.payload['healed']:return False
    validate(t,action.after_store_state)
    return tuple(t.payload['hp'][str(actor)])==tuple(hp)


def final_quoted_hp(action,actor):
    """退场单位仍保留伤害报价供原target CAS，退场安装随后置零。"""
    t=action.jiuchi
    if t is not None and actor in t.payload['retired']:
        validate(t,action.after_store_state)
        return tuple(t.payload['hp'][str(actor)])
    return tuple(action.after_store_state.travel['instance']['hp'][str(actor)])
