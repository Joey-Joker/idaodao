"""Native basic Lingshi adapter; transaction owner supplies audited power math.

The original codecs carry bound forging, identification, orange entry replacement and single refining.
See native_lingshi_catalog.OFFLINE_POLICY for local entry selection.
"""
import copy
import lingshi_protocol as protocol
import native_lingshi_gold as advanced
import native_lingshi_mix as mix
from native_lingshi_catalog import forge_id_for_enums,quote as forge_quote

ADVANCED_REQUESTS=(0x206e,0x2070,0x2076,0x2078,advanced.REIDENTIFY_REQ)
REQUESTS=(0x206c,0x207a,0x207e,*ADVANCED_REQUESTS,protocol.MIX_REQ,protocol.MIX_CFM)
POWER_FOR_SKILLS=None

def initial(actor,progress):return protocol.initial(actor,progress)

def decode_request(inner,actor):
    mid=int.from_bytes(inner[4:8],'big')
    if mid in ADVANCED_REQUESTS:return advanced.decode_request(inner,actor)
    row=protocol.decode_request(mid,inner,actor)
    if row is None:raise ValueError('此灵势协议尚未恢复')
    if mid==protocol.MIX_REQ:return dict(row,action='mix_start')
    if mid==protocol.MIX_CFM:return dict(row,action='mix_confirm')
    if mid==0x207a:return {'mid':mid,'action':'slot_upgrade','slot':row['slot']}
    if mid==0x207e:return {'mid':mid,'action':'query'}
    if row['binding']!=1:raise ValueError('当前仅支持产出绑定灵势的化灵模式')
    return {'mid':mid,'action':'forge','forge_id':forge_id_for_enums(row['quality'],row['slot']),'count':row['count']}

def quote(role,progress,request,wall_now):
    if request.get('mid') in (protocol.MIX_REQ,protocol.MIX_CFM):
        return mix.quote(role,progress,request,wall_now)
    if request.get('mid') in ADVANCED_REQUESTS:
        return advanced.quote(role,progress,request,wall_now)
    if request.get('action')=='query':
        return {'progress':copy.deepcopy(progress),'response':protocol.data(progress),'costs':{},'materials':[],'grants':[],'skills':[]}
    if request.get('action')=='slot_upgrade':
        from lingshi_features import quote_upgrade
        return quote_upgrade(role,progress,request,wall_now)
    context=dict(role)
    if 'lingshi_power_for_skills' not in context and callable(POWER_FOR_SKILLS):context['lingshi_power_for_skills']=POWER_FOR_SKILLS
    return forge_quote(context,progress,request,wall_now)

def failure(request,error):
    if request.get('mid')==protocol.MIX_REQ:return protocol.mix_preview(0,({},)*3,ret=-120008)
    if request.get('mid')==protocol.MIX_CFM:return protocol.mix_result(ret=-120008)
    if request.get('mid') in ADVANCED_REQUESTS:return advanced.failure(request,error)
    if request.get('action')=='slot_upgrade':return protocol.feature_response(request['slot'],0,ret=-120008)
    if request.get('action')=='forge':return protocol.forge_response(ret=-120008)
    return []
