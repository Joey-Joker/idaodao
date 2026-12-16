"""飞雀夺怀·破军使用原指定地面技能17104404。"""
import copy
import math

from native_career_puppet_request import AwaitGround
from native_skill_target_point import decode

ROOT=17104001
FORM=17104404
BUFF=171245
REACH=2500
RADIUS=600
HEIGHT=300
SHAPE='wudu_feique_selected_ground'


def attach(e):
    from native_wudu_description_source import feique_pojun
    if not feique_pojun(e.profile) or ROOT not in e.profile['skills']:return
    from native_career_entry_resources import _row
    rows={r['id']:r for r in e.profile['resources']['rows'] if r['id'] in (ROOT,FORM)}
    for sid in (ROOT,FORM):e.rows[sid]=_row(rows[sid])
    e.data['entries'][ROOT]=dict(career=5,name='飞雀夺怀·破军',mode='variant',stages=[FORM],
        description_semantics=True,feique_ground=True,xp=False)


def request(req,skills):
    entry=skills.entry_skills
    if not entry or not entry.data['entries'].get(ROOT,{}).get('feique_ground'):
        if req['spell_id']==FORM:raise ValueError('需要选中飞雀夺怀·破军')
        return req
    decode(req)
    pending=getattr(entry,'_feique_ground',None)
    if pending is not None and pending['flow']!=req['request_flow'] and entry.clock()<pending['deadline']:
        raise ValueError('飞雀夺怀·破军正在核对上一次施放的落点')
    return dict(req,spell_id=ROOT,selected_target_id=0,feique_input=req['spell_id'])


def cancel(e):
    job=getattr(e,'_feique_ground',None)
    if job is None:return
    e._feique_ground=None
    from npc_terrain import TerrainBridge
    if job['answer'] is None and isinstance(job['terrain'],TerrainBridge):
        job['terrain'].cancel_height(job['ticket'])


def facts(owner,e,context):
    flow=context['flow'];cast=owner.casts[(ROOT,flow)];req=cast['request']
    point=decode(req);origin=context['position'];scope=tuple(context['scope'])
    x,y,layer=point['x'],point['y'],point['terrain_layer']
    if layer!=origin[3] or math.hypot(x-origin[0],y-origin[1])>REACH:
        raise ValueError('飞雀夺怀·破军落点须在同层25米内')
    job=getattr(e,'_feique_ground',None)
    if job is not None and job['cast'] is not cast:
        cancel(e);job=None
    if job is None:
        sample=owner._sample()
        if sample is None:raise ValueError('飞雀夺怀·破军缺少当前施法位置')
        wire=sample[1] if context['private'] else sample['position']
        points=[dict(key=f'feique:{flow}:ground',x=x,y=y,layer=layer),
                dict(key=f'feique:{flow}:source',x=round(origin[0]),y=round(origin[1]),layer=layer)]
        ticket=owner.terrain.request(scope[2],e.actor,scope[1],points,wire[2])
        if not ticket:raise ValueError('无法取得飞雀落点地面')
        job=dict(terrain=owner.terrain,owner=owner,scope=scope,cast=cast,request=copy.deepcopy(req),
                 flow=flow,generation=e.generation,points=points,ticket=ticket,answer=None,deadline=e.clock()+2)
        e._feique_ground=job
    if (job['owner'] is not owner or job['scope']!=scope or job['generation']!=e.generation
        or job['request']!=req or e.clock()>=job['deadline']):
        cancel(e);raise ValueError('飞雀落点请求已失效')
    if job['answer'] is None:job['answer']=job['terrain'].take(job['ticket'])
    if job['answer'] is None:raise AwaitGround('正在取得飞雀落点地面')
    answer=job['answer'];rows=answer.get('points',())
    if answer.get('scene')!=scope[2] or len(rows)!=2:raise ValueError('飞雀地面回报与场景不符')
    found={r['key']:r for r in rows}
    for q in job['points']:
        r=found.get(q['key'])
        if (not r or r.get('ok') is not True or any(r.get(k)!=q[k] for k in ('x','y','layer'))
            or type(r.get('physical_z')) not in (int,float) or not math.isfinite(r['physical_z'])):
            raise ValueError('飞雀地面回报与选点不符')
    aim,source=(found[q['key']] for q in job['points'])
    center=(x,y,aim['physical_z'],layer)
    if math.dist(origin[:3],center[:3])>REACH:raise ValueError('飞雀夺怀·破军落点超过25米')
    if (round(origin[0]),round(origin[1]))!=(source['x'],source['y']) or origin[2]-source['physical_z']>HEIGHT:
        raise ValueError('飞雀夺怀·破军施放位置已变化或超过原离地高度')
    return dict(context,feique_center=center,feique_ack=req['feique_input'])


def poll(e):
    job=e._feique_ground
    if (job['generation']!=e.generation or job['owner'].casts.get((ROOT,job['flow'])) is not job['cast']
        or not e.data['entries'].get(ROOT,{}).get('feique_ground')):
        cancel(e);return []
    req=job['request']
    if job['answer'] is None and e.clock()<job['deadline']:
        job['answer']=job['terrain'].take(job['ticket'])
        if job['answer'] is None:return []
    packets=e.handle_entry(ROOT,job['flow'],req['caster_direction'],0,sequence_id=req['sequence_id'])
    if not e.last_result.get('pending_ground'):cancel(e)
    if e.last_result.get('accepted'):
        packets=job['owner'].c.active[0].finish_entry(ROOT,job['flow'],packets)
    return packets


def adapt(plan,context):
    out=copy.deepcopy(plan)
    stage,=out['stages']
    if stage['skill']!=FORM or stage['row']['behaviorID']!=FORM:raise ValueError('缺少原飞雀破军阶段')
    stage['row']['_feique_center']=tuple(context['feique_center'])
    out['ack_spell']=context['feique_ack']
    return out


def selection(owner,e,packet,context,data):
    phase,row,registry,cast,origin=data
    from native_career_target_registry import within
    from native_career_description_selection import _result
    center=row['_feique_center'];targets=[]
    for target in within(registry,center,RADIUS,height_cm=HEIGHT):
        if registry.private or cast['generation_map'].get(target.actor)==target.generation:targets.append(target)
    return _result(owner,e,packet,context,data,targets,center,dict(shape=SHAPE,
        radius=RADIUS,height=HEIGHT),policy='原17104404指定地面圆，半径600厘米、高度300厘米')
