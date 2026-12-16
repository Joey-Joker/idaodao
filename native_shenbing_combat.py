"""Coordinator/Store bridge for pure QLS defense; owns no durable write.

State.shenbing is always the progress source. State.shenbing_runtime persists
with incoming HP in the caller's ONE Store transaction. Profile synchronization
and scene reentry never initialize a new free resurrection cooldown.
"""
from dataclasses import dataclass
import copy,json,time
from native_shenbing_advanced_qls import (QlsController,QlsRuntime,QlsRejected,
    QlsTransition,load_qls_policy,validate_runtime,_scope)
from native_combat_effect_pipeline import Incoming,validate as validate_incoming
from native_purchase_store import copy_store_draft
from native_shenbing_combat_runtime import runtime_part,replace_part,SCHEMA as RUNTIME_SCHEMA
from shenbing_state import validate_progress

_DEFAULT=object()

def _progress_key(progress):
    validate_progress(progress)
    return json.dumps(progress,sort_keys=True,separators=(',',':'),allow_nan=False)

@dataclass(frozen=True)
class Defense:
    transition:QlsTransition
    expected_progress:str
    @property
    def damage_remaining(self):return self.transition.damage_remaining
    @property
    def packets(self):return self.transition.packets
    @property
    def feedback_damage(self):return self.transition.feedback_damage
    @property
    def after_state(self):return self.transition.after_state
    @property
    def revived(self):return self.transition.revived
    @property
    def reason(self):return self.transition.reason
    def power_changes(self):return self.transition.power_changes()

class ShenbingCombat:
    def __init__(self,actor,store,*,scope_provider=None,policy=_DEFAULT,clock=time.time,runtime_envelope=None):
        if getattr(store,'actor',None)!=actor:raise QlsRejected('qls_store_actor')
        if scope_provider is not None and not callable(scope_provider):raise QlsRejected('qls_scope_provider')
        if runtime_envelope is not None and type(runtime_envelope)is not bool:raise QlsRejected('qls_runtime_envelope_mode')
        self.actor=actor;self.store=store;self.scope_provider=scope_provider;self.runtime_envelope=runtime_envelope
        policy=load_qls_policy()if policy is _DEFAULT else policy
        saved=runtime_part(store.state.shenbing_runtime,'qls',actor=actor)
        self.qls=QlsController(actor,lambda:self.store.state.shenbing,
            policy=policy,runtime=copy.deepcopy(saved)if saved else None,clock=clock)
        self._assert_saved(self.qls.runtime)

    def _saved(self,state=None):
        state=self.store.state if state is None else state
        value=runtime_part(state.shenbing_runtime,'qls',actor=self.actor)
        return validate_runtime(value,actor=self.actor,policy=self.qls.policy)if value else QlsRuntime()

    def _assert_saved(self,expected):
        if self._saved()!=expected:raise QlsRejected('qls_store_runtime_out_of_sync')

    def _use_envelope(self,state):
        # Never flatten an existing wrapper and erase Rose. A running old
        # controller also follows the upgraded owner schema after replacement.
        if state.shenbing_runtime.get('schema')==RUNTIME_SCHEMA:return True
        if self.runtime_envelope is not None:return self.runtime_envelope
        from native_purchase_store import VERSION
        return VERSION>=22

    def _scope(self,scope):
        scope=_scope(scope,self.actor)
        if self.scope_provider is not None and self.scope_provider()!=scope:raise QlsRejected('qls_not_current_scene_scope')
        return scope

    def can_defend(self,scope,*,action_read=None):
        """Require full incoming before HP clamp only when QLS can affect it."""
        try:scope=self._scope(scope)
        except QlsRejected:return False
        self._assert_saved(self.qls.runtime)
        if action_read is not None:
            from native_career_action_defense import at
            now=at(action_read,self,scope)
        progress=self.store.state.shenbing;validate_progress(progress)
        row=progress['rows'].get(15)
        if self.qls.policy is None or not row or row['level']<8 or not progress['qls_enabled']or self.store.state.powers[0][0]<=0:return False
        if action_read is None:now=self.qls.clock()
        runtime=self.qls.runtime
        return now>=runtime.ready_at or(runtime.scope==scope and now<runtime.invulnerable_until)

    def quote_damage(self,scope,event_id,damage,powers,expected_hp=None,*,action_read=None):
        scope=self._scope(scope);self._assert_saved(self.qls.runtime)
        key=_progress_key(self.store.state.shenbing)
        if action_read is not None:
            from native_career_action_defense import at
            transition=self.qls._quote_damage_at(scope,event_id,damage,powers,expected_hp=expected_hp,
                runtime=self.qls.runtime,at=at(action_read,self,scope))
        else:transition=self.qls.quote_damage(scope,event_id,damage,powers,expected_hp=expected_hp)
        return Defense(transition,key)

    def validate(self,plan,oldpowers):
        if type(plan)is not Defense:raise QlsRejected('qls_bridge_transition')
        self._scope(plan.transition.scope)
        if _progress_key(self.store.state.shenbing)!=plan.expected_progress:raise QlsRejected('qls_progress_changed_before_commit')
        return self.qls.validate(plan.transition,oldpowers)

    def after_state(self,incoming):
        """Extract this bridge's next QLS state from an ordered Incoming plan."""
        if type(incoming)is not Incoming:raise QlsRejected('qls_incoming_required')
        stages=[stage for stage in incoming.stages if stage.controller is self]
        if len(stages)!=1:raise QlsRejected('qls_incoming_stage_required')
        plan=stages[0].transition
        if type(plan)is not Defense:raise QlsRejected('qls_bridge_transition')
        return plan.after_state

    def replace_state(self,state,incoming):
        """Clone HP/MP+runtime proposal; parent validates and writes it once."""
        if state is not self.store.state:raise QlsRejected('qls_authoritative_store_state_required')
        powers={i:(current,maximum)for i,current,maximum in incoming.before}
        powers.update(state.powers)
        validate_incoming(incoming,incoming.scope,powers)
        after=self.after_state(incoming)
        stage=next(s for s in incoming.stages if s.controller is self)
        self._assert_saved(stage.transition.transition.expected_runtime)
        proposed=copy_store_draft(state)
        for index,pair in incoming.power_changes().items():
            if index in proposed.powers:proposed.powers[index]=pair
        raw=stage.transition.transition
        if raw.next_runtime!=raw.expected_runtime or proposed.shenbing_runtime:
            if self._use_envelope(proposed):
                previous=runtime_part(proposed.shenbing_runtime,'qls',actor=self.actor)
                proposed.shenbing_runtime=replace_part(proposed.shenbing_runtime,'qls',after,
                    actor=self.actor,expected=previous)
            else:proposed.shenbing_runtime=after
        return proposed

    def commit(self,plan,retained_oldpowers):
        """Pipeline callback; refuses changing runtime before durable Store save."""
        self.validate(plan,retained_oldpowers)
        raw=plan.transition
        if self._saved()!=raw.next_runtime:raise QlsRejected('qls_store_commit_required')
        for index,pair in raw.power_changes().items():
            if tuple(self.store.state.powers.get(index,()))!=pair:raise QlsRejected('qls_store_hp_mp_commit_required')
        self.qls.commit(raw,retained_oldpowers)
    committed=commit

def bind(coordinator,*,policy=_DEFAULT,clock=time.time):
    """Bind once after role/Store creation; safe to call again on profile sync."""
    mall=coordinator.active[2];store=mall.store;actor=mall.actor
    existing=getattr(coordinator,'shenbing_combat',None)
    if type(existing)is ShenbingCombat and existing.actor==actor and existing.store is store:
        existing._assert_saved(existing.qls.runtime)
        return existing
    def current_scope():
        role=coordinator.role;npcs=coordinator.npcs
        if role is None or role.get('actor_id')!=actor or npcs is None:return None
        instance=store.state.travel.get('instance')
        if instance and(instance.get('map_id')!=npcs.map_id or instance.get('phase')not in('active','complete')):return None
        return(actor,npcs.map_id,npcs.scene,instance['id']if instance else 0)
    controller=ShenbingCombat(actor,store,scope_provider=current_scope,policy=policy,clock=clock)
    coordinator.shenbing_combat=controller
    return controller
