"""话本机制的角色速度来源，共用原DA3及角色Store。"""
from dataclasses import dataclass,replace
import copy,hashlib,re

_SEAL=object()


class SourceChanged(ValueError):pass


@dataclass(frozen=True)
class Frame:
    token:str
    scope:tuple
    boss:int
    frost:int
    multiplier:float


@dataclass(frozen=True)
class QuwuyiFrame:
    token:str
    scope:tuple
    boss:int
    slow:int
    multiplier:float


@dataclass(frozen=True)
class JiuchiFrame:
    token:str
    scope:tuple
    boss:int
    slow:int
    multiplier:float


@dataclass(frozen=True)
class CongLongFrame:
    token:str
    scope:tuple
    boss:int
    until_ms:int
    multiplier:float
    addition:int


@dataclass(frozen=True)
class WanMistFrame:
    token:str
    scope:tuple
    boss:int
    dose:int
    multiplier:float


@dataclass(frozen=True)
class GaoJarFrame:
    token:str
    scope:tuple
    boss:int
    slow:int
    multiplier:float


@dataclass(frozen=True)
class Source:
    seal:object
    owner:object
    mechanic:object
    frame:Frame
    signature:str


@dataclass(frozen=True)
class Override:
    seal:object
    source:Source
    store:object
    after:Frame
    receipt:str
    signature:str


def _signature(p):
    value=(id(p.owner),id(p.mechanic),p.frame)if type(p)is Source else(p.source.signature,id(p.store),p.after,p.receipt)
    return hashlib.sha256(repr(value).encode('utf8')).hexdigest()


def _scope(owner):return(owner.mall.actor,owner.context['map_id'],owner.scene,owner.instance)


def _frame(owner,mechanic,frost=None):
    from native_dungeon_gaolaoda import GaoLaoda
    if type(mechanic) is GaoLaoda:
        from native_dungeon_gaolaoda_coins import JAR_WALK
        coins=mechanic.coins
        slow=coins.slow if frost is None else frost
        if type(slow) is not int or slow not in (0,1) or coins.scope!=_scope(owner):
            raise SourceChanged('高老大酒坛减速来源不符')
        return GaoJarFrame(coins.token,coins.scope,id(owner.boss),slow,JAR_WALK if slow else 1.)
    from native_dungeon_wanrentu import WanRenTu
    if type(mechanic) is WanRenTu:
        from native_dungeon_wanrentu_mist import PULSES, multiplier
        mist=mechanic.mist
        dose=mist.dose if frost is None else frost
        if type(dose) is not int or not 0<=dose<=PULSES or mist.scope()!=_scope(owner):
            raise SourceChanged('万人屠酒雾速度来源不符')
        return WanMistFrame(mist.token,mist.scope(),id(owner.boss),dose,multiplier(dose))
    from native_dungeon_conglongxuan import CongLongXuan, rules
    if type(mechanic) is CongLongXuan:
        row = mechanic.speed_frame(frost)
        if (set(row) != {'token','scope','boss','until_ms','multiplier','addition'}
                or row['scope'] != _scope(owner) or row['boss'] != id(owner.boss)
                or row['token'] != mechanic.token or not re.fullmatch('[0-9a-f]{32}',row['token'])
                or type(row['until_ms']) is not int or row['until_ms'] < 0 or row['multiplier'] != 1.
                or row['addition'] != (rules()['water_speed_add'] if row['until_ms'] else 0)):
            raise SourceChanged('从龙玄原水减速来源不符')
        return CongLongFrame(**row)
    from native_dungeon_quwuyi import Quwuyi
    from native_dungeon_jiuchi import Jiuchi
    if type(mechanic)is Jiuchi:
        row=mechanic.speed_frame()if frost is None else mechanic.speed_frame(frost)
        if(type(row)is not dict or set(row)!={'token','scope','boss','slow','multiplier'}
           or type(row['token'])is not str or not re.fullmatch('[0-9a-f]{32}',row['token'])
           or type(row['scope'])is not tuple or row['scope']!=_scope(owner)
           or row['boss']!=id(owner.boss)or row['token']!=mechanic.token
           or type(row['slow'])is not int or row['slow']not in(0,1)
           or row['multiplier']!=(mechanic.rules['worlds']['water']['slow_factor']if row['slow']else 1.)
           or frost is not None and row['slow']!=frost):
            raise SourceChanged('久蚩水圈速度快照与当前角色/首领不符')
        return JiuchiFrame(**row)
    if type(mechanic)is Quwuyi:
        row=mechanic.speed_frame()if frost is None else mechanic.speed_frame(frost)
        if(type(row)is not dict or set(row)!={'token','scope','boss','slow','multiplier'}
           or type(row['token'])is not str or not re.fullmatch('[0-9a-f]{32}',row['token'])
           or type(row['scope'])is not tuple or row['scope']!=_scope(owner)
           or row['boss']!=id(owner.boss)or row['token']!=mechanic.token
           or type(row['slow'])is not int or row['slow']not in(0,1)
           or row['multiplier']!=(.5 if row['slow']else 1.)
           or frost is not None and row['slow']!=frost):
            raise SourceChanged('曲无忆玄武速度快照与当前角色/首领不符')
        return QuwuyiFrame(**row)
    row=mechanic.speed_frame()if frost is None else mechanic.speed_frame(frost)
    if(type(row)is not dict or set(row)!={'token','scope','boss','frost','multiplier'}
       or type(row['token'])is not str or not re.fullmatch('[0-9a-f]{32}',row['token'])
       or type(row['scope'])is not tuple or row['scope']!=_scope(owner)
       or row['boss']!=id(owner.boss)or row['token']!=mechanic.token
       or type(row['frost'])is not int or not 0<=row['frost']<2**31
       or type(row['multiplier'])not in(int,float)or row['multiplier']!=max(.5,1-.04*row['frost'])):
        raise SourceChanged('江山冻伤速度快照与当前角色/首领不符')
    if frost is not None and row['frost']!=frost:raise SourceChanged('冻伤速度提案层数不符')
    return Frame(**row)


def source(owner,*,ending_jiuchi=False,preparing_override=False):
    context=getattr(owner,'context',None);boss=getattr(owner,'boss',None)
    if not context or boss is None:return None
    from native_dungeon_jiangshan import Jiangshan
    from native_dungeon_conglongxuan import CongLongXuan
    from native_dungeon_quwuyi import Quwuyi
    from native_dungeon_jiuchi import Jiuchi
    from native_dungeon_wanrentu import BOSSES as WANRENTU_BOSSES, WanRenTu
    from native_dungeon_gaolaoda import BOSSES as GAO_BOSSES, GaoLaoda
    expected=(GaoLaoda if context['map_id']in GAO_BOSSES and boss['row']['template_id']==GAO_BOSSES[context['map_id']] else
              WanRenTu if context['map_id']in WANRENTU_BOSSES and boss['row']['template_id']==WANRENTU_BOSSES[context['map_id']] else
              CongLongXuan if context['map_id']in(11626,11627)and boss['row']['boss_id']==1 else
              Jiangshan if context['map_id']in(10530,10531)and boss['row']['boss_id']==1 else
              Quwuyi if context['map_id']in(11602,11603)and boss['row']['boss_id']==3 else
              Jiuchi if context['map_id']in(11608,11609)and boss['row']['boss_id']==3 else None)
    if expected is None:return None
    mechanic=owner.document_mechanics
    if type(mechanic)is not expected or mechanic.r is not owner or mechanic.boss is not boss:return None
    if not preparing_override:
        if expected is GaoLaoda and not mechanic.coins.slow:return None
        if expected is WanRenTu and not mechanic.mist.dose:return None
    if not mechanic.active():
        if not(ending_jiuchi and expected is Jiuchi and not mechanic.closed
               and mechanic.bound_scope==_scope(owner)and owner.active()and mechanic.water_inside
               and(owner.store.state.powers[0][0]<=0 or context['hp'][str(boss['actor'])][0]<=0)):
            return None
    value=Source(_SEAL,owner,mechanic,_frame(owner,mechanic),'')
    return replace(value,signature=_signature(value))


def prepare_override(owner,after_frost,receipt):
    # 死亡后的旧水圈投影仅可在同owner/scope/首领生命期清零，不可再加减速。
    before=source(owner,ending_jiuchi=type(after_frost)is int and after_frost==0,preparing_override=True)
    if before is None:raise SourceChanged('话本速度变更需要当前已绑定机制')
    if type(receipt)is not str or not 1<=len(receipt)<=128 or receipt in owner.context['casts']:
        raise SourceChanged('冻伤速度需要未提交的本轮事件凭据')
    after=_frame(owner,before.mechanic,after_frost)
    value=Override(_SEAL,before,owner.store.state,after,receipt,'')
    return replace(value,signature=_signature(value))


def bind(owner,override=None):
    if override is None:return source(owner)
    if type(override)is not Override or override.seal is not _SEAL or override.signature!=_signature(override):
        raise SourceChanged('需要封装的江山冻伤速度提案')
    validate(override,owner)
    return override


def frame(value):return value.after if type(value)is Override else value.frame


def validate(value,owner,*,store_draft=None,after_store=False):
    if value is None:
        if source(owner)is not None:raise SourceChanged('江山速度来源在本次事务内出现')
        return
    override=type(value)is Override
    if type(value)not in(Source,Override)or value.seal is not _SEAL or value.signature!=_signature(value):
        raise SourceChanged('江山速度提案已改变')
    current=value.source if override else value
    if(current.seal is not _SEAL or current.signature!=_signature(current)or current.owner is not owner
       or owner.document_mechanics is not current.mechanic or owner.boss is not current.mechanic.boss
       or id(owner.boss)!=current.frame.boss or not owner.active()or _scope(owner)!=current.frame.scope):
        raise SourceChanged('江山速度来源或场景已变化')
    expected=value.after if override and after_store else current.frame
    # 致死命中后机制active可为False；已提交事件仍按同一生命期安装。
    if _frame(owner,current.mechanic)!=expected:raise SourceChanged('江山冻伤层数未按本次事务提交')
    if override:
        from native_dungeon_conglongxuan import rules as clx_rules
        if type(current.frame) is WanMistFrame:
            expected_after=_frame(owner,current.mechanic,value.after.dose)
        elif type(current.frame) is GaoJarFrame:
            expected_after=_frame(owner,current.mechanic,value.after.slow)
        else:
            expected_after=(replace(current.frame,until_ms=value.after.until_ms,addition=clx_rules()['water_speed_add']if value.after.until_ms else 0)
                            if type(current.frame)is CongLongFrame else
                            replace(current.frame,slow=value.after.slow,multiplier=current.mechanic.rules['worlds']['water']['slow_factor']if value.after.slow else 1.)
                            if type(current.frame)is JiuchiFrame else
                            replace(current.frame,slow=value.after.slow,multiplier=.5 if value.after.slow else 1.)
                            if type(current.frame)is QuwuyiFrame else
                            replace(current.frame,frost=value.after.frost,multiplier=max(.5,1-.04*value.after.frost)))
        if value.after!=expected_after:
            raise SourceChanged('冻伤提案不能改变来源身份')
        if after_store:
            if owner.store.state is value.store:raise SourceChanged('冻伤速度尚未写入角色Store')
        elif owner.store.state is not value.store:raise SourceChanged('冻伤速度原Store已变化')
        if store_draft is not None and value.receipt not in store_draft.travel['instance']['casts']:
            raise SourceChanged('最终Store缺少冻伤速度事件凭据')


def reconcile(owner):
    """机制已清冻伤、尚未卸载当前场景时，单Store重算保留职业加速。"""
    if not owner.active():return []
    entry=getattr(owner.c.active[0],'entry_skills',None)
    if entry is None or entry.state is None:return []
    scope=_scope(owner)
    if entry.scope!=scope:return []
    sample=owner._sample()
    if sample is None:
        owner.emit('career_speed_unexecuted',reason='清理冻伤时缺少当前角色位置');return []
    from native_career_speed_runtime import prepare,validate as validate_speed,installed,Unavailable
    draft=copy.deepcopy(owner.store.state)
    proposal=prepare(owner,entry,entry.state,dict(scope=scope,position=sample[0],now=entry.clock()),draft)
    if proposal is None:return []
    if isinstance(proposal,Unavailable):return installed(owner,entry,proposal,())[0]
    if proposal.state==entry.state and not proposal.packets:return []
    validate_speed(proposal);owner._commit(draft)
    return installed(owner,entry,proposal,())[0]
