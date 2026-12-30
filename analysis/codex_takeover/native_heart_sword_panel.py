"""挑战 → 心剑战境。原生选层、角色记录与进场共用同一份关卡计划。"""
import struct,uuid
import heart_sword_content as heart
from native_items import response
from native_system_chat import build_system_chat
from static.dungeons.entry_protocol import _request

LEVEL,BRIEF,ENTER,SELECTION,REWARDS=0x7d65,0x7d67,0x7d6d,0x7d72,0x7d89


def _decode(mid,inner,actor,levels):
    if mid==BRIEF:
        if len(inner) not in (36,40,44):raise ValueError('心剑模式数量错误')
        count,*modes=struct.unpack('>'+str((len(inner)-28)//4)+'i',_request(inner,mid,actor,len(inner)-28))
        if count!=len(modes) or len(set(modes))!=count or not set(modes)<=levels.keys():
            raise ValueError('心剑模式列表错误')
        return modes
    if mid==SELECTION:
        _request(inner,mid,actor,4)  # iReserve 在原客户端中并不总为 0。
        return ()
    if mid==REWARDS:
        mode,=struct.unpack('>i',_request(inner,mid,actor,4))
        if mode==0:return tuple(levels)
        if mode not in levels:raise ValueError('心剑奖励模式错误')
        return (mode,)
    mode,floor=struct.unpack('>ii',_request(inner,mid,actor,8))
    if mode not in levels or floor not in levels[mode]:raise ValueError('心剑战境层数无效')
    return mode,floor


def _design(instances,mode,floor,row):
    ctx=instances.context
    if ctx and ctx.get('heart_sword',{}).get('tower')==[mode,floor]:
        return ctx['plane_id'],ctx['heart_sword']
    # 同一次登录中多次预览、切层再返回及进入必须选中同一场地和三名首领。
    seed=f'{instances.nonce}:{mode}:{floor}'
    plane=heart.random_for(seed,'plane').choice(row['planes'])
    plan=heart.plan(seed,instances.role['level'],minimum=row['required'])
    plan['tower']=[mode,floor]
    return plane,plan


def _record(progress,mode,floor):
    complete=progress.get(f'{mode}:{floor}',0)
    # 通关与首通奖励领取是两件事。当前没有心剑首通奖领取凭证。
    return struct.pack('>iiBBi',mode,floor,complete==3,0,complete)


def _enter(instances,plane,route,row,plan):
    state=instances.mall.store.state
    team=instances.team_provider() if instances.team_provider else None
    if instances.context or state.travel['pending'] or instances.travel.scene is None:
        error='请先退出当前场景或等待地图加载完成。'
    elif state.powers[0][0]<=0:error='请先复活再进入心剑战境。'
    elif instances.role['level']<row['required']:error=f"本层心剑战境需要达到{row['required']}级。"
    elif team and team.team_id and (team.leader!=instances.mall.actor or len(team.member_actor_ids)!=1):
        error='当前心剑战境仅支持单人进入，请单人挑战。'
    else:
        target=dict(route['target']);mode,floor=plan['tower']
        token,ctx=instances._reservation(plane,target,b'heart-sword-tower:'+uuid.uuid4().bytes)
        ctx['heart_sword']=plan
        packets=instances.travel.change_instance(target,ctx,token,[response(ENTER+1,struct.pack('>i',0))])
        instances.emit('heart_sword_panel_enter',mode=mode,floor=floor,map_id=target['map_id'],plane_id=plane,instance=ctx['id'])
        return packets
    return [response(ENTER+1,struct.pack('>i',-1)),build_system_chat(error,server_time=int(instances.wall_clock()))]


def handle_request(instances,mid,inner):
    levels,routes=heart.panel()
    try:args=_decode(mid,inner,instances.mall.actor,levels)
    except ValueError as error:
        instances.emit('heart_sword_panel_rejected',mid=mid,error=str(error))
        return []
    progress=instances.mall.store.state.travel.get('dungeons',{}).get('heart_sword',{})
    if mid==BRIEF:
        body=struct.pack('>iii',0,1,len(args))
        for mode in args:
            finish=max((n for n in levels[mode] if progress.get(f'{mode}:{n}')==3),default=0)
            body+=struct.pack('>iiiii',mode,len(levels[mode]),finish,0,0)
        body+=struct.pack('>iii',int(instances.wall_clock()),0,0)
    elif mid==REWARDS:
        records=[_record(progress,mode,n) for mode in args for n in levels[mode]]
        body=struct.pack('>i',len(records))+b''.join(records)
    elif mid==SELECTION:
        selected=(instances.context or {}).get('heart_sword',{}).get('tower')
        body=struct.pack('>Bii',bool(selected),*(selected or (0,0)))
    else:
        mode,floor=args;row=levels[mode][floor]
        plane,plan=_design(instances,mode,floor,row)
        if mid==ENTER:return _enter(instances,plane,routes[plane],row,plan)
        body=struct.pack('>6i',0,mode,floor,1,0,3)
        body+=struct.pack('>8i',*plan['bosses'],1,2,3,plane,0)
        body+=_record(progress,mode,floor)+struct.pack('>iii',0,0,int(progress.get(f'{mode}:{floor}')==3))
    return [response(mid+1,body)]
