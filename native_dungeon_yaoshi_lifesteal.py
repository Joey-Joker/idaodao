"""药师吸血并入原来袭Store；职业反击先结算，死亡首领不回血。"""
from dataclasses import dataclass,replace
import copy
from native_combat_effect_pipeline import Incoming
from native_dungeon_packets import build_unit_powers
from native_shenbing_combat import Defense,ShenbingCombat

_SEAL=object()


@dataclass(frozen=True)
class Heal:
    seal:object
    owner:object
    event:object
    boss:object
    scope:tuple
    before:tuple
    staged:tuple
    after:tuple
    incoming:object
    damage:int
    receipt:str
    packet:bytes


def damage_taken(incoming):
    if type(incoming)is not Incoming:raise ValueError('药师吸血须使用完整来袭结算')
    powers={i:(v,m)for i,v,m in incoming.before}
    for stage in incoming.stages:
        if type(stage.controller)is ShenbingCombat and type(stage.transition)is Defense and stage.transition.revived:
            hp=next(v for i,v,m in stage.before if i==0)
            return min(hp,incoming.feedback_damage)
        powers.update(stage.transition.power_changes())
    return min(powers[0][0],incoming.damage_remaining)


def validate(heal,owner):
    if type(heal)is not Heal or heal.seal is not _SEAL or heal.owner is not owner:raise ValueError('药师吸血提案来源不符')
    event=heal.event;m=event.controller
    if owner.boss is not heal.boss or owner.document_mechanics is not m:raise ValueError('药师吸血首领已变化')
    if (owner.mall.actor,owner.context['map_id'],owner.scene,owner.instance)!=heal.scope:raise ValueError('药师吸血场景已变化')
    if tuple(heal.boss['hp'])!=heal.before:raise ValueError('药师吸血原生命已变化')
    event.validate()
    if heal.incoming.scope!=heal.scope or heal.incoming.original_damage!=event.damage or heal.damage!=damage_taken(heal.incoming)or heal.receipt!=event.receipt:
        raise ValueError('药师吸血必须对应本次实际扣血')
    if heal.after!=(min(heal.staged[1],heal.staged[0]+heal.damage),heal.staged[1])or heal.staged[0]<=0:raise ValueError('药师吸血生命提案不符')


def prepare(owner,event,incoming,transition,proposed,*,death_owner_prepared=()):
    from native_dungeon_yaoshi import YaoshiHit
    if type(event)is not YaoshiHit or event.kind!='drain':return incoming,transition,proposed,None
    event.validate();boss=owner.boss;actor=boss['actor'];ctx=proposed.travel['instance'];hp=tuple(ctx['hp'][str(actor)])
    if actor in ctx['dead']or hp[0]<=0:return incoming,transition,proposed,None
    damage=damage_taken(incoming)
    if not damage or hp[0]==hp[1]:return incoming,transition,proposed,None
    scope=(owner.mall.actor,owner.context['map_id'],owner.scene,owner.instance)
    if incoming.scope!=scope or event.receipt not in ctx['casts']:raise ValueError('药师吸血须与本次来袭凭据同事务')
    after=(min(hp[1],hp[0]+damage),hp[1])
    heal=Heal(_SEAL,owner,event,boss,scope,tuple(boss['hp']),hp,after,incoming,damage,event.receipt,
        build_unit_powers(actor,hp=after))
    validate(heal,owner)
    proposed=copy.deepcopy(proposed);proposed.travel['instance']['hp'][str(actor)]=list(heal.after)
    if transition is not None:
        original=transition;transition=transition.controller.precompose_yaoshi_lifesteal(transition,heal)
        incoming=replace(incoming,stages=tuple(replace(s,transition=transition)if s.transition is original else s for s in incoming.stages))
        transition.controller.action_owner.validate_store_draft(transition.effects,proposed,death_owner_prepared=death_owner_prepared)
    return incoming,transition,proposed,heal


def installed(heal):
    if heal is None:return []
    if type(heal)is not Heal or heal.seal is not _SEAL:raise ValueError('药师吸血提交提案不符')
    r=heal.owner;ctx=r.context
    if r.boss is not heal.boss or (r.mall.actor,ctx['map_id'],r.scene,r.instance)!=heal.scope:raise ValueError('药师吸血安装场景不符')
    if heal.receipt not in ctx['casts']or heal.boss['actor']in ctx['dead']or tuple(ctx['hp'][str(heal.boss['actor'])])!=heal.after:
        raise ValueError('药师吸血尚未完整提交')
    heal.boss['hp']=heal.after
    return [heal.packet]
