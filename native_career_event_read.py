"""原owner捕获后、同场位置覆盖的职业事件窗口。

窗口必须先于事件捕获，不能拿当前状态回填捕获前的历史。仅签发状态、
位置与已付费防御来源的认证事实；原来袭/ActionOwner封存职业批次，
唯一Store仍由调用方原owner写入，成功后一次安装。
"""
from dataclasses import dataclass,replace
from contextlib import contextmanager
import copy,hashlib,math,pickle
from native_career_mechanic_state import profile_fingerprint
from native_career_target_registry import bind
from native_combat_effect_pipeline import _powers,_thaw

_SEAL=object();KEY='_career_event_read'
_SERVICES=('puppet_bridge','career_image_owner','sister_owner','_career_changsheng_shadow_owner')
_MOTIONS=('_yihua_guiqu_motion','_xueyi_cleanse_motion','_wanxiang_retreat_motion')


def _hash(value):return hashlib.sha256(pickle.dumps(value,protocol=5)).hexdigest()


def _headers(owner,entry):
    casts={k:(id(v),copy.deepcopy({n:v.get(n)for n in('created','charged','entry_controller','entry_generation','entry_scope','request','wuhen_interruption')}))for k,v in owner.casts.items()}
    issued={k:(id(v),copy.deepcopy({n:v.get(n)for n in('root','flow','generation','valid','done','expires','cancel_reason')}))for k,v in entry.issued.items()}
    pending=entry.pending
    plan=(pending or{}).get('plan',{})
    return casts,issued,(id(pending),copy.deepcopy({k:plan.get(k)for k in('spell','flow','generation')}))


def _document(owner):
    value=getattr(owner,'document_control',None)
    return(value,value.active(),value.stagger_until,value.actor)if value is not None else(None,False,0,None)


def _team(owner):
    from native_solo_team import SoloTeam
    from native_raid_team import RaidTeam
    team=getattr(owner.c,'team',None)
    if team is None:return(None,(),())
    if type(team)is SoloTeam:return(id(team),(team.actor,team.nonce,team.team_id,team.team_type,team.entered),())
    if type(team)is not RaidTeam:raise ValueError('职业历史队伍须为原连接队伍owner')
    with team.registry.lock:
        membership=team.own_membership();room=team.registry.rooms.get(membership[0])
        value=(id(team),(id(team.registry),id(team.lease),team.detached,membership,copy.deepcopy(room)),team.registry.combat_peers(team.lease))
        from native_azhu_shared_admission import team_snapshot
        return team_snapshot(owner,team,value)


def _tracking(owner):
    from native_career_wudu_tracking import _tracker,_view
    source=_tracker(owner)
    return id(source),copy.deepcopy(_view(source))


@dataclass(frozen=True)
class EventRead:
    seal:object
    window:object
    ordinal:int
    at:float
    position:tuple
    state:dict
    powers:dict
    serial:int
    cooldowns:dict
    store:object
    revision:int
    targets:dict
    signature:str

    def __deepcopy__(self,memo):return self
    @property
    def scope(self):return self.window.scope
    def _digest(self):
        return _hash((self.at,self.position,self.state,self.powers,self.serial,self.cooldowns,self.store,self.revision,self.targets))
    def validate(self,entry):
        w=self.window
        if self.seal is not _SEAL or w.entry is not entry or w.frames.get(self.ordinal)is not self:
            raise ValueError('职业事件读取不属于原窗口/Entry')
        w.validate()
        if self.ordinal not in w._checked_frames and self._digest()!=self.signature:
            raise ValueError('职业事件只读草稿被修改')
        if w._preparing:w._checked_frames[self.ordinal]=self
        return self


def get(entry,context):
    value=context.get(KEY)
    if value is None:return None
    if type(value)is not EventRead:raise ValueError('职业事件读取须由原窗口签发')
    value.validate(entry)
    if(context.get('scope',value.scope)!=value.scope or context.get('now',value.at)!=value.at
       or tuple(context.get('position',value.position))!=value.position
       or _powers(context.get('powers',value.powers))!=value.powers):
        raise ValueError('职业事件上下文与原视图不符')
    return value


def values(entry,context):
    value=get(entry,context)
    if value is not None:return value.state,value.at,value.scope
    from native_leizang_stacks_read import get as stack_read
    stacked=stack_read(entry,context)
    if stacked is not None:return entry.state,stacked.at,stacked.scope
    from native_juezhi_event_read import get as juezhi_read
    juezhi=juezhi_read(entry,context)
    if juezhi is not None:return entry.state,juezhi.at,juezhi.scope
    from native_career_action_read import values as action_values
    return action_values(entry,context)


class EventReadWindow:
    def __init__(self,owner,entry,context,*,previous=None,relay=None):
        from npc_terrain import TerrainBridge
        if KEY in context:raise ValueError('不能从旧事件视图反向创建职业捕获窗口')
        self.owner=owner;self.entry=entry;self.context=copy.deepcopy(context);self._preparing=False;self._checked_frames={};self._preparation_token=None;self._preparation_checks=[]
        self.registry=bind(owner,entry,context);self.scope=self.registry.scope
        if not self.registry.private:raise ValueError('话本职业读取窗口要求原私有场景')
        self.terrain=owner.terrain
        if type(self.terrain)is not TerrainBridge or self.terrain.player_history is None:
            raise ValueError('职业读取窗口要求本场原位置历史')
        self.history=self.terrain.player_history;self.cursor=self.history.cursor;self.epoch=self.history.epoch
        if self.cursor is None or self.history.pending is not None:raise ValueError('须在新事件窗口到达前捕获职业状态')
        from native_career_action_read import get as action_read
        action=action_read(entry,context)
        self.since=entry.clock()if action is None else action.at
        self.clock_god=owner.c.shenbing_combat if action is None else action.clock_god
        self.clock_qls=self.clock_god.qls
        self.clock_pair=(entry.clock(),self.clock_qls.clock())if action is None else action.clock_pair
        if type(self.since)not in(int,float)or not math.isfinite(self.since)or self.since<0:raise ValueError('职业窗口捕获时刻无效')
        self.store=owner.store;self.before_store=self.store.state;self.store_sha=_hash(self.before_store)
        self.effect=owner.c.active[1].bag.effect_handler;self.before_effect=copy.deepcopy(self.effect.powers)
        actual=dict(self.before_effect);actual.update(self.before_store.powers)
        self.powers=_powers(actual)
        if _powers(context['powers'])!=self.powers:raise ValueError('职业窗口须捕获真实原资源')
        self.before_state=copy.deepcopy(entry.state);self.lifetime=(entry.scope,entry.generation,entry.serial)
        self.profile=profile_fingerprint(entry.profile);self.headers=_headers(owner,entry)
        from native_dungeon_units import rows
        self.targets={actor:(node,copy.deepcopy(node))for actor,node in rows(owner)}
        self.working_targets={actor:copy.deepcopy(node)for actor,node in rows(owner)}
        self.before_cooldowns=copy.deepcopy(owner.cooldowns)
        self.document=_document(owner)
        self.team=_team(owner);self.services=tuple(id(getattr(owner.c,name,None))for name in _SERVICES)
        from native_career_event_team_source import capture as capture_team_source
        self.team_source=capture_team_source(self)
        from native_career_event_puppet_source import capture as capture_puppet_source
        self.puppet_source=capture_puppet_source(self);self.puppet_result=None
        from native_career_event_sister_source import capture as capture_sister_source
        self.sister_source=capture_sister_source(self)
        self.motions=tuple(id(getattr(entry,name,None))for name in _MOTIONS)
        self.tracking=_tracking(owner)
        self.working_state=entry.fresh_state(self.scope);self.working_powers=copy.deepcopy(self.powers)
        self.working_store=copy.deepcopy(self.before_store);self.working_serial=entry.serial
        self.working_cooldowns=copy.deepcopy(self.before_cooldowns);self.events=[];self.steps=[];self.gold=[];self.death_receipts=();self.revision=0
        self.frames={};self.last_at=self.since;self.batch=None
        self.final=None;self.sealed=None;self.installed=False;self.defense=None;self.event_effects={}
        self.terminal=None;self.terminal_cleanup=None
        from native_career_lifecycle import runtime_stamp
        self.lifecycle_stamp=runtime_stamp(entry)
        self.committed_store=None;self.mechanism=None;self.empty_effects=None
        if relay is not None:
            from native_career_action_read import ActionRelay
            if type(relay)is not ActionRelay:raise ValueError('历史动作接力须由原边界owner签发')
            self.since=relay.validate(previous,owner,entry,context)/1_000_000_000;self.last_at=self.since
            self.clock_pair=relay.action.clock_pair
            self.clock_god=relay.action.clock_god;self.clock_qls=self.clock_god.qls
        elif previous is not None:self._continue(previous)
        self._clock_stamp=(self.clock_pair,id(self.clock_god),id(self.clock_qls))
        self.validate()

    def _continue(self,prior):
        from native_career_effects import window_install_state
        from native_career_event_puppet_source import continuation_headers,continue_from
        continue_from(self.puppet_source,prior.puppet_source)
        from native_career_event_sister_source import continue_from as continue_sister
        continue_sister(self.sister_source,prior.sister_source)
        """原已提交窗口可证明其后接收、尚未处理的历史，不拿当前状态倒填。"""
        if(type(prior)is not EventReadWindow or not prior.installed or prior.terminal is not None or prior.owner is not self.owner or prior.entry is not self.entry
           or prior.batch is None or self.cursor is not prior.batch.after or self.scope!=prior.scope
           or self.before_store is not prior.committed_store or prior._result_hash()!=prior.sealed
           or self.profile!=prior.profile or self.headers!=continuation_headers(prior) or self.before_effect!=prior.working_powers
           or self.before_state!=window_install_state(prior.final.primitive,prior.working_state) or self.entry.scope!=prior.scope
           or self.entry.generation!=prior.lifetime[1]or self.entry.serial!=prior.working_serial
           or self.before_cooldowns!=prior.working_cooldowns or self.team!=prior.team or self.services!=prior.services
           or self.motions!=prior.motions or self.tracking!=prior.tracking or self.document!=prior.document
           or set(self.targets)!=set(prior.targets)):
            raise ValueError('历史续窗须有未被其他动作改变的原成功Store/完整状态凭据')
        for actor,(node,before)in self.targets.items():
            if node is not prior.targets[actor][0]or before!=prior.working_targets[actor]:raise ValueError('历史续窗原目标已改变')
        if prior.defense is not None:
            d=prior.defense
            if(self.owner.c.shenbing_combat is not d.god or d.god.qls.runtime!=d.qls_working
               or self.entry.bianfu_controller is not d.shield or d.shield is not None and d.shield.state!=d.shield_working):
                raise ValueError('历史续窗原护盾/神兵来源已改变')
        self.since=self.cursor.received_ns/1_000_000_000;self.last_at=self.since
        self.clock_pair=prior.clock_pair
        self.clock_god=prior.clock_god;self.clock_qls=prior.clock_qls

    def prepare_cultivation_expiry_profile(self,action,profile,proposed):
        from native_cultivation_expiry_profile import prepare
        return prepare(self,action,profile,proposed)

    def validate(self,*,committed_store=None):
        if self._preparing:
            if committed_store is not None:raise ValueError('职业纯准备域不能写入或安装Store')
            return True
        current=bind(self.owner,self.entry,self.context)
        if((self.clock_pair,id(self.clock_god),id(self.clock_qls))!=self._clock_stamp
           or self.owner.c.shenbing_combat is not self.clock_god or self.clock_god.qls is not self.clock_qls):
            raise ValueError('职业历史配对时钟所属原神兵owner已变化')
        if current.scope!=self.scope or current.service_ids!=self.registry.service_ids:raise ValueError('职业读取窗口场景已变化')
        expected=self.before_store if committed_store is None else committed_store
        if(self.owner.store is not self.store or self.store.state is not expected or _hash(self.before_store)!=self.store_sha
           or self.owner.c.active[1].bag.effect_handler is not self.effect or self.effect.powers!=self.before_effect):
            raise ValueError('职业读取窗口原Store/资源已变化')
        actual=dict(self.before_effect);actual.update(self.before_store.powers)
        if _powers(actual)!=self.powers:raise ValueError('职业读取窗口捕获资源被修改')
        e=self.entry
        if(e.state!=self.before_state or(e.scope,e.generation,e.serial)!=self.lifetime
           or profile_fingerprint(e.profile)!=self.profile or _headers(self.owner,e)!=self.headers
           or self.owner.cooldowns!=self.before_cooldowns or _document(self.owner)!=self.document
           or _team(self.owner)!=self.team or tuple(id(getattr(self.owner.c,n,None))for n in _SERVICES)!=self.services
           or tuple(id(getattr(e,n,None))for n in _MOTIONS)!=self.motions
           or _tracking(self.owner)!=self.tracking):raise ValueError('职业读取窗口原状态/施法凭据已变化')
        from native_career_event_team_source import validate as validate_team_source
        validate_team_source(self.team_source)
        from native_career_event_puppet_source import validate as validate_puppet_source
        validate_puppet_source(self.puppet_source)
        from native_career_event_sister_source import validate as validate_sister_source
        validate_sister_source(self.sister_source)
        h=self.history
        if(self.owner.terrain is not self.terrain or self.terrain.player_history is not h or h.epoch!=self.epoch
           or h.cursor is not self.cursor or h.scope!=(self.scope[2],str(self.scope[0]),self.scope[1])):
            raise ValueError('职业读取窗口位置代际已变化')
        if self.batch is not None and h.pending is not self.batch:raise ValueError('职业读取窗口不再持有原位置批次')
        if self.defense is not None:self.defense._validate_live(committed_store=committed_store)
        if self.terminal is not None:
            from native_career_lifecycle import runtime_stamp
            if runtime_stamp(self.entry)!=self.lifecycle_stamp:raise ValueError('职业死亡窗口原生命周期凭据已变化')
        return True

    @contextmanager
    def preparation(self):
        """一个同步纯操作内复用读取；进出均复核原owner和使用过的视图。"""
        if self._preparing:raise ValueError('职业纯准备操作不能重入')
        self.validate();self._checked_frames={};self._preparation_checks=[];self._preparing=True;self._preparation_token=object()
        try:yield
        finally:
            self._preparing=False;self._preparation_token=None
            checked=self._checked_frames;checks=self._preparation_checks;self._checked_frames={};self._preparation_checks=[]
            self.validate()
            for ordinal,view in checked.items():
                if self.frames.get(ordinal)is not view or view._digest()!=view.signature:
                    raise ValueError('职业纯准备期间原事件视图被修改')
            for check in checks:check()

    def bind_history(self,batch):
        from npc_position_history import Batch
        self.validate()
        if self.batch is not None or type(batch)is not Batch or self.history.pending is not batch or batch.before is not self.cursor:
            raise ValueError('职业窗口须绑定本场唯一已准备位置批次')
        self.batch=batch
        from native_azhu_team_history import bind as bind_team_history
        bind_team_history(self.team_source,batch)

    def bind_defense(self):
        from native_incoming_defense_sequence import DefenseSequence
        self.validate()
        if self.defense is not None or self.batch is None or self.events:raise ValueError('须在原位置批次绑定后、首事件前接原防御尾链')
        self.defense=DefenseSequence(self.owner,self.entry,self.context,history=self.batch,window=self)
        return self.defense

    def frame(self,at):
        self.validate()
        if self.sealed is not None:raise ValueError('职业批次封存后不得追加事件')
        if self.terminal is not None or self.working_powers[0][0]==0:raise ValueError('职业窗口最终死亡后不得追加事件或复活')
        if self.batch is None or type(at)not in(int,float)or not math.isfinite(at):
            raise ValueError('职业事件时刻未覆盖或早于状态捕获')
        at_ns=round(at*1_000_000_000)
        if(at_ns<round(self.since*1_000_000_000)or at_ns<round(self.last_at*1_000_000_000)
           or at_ns>round(self.entry.clock()*1_000_000_000)):
            raise ValueError('职业事件时刻未覆盖或早于状态捕获')
        p=self.batch.position_at(at_ns)['physical']
        state=copy.deepcopy(self.working_state);powers=copy.deepcopy(self.working_powers)
        cooldowns=copy.deepcopy(self.working_cooldowns);store=copy.deepcopy(self.working_store)
        targets=copy.deepcopy(self.working_targets)
        number=len(self.frames)+1;signature=_hash((at,p,state,powers,self.working_serial,cooldowns,store,self.revision,targets))
        value=EventRead(_SEAL,self,number,at,p,state,powers,self.working_serial,cooldowns,store,self.revision,targets,signature)
        self.frames[number]=value;self.last_at=at
        return dict(self.context,scope=self.scope,position=p,powers=powers,now=at,**{KEY:value})

    def target(self,actor,node):
        self.validate();captured=self.targets.get(actor)
        if captured is None or captured[0]is not node or node!=captured[1]:raise ValueError('职业窗口目标在状态捕获后已变化')

    def document_controlled(self,actor,at):
        self.validate()
        return actor==self.entry.actor and self.document[1]and at<self.document[2]

    def admit_incoming_sources(self):
        self.validate()
        from native_career_event_team_source import admit as admit_team_source
        admit_team_source(self.team_source)
        if getattr(self.owner.c,'puppet_bridge',None)is not None:
            from native_career_event_puppet_source import admit as admit_puppet_source
            admit_puppet_source(self.puppet_source)
        if any(getattr(self.owner.c,name,None)is not None for name in _SERVICES if name not in('puppet_bridge','sister_owner')):
            raise ValueError('历史伙伴/分身来源尚须原生命周期批次，不能使用当前对象补历史')

    def evaluate(self,controller,event_id):
        """原环境来袭计算器逐次推进未提交状态；没有Store/Entry安装权限。"""
        from native_career_incoming import Controller
        from native_career_action_owner import ActionsProposal
        from native_combat_effect_pipeline import quote
        self.validate()
        if self.sealed is not None:raise ValueError('职业批次封存后不得追加事件')
        if self.terminal is not None or self.working_powers[0][0]==0:raise ValueError('职业窗口最终死亡后不得追加事件或复活')
        if type(controller)is not Controller or controller.owner is not self.owner or controller.entry is not self.entry:
            raise ValueError('职业窗口要求原owner/Entry来袭控制器')
        view=get(self.entry,controller.context)
        if(view is None or view.window is not self or view.revision!=self.revision
           or view.state!=self.working_state or view.powers!=self.working_powers
           or controller.attack_quote is None or controller.attack_quote.get('environmental')is not True):
            raise ValueError('职业窗口要求当前顺序状态的环境来袭报价')
        if any(p.event_id==event_id for p in self.events):raise ValueError('职业窗口来袭事件重复')
        damage=controller.attack_quote['incoming_damage']
        plan=(quote(self.scope,event_id,damage,self.working_powers,(controller,))if self.defense is None else
              self.defense.quote_window(self,event_id,damage,at=view.at,career=controller))
        plan,fx=self._compose_defense(plan,plan.stages[0].transition.effects)
        return self._accept(plan,fx,view)

    def _compose_defense(self,plan,fx,*,replay=False):
        if self.defense is None:return plan,fx
        import native_bianfu_local_bridge as bridge
        import native_career_action_owner as actions
        from native_career_incoming import Controller
        auxiliary=bridge.prepare_window_incoming(self,plan,fx,replay=replay)
        if not auxiliary:return plan,fx
        if type(plan.stages[0].controller)is Controller:
            c=plan.stages[0].controller;t=c.compose_event_auxiliary(plan.stages[0].transition,auxiliary)
            plan=replace(plan,stages=(replace(plan.stages[0],transition=t),*plan.stages[1:]));fx=t.effects
        else:
            for b in auxiliary:fx=actions.compose_event_bianfu(fx,b)
        return plan,fx

    def _poll_effects(self,view,event_id):
        import native_career_action_owner as actions
        context=dict(self.context,position=view.position,powers=view.powers,scope=self.scope,now=view.at,root=0,flow=0,
            event_id=event_id,store_draft=copy.deepcopy(view.store),_career_allocator_start=view.serial,
            _career_initial_cooldowns=view.cooldowns,**{KEY:view})
        return actions.prepare_actions(self.owner,self.entry,[],view.state,context,cooldowns=self.owner.cooldowns)

    def poll(self,event_id,*,at):
        self.admit_incoming_sources()
        if self.defense is None:raise ValueError('护盾周期须先绑定原防御尾链')
        self.defense._admit(event_id,at)
        context=self.frame(at);view=get(self.entry,context)
        plan=self.defense.quote_window(self,event_id,0,at=at,poll=True)
        if plan is None:
            self.defense.ids.add(event_id);self.defense.last_at=at
            return None
        plan,fx=self._compose_defense(plan,self._poll_effects(view,event_id))
        return self._accept(plan,fx,view)

    def replay_event(self,plan):
        from native_combat_effect_pipeline import quote,_thaw
        from native_career_incoming import Controller
        view,_=self.event_effects[plan.event_id]
        if type(plan.stages[0].controller)is not Controller and plan.stages[0].controller.kind!='poll':
            raise ValueError('缺少本窗口原职业阶段')
        replay=quote(self.scope,plan.event_id,plan.original_damage,_thaw(plan.before),tuple(s.controller for s in plan.stages))
        fx=(replay.stages[0].transition.effects if type(replay.stages[0].controller)is Controller
            else self._poll_effects(view,plan.event_id))
        return self._compose_defense(replay,fx,replay=True)

    def _accept(self,plan,fx,view):
        from native_career_action_owner import ActionsProposal
        if(type(fx)is not ActionsProposal or fx.owner is not self.owner or fx.quotes or fx.death_requests
           or fx.before_world is not None or fx.external_wudu or fx.jiuchi is not None):
            raise ValueError('职业窗口尚未合并派生伤害/外部生命周期事务')
        if self.defense is not None:self.defense.accept_window(self,plan,fx.event_bianfu)
        self.working_state=copy.deepcopy(fx.state);self.working_serial=fx.primitive.after_serial
        self.working_cooldowns.update(dict(fx.primitive.cooldown_after));self.working_powers=_thaw(plan.after)
        self.working_store=(copy.deepcopy(fx.after_store_state)if self.mechanism is None else self.mechanism.accept_store(fx.after_store_state))
        self.working_store.powers.update({i:v for i,v in self.working_powers.items()if i in self.working_store.powers})
        if self.defense is not None:self.working_store.shenbing_runtime=self.defense._runtime()
        self.working_targets.update({actor:copy.deepcopy(node)for actor,node in fx.private_nodes})
        for patch in fx.primitive.targets:
            self.working_targets[patch.target.actor].update(copy.deepcopy(patch.changes))
        self.events.append(plan);self.event_effects[plan.event_id]=(view,fx);self.revision+=1
        self.steps.append(plan)
        if self.working_powers[0][0]==0:self.terminal=(plan.event_id,view.at)
        return plan

    def accept_gold(self,proposal):
        from native_dungeon_azhu_gold import Proposal
        if type(proposal)is not Proposal or self.mechanism is not proposal.source.window or self.sealed is not None:
            raise ValueError('金扇结算须由本窗口原到达事件提出')
        self.validate();proposal.validate();view=proposal.source.view;fx=proposal.action
        if(self.terminal is not None or view.revision!=self.revision or view.state!=self.working_state
           or view.powers!=self.working_powers or vars(view.store)!=vars(self.working_store)):
            raise ValueError('金扇原逐步状态不连续')
        self.working_store=self.mechanism.accept_store(fx.after_store_state)
        self.working_state=copy.deepcopy(fx.state);self.working_serial=fx.primitive.after_serial
        self.working_cooldowns.update(dict(fx.primitive.cooldown_after))
        self.working_targets.update({actor:copy.deepcopy(node)for actor,node in fx.private_nodes})
        self.gold.append(proposal);self.steps.append(proposal);self.death_receipts+=proposal.death_receipts;self.revision+=1
        return proposal

    def _prepare_terminal(self,state,powers,serial,*,store=None):
        if self.terminal is None:
            if powers[0][0]==0:raise ValueError('职业最终死亡缺少原末击事实')
            return None
        last=self.events[-1];view=self.event_effects[last.event_id][0]
        if(self.defense is None or powers[0][0]!=0 or self.terminal!=(last.event_id,view.at)
           or last.hp_after[0]!=0 or any(p.hp_after[0]==0 for p in self.events[:-1])):
            raise ValueError('职业统一最终死亡须来自完整原防御链的唯一末击')
        import native_bianfu_local_bridge as bridge
        from native_career_lifecycle import prepare_revoke
        bianfu=bridge.prepare_window_terminal(self,state,powers,serial,view.at)
        lifecycle=prepare_revoke(self.entry,'dead',state=state if bianfu is None else bianfu.state_after,
                                 powers=powers,at=view.at,scope=self.scope)
        before_store=self.working_store if store is None else store
        from native_career_event_sister_source import prepare_terminal as prepare_sister_terminal
        sister=prepare_sister_terminal(self.sister_source,lifecycle['state'],before_store,last.event_id,view.at)
        if sister is not None:lifecycle['state']=copy.deepcopy(sister.state)
        return dict(before_state=copy.deepcopy(state),before_store=copy.deepcopy(before_store),
                    state=lifecycle['state'],lifecycle=lifecycle,bianfu=bianfu,sister=sister)

    @staticmethod
    def _terminal_digest(value):
        if value is None:return None
        from native_career_action_owner import _bianfu_fingerprint
        from native_career_sister_owner import _signature as sister_signature
        return _hash((value['before_state'],value['before_store'],value['state'],value['lifecycle'],
                      None if value['bianfu']is None else _bianfu_fingerprint(value['bianfu']),
                      None if value['sister']is None else(sister_signature(value['sister']),value['sister'].signature)))

    def _result_hash(self):
        from native_career_incoming import _fingerprint as transition_hash,Controller
        from native_career_action_owner import _fingerprint as action_hash
        from native_career_event_team_source import fingerprint as team_source_fingerprint
        from native_career_event_puppet_source import fingerprint as puppet_fingerprint
        from native_career_event_sister_source import fingerprint as sister_fingerprint
        return _hash((sister_fingerprint(self.sister_source),puppet_fingerprint(self.puppet_source,self.puppet_result),team_source_fingerprint(self.team_source),self.clock_pair,self.working_state,self.working_powers,self.working_targets,self.working_serial,
            self.working_cooldowns,self.working_store,action_hash(self.final),None if self.defense is None else self.defense._fingerprint(),
            self.terminal,self._terminal_digest(self.terminal_cleanup),None if self.mechanism is None else self.mechanism.fingerprint(),
            [(type(step).__name__,step.event_id)for step in self.steps],[(g.signature,g.digest())for g in self.gold],self.death_receipts,
            [(p.scope,p.event_id,p.before,p.after,p.original_damage,p.damage_remaining,p.feedback_damage,p.packets,
              id(p.stages[0].controller),self.event_effects[p.event_id][0]._digest(),
              transition_hash(p.stages[0].transition)if type(p.stages[0].controller)is Controller else None,
              action_hash(self.event_effects[p.event_id][1]))for p in self.events]))

    def seal(self):
        with self.preparation():return self._seal()

    def _seal(self):
        from native_career_action_owner import prepare_event_batch
        if self.sealed is not None or not self.events and self.mechanism is None:raise ValueError('职业事件须完整报价且只封存一次')
        if self.mechanism is not None:
            from native_dungeon_azhu_window import Window
            if type(self.mechanism)is not Window or self.mechanism.read is not self:raise ValueError('职业机制窗口须由原阿筑owner签发')
            if self.mechanism.fingerprint()!=self.mechanism.sealed:raise ValueError('阿筑完整事件记录尚未封存')
            if not self.steps:
                context=self.frame(self.batch.after.received_ns/1_000_000_000);view=get(self.entry,context)
                self.empty_effects=self._poll_effects(view,'azhu-empty:'+self.mechanism.before['generation']+':'+str(self.mechanism.before['serial']))
                self.working_state=copy.deepcopy(self.empty_effects.state);self.working_serial=self.empty_effects.primitive.after_serial
        # prepare_event_batch在同一同步纯操作中完整回放防御链，避免再重放一次。
        terminal=self._prepare_terminal(self.working_state,self.working_powers,self.working_serial)
        self.final=prepare_event_batch(self,terminal=terminal);self.terminal_cleanup=terminal
        self.working_state=copy.deepcopy(self.final.state);self.working_serial=self.final.primitive.after_serial
        self.working_store=copy.deepcopy(self.final.after_store_state)
        from native_career_event_puppet_source import prepare as prepare_puppet_result
        self.puppet_result=prepare_puppet_result(self.puppet_source,self.working_state,self.working_powers,self.last_at)
        self.sealed=self._result_hash()
        draft=copy.deepcopy(self.working_store);self.validate_result(draft)
        return draft

    def validate_result(self,draft,*,after_store=False):
        if self.installed or self.sealed is None or self._result_hash()!=self.sealed:
            raise ValueError('职业事件封存草稿被修改或已安装')
        self.validate(committed_store=draft if after_store else None)
        if vars(draft)!=vars(self.working_store):raise ValueError('职业事件最终Store草稿不符')
        from native_career_event_puppet_source import validate_result as validate_puppet_result
        validate_puppet_result(self.puppet_source,self.puppet_result,self.working_state,self.working_powers,self.last_at)
        if self.defense is not None:
            if self.defense.events!=self.events or self.defense.working!=self.working_powers or draft.shenbing_runtime!=self.defense._runtime():
                raise ValueError('职业与原盾/神兵事件、资源或存档终值不一致')
        for actor,(node,before)in self.targets.items():
            from native_dungeon_units import target
            if target(self.owner,actor)is not node or node!=before:raise ValueError('职业事件原目标已变化')
        if not after_store:
            from native_combat_effect_pipeline import validate as validate_incoming,_thaw
            import native_career_action_owner as actions
            for p in self.events:validate_incoming(p,self.scope,_thaw(p.before))
            if self.terminal_cleanup is not None:
                replay=self._prepare_terminal(self.terminal_cleanup['before_state'],self.working_powers,self.working_serial,
                                              store=self.terminal_cleanup['before_store'])
                if self._terminal_digest(replay)!=self._terminal_digest(self.terminal_cleanup):
                    raise ValueError('职业最终死亡清理与原生命周期回放不一致')
            for gold in self.gold:gold.validate()
            actions.validate(self.final,cooldowns=self.owner.cooldowns);actions.validate_store_draft(self.final,draft,death_owner_prepared=self.death_receipts)
        return True

    def install_after_store(self,draft):
        from collections import OrderedDict
        import native_career_action_owner as actions
        self.validate_result(draft,after_store=True)
        terminal_bianfu=None if self.terminal_cleanup is None else self.terminal_cleanup['bianfu']
        if self.defense is not None:
            self.defense._install_runtime(terminal=None if terminal_bianfu is None else terminal_bianfu.transition)
        result=actions.install_after_store(self.final,cooldowns=self.owner.cooldowns,committed_store=draft,death_owner_prepared=self.death_receipts)
        from native_career_event_team_source import install as install_team_source
        install_team_source(self.team_source,draft)
        from native_career_event_puppet_source import install as install_puppet_result
        install_puppet_result(self.puppet_source,self.puppet_result,draft)
        from native_career_event_sister_source import install as install_sister_result
        sister_packets=install_sister_result(self.sister_source,
            None if self.terminal_cleanup is None else self.terminal_cleanup['sister'],draft)
        receipts=getattr(self.entry,'_career_incoming_receipts',None)
        if receipts is None:receipts=OrderedDict();self.entry._career_incoming_receipts=receipts
        from native_career_incoming import Controller
        for p in self.events:
            if type(p.stages[0].controller)is Controller:
                t=p.stages[0].transition;receipts[t.receipt]=dict(token=t.token,installed=True)
        while len(receipts)>512:receipts.popitem(last=False)
        if self.defense is not None:
            import native_bianfu_local_bridge as bridge
            bridge.install_window_receipts(self,draft);self.defense.installed=True
        self.effect.powers.update(self.working_powers);self.installed=True;self.committed_store=draft
        packets=tuple(packet for p in self.events for packet in(*p.packets,*(packet for b in self.event_effects[p.event_id][1].event_bianfu for packet in b.packets)))
        packets+=tuple(packet for gold in self.gold for packet in gold.action.packets)+tuple(result.get('document_packets',()))
        packets+=tuple(sister_packets)
        if self.terminal_cleanup is not None:
            from native_career_lifecycle import install_revoke
            if terminal_bianfu is not None:
                packets+=terminal_bianfu.packets
                if terminal_bianfu.transition is not None:packets+=terminal_bianfu.transition.packets
            packets+=tuple(install_revoke(self.entry,'dead',self.terminal_cleanup['lifecycle']))
            self.entry.cancel('dead')
            packets+=tuple(self.owner._player_defeated())
        return dict(result,packets=packets)

