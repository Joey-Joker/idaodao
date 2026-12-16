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
    owner=e._career_cast_owner;bridge=getattr(owner.c,'puppet_bridge',None)
    from native_career_puppet_bridge import PuppetBridge
    if type(bridge)is not PuppetBridge or bridge.owner is not owner or bridge.controller is not e:
        raise ValueError('Actual initialized puppet placement owner required')
    key=(ROOT,context['flow']);cast=owner.casts.get(key)
    if not cast or cast.get('charged'):raise ValueError('Original uncharged puppet request required')
    req=cast['request']
    from native_skill_target_point import decode
    point=decode(req);layer=point['terrain_layer'];x=point['x'];y=point['y'];encoded_z=point['encoded_z']
    rows=_rows(e);row=rows.get(key)
    if row is None:
        if len(rows)>=4:raise ValueError('Bounded actual puppet request queue full')
        job=bridge.begin_xy_placement(x,y,layer,context)
        row=dict(owner=owner,bridge=bridge,cast=cast,request=copy.deepcopy(req),generation=e.generation,
            scope=context['scope'],job=job,proof=None,direction=req['caster_direction'],target=req['selected_target_id'],
            sequence=req['sequence_id'],encoded_z=encoded_z)
        rows[key]=row
    if(row['owner']is not owner or row['bridge']is not bridge or row['cast']is not cast
       or row['request']!=req or row['generation']!=e.generation or row['scope']!=context['scope']):
        rows.pop(key,None);raise ValueError('Original puppet request scope/generation changed')
    if row['proof']is None:row['proof']=bridge.poll_placement(row['job'])
    if row['proof']is None:raise AwaitGround('Awaiting original puppet placement terrain')
    return bridge.augment(context,placement=row['proof'])

def prepare(owner,e,source):
    if source is None or e.profile['id']!=4:return None
    actions=source.cast.batch.actions
    wanted=[a for a in actions if a.get('kind')=='delegate_mechanic'and a.get('feature')in('puppet.place','explosion.recall')]
    if not wanted:return None
    context=source.cast.mechanic_context;bridge=getattr(owner.c,'puppet_bridge',None)
    from native_career_puppet_bridge import PuppetBridge
    if type(bridge)is not PuppetBridge or bridge.owner is not owner or bridge.controller is not e:
        raise ValueError('Actual puppet same-transaction owner required')
    row=_rows(e).get((context['root'],context['flow']))
    proof=row['proof']if row is not None else None
    p=bridge.prepare_actions(wanted,context,source.action.state,placement=proof,store_draft=source.store)
    bridge.validate_store_draft(p,p.after_store_state)
    return p

def installed(owner,e,p):
    if p is None:return []
    result=p.bridge.install_after_store(p,committed_store=owner.store.state,store_commit_id='cast:'+p.token)
    for key,row in list(_rows(e).items()):
        if row['proof']is p.ground:_rows(e).pop(key,None)
    return list(result['packets'])

def poll(e):
    rows=getattr(e,'_career_puppet_requests',{})
    for key,row in list(rows.items()):
        if row['generation']!=e.generation:
            rows.pop(key,None);continue
        packets=e.handle_entry(*key,row['direction'],row['target'],sequence_id=row['sequence'])
        if not e.last_result.get('pending_ground'):rows.pop(key,None)
        return packets,True
    return [],False
