"""原切磋关系内的真人目标副本；不把玩家放进NPC表。"""
from dataclasses import dataclass
import copy
from native_player_combat_relation import Relation


@dataclass(frozen=True)
class PlayerTarget:
    registry:object
    relation:Relation
    snapshot:object
    actor:int
    generation:int
    before:dict
    physical:tuple
    wire:tuple


def selected(registry,actor):
    service=getattr(registry.owner.c,'player_combat',None)
    if service is None:return None
    relation=service.relation_for(actor)
    if relation is None:return None
    relation.service.validate(relation,service.lease)
    snapshot=(relation.target_snapshot if actor==relation.target.actor else relation.source_snapshot
              if actor==relation.source.actor else None)
    if snapshot is None or actor==registry.controller.actor:return None
    p=snapshot.context['powers'];position=tuple(snapshot.context['position'])
    before=dict(actor=actor,hp=tuple(p[0]),dingli=tuple(p[3]),enemy=True,visible=True,
        alive=p[0][0]>0,service=False,is_elite=False,is_boss=False,target_is_boss=False,
        map_id=snapshot.context['scope'][1],scene=snapshot.context['scope'][2],
        player_snapshot=snapshot.signature)
    return PlayerTarget(registry,relation,snapshot,actor,snapshot.entry_id,before,position,
                        tuple(snapshot.context['wire_position']))


def validate(target):
    if type(target)is not PlayerTarget:raise ValueError('原切磋真人目标凭据缺失')
    current=selected(target.registry,target.actor)
    if(current is None or current.relation is not target.relation or current.snapshot is not target.snapshot
       or current.before!=target.before or current.physical!=target.physical):
        raise ValueError('原切磋真人目标生命周期或资源已改变')
    return True


def reuse_for_plan(target,registry,actor):
    """Reuse a target already authenticated earlier in this synchronous plan."""
    from native_career_target_registry import Registry
    if(type(target)is not PlayerTarget or type(registry)is not Registry or target.actor!=actor
       or target.registry.owner is not registry.owner or target.registry.controller is not registry.controller
       or target.registry.scope!=registry.scope):
        raise ValueError('原切磋真人目标不属于当前技能规划')
    service=getattr(registry.owner.c,'player_combat',None)
    relation=target.relation
    if(service is None or relation.service is not service.manager.relations
       or service.relation_for(actor)is not relation):
        raise ValueError('原切磋真人目标关系已改变')
    snapshot=(relation.target_snapshot if actor==relation.target.actor else
              relation.source_snapshot if actor==relation.source.actor else None)
    if snapshot is not target.snapshot:raise ValueError('原切磋真人目标快照已改变')
    relation.service.validate(relation,service.lease,check_snapshots=False)
    return target


def is_player(target):return type(target)is PlayerTarget


def project_facts(target,facts):
    if not is_player(target):return facts
    out=dict(facts);out.update(target_is_player=True,target_is_boss=False,target_is_head=False,
        target_is_elite=False,target_count=1,target_player_count=1,player_target_count=1)
    out.setdefault('fact_origins',{})['target_generation']='signed real peer Entry lifetime; original duel counterpart grant'
    out['fact_origins']['target_is_player']='actual Registry player lease and signed owner snapshot'
    out['target_powers']=copy.deepcopy(target.snapshot.context['powers'])
    return out
