"""Pure ordered incoming effects; one caller-owned durable write.

Shield debit precedes God resurrection. Every stage keeps its own old resource
snapshot, validates before the Store write, and commits after that write but
before live powers change. No I/O, game calls or independent damage authority.
"""
from dataclasses import dataclass
from collections.abc import Mapping

POLICY='offline-ordered-owned-incoming-effects-v1'

def _integer(value,name):
    if type(value)is not int or not 0<=value<2**31:raise ValueError('Invalid incoming '+name)
    return value

def _powers(values):
    if not isinstance(values,Mapping):raise ValueError('Incoming powers mapping required')
    result={}
    for index,pair in values.items():
        if type(index)is not int or not 0<=index<15 or not isinstance(pair,(tuple,list))or len(pair)!=2:
            raise ValueError('Incoming power index/shape')
        current,maximum=pair;_integer(current,'current');_integer(maximum,'maximum')
        if current>maximum:raise ValueError('Incoming current exceeds maximum')
        result[index]=(current,maximum)
    if 0 not in result or result[0][1]<1:raise ValueError('Incoming authoritative HP required')
    return result

def _freeze(values):return tuple((i,*pair)for i,pair in sorted(values.items()))
def _thaw(values):return {i:(current,maximum)for i,current,maximum in values}

@dataclass(frozen=True)
class Stage:
    controller:object
    transition:object
    before:tuple

@dataclass(frozen=True)
class Incoming:
    scope:tuple
    event_id:str
    before:tuple
    after:tuple
    stages:tuple
    packets:tuple
    original_damage:int
    damage_remaining:int
    feedback_damage:int
    policy:str=POLICY
    @property
    def hp_after(self):return _thaw(self.after)[0]
    @property
    def killed(self):return self.hp_after[0]==0
    def power_changes(self):
        original=_thaw(self.before)
        return {i:pair for i,pair in _thaw(self.after).items()if original.get(i)!=pair}

def quote(scope,event_id,damage,powers,controllers=(),*,controller_scopes=None,action_read=None):
    if not isinstance(scope,tuple)or len(scope)!=4:raise ValueError('Owned actor/map/scene/instance scope required')
    if type(event_id)is not str or not 1<=len(event_id)<=256:raise ValueError('Bounded incoming event identity required')
    _integer(damage,'damage');original=_powers(powers)
    if original[0][0]<=0:raise ValueError('Incoming event cannot resurrect an already-dead actor')
    if action_read is not None:
        from native_career_action_defense import validate as validate_action
        from native_wudu_bianfu import BianfuShield
        from native_shenbing_combat import ShenbingCombat
        validate_action(action_read,scope)
    stages=[];packets=[];working=dict(original);remaining=damage;feedback=damage
    for controller in controllers:
        if controller is None:continue
        before=dict(working)
        current_scope=controller_scopes.get(controller,scope) if controller_scopes is not None else scope
        action_args={'action_read':action_read}if action_read is not None and type(controller)in(BianfuShield,ShenbingCombat)else{}
        transition=controller.quote_damage(current_scope,event_id,remaining,before,expected_hp=before[0],**action_args)
        after_damage=transition.damage_remaining;_integer(after_damage,'remaining damage')
        if after_damage>remaining:raise ValueError('Defensive effect increased incoming damage')
        changes=transition.power_changes()
        for index,pair in _powers({0:before[0],**changes}).items():
            if index not in before:raise ValueError('Defensive effect introduced unknown pool')
            if pair[1]!=before[index][1]:raise ValueError('Defensive effect changed a resource maximum')
        if any(type(packet)is not bytes for packet in transition.packets):raise ValueError('Incoming packet encoding required before commit')
        controller.validate(transition,before)
        working.update(changes);remaining=after_damage
        stage_feedback=getattr(transition,'feedback_damage',None)
        feedback=remaining if stage_feedback is None else _integer(stage_feedback,'feedback damage')
        if feedback>damage:raise ValueError('Incoming feedback exceeds original damage')
        packets.extend(transition.packets);stages.append(Stage(controller,transition,_freeze(before)))
    current,maximum=working[0];working[0]=(max(0,current-remaining),maximum)
    return Incoming(scope,event_id,_freeze(original),_freeze(working),tuple(stages),tuple(packets),damage,remaining,feedback)

def validate(plan,scope,current_powers):
    if not isinstance(plan,Incoming)or plan.policy!=POLICY or plan.scope!=scope:raise ValueError('Incoming scope/plan changed')
    if _freeze(_powers(current_powers))!=plan.before:raise ValueError('Incoming resources changed before durable commit')
    for stage in plan.stages:stage.controller.validate(stage.transition,_thaw(stage.before))

def committed(plan):
    """Call on the same socket owner ONLY after its successful Store commit."""
    if not isinstance(plan,Incoming):raise ValueError('Incoming plan required')
    for stage in plan.stages:stage.controller.commit(stage.transition,_thaw(stage.before))
    return plan.power_changes()
