"""时装召唤入口，复用唯一Store及原地图加载事务。"""
import copy,hashlib,math,time
from native_fashion_summons import FashionSummons,prepare_cast_state
import fashion_fangcun_resources as fangcun
import fashion_white_egret_resources as white_egret
from fashion_private_scene import ROOMS
from skill_protocol import decode_cast_request,build_cast_visual_probe
from skill_support import build_cast_failure
from native_system_chat import build_system_chat
from native_skill_cooldowns import binding,build_skill_cooldown
from cooldown_protocol import CooldownRow,build_cooldown_instance
from npc_protocol import (NpcSpawn,build_npc_spawn,build_npc_talk_response,build_npc_leave_talk,
    decode_npc_talk_request,decode_npc_function_request,build_npc_function_response,build_npc_turn)
from native_buff_protocol import build_buff_add,build_buff_remove

PORTALS={route.ROOT:route for route in (white_egret,fangcun)}
FUNCTIONS={route.FUNCTION for route in PORTALS.values()}

class WhiteEgretSummons(FashionSummons):
    default_spell=white_egret.ROOT

    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.talking=None

    def _sample(self,scope,route):
        if self._scope()!=scope:raise ValueError('角色或场景已改变')
        store=self.c.active[2].store
        if route.ROOT not in self.c.profile.get('_literal_book_skills',()):raise ValueError('尚未学习'+route.NAME)
        if store.state.powers[0][0]<=0:raise ValueError('角色已重伤')
        if store.state.travel.get('pending')is not None:raise ValueError('正在切换地图')
        sample=self.terrain.player_sample(scope[2],scope[0],scope[1])if self.terrain else None
        if sample is None:raise ValueError('暂时无法确认当前位置')
        return sample

    def _reject(self,route,flow,reason):
        self.emit('fashion_portal_rejected',spell=route.ROOT,flow=flow,reason=str(reason),policy=route.POLICY)
        text={'original_NeedsStatusFunc_blocked':'当前状态或地图无法使用'+route.NAME,
            'original_owned_Buff_SkillOut_blocked':'当前姿态无法使用'+route.NAME,
            'original_cosmetic_SkillOutFunc_blocked':'当前姿态无法使用'+route.NAME}.get(str(reason),str(reason))
        return [build_cast_failure(route.ROOT,flow),build_system_chat('【'+route.NAME+'】'+text,server_time=int(time.time()))]

    def handle(self,mid,packet):
        if mid==0x172 and len(packet)>=39:
            route=PORTALS.get(int.from_bytes(packet[32:36],'big'))
            if route is not None:return self._cast(packet,route)
        if mid in(0xcdc,0xcf0,0x151a):return self._interaction(mid,packet)
        context=self.c.active[2].store.state.travel.get('instance')if len(self.c.active)>=3 else None
        if context and ROOMS.get(context['plane_id'])==context['map_id'] and mid in(0x4e2f,0xcab,0x5079):
            return self._leave(mid,packet,context)
        return None

    def _cast(self,packet,route):
        scope=self._scope()
        if scope is None or int.from_bytes(packet[16:24],'big')!=scope[0]:return []
        spell=route.ROOT;flow=int.from_bytes(packet[36:38],'big');key=(scope,spell,flow)
        cooldown=(scope[0],spell)
        if key in self.seen:return []
        try:
            cd_binding=binding(spell)
            gcd_group=next((group for group in cd_binding['groups'] if group['id']==0),None)
            gcd_manager=self.c.fashion_summons
            if self.clock()<self.cooldowns.get(cooldown,0):raise ValueError(route.NAME+'尚在冷却')
            if gcd_group is not None and self.clock()<gcd_manager.cooldowns.get((scope[0],0),0):
                raise ValueError(route.NAME+'动作尚在公共冷却')
            req=decode_cast_request(packet)
            if not math.isfinite(req['caster_direction']):raise ValueError('施放方向无效')
            sample=self._sample(scope,route);data=route.material();entry=self.c.active[0].entry_skills;store=self.c.active[2].store
            battle=sample.get('native_status',{}).get('battle',{})
            if battle.get('known')is not True:raise ValueError('暂时无法确认角色状态')
            context=dict(scope=scope,powers=store.state.powers,battle=battle['value'],literal_book_root=spell)
            entry.check(data['root'],entry.fresh_state(scope),context)
            from literal_skill_books import before_cast
            before_cast(entry,data['root'],entry.fresh_state(scope),context)
            state,serial,status=prepare_cast_state(entry,data['root'],scope,sample,store)
            next_serial=self.serial+1
            actor=(2<<48)|int.from_bytes(hashlib.sha256(f'white-egret:{self.c.session_nonce}:{scope}:{next_serial}'.encode()).digest()[:6],'big')
            row=data['template'];x,y,z,layer=sample['position']
            spawn=build_npc_spawn(NpcSpawn(actor,route.NPC,x,y,z,layer=layer,name=row['name'],level=row['level'],
                direction=req['caster_direction'],hp=row['hp'],camp=row['camp'],nature=row['nature'],lord_rid=scope[0]))
            buff=build_buff_add(actor,route.BUFF,actor,1,0,run_forever=True)
            visual=build_cast_visual_probe(spell,scope[0],flow,routine=0x101,caster_direction=req['caster_direction'])
            cd=build_skill_cooldown(cd_binding,total_ms=route.CD_MS)
            gcd_duration=int(gcd_group['duration_ms']) if gcd_group is not None else None
            gcd=(build_cooldown_instance([CooldownRow(0,gcd_group['id'],gcd_duration,gcd_duration)])
                if gcd_group is not None else None)
            store._commit(copy.deepcopy(store.state))
        except OSError:return self._reject(route,flow,'暂时无法召唤，请重试')
        except ValueError as error:return self._reject(route,flow,error)
        out=self.clear_group(spell);entry.cancel('other_accepted_cast');entry.scope=scope;entry.state=state;entry.serial=serial
        accepted_at=self.clock()
        self.serial=next_serial;self.cooldowns[cooldown]=accepted_at+route.CD_MS/1000;self.seen[key]=True
        if len(self.seen)>256:self.seen.pop(next(iter(self.seen)))
        self.groups[spell]=dict(scope=scope,actors=(actor,),until=self.clock()+route.LEASE_MS/1000,
            position=tuple(sample['position']),physical_position=tuple(sample['physical_position']),
            store=store,entry=entry,sender=self.terrain.sender,
            birth_removals=(build_buff_remove(actor,route.BUFF,1),))
        if gcd_group is not None:
            gcd_until=gcd_manager.clock()+gcd_duration/1000
            gcd_manager.cooldowns[(scope[0],0)]=gcd_until
            gcd_manager.performance_gcd=(scope[0],gcd_until,gcd_duration)
        self.emit('fashion_portal_spawned',spell=spell,flow=flow,actor=actor,template=route.NPC,
            position=(x,y,z,layer),buff=route.BUFF,lifetime_ms=route.LEASE_MS,policy=route.POLICY)
        return [*out,*status,visual,cd,spawn,buff]+([gcd] if gcd is not None else [])

    def _point(self,group,route):
        if(group is None or group['scope']!=self._scope()
           or self.clock()>=group['until']):raise ValueError('入口已消失')
        if(self.c.active[2].store is not group['store']
           or self.c.active[0].entry_skills is not group['entry']or self.terrain.sender is not group['sender']):
            raise ValueError('入口归属已改变')
        sample=self._sample(group['scope'],route)
        if(sample['position'][3]!=group['position'][3]
           or math.dist(sample['physical_position'],group['physical_position'])>=300):raise ValueError('请靠近入口')
        return sample

    def _interaction(self,mid,packet):
        if not self.c.role:return None
        owner=self.c.role['actor_id']
        req=(decode_npc_function_request if mid==0x151a else decode_npc_talk_request)(packet,owner)
        actor=req['npc']
        portal_function=mid==0x151a and req['function_id'] in FUNCTIONS
        if portal_function:
            progress=self.c.active[2].store.state.travel
            token=hashlib.sha256(self.c.session_nonce.encode()+packet).hexdigest()
            if token in progress['history']or progress['pending']and progress['pending']['token']==token:return []
        spell=next((key for key,group in self.groups.items() if actor in group['actors']),None)
        if spell is None and not portal_function:return None
        if mid==0xcf0:
            if self.talking==actor:self.talking=None
            return [build_npc_leave_talk(actor)]
        try:
            if spell is None:raise ValueError('入口已消失')
            route=PORTALS[spell];group=self.groups[spell]
            if mid==0x151a and(req['function_id']!=route.FUNCTION or req['params']):raise ValueError('入口功能无效')
            sample=self._point(group,route)
            if mid==0xcdc:
                self.talking=actor;pos=group['position']
                direction=math.atan2(sample['physical_position'][1]-pos[1],sample['physical_position'][0]-pos[0])
                self.emit('fashion_portal_talk',spell=spell,actor=actor,function=route.FUNCTION)
                # 原2468530先按模板加入满足IsSummon的静态根；CE5只补充且不去重。
                return [build_npc_turn(actor,direction),build_npc_talk_response(actor)]
            return self._enter(packet,actor,route)
        except(OSError,ValueError)as error:
            self.emit('fashion_portal_interaction_rejected',spell=spell,actor=actor,reason=str(error))
            return [build_npc_function_response(actor,req['function_id'],error=-1)]if mid==0x151a else [build_npc_talk_response(actor,error=-1)]

    def _enter(self,packet,actor,route):
        c=self.c;travel=c.travel;progress=c.active[2].store.state.travel
        token=hashlib.sha256(c.session_nonce.encode()+packet).hexdigest()
        if token in progress['history']or progress['pending']and progress['pending']['token']==token:return []
        if progress.get('instance'):raise ValueError('请先退出当前位面')
        target=copy.deepcopy(route.material()['arrival'])
        instance_id=int.from_bytes(hashlib.sha256(b'white-egret-room\0'+token.encode()).digest()[:8],'big')or 1
        context=dict(id=instance_id,plane_id=route.PLANE,map_id=route.MAP,origin=travel.current_location(),location=target,
            created=int(time.time()),phase='loading',session=c.session_nonce,hp={},dead=[],casts=[])
        packets=travel.change_instance(target,context,token,
            [build_npc_function_response(actor,route.FUNCTION,error=0),build_npc_leave_talk(actor)])
        self.emit('fashion_portal_enter_started',spell=route.ROOT,actor=c.role['actor_id'],
            plane=route.PLANE,map_id=route.MAP,instance=instance_id,policy=route.POLICY)
        return packets

    def _leave(self,mid,packet,context):
        from static.travel.travel_protocol import decode_return,return_response
        from static.dungeons.entry_protocol import decode_waypoint_instance
        from static.dungeons.designer_event_protocol import decode_loadpro_exit
        owner=self.c.role['actor_id'];ack=[]
        if mid==0x4e2f:decode_return(packet,owner);ack=[return_response(0)]
        elif mid==0x5079:decode_loadpro_exit(packet,owner)
        else:
            req=decode_waypoint_instance(packet,owner,leave=True)
            if req['target_map_id']not in(0,context['origin']['map_id']):return []
        try:
            if context['session']!=self.c.session_nonce:raise ValueError('位面归属已改变')
            token=hashlib.sha256(self.c.session_nonce.encode()+packet).hexdigest()
            return self.c.travel.change_instance(copy.deepcopy(context['origin']),None,token,ack)
        except(OSError,ValueError)as error:
            self.emit('fashion_portal_leave_rejected',plane=context['plane_id'],reason=str(error))
            return [return_response(-1)]if mid==0x4e2f else []

    def poll(self):
        out=[]
        for spell,group in list(self.groups.items()):
            if group['scope']!=self._scope():
                self.clear_group(spell)
            elif(self.clock()>=group['until']or self.c.active[2].store.state.powers[0][0]<=0
                 or spell not in self.c.profile.get('_literal_book_skills',())
                 or self.c.active[2].store is not group['store']
                 or self.c.active[0].entry_skills is not group['entry']
                 or self.terrain.sender is not group['sender']):out.extend(self.clear_group(spell))
        return out

    def clear_group(self,spell=None,*,replacement_state=None,animate=True):
        group=self.groups.get(self.default_spell if spell is None else spell)
        if group and self.talking in group['actors']:self.talking=None
        return super().clear_group(spell,replacement_state=replacement_state,animate=animate)

    def clear(self):
        self.talking=None
        return super().clear()

    def sync_cooldown(self):
        if not self.c.role:return []
        out=[]
        for spell,route in PORTALS.items():
            if spell not in self.c.profile.get('_literal_book_skills',()):continue
            key=(self.c.role['actor_id'],spell)
            remaining=math.ceil((self.cooldowns.get(key,0)-self.clock())*1000)
            if remaining>0:
                out.append(build_skill_cooldown(binding(spell),remaining_ms=min(remaining,route.CD_MS),total_ms=route.CD_MS))
        return out
