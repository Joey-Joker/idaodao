"""One-use debug defeat's optional next-Boss preview, never normal travel.

Only a5m player stand-off or deterministic intermediate points along the
latest nativeXY->original BossXY line are accepted. Partial steps are<=80m
and leave>=50m,outside35m intro range. Native terrain supplies every height.
Original53D invokes OnAlive (including state resets) and its position setter;
Store powers stay unchanged. Confirm movement from a later native sample.
This is debug preview, not normal travel or combat.
"""
import math,time,uuid
from native_dungeon_packets import build_player_alive
from native_dungeon_preview_geometry import (MAX_ENDPOINT_DISTANCE,MAX_PARTIAL_STEP,MIN_PARTIAL_REMAINING,
    waypoint_candidates as _waypoint_candidates,is_final_landing)

def _position_packet(r,row,guard,*,clock=time.monotonic,sleep=time.sleep,timeout=2.5):
    ctx=r.context
    if not r.active() or ctx['phase']!='active' or not guard():raise ValueError('预览所属阶段已变化')
    sample=r._sample()
    if sample is None or r.store.state.powers[0][0]<=0:raise ValueError('角色位置尚未就绪')
    if type(timeout)not in(int,float) or not 0<timeout<=2.5:raise ValueError('预览地形等待上限无效')
    p=row['position'];scene=r.scene;iid=r.instance;actor=r.mall.actor;mid=ctx['map_id']
    if any(type(p.get(k))is not int for k in ('x','y','layer')):raise ValueError('原始出生点坐标无效')
    source=tuple(sample[0][:2]);candidates=list(_waypoint_candidates(source,(p['x'],p['y'])))
    deadline=clock()+timeout
    def current():
        if not r.active() or r.instance!=iid or r.scene!=scene or r.mall.actor!=actor or r.context['map_id']!=mid:
            raise ValueError('预览所属角色或话本已变化')
        fresh=r._sample()
        if r.context['phase']!='active' or not guard() or fresh is None or r.store.state.powers[0][0]<=0:
            raise ValueError('预览所属阶段或角色状态已变化')
        if math.hypot(fresh[0][0]-source[0],fresh[0][1]-source[1])>1:
            raise ValueError('预览等待期间原生XY已变化，请用新样本重试')
        return fresh
    for x,y in candidates:
        if clock()>=deadline:break
        fresh=current();key='preview-'+uuid.uuid4().hex
        rid=r.terrain.request(scene,actor,mid,[dict(key=key,x=x,y=y,layer=p['layer'])],fresh[1][2])
        if not rid:raise ValueError('原生地形桥尚未就绪')
        result=None
        while clock()<deadline:
            result=r.terrain.take(rid)
            if result is not None:break
            current();sleep(min(.025,max(0,deadline-clock())))
        if not result or result.get('scene')!=scene:raise ValueError('预览路径原生地形采样超时')
        current()
        if clock()>=deadline:raise ValueError('预览路径原生地形采样超时')
        point=next((q for q in result.get('points',[]) if q.get('key')==key),None)
        if not point or point.get('x')!=x or point.get('y')!=y:raise ValueError('预览路径地形身份不匹配')
        if point.get('ok')is False:continue
        if (point.get('ok')is not True or type(point.get('physical_z'))not in(int,float) or
            not math.isfinite(point['physical_z']) or not -2**31<=round(point['physical_z'])<2**31):
            raise ValueError('预览路径没有可靠地形高度')
        position=(x,y,round(point['physical_z']),p['layer']);state=r.store.state
        packet=build_player_alive(actor,hp=state.powers[0][0],mp=state.powers[1][0],position=position)
        return packet,position
    raise ValueError('所有有界预览候选均无可靠地形高度')

def approach_next(runtime,**timing):
    r=runtime;ctx=r.context
    if not r.active() or not r.boss or r.boss['hp'][0]!=0 or ctx['phase']!='active':
        raise ValueError('仅能在本次调试击败后预览下一位首领')
    if r.index+1>=len(r.rows):raise ValueError('没有下一位首领')
    index=r.index;boss=r.boss;row=r.rows[index+1]
    def guard():
        return (r.index==index and r.boss is boss and boss['hp'][0]==0 and
                boss['actor'] in r.context['dead'] and r.rows[index+1] is row)
    packet,position=_position_packet(r,row,guard,**timing)
    movement=getattr(r.c,'movement',None)
    if movement is not None:movement.sampled=False
    p=row['position'];partial=not is_final_landing(position[:2],(p['x'],p['y']))
    r.emit('dungeon_debug_next_preview_requested',instance=r.instance,map_id=ctx['map_id'],boss_id=row['boss_id'],
           position=list(position),destination=[p['x'],p['y'],p['layer']],partial_step=partial,
           normal_travel_validation=False,normal_combat_validation=False)
    message=('调试预览：已提交朝下一位首领'+row['name']+'的有界中间点；确认原生位置后仍需继续预览。' if partial else
             '调试预览：定位到下一位首领'+row['name']+'的5米预览点，请等待登场镜头。')
    return [packet,*r._notice(message)]
