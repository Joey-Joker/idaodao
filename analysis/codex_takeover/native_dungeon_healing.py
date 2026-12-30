"""白花减疗、寒冰冻结和郡王府单挑禁疗。只缩放治疗量，不处理复活。"""
import copy

KEY='document_received_healing'
POLICY='offline-bailuzhou-white-received-healing-v1'
FROZEN='offline-yaoyue-frozen-v1'
DUEL='offline-night-palace-duel-v1'
RATIOS={POLICY:(7,10),FROZEN:(0,1),DUEL:(0,1)}


def source(owner):
    context=getattr(owner,'context',None)
    if not context:return None
    if context['map_id']==10899:
        from native_dungeon_nightpalace import NightPalace
        m=owner.document_mechanics
        if type(m) is not NightPalace or m.stage!=3 or not m.active() or not m.boss['aggro']:return None
        hp,maximum=owner.store.state.powers[0]
        if hp*10>maximum*3:return None
        return dict(policy=DUEL,token=m.token,boss=id(owner.boss),
            scope=(owner.mall.actor,context['map_id'],owner.scene,owner.instance),numerator=0,denominator=1)
    if context['map_id'] in (202581,202582):
        from native_dungeon_yaoyue import current
        m=current(owner)
        if m is None or m.boss is not owner.boss or not m.cold.frozen():return None
        return dict(policy=FROZEN,token=m.saved['attempt'],boss=id(owner.boss),
            scope=(owner.mall.actor,context['map_id'],owner.scene,owner.instance),numerator=0,denominator=1)
    if context['map_id']not in(10530,10531):return None
    from native_dungeon_bailuzhou import Bailuzhou
    mechanic=owner.document_mechanics
    if(type(mechanic)is not Bailuzhou or mechanic.r is not owner or mechanic.boss is not owner.boss
       or not mechanic.active()or 'white'not in mechanic.colors):return None
    return dict(policy=POLICY,token=mechanic.token,boss=id(owner.boss),
        scope=(owner.mall.actor,context['map_id'],owner.scene,owner.instance),numerator=7,denominator=10)


def received(owner,amount):
    if type(amount)is not int or amount<0:raise ValueError('受治疗量必须为非负整数')
    value=source(owner)
    return amount*value['numerator']//value['denominator'] if value is not None else amount


def facts(owner,context):
    value=source(owner)
    if value is None and KEY not in context:return context
    out=copy.deepcopy(context);out.pop(KEY,None)
    if value is not None:
        if tuple(context['scope'])!=value['scope']:raise ValueError('受治疗来源不属于当前角色场景')
        out[KEY]=value
    return out


def from_context(context,amount):
    if type(amount)is not int or amount<0:raise ValueError('受治疗量必须为非负整数')
    value=context.get(KEY)
    if value is None:return amount
    if(type(value)is not dict or set(value)!={'policy','token','boss','scope','numerator','denominator'}
       or tuple(value['scope'])!=tuple(context['scope'])
       or(value['numerator'],value['denominator'])!=RATIOS.get(value['policy'])):
        raise ValueError('受治疗系数必须来自当前已验证话本上下文')
    return amount*value['numerator']//value['denominator']
