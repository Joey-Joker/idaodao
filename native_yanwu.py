"""开封少匠的原始入口、场内管事及演武区往返。"""
import copy,hashlib,json,math,time
from functools import lru_cache
from pathlib import Path

from npc_protocol import (decode_npc_function_request,build_npc_function_response,
                          build_npc_leave_talk)
from static.dungeons.entry_protocol import decode_enter_plane,response

PUBLIC_MAP=10012
MAP=11610
PLANE=410220
ENTRY_TEMPLATE=10112318
ENTRY_INSTANCE=4998
ENTRY_FUNCTION=1011231800
EXIT_FUNCTION=1011231903
MODE_FUNCTIONS={1011231900:1,1011231901:3,1011231902:2}
MINIMUM_LEVEL=70

@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).resolve().parent/'static/yanwu/resources.json').read_text(encoding='utf-8'))

def merge_world_catalog(existing):
    from static.dungeons.build_all_entry_world import merge_world_catalog as merge
    extra={int(mid):(world['manifest'],world['functions']) for mid,world in resources()['worlds'].items()}
    return merge(existing,extra)

class Yanwu:
    def __init__(self,coordinator,emit,*,wall_clock=time.time):
        self.c=coordinator;self.emit=emit;self.wall_clock=wall_clock
        self.mode_requests={}

    def _entry(self,npc):
        c=self.c;state=c.active[2].store.state
        if not c.scene_ready or c.travel.location['map_id']!=PUBLIC_MAP or c.npcs.map_id!=PUBLIC_MAP:
            raise ValueError('请在开封少匠处进入演武区')
        if state.travel['pending'] or state.travel.get('instance'):
            raise ValueError('请先完成当前地图加载或退出位面')
        if c.role['level']<MINIMUM_LEVEL:raise ValueError('演武区需要70级')
        if state.powers[0][0]<=0:raise ValueError('重伤时不能进入演武区')
        point=c.npcs.interaction_point(npc)
        if point is None or point['template_id']!=ENTRY_TEMPLATE or point['instance_id']!=ENTRY_INSTANCE:
            raise ValueError('请靠近开封演武区的少匠')
        # 交互读取的本地位置比最后一个移动请求更新，返回时使用此处位置。
        c.travel.location.update(zip(('x','y','z','layer'),c.npcs.position))

    def _enter(self,npc,inner,ack):
        self._entry(npc)
        c=self.c;target=copy.deepcopy(resources()['transfer'])
        target['direction']=math.radians(target.pop('direction_degrees'))
        token=hashlib.sha256(c.session_nonce.encode()+inner).hexdigest()
        instance_id=int.from_bytes(hashlib.sha256(b'local-yanwu\0'+token.encode()).digest()[:8],'big') or 1
        context=dict(id=instance_id,plane_id=PLANE,map_id=MAP,origin=c.travel.current_location(),
            location=target,created=int(self.wall_clock()),phase='loading',session=c.session_nonce,
            hp={},dead=[],casts=[])
        packets=c.travel.change_instance(target,context,token,ack)
        self.emit('yanwu_entered',actor=c.role['actor_id'],instance=instance_id,map_id=MAP)
        return packets

    def handle_request(self,mid,inner):
        c=self.c
        if mid==0x151a:
            req=decode_npc_function_request(inner,c.role['actor_id'])
            function=req['function_id']
            if function not in (ENTRY_FUNCTION,EXIT_FUNCTION) and function not in MODE_FUNCTIONS:return None
            if c.instances._seen(inner):return []
            try:
                if req['params']:raise ValueError('演武入口不接受额外参数')
                ack=[build_npc_function_response(req['npc'],function,error=0),build_npc_leave_talk(req['npc'])]
                if function==ENTRY_FUNCTION:
                    # type50由151A交服务端执行；1519仅处理加载图并关闭对话。
                    return self._enter(req['npc'],inner,ack)
                context=c.instances.context
                if (not c.scene_ready or c.travel.location['map_id']!=MAP or c.npcs.map_id!=MAP
                        or not context or context['plane_id']!=PLANE or context['phase']not in('active','complete')):
                    raise ValueError('当前不在演武区')
                point=c.npcs.interaction_point(req['npc'])
                if point is None or point['template_id']!=10112319 or point['instance_id']!=2:
                    raise ValueError('请靠近演武区内的少匠')
                if function in MODE_FUNCTIONS:
                    if c.active[2].store.state.powers[0][0]<=0:raise ValueError('重伤时不能切换演武模式')
                    token=hashlib.sha256(c.session_nonce.encode()+inner).hexdigest()
                    if token in self.mode_requests:return []
                    packets=c.dungeon.select_yanwu_mode(MODE_FUNCTIONS[function])
                    self.mode_requests[token]=context['id']
                    while len(self.mode_requests)>256:del self.mode_requests[next(iter(self.mode_requests))]
                    return [*ack,*packets]
                return c.instances._leave(inner,ack)
            except ValueError as error:
                self.emit('yanwu_action_rejected',function=function,error=str(error))
                return [build_npc_function_response(req['npc'],function,error=-1)]
        if mid==0x3f4:
            req=decode_enter_plane(inner,c.role['actor_id'])
            if req['plane_id']!=PLANE:return None
            if c.instances._seen(inner):return []
            from native_world_npcs import npc_actor_id
            try:return self._enter(npc_actor_id(PUBLIC_MAP,ENTRY_INSTANCE),inner,[response(0x3f5,0)])
            except ValueError as error:
                self.emit('yanwu_action_rejected',plane_id=PLANE,error=str(error))
                return [response(0x3f5,-1)]
        return None
