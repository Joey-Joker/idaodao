"""冲盈原生自身请求；界面选中RID只作观察记录，不授予目标攻击权限。"""
import math

CHONGYING=18109001
POLICY='original-chongying-self-selector-union34-v1'
SELECTION=dict(cooperatorType=0,refPoint=0,method=5,connectivity=1,modelType=0,
    range=0,identity=4,distanceMin=0,distanceMax=0)


def armed_marker(entry,scope):
    from native_zhenwu_visual_resources import CHONGYING_BUFF
    state=entry.fresh_state(scope);now=entry.clock()
    marker=state['buffs'].get(str(entry.actor),{}).get(str(CHONGYING_BUFF))
    armed=state['career_semantics'].get('0',{}).get('statuses',{}).get('chongying_armed')
    if (marker and armed and armed['until']==marker['until'] and now<marker['until']
        and (marker['source'],marker['group'],marker.get('career_effect_source'),marker.get('career_effect_scope'))
            ==(entry.actor,CHONGYING_BUFF,CHONGYING,scope)):
        return marker['serial']
    return None


def _qualified(entry,actor):
    if entry is None or entry.actor!=actor or entry.profile['id']!=0 or not entry.handles(CHONGYING):
        raise ValueError('冲盈原已学自身入口缺失')
    row=entry.row(CHONGYING)
    if (row['selection']!=SELECTION or row['behaviorID']!=181020 or row['subSkills']['values']
        or row['logicFunction']!='0x0' or row['preCastFunction']!='0x0'):
        raise ValueError('冲盈原自身选择来源变化')


def project(request,inner,actor,entry):
    if request['spell_id']!=CHONGYING:return request
    _qualified(entry,actor)
    if (int.from_bytes(inner[16:24],'big')!=actor or request['sequence_id']!=0
        or request['target_type']!=0 or request['target_raw']!='34' or request['interact_positions']
        or not math.isfinite(request['caster_direction']) or not math.isfinite(request['caster_level_direction'])):
        raise ValueError('冲盈原生自身请求形状不符')
    return dict(request,selected_target_id=0,observed_selected_target_id=request['selected_target_id'],
        effective_target_actor=actor,effective_target_policy=POLICY)


def owns(entry,cast,spell):
    if spell!=CHONGYING or cast is None:return False
    request=cast['request']
    if request.get('effective_target_policy')!=POLICY:return False
    _qualified(entry,request['effective_target_actor'])
    return request['spell_id']==CHONGYING and request['selected_target_id']==0
