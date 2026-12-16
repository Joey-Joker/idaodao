"""Pure debug-preview XY geometry;no IO,packets,Store or game state.

Original Boss XY is never changed. The final player point is an explicitly
offline5m stand-off along the native source->original Boss line,so target
camera math does not receive a coincident player/target horizontal origin.
Every generated point still requires a fresh scoped native terrain query.
"""
import math

MAX_ENDPOINT_DISTANCE=12000
MAX_PARTIAL_STEP=8000
MIN_PARTIAL_REMAINING=5000
FINAL_STANDOFF_CM=500
FINAL_TOLERANCE_CM=100
FINAL_MIN_CM=FINAL_STANDOFF_CM-FINAL_TOLERANCE_CM
FINAL_MAX_CM=FINAL_STANDOFF_CM+FINAL_TOLERANCE_CM

def _xy(value):
    if not isinstance(value,(list,tuple)) or len(value)!=2 or any(type(v)not in(int,float) or not math.isfinite(v) or not -2**31<=v<2**31 for v in value):
        raise ValueError('原生位置或原始出生点XY无效')
    return tuple(value)

def is_final_landing(point_xy,boss_xy):
    """Shared final predicate:4..6m horizontal radius;not the Boss origin."""
    point,boss=_xy(point_xy),_xy(boss_xy)
    return FINAL_MIN_CM<=math.dist(point,boss)<=FINAL_MAX_CM

def final_waypoint(source_xy,boss_xy):
    source,boss=_xy(source_xy),_xy(boss_xy);distance=math.dist(source,boss)
    if distance>MAX_ENDPOINT_DISTANCE:raise ValueError('超过120米，仅允许有界中间点')
    if distance==0:raise ValueError('玩家与首领XY重合，不能猜测5米预览方向')
    if is_final_landing(source,boss):
        # Native53D uses integerXY. Choose the nearest in-band lattice point;
        # once quantized,the exact same final source is returned on replay.
        x,y=round(source[0]),round(source[1]);choices=[]
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                point=(x+dx,y+dy)
                if all(-2**31<=v<2**31 for v in point) and is_final_landing(point,boss):choices.append(point)
        if not choices:raise ValueError('5米预览点整数边界无效')
        return min(choices,key=lambda p:(math.dist(p,source),p))
    ratio=FINAL_STANDOFF_CM/distance
    point=(round(boss[0]+(source[0]-boss[0])*ratio),round(boss[1]+(source[1]-boss[1])*ratio))
    _xy(point)
    if not is_final_landing(point,boss):raise ValueError('5米预览点量化失败')
    return point

def waypoint_candidates(source_xy,boss_xy):
    """At most4 exact/derived points:final stand-off,then bounded fallbacks.

    A final source within120m may move at most115m forward to5m stand-off.
    Intermediate points remain<=80m away and>=50m from original Boss XY.
    Z is intentionally absent from this module.
    """
    source,boss=_xy(source_xy),_xy(boss_xy);sx,sy=source;tx,ty=boss
    dx,dy=tx-sx,ty-sy;distance=math.hypot(dx,dy);seen=set()
    if distance<=MAX_ENDPOINT_DISTANCE:
        point=final_waypoint(source,boss);seen.add(point);yield point
    if distance<=MIN_PARTIAL_REMAINING:return
    maximum=min(MAX_PARTIAL_STEP,distance-MIN_PARTIAL_REMAINING)
    for fraction in (1.,.5,.25):
        desired=maximum*fraction;point=None
        for reduction in range(4):
            step=max(0.,desired-reduction)
            candidate=(round(sx+dx*step/distance),round(sy+dy*step/distance))
            length=math.dist(source,candidate);remaining=math.dist(candidate,boss)
            if 0<length<=min(MAX_PARTIAL_STEP,desired) and remaining>=MIN_PARTIAL_REMAINING:
                point=candidate;break
        if point is not None and point not in seen:seen.add(point);yield point
