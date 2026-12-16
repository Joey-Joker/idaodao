"""真实owner的连续护盾/潜龙防御草稿，可接原职业事件窗口。

每击复用原有防御算法与原一击pipeline，依次读取前击资源和QLS状态。
不复制Entry/owner，不替换真实clock，不写盘。原owner单Store成功后统一安装。
原窗口可把职业阶段、破盾副作用及破军周期统一封存安装；机关权限、
普通招式/伙伴/队友来源与最终死亡清理仍由后续原完整调度接入。
"""
from dataclasses import asdict,dataclass,is_dataclass
import copy,hashlib,json,math
from native_combat_effect_pipeline import quote,_powers,_freeze,_thaw,validate as validate_incoming
from native_career_mechanic_state import profile_fingerprint
from native_career_target_registry import bind
from native_shenbing_combat import ShenbingCombat,Defense,_progress_key
from native_shenbing_combat_runtime import runtime_part,replace_part
from native_wudu_bianfu import BianfuShield,Transition as ShieldTransition,LIFETIME_MS


def _number(value,label):
    if type(value)not in(int,float)or not math.isfinite(value)or value<0:raise ValueError('连续防御时刻无效：'+label)
    return value


def _json(value):
    if type(value)is bytes:return dict(packet_hex=value.hex())
    if is_dataclass(value):return asdict(value)
    raise TypeError(type(value).__name__)


@dataclass(frozen=True)
class _Step:
    sequence:object
    kind:str
    at:float
    wall_at:float|None
    shield_state:object
    qls_runtime:object

    def quote_damage(self,scope,event_id,damage,powers,*,expected_hp):
        s=self.sequence
        if self.kind in('shield','poll'):
            if self.shield_state.instance and self.at<self.shield_state.until-LIFETIME_MS/1000:
                raise ValueError('历史来袭早于当前护盾开盾，须先完成真实动作时间排序')
            if self.kind=='poll':
                if damage!=0:raise ValueError('护盾周期不能伪装来袭伤害')
                plan=self.poll_quote(powers)
                if plan is None:raise ValueError('护盾周期在本事件没有原报价')
                return plan
            return s.shield._quote_damage_at(scope,event_id,damage,powers,expected_hp=expected_hp,state=self.shield_state,at=self.at)
        raw=s.god.qls._quote_damage_at(scope,event_id,damage,powers,expected_hp=expected_hp,runtime=self.qls_runtime,at=self.wall_at)
        return Defense(raw,s.progress)

    def poll_quote(self,powers):
        s=self.sequence
        expired=s.shield._quote_expire_at(state=self.shield_state,at=self.at)
        if expired is not None:return expired
        from native_dungeon_healing import from_context
        return s.shield._quote_periodic_at(s.scope,powers,expected_hp=powers[0],
            received_heal=lambda amount:from_context(s.healing_context,amount),state=self.shield_state,at=self.at)

    def validate(self,plan,powers):
        s=self.sequence
        if self.kind in('shield','poll'):
            if(type(plan)is not ShieldTransition or plan.owner is not s.shield._owner
               or plan.before!=self.shield_state or plan.at!=self.at):raise ValueError('连续防御护盾草稿不属于本owner/前击状态')
            for index,current,maximum in plan.expected_powers:
                if tuple(powers[index])!=(current,maximum):raise ValueError('连续防御护盾资源链断裂')
        else:
            if type(plan)is not Defense or plan.expected_progress!=s.progress:raise ValueError('连续防御神兵来源改变')
            s.god.qls._validate_against(plan.transition,powers,self.qls_runtime)
        return True

    def commit(self,plan,powers):
        raise ValueError('连续防御只能在单Store成功后整体安装，不可逐击commit')


class DefenseSequence:
    def __init__(self,owner,entry,context,*,history=None,window=None):
        self.owner=owner;self.entry=entry;self.context=copy.deepcopy(context)
        self.registry=bind(owner,entry,context);self.scope=self.registry.scope
        self.store=owner.store;self.before_store=self.store.state
        self.effect=owner.c.active[1].bag.effect_handler
        self.effect_before=copy.deepcopy(self.effect.powers)
        actual=dict(self.effect_before);actual.update(self.before_store.powers)
        self.before_powers=_freeze(_powers(actual))
        if _freeze(_powers(context['powers']))!=self.before_powers:raise ValueError('连续防御须使用真实原资源')
        self.working=_thaw(self.before_powers)
        self.entry_before=copy.deepcopy(entry.state);self.entry_lifetime=(entry.scope,entry.generation,entry.serial)
        self.profile=profile_fingerprint(entry.profile)
        self.god=owner.c.shenbing_combat
        if type(self.god)is not ShenbingCombat or self.god.store is not self.store or self.god.actor!=entry.actor:
            raise ValueError('连续防御须绑定本角色原神兵Store桥')
        self.god._scope(self.scope);self.god._assert_saved(self.god.qls.runtime)
        self.progress=_progress_key(self.before_store.shenbing);self.policy=self.god.qls.policy
        self.runtime_policy=self.god.qls._runtime_policy
        self.qls_before=self.god.qls.runtime;self.qls_working=self.qls_before
        self.shield=entry.bianfu_controller
        if self.shield is not None and(type(self.shield)is not BianfuShield or self.shield.actor!=entry.actor):
            raise ValueError('连续防御须绑定本Entry原护盾')
        self.shield_before=None if self.shield is None else self.shield.state
        self.shield_working=self.shield_before
        self.shield_seen=None if self.shield is None else tuple(self.shield._seen)
        self.shield_serial=None if self.shield is None else self.shield._serial
        # 不混用两类时钟。批次用实际成对读数作LOCAL线性映射，QLS持久化仍为墙上时间。
        self.observed_mono=_number(entry.clock(),'monotonic')
        self.observed_wall=_number(self.god.qls.clock(),'wall')
        self.clock_pair=(self.observed_mono,self.observed_wall)if window is None else window.clock_pair
        from native_dungeon_healing import facts
        self.healing_context=facts(owner,dict(scope=self.scope))
        self.events=[];self.auxiliary=[];self.ids=set();self.last_at=None;self.sealed=None;self.installed=False
        self.history=history;self.window=window
        if history is not None:
            from npc_position_history import Batch
            from npc_terrain import TerrainBridge
            if type(history)is not Batch or type(owner.terrain)is not TerrainBridge:
                raise ValueError('连续防御历史必须来自原位置桥')
            self.history_owner=owner.terrain.player_history
            if self.history_owner is None:raise ValueError('连续防御缺少本场位置历史')
        self._validate_live()

    def _validate_live(self,*,committed_store=None):
        current=bind(self.owner,self.entry,self.context)
        if current.scope!=self.scope or current.service_ids!=self.registry.service_ids:raise ValueError('连续防御角色/场景代际已变化')
        if self.owner.store is not self.store or self.owner.c.active[1].bag.effect_handler is not self.effect:
            raise ValueError('连续防御Store或资源owner已更换')
        if self.store.state is not(self.before_store if committed_store is None else committed_store):raise ValueError('连续防御原Store已改变')
        if self.effect.powers!=self.effect_before:raise ValueError('连续防御真实资源已改变')
        if(self.entry.state!=self.entry_before or(self.entry.scope,self.entry.generation,self.entry.serial)!=self.entry_lifetime
           or profile_fingerprint(self.entry.profile)!=self.profile):raise ValueError('连续防御原职业状态已改变')
        if(self.owner.c.shenbing_combat is not self.god or self.god.qls.runtime!=self.qls_before
           or self.god.qls.policy!=self.policy or self.god.qls._runtime_policy!=self.runtime_policy
           or _progress_key(self.store.state.shenbing)!=self.progress):raise ValueError('连续防御神兵状态或进度已改变')
        self.god._scope(self.scope)
        if self.entry.bianfu_controller is not self.shield:raise ValueError('连续防御护盾owner已改变')
        if self.shield is not None:
            if(self.shield.state!=self.shield_before or tuple(self.shield._seen)!=self.shield_seen
               or self.shield._serial!=self.shield_serial):raise ValueError('连续防御护盾状态或凭据已改变')
        self.god._assert_saved(self.qls_before if committed_store is None else self.qls_working)
        if committed_store is None:
            from native_dungeon_healing import facts
            if facts(self.owner,dict(scope=self.scope))!=self.healing_context:
                raise ValueError('连续防御原受治疗来源已改变')
        if self.history is not None:
            h=self.history_owner
            if(self.owner.terrain.player_history is not h or h.pending is not self.history
               or h.cursor is not self.history.before or h.scope!=(self.scope[2],str(self.scope[0]),self.scope[1])
               or self.history.after.epoch!=h.epoch):raise ValueError('连续防御历史窗口或场景代际已变化')

    def position_at(self,at):
        if self.history is not None:return self.history.position_at(round(at*1_000_000_000))['physical']
        if at!=self.observed_mono:raise ValueError('历史破盾须有原位置桥已准备窗口，不能用当前站位回填')
        return self.context['position']

    def validate_pending(self,incoming):
        self._validate_live()
        if incoming.scope!=self.scope or incoming.before!=_freeze(self.working):raise ValueError('连续防御当前事件资源基线不符')
        for stage in incoming.stages:
            step=stage.controller
            if self.window is not None and step is incoming.stages[0].controller and type(step)is not _Step:
                if step.event_read.window is not self.window:raise ValueError('连续防御职业来源不属于同一窗口')
                continue
            if(type(step)is not _Step or step.sequence is not self or step.shield_state!=self.shield_working
               or step.qls_runtime!=self.qls_working):raise ValueError('连续防御事件不是本批当前步骤')
        validate_incoming(incoming,self.scope,self.working)

    def quote_window(self,window,event_id,damage,*,at,career=None,poll=False):
        if self.window is not window:raise ValueError('连续防御不属于原职业窗口')
        self._admit(event_id,at)
        if _freeze(window.working_powers)!=_freeze(self.working):raise ValueError('职业/尾链工作资源未统一')
        if poll:
            if self.working[0][0]<=0:raise ValueError('倒地不能继续周期回血')
            if self.shield is None:return None
            step=_Step(self,'poll',at,None,self.shield_working,self.qls_working)
            if step.poll_quote(self.working)is None:return None
            return quote(self.scope,event_id,0,self.working,(step,))
        from native_career_incoming import Controller
        if type(career)is not Controller or career.event_read.window is not window or career.event_read.at!=at:
            raise ValueError('职业阶段须由本窗口同一事件时刻签发')
        wall=_number(self.clock_pair[1]+at-self.clock_pair[0],'mapped wall')
        if(self.policy is not None and self.qls_before.events and wall<self.qls_before.ready_at-self.policy.cooldown_seconds):
            raise ValueError('历史来袭早于当前神兵复活状态，须先完成真实动作时间排序')
        steps=[career]
        if self.shield is not None:steps.append(_Step(self,'shield',at,wall,self.shield_working,self.qls_working))
        steps.append(_Step(self,'qls',at,wall,self.shield_working,self.qls_working))
        return quote(self.scope,event_id,damage,self.working,steps)

    def accept_window(self,window,incoming,auxiliary):
        if self.window is not window:raise ValueError('连续防御窗口已改变')
        self.validate_pending(incoming)
        if auxiliary and self.auxiliary:raise ValueError('同批原护盾只能破盾或过期一次')
        for stage in incoming.stages:
            if type(stage.controller)is not _Step:continue
            if stage.controller.kind in('shield','poll'):self.shield_working=stage.transition.after
            else:self.qls_working=stage.transition.transition.next_runtime
        self.working=_thaw(incoming.after);self.events.append(incoming);self.auxiliary.extend(auxiliary)
        self.ids.add(incoming.event_id);self.last_at=next(s.controller.at for s in incoming.stages if type(s.controller)is _Step)

    def append(self,event_id,damage,*,at):
        if self.window is not None:raise ValueError('绑定职业窗口的尾链不能独立追加或提交')
        return self._append(event_id,damage,at=at,kind='shield')

    def _admit(self,event_id,at):
        if self.sealed is not None or self.installed:raise ValueError('连续防御批次已封存')
        self._validate_live();_number(at,'event')
        if at>self.observed_mono or self.last_at is not None and at<self.last_at:raise ValueError('连续防御事件未被实际时刻覆盖或发生逆序')
        if type(event_id)is not str or not 1<=len(event_id)<=256:raise ValueError('连续防御须有原事件身份')
        if event_id in self.ids:raise ValueError('连续防御事件重复')

    def append_poll(self,event_id,*,at):
        """仅处理一次实际owner轮询；原规则不回放/补发错过的破军跳数。"""
        if self.window is not None:raise ValueError('绑定职业窗口的尾链不能独立追加或提交')
        self._admit(event_id,at)
        if self.working[0][0]<=0:raise ValueError('倒地后的原清理须合入最终死亡事务，不能再进行周期回血')
        plan=None if self.shield is None else _Step(self,'poll',at,None,self.shield_working,self.qls_working).poll_quote(self.working)
        if plan is None:
            self.ids.add(event_id);self.last_at=at
            return None
        return self._append(event_id,0,at=at,kind='poll')

    def _append(self,event_id,damage,*,at,kind):
        self._admit(event_id,at)
        mapped_wall=self.observed_wall+at-self.observed_mono
        wall_at=None if kind=='poll'else _number(mapped_wall,'mapped wall')
        if(self.policy is not None and self.qls_before.events and mapped_wall<self.qls_before.ready_at-self.policy.cooldown_seconds):
            raise ValueError('历史来袭早于当前神兵复活状态，须先完成真实动作时间排序')
        steps=[]
        if self.shield is not None:steps.append(_Step(self,kind,at,wall_at,self.shield_working,self.qls_working))
        if kind!='poll':steps.append(_Step(self,'qls',at,wall_at,self.shield_working,self.qls_working))
        incoming=quote(self.scope,event_id,damage,self.working,steps)
        import native_bianfu_local_bridge as bridge
        auxiliary=bridge.prepare_sequence_incoming(self,incoming)if self.shield is not None else ()
        if auxiliary and self.auxiliary:raise ValueError('同批原护盾只能破盾或过期一次')
        # 原一击pipeline全部报价成功后才推进本批草稿，失败不消费前一击结果。
        for stage in incoming.stages:
            if stage.controller.kind in('shield','poll'):self.shield_working=stage.transition.after
            else:self.qls_working=stage.transition.transition.next_runtime
        self.working=_thaw(incoming.after);self.events.append(incoming);self.auxiliary.extend(auxiliary)
        self.ids.add(event_id);self.last_at=at
        return incoming

    def _fingerprint(self):
        rows=[]
        for incoming in self.events:
            stages=[]
            for stage in incoming.stages:
                step=stage.controller;t=stage.transition
                if type(step)is not _Step:
                    from native_career_incoming import _fingerprint
                    stages.append(dict(kind='career',controller=id(step),transition=_fingerprint(t)))
                    continue
                raw={k:v for k,v in vars(t).items()if k!='owner'}if step.kind in('shield','poll')else vars(t)
                stages.append(dict(kind=step.kind,at=step.at,wall_at=step.wall_at,before=stage.before,transition=raw))
            rows.append(dict(scope=incoming.scope,event_id=incoming.event_id,before=incoming.before,after=incoming.after,
                original=incoming.original_damage,remaining=incoming.damage_remaining,feedback=incoming.feedback_damage,
                packets=incoming.packets,stages=stages))
        from native_career_action_owner import _bianfu_fingerprint
        payload=dict(scope=self.scope,observed=(self.observed_mono,self.observed_wall),before=self.before_powers,
            after=self.working,shield=self.shield_working,qls=self.qls_working,rows=rows,
            auxiliary=[_bianfu_fingerprint(p)for p in self.auxiliary],healing=self.healing_context,ids=sorted(self.ids),last_at=self.last_at)
        return hashlib.sha256(json.dumps(payload,default=_json,sort_keys=True,allow_nan=False).encode()).hexdigest()

    @property
    def controls(self):
        return tuple(stage.transition for event in self.events for stage in event.stages
            if type(stage.controller)is _Step and stage.controller.kind in('shield','poll')and stage.transition.control)

    def _check_chain(self,*,replayed=None):
        from native_bianfu_effects import effects_for_transition
        if replayed is not None and(self.window is None or set(replayed)!={p.event_id for p in self.events}):
            raise ValueError('原防御共享回放须覆盖本职业窗口全部事件')
        powers=self.before_powers;shield=self.shield_before;qls=self.qls_before;last=None;ids=set();auxiliary=[]
        for incoming in self.events:
            if incoming.before!=powers or incoming.scope!=self.scope or incoming.event_id in ids:
                raise ValueError('连续防御事件/资源前后链不连续')
            all_steps=tuple(stage.controller for stage in incoming.stages)
            steps=tuple(s for s in all_steps if type(s)is _Step)
            kinds=tuple(step.kind for step in steps)
            if kinds not in((('shield','qls'),('poll',))if self.shield is not None else(('qls',),)):
                raise ValueError('连续防御原阶段顺序被改变')
            at=steps[0].at
            if self.window is not None:
                from native_career_incoming import Controller
                career=tuple(s for s in all_steps if type(s)is not _Step)
                if kinds==('poll',):
                    if career or incoming.original_damage!=0:raise ValueError('纯周期不能伪装职业或普通伤害')
                elif(len(career)!=1 or type(all_steps[0])is not Controller or all_steps[0]is not career[0]
                     or career[0].event_read.window is not self.window or career[0].event_read.at!=at):
                    raise ValueError('完整职业→原护盾→原神兵阶段顺序被改变')
            if at>self.observed_mono or last is not None and at<last:raise ValueError('连续防御封存时刻链不连续')
            for step in steps:
                expected_wall=None if step.kind=='poll'else self.clock_pair[1]+at-self.clock_pair[0]
                if(step.sequence is not self or step.at!=at or step.wall_at!=expected_wall
                   or step.shield_state!=shield or step.qls_runtime!=qls):raise ValueError('连续防御步骤未继承原前击状态')
            replay=(quote(self.scope,incoming.event_id,incoming.original_damage,_thaw(powers),all_steps)
                    if replayed is None else replayed[incoming.event_id])
            if self.window is None and replay!=incoming:
                raise ValueError('连续防御结果与原算法重新报价不一致')
            if self.window is not None:
                if(incoming.after!=replay.after or incoming.packets!=replay.packets
                   or (incoming.damage_remaining,incoming.feedback_damage)!=(replay.damage_remaining,replay.feedback_damage)):
                    raise ValueError('完整职业防御结果与原算法重新报价不一致')
                for a,b in zip(incoming.stages,replay.stages):
                    if type(a.controller)is _Step and (a.before!=b.before or a.transition!=b.transition):
                        raise ValueError('原盾/神兵逐击阶段被修改')
            for stage in incoming.stages:
                if type(stage.controller)is not _Step:continue
                if stage.controller.kind in('shield','poll'):
                    shield=stage.transition.after;bundle=effects_for_transition(stage.transition)
                    if any(bundle[k]for k in('native_buffs','remove_native_buffs','speed','remove_speed','threat','controls')):
                        auxiliary.append(stage.transition)
                else:qls=stage.transition.transition.next_runtime
            powers=incoming.after;last=at;ids.add(incoming.event_id)
        if(powers!=_freeze(self.working)or shield!=self.shield_working or qls!=self.qls_working
           or [p.transition for p in self.auxiliary]!=auxiliary):raise ValueError('连续防御终值或原破盾副作用未闭合')

    def seal(self):
        if self.window is not None:raise ValueError('绑定职业窗口的尾链只能共同封存')
        if self.sealed is not None or not self.events:raise ValueError('连续防御须完整报价且只封存一次')
        self._validate_live();self._check_chain();self.sealed=self._fingerprint()
        return self.proposed_state()

    def _runtime(self,events=None):
        last=next((stage.transition.transition for event in reversed(self.events if events is None else events)for stage in reversed(event.stages)
            if type(stage.controller)is _Step and stage.controller.kind=='qls'),None)
        if last is None:return copy.deepcopy(self.before_store.shenbing_runtime)
        if last.next_runtime==self.qls_before and not self.before_store.shenbing_runtime:return {}
        raw=self.god.qls.dump_runtime(last)
        if self.god._use_envelope(self.before_store):
            return replace_part(self.before_store.shenbing_runtime,'qls',raw,actor=self.entry.actor,
                expected=runtime_part(self.before_store.shenbing_runtime,'qls',actor=self.entry.actor))
        return raw

    def proposed_state(self):
        if self.sealed is None:raise ValueError('连续防御尚未封存')
        draft=copy.deepcopy(self.before_store)
        draft.powers.update({i:p for i,p in self.working.items()if i in draft.powers})
        draft.shenbing_runtime=self._runtime();self.validate(draft)
        return draft

    def validate(self,draft,*,after_store=False):
        if self.installed or self.sealed is None or self._fingerprint()!=self.sealed:raise ValueError('连续防御封存结果被修改或重复安装')
        self._validate_live(committed_store=draft if after_store else None)
        import native_bianfu_local_bridge as bridge
        for prepared in self.auxiliary:bridge.validate(prepared,prepared.before_powers,shield=False)
        for plan in self.events:validate_incoming(plan,self.scope,_thaw(plan.before))
        if(draft.powers!={i:self.working[i]for i in self.before_store.powers}
           or draft.shenbing_runtime!=self._runtime()):raise ValueError('连续防御资源或神兵状态未与单Store提案一致')
        return True

    def install_after_store(self,draft):
        if self.window is not None:raise ValueError('绑定职业窗口的尾链只能共同安装')
        self.validate(draft,after_store=True)
        self._install_runtime()
        import native_bianfu_local_bridge as bridge
        for prepared in self.auxiliary:bridge.committed(prepared,prepared.before_powers)
        before=_thaw(self.before_powers);changes={i:p for i,p in self.working.items()if p!=before[i]}
        self.effect.powers.update(changes);self.installed=True
        packets=[]
        for incoming in self.events:
            packets.extend(incoming.packets)
            for prepared in self.auxiliary:
                if any(stage.transition is prepared.transition for stage in incoming.stages):packets.extend(prepared.packets)
        return tuple(packets)

    def _install_runtime(self,*,terminal=None):
        if self.shield is not None:
            self.shield.state=self.shield_working if terminal is None else terminal.after
            for incoming in self.events:
                for stage in incoming.stages:
                    if type(stage.controller)is _Step and stage.controller.kind in('shield','poll'):self.shield._seen[stage.transition.key]=True
            if terminal is not None:self.shield._seen[terminal.key]=True
            while len(self.shield._seen)>256:self.shield._seen.popitem(last=False)
            self.shield._serial=max(self.shield._serial,self.shield.state.instance)
        self.god.qls.runtime=self.qls_working
