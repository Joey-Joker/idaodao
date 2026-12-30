"""Actual cast targetPosition XY -> native terrain -> original puppet owner.

396CA7D..396CAF3/1A76915..42 prove signed layer/XY/encoded-Z. Physical Z
comes solely from the scoped terrain query, never a guessed Z multiplier.
"""
import copy

ROOT=14110001

class AwaitGround(Exception):pass

def _rows(e):
    if not hasattr(e,'_career_puppet_requests'):e._career_puppet_requests={}
    return e._career_puppet_requests

def facts(e,context):
    if e.profile['id']!=4 or context['root']!=ROOT:return context
    owner=e._career_cast_owner;bridge=getattr(owner.c,'puppet_bridge',None);rng=owner.rng.getstate()
    from native_career_puppet_bridge import PuppetBridge
    if type(bridge)is not PuppetBridge or bridge.owner is not owner or bridge.controller is not e:
        raise ValueError('Actual initialized puppet placement owner required')
    key=(ROOT,context['flow']);cast=owner.casts.get(key)
    if not cast or cast.get('charged'):raise ValueError('Original uncharged puppet request required')
    req=cast['request']
    from native_skill_target_point import decode
    point=decode(req);layer=point['terrain_layer'];x=point['x'];y=point['y'];encoded_z=point['encoded_z']
    rows=_rows(e);row=rows.get(key);new=row is None
    if row is None:
        if len(rows)>=4:raise ValueError('Bounded actual puppet request queue full')
        job=bridge.begin_xy_placement(x,y,layer,context)
        row=dict(owner=owner,bridge=bridge,cast=cast,request=copy.deepcopy(req),generation=e.generation,
            scope=context['scope'],job=job,proof=None,direction=req['caster_direction'],target=req['selected_target_id'],
            sequence=req['sequence_id'],encoded_z=encoded_z,cancellation_serial=e.cancellation_serial)
        rows[key]=row
    if(row['owner']is not owner or row['bridge']is not bridge or row['cast']is not cast
       or row['request']!=req or row['generation']!=e.generation or row['scope']!=context['scope']):
        rows.pop(key,None);raise ValueError('Original puppet request scope/generation changed')
    if row['proof']is None:
        jobs=dict(bridge._jobs)
        row['proof']=bridge.poll_placement(row['job'])
        # 原地形读取消费 ticket，job 保留到同一 Store 成功或请求取消。
        bridge._jobs.clear();bridge._jobs.update(jobs)
    if row['proof']is None:
        from native_entry_summon_action import waiting
        waiting(e,'puppet',key,row,new=new,rng=rng)
        raise AwaitGround('Awaiting original puppet placement terrain')
    return bridge.augment(context,placement=row['proof'])

def prepare(owner,e,source):
    if source is None or e.profile['id']!=4:return None
    actions=source.cast.batch.actions
    wanted=[a for a in actions if a.get('kind')=='delegate_mechanic'and a.get('feature')in('puppet.place','explosion.recall','shape.reposition','puppet.display','puppet.restore')]
    if not wanted:return None
    context=source.cast.mechanic_context;bridge=getattr(owner.c,'puppet_bridge',None)
    from native_career_puppet_bridge import PuppetBridge
    if type(bridge)is not PuppetBridge or bridge.owner is not owner or bridge.controller is not e:
        raise ValueError('Actual puppet same-transaction owner required')
    row=_rows(e).get((context['root'],context['flow']))
    proof=row['proof']if row is not None else None
    if any(a.get('feature')=='shape.reposition'for a in wanted):
        proof=getattr(e,'_tangmen_coattack_ground',{}).get((context['root'],context['flow']))
    p=bridge.prepare_actions(wanted,context,source.action.state,placement=proof,store_draft=source.store)
    bridge.validate_store_draft(p,p.after_store_state)
    return p

def installed(owner,e,p):
    if p is None:return []
    result=p.bridge.install_after_store(p,committed_store=owner.store.state,store_commit_id='cast:'+p.token)
    for key,row in list(_rows(e).items()):
        if row['proof']is p.ground:
            from native_entry_summon_action import discard
            discard(e,'puppet',key,row,installed=True)
    return list(result['packets'])

def poll(e):
    rows=getattr(e,'_career_puppet_requests',{})
    for key,row in list(rows.items()):
        packets,waiting=poll_one(e,key,row)
        if waiting:return packets,True
    return [],False


def poll_one(e,key,row):
    from native_entry_summon_action import resume
    return resume(e,'puppet',key,row)
