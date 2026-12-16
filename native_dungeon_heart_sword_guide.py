"""开封心剑入口与场内燕南飞引导，共用原菜单和话本切图事务。"""
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid

from npc_protocol import (NpcSpawn,build_npc_spawn,build_npc_leave,
    decode_npc_talk_request,build_npc_talk_response,build_npc_leave_talk,
    decode_npc_function_request,build_npc_function_response)

ROOT=Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def resources():
    data=json.loads((ROOT/'static/dungeons/heart_sword/guides.json').read_bytes())
    if data['schema']!='heart-sword-guides-v1':raise ValueError('心剑燕南飞资源版本不符')
    for row in data['maps'].values():
        source=row['source']
        if hashlib.sha256((ROOT/'static/dungeons'/source['source']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑燕南飞原点位已变化')
    return data


def guide_points(map_id):
    from heart_sword_content import MAPS,panel,panel_maps
    if map_id in MAPS:return resources()['maps'][str(map_id)]['points']
    return panel()[1][panel_maps()[map_id]]['points']


def add_kaifeng_entries(manifest):
    # 开封少匠旁的本地入口。每层独立点位，菜单由客户端按燕南飞模板读取。
    guide=resources()['npcs']['1'];template=guide['template_id'];attrs=guide['definition']['attributes']
    manifest['definitions'][str(template)]=dict(id=template,name=attrs['szName'],type=1,
        level=int(attrs['nLevel']),avatar_id=int(attrs['iAvatarID']),selectable=1)
    for mid,floor,x,y in ((10190,'一',294588,169853),(10191,'二',294896,169909),
                          (10192,'三',295208,169960),(10193,'四',295411,169998)):
        manifest['npcs'].append(dict(instance_id=920000+mid,template_id=template,position=dict(x=x,y=y),
            heart_sword_map=mid,display_name=f'心剑战境{floor}层'))


def enter_from_kaifeng(instances,point,req):
    from heart_sword_content import MAPS
    from native_system_chat import build_system_chat
    guide=resources()['npcs']['1'];npc=req['npc'];fn=req['function_id']
    world=instances.npcs;travel=instances.travel
    failure=build_npc_function_response(npc,fn,error=-1)
    if (world.map_id!=10012 or travel.location['map_id']!=10012 or travel.scene!=world.scene
        or instances.context or instances.mall.store.state.travel['pending'] or not instances.gameplay
        or point['template_id']!=guide['template_id'] or req['params'] or world.talking!=npc
        or world.interaction_point(npc) is not point or fn not in (guide['ready'],guide['leave'])):
        return [failure]
    ack=[build_npc_function_response(npc,fn,error=0),build_npc_leave_talk(npc)]
    if fn==guide['leave']:
        world.talking=None
        return ack
    if instances.role['level']<106 or instances.mall.store.state.powers[0][0]<=0:
        return [failure,build_system_chat('角色需达到106级且存活才能进入心剑战境。',server_time=int(instances.wall_clock()))]
    # 退出后再次选择同一层时，客户端发来的对话内容可以完全相同。
    travel.location.update(zip(('x','y','z','layer'),world.position))
    return instances._enter(MAPS[point['heart_sword_map']],b'heart-sword-guide:'+uuid.uuid4().bytes,ack)


def handle_request(coordinator,mid,inner):
    if mid not in(0xcdc,0xcf0,0x151a):return None
    r=coordinator.dungeon
    if r is None or r.heart_guide is None or not r.active():return None
    return r.heart_guide.handle(mid,inner)


class HeartSwordGuide:
    def __init__(self,runtime):
        self.r=runtime;self.token=uuid.uuid4().hex
        self.points=guide_points(runtime.context['map_id'])
        self.ready_stage=0;self.unit=None;self.talking=None;self.pending=None;self.retry=0
        from native_dungeon_runtime import actor_id
        self.actors={stage:actor_id(runtime.instance,f'heart-guide:{stage}')for stage in range(1,5)}

    def stage(self):
        from native_dungeon_runtime import actor_id
        return next((stage for stage in range(1,4)
            if actor_id(self.r.instance,stage)not in self.r.context['dead']),4)

    def clear(self):
        packets=[]
        if self.pending is not None:self.r.terrain.cancel_height(self.pending['ticket'])
        self.pending=None
        if self.talking is not None:packets.append(build_npc_leave_talk(self.talking))
        if self.unit is not None:packets.append(build_npc_leave(self.unit['actor']))
        self.unit=None;self.talking=None
        return packets

    def poll(self):
        r=self.r
        if not r.active():return self.clear()
        stage=self.stage();packets=[]
        if stage==self.ready_stage:return self.clear()
        if self.unit is not None and self.unit['stage']!=stage:packets.extend(self.clear())
        if self.pending is not None and self.pending['stage']!=stage:packets.extend(self.clear())
        if self.unit is not None or r.store.state.powers[0][0]<=0:return packets
        if stage<4 and (r.boss is None or r.boss['row']['boss_id']!=stage):return packets
        sample=r._sample()
        if sample is None:return packets
        p=self.points[stage-1]
        if self.pending is None:
            if r.clock()<self.retry or math.dist(sample[0][:2],(p['x'],p['y']))>20000:return packets
            key=f'heart-guide:{self.token}:{stage}'
            point=dict(key=key,x=p['x'],y=p['y'],layer=p['layer'])
            ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],[point],sample[1][2])
            if ticket is not None:self.pending=dict(ticket=ticket,stage=stage,point=point,deadline=r.clock()+5)
            else:self.retry=r.clock()+1
            return packets
        q=self.pending;answer=r.terrain.take(q['ticket'])
        if answer is None and r.clock()<q['deadline']:return packets
        r.terrain.cancel_height(q['ticket']);self.pending=None;self.retry=r.clock()+1
        if answer is None or answer.get('scene')!=r.scene:return packets
        g=next((g for g in answer.get('points',())if g.get('key')==q['point']['key']and g.get('ok')),None)
        if (g is None or (g.get('x'),g.get('y'),g.get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])
            or any(type(g.get(k))not in(int,float)or not math.isfinite(g[k])for k in('wire_z','physical_z'))
            or not 0<=round(g['wire_z'])<2**24):return packets
        wire=(p['x'],p['y'],round(g['wire_z']),p['layer'])
        a=resources()['npcs'][str(stage)]['definition']['attributes'];actor=self.actors[stage]
        packet=build_npc_spawn(NpcSpawn(actor,p['template_id'],*wire[:3],layer=wire[3],name=a['szName'],
            level=int(a['nLevel']),instance_id=p['instance_id'],hp=(int(a['nMAX_HP']),)*2,
            camp=int(a['dwGang']),nature=int(a['dwAttitude'])))
        self.unit=dict(stage=stage,actor=actor,physical=(*wire[:2],g['physical_z'],wire[3]),wire=wire)
        return [*packets,packet,*r._notice('请与燕南飞交谈，准备好后开始本场挑战。'if stage<4 else'挑战成功，可以与燕南飞辞别。')]

    def near(self,npc):
        if (self.unit is None or npc!=self.unit['actor']or self.unit['stage']!=self.stage()
            or self.ready_stage==self.unit['stage']or self.r.store.state.powers[0][0]<=0):return False
        sample=self.r._sample()
        return bool(sample and sample[0][3]==self.unit['physical'][3]
            and math.dist(sample[0][:3],self.unit['physical'][:3])<300)

    def handle(self,mid,inner):
        if int.from_bytes(inner[28:36],'big')not in self.actors.values():return None
        try:
            req=(decode_npc_function_request if mid==0x151a else decode_npc_talk_request)(inner,self.r.mall.actor)
        except ValueError as error:
            self.r.emit('heart_sword_guide_rejected',mid=mid,error=str(error));return []
        npc=req['npc']
        if mid==0xcf0:
            if self.talking==npc:self.talking=None
            return [build_npc_leave_talk(npc)]
        if mid==0xcdc:
            if not self.near(npc):return [build_npc_talk_response(npc,error=-1)]
            self.talking=npc
            row=resources()['npcs'][str(self.unit['stage'])]
            roots=tuple(v for v in row['entry']['arrays']['func']if v)
            return [build_npc_talk_response(npc,roots)]
        fn=req['function_id'];failure=[build_npc_function_response(npc,fn,error=-1)]
        if req['params']or self.talking!=npc or not self.near(npc):return failure
        stage=self.unit['stage'];row=resources()['npcs'][str(stage)]
        if fn==row['leave']:
            ack=[build_npc_function_response(npc,fn,error=0)]
            return self.r.c.instances._leave(inner,ack,voluntary=True)
        if fn!=row['ready']:return failure
        draft=copy.deepcopy(self.r.store.state);ctx=draft.travel['instance']
        ctx['casts']=(ctx['casts']+[f'heart-sword-guide:{self.token}:{stage}:ready'])[-256:]
        self.r._commit(draft)
        self.ready_stage=stage
        return [build_npc_function_response(npc,fn,error=0),*self.clear()]
