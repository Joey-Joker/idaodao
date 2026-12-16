"""阿筑金扇：真实已投掷飞行→LOCAL固定报价→原stage_hits/death/reward。

不借用职业技能授权，也不直接写目标HP。唯一HP与奖励变更由既有
native_dungeon_units.stage_hits产生；调用者负责将本提案顺序并入窗口。
"""
from dataclasses import dataclass,replace
import copy,hashlib,pickle,time

_SEAL=object()
LOCAL_DAMAGE=500000
ORIGINAL_VISUAL_SKILL=233352


def _hash(value):return hashlib.sha256(pickle.dumps(value,protocol=5)).hexdigest()


@dataclass(frozen=True)
class Source:
    seal:object
    window:object
    event:object
    view:object
    flight:dict
    death_at:int
    signature:str

    def __deepcopy__(self,memo):return self
    @property
    def receipt(self):return 'azhu-gold:'+self.event.identity
    def digest(self):
        return _hash((self.window.scope,self.window.before,self.event,self.view.signature,self.flight,self.death_at))
    def validate(self):
        from native_dungeon_azhu import Event
        from native_dungeon_azhu_window import Window
        w=self.window
        if(type(w)is not Window or self.seal is not _SEAL or self.digest()!=self.signature
           or type(self.event)is not Event or self.event.kind!='gold' or self.event.damage!=LOCAL_DAMAGE
           or not any(item is self.event for item in w.timeline.events)):
            raise ValueError('金扇来源不是原阿筑时间轴的固定到达事件')
        w.validate();self.view.validate(w.read.entry)
        matches=[row for row in w.before['flights']if row['id']==self.event.identity]
        if(matches!=[self.flight]or self.flight['due']!=self.event.at
           or self.view.window is not w.read or self.view.at!=w.at(self.event)
           or self.view.position!=self.event.position or self.view.powers[0][0]<=0):
            raise ValueError('金扇到达不属于原已提交飞行/当前历史事件')
        slot=self.view.store.travel['instance']['mechanics']['state']
        if slot['generation']!=w.before['generation']or slot['epoch']!=w.before['epoch']or slot['closed']or slot['paused']:
            raise ValueError('金扇遭遇已关闭或换代')
        if any(row['id']==self.event.identity for key in('gold','tokens','flights')for row in slot[key]):
            raise ValueError('金扇到达前尚未消费原飞行或实体重复')
        if self.receipt in self.view.store.travel['instance']['casts']:raise ValueError('金扇到达已提交')
        return self


@dataclass(frozen=True)
class Proposal:
    seal:object
    source:Source
    action:object
    quote:dict
    death_receipts:tuple
    rng_before:tuple
    rng_after:tuple
    signature:str

    def __deepcopy__(self,memo):return self
    @property
    def event_id(self):return self.source.receipt
    def digest(self):
        return _hash((self.source.signature,self.action.payload_sha256,self.quote,self.death_receipts,self.rng_before,self.rng_after))
    def validate(self):
        import native_career_action_owner as actions
        if self.seal is not _SEAL or self.digest()!=self.signature:raise ValueError('金扇原结算提案被修改')
        self.source.validate();actions.validate(self.action,cooldowns=self.action.owner.cooldowns)
        actions.validate_store_draft(self.action,self.action.after_store_state,death_owner_prepared=self.death_receipts)
        return self


def prepare(window,event,context,*,rng_state=None):
    """仅供正在处理该真实gold yield的Window调用；不写Store/Entry。"""
    from native_career_event_read import get
    view=get(window.read.entry,context)
    if(view is None or view.window is not window.read or view.revision!=window.read.revision
       or not window.timeline.events or window.timeline.events[-1]is not event):
        raise ValueError('金扇须由当前原时间轴yield及事件视图发行')
    flights=[row for row in window.before['flights']if row['id']==event.identity]
    if len(flights)!=1:raise ValueError('金扇缺少原已提交飞行')
    source=Source(_SEAL,window,event,view,copy.deepcopy(flights[0]),int(time.time()),'')
    source=replace(source,signature=source.digest());source.validate()
    return _prepare(source,window.mechanic.r.rng.getstate()if rng_state is None else rng_state)


def _prepare(source,rng_state):
    from native_career_event_read import KEY
    from native_career_target_registry import selected
    from native_dungeon_units import stage_hits
    from native_dungeon_packets import build_unit_powers
    import native_career_action_owner as actions
    source.validate();w=source.window;r=w.mechanic.r;e=w.read.entry;view=source.view
    context=dict(w.read.context,scope=view.scope,position=view.position,powers=view.powers,now=view.at,
        root=0,flow=0,event_id=source.receipt,store_draft=copy.deepcopy(view.store),
        _career_allocator_start=view.serial,_career_initial_cooldowns=view.cooldowns,**{KEY:view})
    base=actions.prepare_actions(r,e,[],view.state,context,cooldowns=r.cooldowns)
    if base.quotes or base.death_requests or base.external_wudu or base.jiuchi is not None:
        raise ValueError('金扇原空动作提案含其他未组合结算')
    target=selected(base.registry,w.mechanic.boss['actor'])
    if target.node is not w.mechanic.boss:raise ValueError('金扇目标不是本场原首领')
    node=copy.deepcopy(target.before);hp=tuple(view.store.travel['instance']['hp'][str(target.actor)])
    dp=(view.store.travel['instance']['mechanics']['state']['dp'],w.mechanic.spec['max_dp'])
    if hp[0]<=0 or tuple(node['hp'])!=hp:raise ValueError('金扇原首领HP池与历史目标不连续')
    damage=min(hp[0],LOCAL_DAMAGE);after_hp=(hp[0]-damage,hp[1])
    plan=dict(policy='LOCAL-azhu-gold-fixed-500000-v1',original_server_formula=False,
        caster=e.actor,target=target.actor,skill_id=ORIGINAL_VISUAL_SKILL,expected_hp=hp,new_hp=after_hp,
        expected_dingli=dp,new_dingli=dp,damage=damage,dingli_damage=0,killed=after_hp[0]==0,
        non_damaging=False,derived_event=True,trigger_recursive=False,hp_only=True,
        hits=[dict(skill_id=ORIGINAL_VISUAL_SKILL,hit=True,blocked=False,critical=False,
            damage=damage,new_hp=after_hp[0],new_dingli=dp[0],dingli_damage=0)],
        notes=['原233352直接伤害为0；500000是离线金扇规则，非原技能系数'])
    quote=dict(context=dict(owner=e.actor,map_id=view.scope[1],scene=view.scope[2]),receipt=source.receipt,
        target=target.actor,generation=target.generation,template_id=node['row']['template_id'],
        expected_position=target.physical,damage_plan=plan,
        death_token=f'{view.scope[2]}:{target.actor}:{target.generation}'if plan['killed']else None,
        resources_consumed=False,rewards=None,derived_event=True)
    draft=copy.deepcopy(base.after_store_state);rng=copy.deepcopy(r.rng);rng.setstate(rng_state)
    # 此原入口执行HP compare-and-set、死亡簿和原奖励抽取；本模块不写HP字典。
    deaths=stage_hits(r,draft,(quote,),rng,death_at=source.death_at)
    draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[source.receipt])[-256:]
    node.update(hp=after_hp,dingli=dp,aggro=True)
    death_requests=(()if not deaths else(dict(receipt=source.receipt,target=target.actor,generation=target.generation,
        private=True,shared=False,quote=quote,requires_existing_death_owner=True),))
    action=replace(base,after_store_state=draft,targets=(target,),private_nodes=((target.actor,node),),
        quotes=(quote,),death_requests=death_requests,rng_before=r.rng.getstate(),rng_after=rng.getstate(),
        packets=(*base.packets,build_unit_powers(target.actor,hp=after_hp,dingli=dp)),
        applied=(*base.applied,dict(kind='azhu_gold',target=target.actor,receipt=source.receipt,
            damage=damage,policy=plan['policy'])),payload_sha256='')
    action=replace(action,payload_sha256=actions._fingerprint(action))
    result=Proposal(_SEAL,source,action,quote,(source.receipt,)if deaths else(),rng_state,rng.getstate(),'')
    result=replace(result,signature=result.digest());result.validate();return result


def replay(proposal):
    """同原时间轴事件、原视图、原RNG和捕获时间重算原HP/death/reward。"""
    proposal.validate();result=_prepare(proposal.source,proposal.rng_before)
    if result.signature!=proposal.signature:raise ValueError('金扇原HP/死亡/奖励重放不一致')
    return result
