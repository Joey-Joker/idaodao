"""演武傀儡复用私有场景战斗处理，模式切换不产生话本奖励。"""
import copy,hashlib,math,time

from native_dungeon_runtime import DungeonRuntime,MAPS
from native_dungeon_content import reward_quote
from native_dungeon_packets import build_unit_powers,build_npc_stop
from native_buff_protocol import build_buff_add,build_buff_remove
from native_system_chat import build_system_chat
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from skill_protocol import build_cast_visual_probe,decode_cast_request
from skill_support import build_cast_failure
from skill_movement_protocol import MovePoint,with_move_path
from native_yanwu import MAP,PLANE,resources

MODES={1:10112320,3:10112322,2:10112321}
RESPAWN_SECONDS=3 # 沿用离线战斗的死亡展示间隔，随后恢复练习。
# 原技能CD/Curve和AI参数见static/yanwu/mode_effects.json；数值AI的调度为本地重建。
ROLL_SKILL=122504463;RETURN_SKILL=122504464
ROLL_SECONDS=.49833300709724426;RETURN_SECONDS=.9916670024394989
ROLL_DISTANCE=700;ROLL_COOLDOWN=1.;ROLL_WINDOW=1.5

class YanwuRuntime(DungeonRuntime):
    def __init__(self,*args,reward_provider=reward_quote,supported_maps=None,**kwargs):
        self.dungeon_rewards=reward_provider
        super().__init__(*args,reward_provider=self._rewards,
            supported_maps=set(MAPS if supported_maps is None else supported_maps)|{MAP},**kwargs)

    def _rewards(self,map_id,boss_id,rng):
        return [] if map_id==MAP else self.dungeon_rewards(map_id,boss_id,rng)

    def reset(self):
        super().reset()
        self.yanwu_mode=None;self.yanwu_generation=0;self.yanwu_deadline=None
        self.yanwu_motion=None;self.yanwu_returning=None

    def _notice(self,text):
        if self.context and self.context['map_id']==MAP:
            # 通用致死路径仍完成伤害结算，演武不播报话本通关。
            return []
        return super()._notice(text)

    def scene_loaded(self,map_id):
        if map_id!=MAP:return super().scene_loaded(map_id)
        self.reset();ctx=self.context
        if not ctx or ctx['map_id']!=MAP or ctx['plane_id']!=PLANE:return []
        self.instance=ctx['id'];self.scene=self.c.npcs.scene
        from static.dungeons.designer_event_protocol import fresh_full_data,actor_membership
        from intro_protocol import build_generic_event
        self.emit('yanwu_training_ready',instance=self.instance,map_id=MAP)
        return [self._camp(),fresh_full_data(PLANE,ctx['created']),actor_membership(self.mall.actor,PLANE),
            build_generic_event(1,PLANE,667497,(0,0,0,0))]

    def select_yanwu_mode(self,mode):
        if not self.active() or self.context['map_id']!=MAP:raise ValueError('当前不在演武区')
        if mode not in MODES:raise ValueError('未知演武模式')
        data=resources();template=MODES[mode];key=str(template)
        definition=data['definitions'][key];attrs=definition['attributes'];point=data['points'][key]
        native=data['native_definitions'][key]
        if not native['selectable'] or native['hide_condition'] or native['attribute_template_id']:
            raise ValueError('演武傀儡原始资源不可用')
        row=dict(boss_id=point['instance_id'],template_id=template,name=native['name'],level=native['level'],
            max_hp=int(attrs['nMAX_HP']),position=dict(x=point['position']['x'],y=point['position']['y'],layer=0),
            skills=[],original_definition=definition,basic_attack_skill=None)
        old=self.boss or (self.yanwu_returning['boss'] if self.yanwu_returning else None)
        packets=[build_npc_leave(old['actor'])] if old else []
        proposed=copy.deepcopy(self.store.state);ctx=proposed.travel['instance']
        ctx.update(hp={},dead=[],casts=[],phase='active')
        self._commit(proposed)
        packets.extend(self._clear_casts())
        self.casts.clear();self.boss=None;self.pending_height=None;self.retry_height=0
        self.rows=[row];self.index=0;self.yanwu_mode=mode;self.yanwu_generation+=1
        self.yanwu_deadline=None;self.next_stage=0
        self.yanwu_motion=None;self.yanwu_returning=None
        packets.append(self._camp())
        self.emit('yanwu_mode_selected',instance=self.instance,mode=mode,template=template,generation=self.yanwu_generation)
        return packets

    def _spawn(self,row,ground,*,reset_health=False,store_draft=None):
        if self.context['map_id']!=MAP:return super()._spawn(row,ground,reset_health=reset_health,store_draft=store_draft)
        token=f'yanwu:{self.instance}:{row["boss_id"]}:{self.yanwu_generation}'.encode()
        actor=(2<<48)|int.from_bytes(hashlib.sha256(token).digest()[:6],'big')
        attrs=row['original_definition']['attributes'];maximum=row['max_hp'];md=int(attrs['nMAX_DINGLI'])
        p=row['position'];wire=(p['x'],p['y'],ground['wire_z'],p['layer'])
        physical=(p['x'],p['y'],ground['physical_z'],p['layer'])
        point=resources()['points'][str(row['template_id'])]
        n=NpcSpawn(actor,row['template_id'],*wire[:3],layer=wire[3],name=row['name'],level=row['level'],
            instance_id=point['instance_id'],hp=(maximum,maximum),camp=int(attrs['dwGang']),
            nature=int(attrs['dwAttitude']),direction=point['heading'])
        packets=[build_npc_spawn(n),build_unit_powers(actor,hp=(maximum,maximum),dingli=(md,md))]
        born=[]
        for action in row['original_definition']['born_actions']:
            if action['attributes']['mName']!='AddBuff':continue
            params={p['mName']:p['mValue'] for p in action['params']};buff=int(params['sBuffID'])
            packets.append(build_buff_add(actor,buff,actor,len(born)+1,0,run_forever=True))
            born.append(buff)
        proposed=copy.deepcopy(self.store.state)
        proposed.travel['instance']['hp'][str(actor)]=[maximum,maximum]
        self._commit(proposed)
        self.boss=dict(row=row,actor=actor,hp=(maximum,maximum),dingli=(md,md),wire=wire,physical=physical,
            spawn_wire=wire,spawn_physical=physical,aggro=False,phase=0,next_attack=0,skill_ready={},
            last_move=self.clock(),step=None,skill_index=0,owned_facing_radians=float(n.direction),
            owned_facing_verified=True,owned_facing_origin='原始演武傀儡出生方向',born_buffs=born,
            control_immune=2122 in born,target_is_boss=self.yanwu_mode==3,
            yanwu_rolls=0,yanwu_roll_at=0,yanwu_move_until=0,yanwu_finished=False)
        # 原出生CastSkill的目标是自身；用已测量的同点路径限定其位移终点。
        packets.append(with_move_path(build_cast_visual_probe(RETURN_SKILL,actor,0,routine=0x101,
            caster_direction=float(n.direction)),[MovePoint(*wire),MovePoint(*wire)],float(n.direction)))
        self.emit('yanwu_dummy_spawned',instance=self.instance,mode=self.yanwu_mode,actor=actor,
            template=row['template_id'],hp=maximum,dingli=md,position=wire)
        return packets

    def preflight(self,mid,inner):
        if mid==0x172 and self.active() and self.yanwu_returning:
            req=decode_cast_request(inner)
            if req['selected_target_id']==self.yanwu_returning['boss']['actor']:
                return [build_cast_failure(req['spell_id'],req['request_flow'])]
        return super().preflight(mid,inner)

    def _yanwu_query_motion(self,kind,end,direction):
        b=self.boss or self.yanwu_returning['boss'];start=b['wire']
        count=max(1,min(16,math.ceil(math.dist(start[:2],end[:2])/100)))
        points=[dict(key=f'yanwu:{self.yanwu_generation}:{kind}:{i}',
            x=round(start[0]+(end[0]-start[0])*i/count),
            y=round(start[1]+(end[1]-start[1])*i/count),layer=start[3]) for i in range(1,count+1)]
        rid=self.terrain.request(self.scene,self.mall.actor,MAP,points,start[2])
        if rid:self.yanwu_motion=dict(id=rid,kind=kind,actor=b['actor'],start=start,points=points,
            direction=direction,deadline=self.clock()+2)

    def _yanwu_motion_ready(self,entry):
        job=self.yanwu_motion
        if not job:return []
        result=self.terrain.take(job['id']);now=self.clock()
        if result is None and now<job['deadline']:return []
        self.yanwu_motion=None
        b=self.boss or (self.yanwu_returning['boss'] if self.yanwu_returning else None)
        if (not b or b['actor']!=job['actor'] or b['wire']!=job['start'] or
                not result or result.get('scene',self.scene)!=self.scene):return []
        from native_career_target_runtime import blocks_ai
        if job['kind']=='roll' and (b['hp'][0]<=0 or (entry and entry.controlled(b['actor'])) or blocks_ai(self,entry,b['actor'])):return []
        found={p['key']:p for p in result.get('points',[]) if p.get('ok')}
        if any(p['key']not in found for p in job['points']):
            b['yanwu_roll_at']=now
            return []
        ground=[found[p['key']] for p in job['points']]
        path=[MovePoint(*job['start']),*[MovePoint(p['x'],p['y'],g['wire_z'],p['layer']) for p,g in zip(job['points'],ground)]]
        end=job['points'][-1];last=ground[-1]
        physical=(end['x'],end['y'],last['physical_z'],end['layer'])
        # 已验证的短地形路径；地面高度突变不作为可用闪避路径。
        heights=[b['physical'][2],*[p['physical_z'] for p in ground]]
        if any(abs(z1-z0)>120 for z0,z1 in zip(heights,heights[1:])):return []
        skill=ROLL_SKILL if job['kind']=='roll' else RETURN_SKILL
        flow=(self.flow+1)&65535
        packet=with_move_path(build_cast_visual_probe(skill,b['actor'],flow,routine=0x101,
            caster_direction=job['direction']),path,job['direction'])
        packets=[]
        if job['kind']=='roll':
            hp=(b['hp'][1],b['hp'][1]);dingli=(b['dingli'][1],b['dingli'][1])
            proposed=copy.deepcopy(self.store.state)
            proposed.travel['instance']['hp'][str(b['actor'])]=list(hp)
            self._commit(proposed)
            if now-b['yanwu_roll_at']>ROLL_WINDOW:b['yanwu_rolls']=0
            b.update(hp=hp,dingli=dingli,yanwu_rolls=b['yanwu_rolls']+1,yanwu_roll_at=now)
            packets.append(build_unit_powers(b['actor'],hp=hp,dingli=dingli))
        else:self.yanwu_returning['arrived_at']=now+RETURN_SECONDS
        self.flow=flow
        b.update(wire=(end['x'],end['y'],last['wire_z'],end['layer']),physical=physical,
            owned_facing_radians=job['direction'],yanwu_move_until=now+(ROLL_SECONDS if job['kind']=='roll' else RETURN_SECONDS))
        self.emit('yanwu_dummy_motion',instance=self.instance,actor=b['actor'],motion=job['kind'],
            spell=skill,position=b['wire'],rolls=b['yanwu_rolls'],policy='offline-yanwu-ai-v1')
        return [packet,*packets]

    def _yanwu_combo(self,entry,player):
        now=self.clock();packets=self._yanwu_motion_ready(entry)
        returning=self.yanwu_returning
        if returning:
            b=returning['boss']
            if returning['arrived_at'] is not None:
                if now<max(returning['started']+3,returning['arrived_at']):return packets
                packets.extend(build_buff_remove(b['actor'],buff,serial) for buff,serial in ((1015,10),(1016,11)))
                packets.append(build_npc_stop(b['actor'],b['wire'],b['owned_facing_radians']))
                b.update(aggro=False,yanwu_finished=True)
                self.boss=b;self.yanwu_returning=None
                self.emit('yanwu_combo_finished',instance=self.instance,actor=b['actor'])
            elif now>=returning['started']+2 and not self.yanwu_motion:
                end=(295223,166681)
                direction=math.atan2(end[1]-b['wire'][1],end[0]-b['wire'][0])
                self._yanwu_query_motion('return',end,direction)
            return packets
        b=self.boss
        if not b or b['hp'][0]<=0 or not b['aggro'] or b['yanwu_finished']:return packets
        if b['yanwu_rolls']>=2 and now>=b['yanwu_move_until']:
            packets.extend(self._clear_casts());self.casts.clear()
            self.yanwu_motion=None
            packets.extend(build_buff_add(b['actor'],buff,b['actor'],serial,3000) for buff,serial in ((1015,10),(1016,11)))
            packets.append(build_buff_add(b['actor'],1299144,b['actor'],12,0,run_forever=True))
            packets.append(build_system_chat('连招错失良机，傀儡即将归位！',server_time=int(time.time())))
            self.yanwu_returning=dict(boss=b,started=now,arrived_at=None);self.boss=None
            self.emit('yanwu_combo_returning',instance=self.instance,actor=b['actor'])
            return packets
        from native_career_target_runtime import blocks_ai
        if (self.yanwu_motion or now<max(b['yanwu_move_until'],b['yanwu_roll_at']+ROLL_COOLDOWN)
                or entry and entry.controlled(b['actor']) or blocks_ai(self,entry,b['actor'])):return packets
        direction=math.atan2(b['physical'][1]-player[1],b['physical'][0]-player[0])
        end=(round(b['wire'][0]+ROLL_DISTANCE*math.cos(direction)),round(b['wire'][1]+ROLL_DISTANCE*math.sin(direction)))
        self._yanwu_query_motion('roll',end,direction)
        return packets

    def poll_replies(self):
        if not self.context or self.context['map_id']!=MAP:return super().poll_replies()
        from native_entry_motion import poll as poll_motion
        from native_career_target_runtime import tick as tick_targets
        packets=list(poll_motion(self))
        if not self.active():return packets
        entry=getattr(self.c.active[0],'entry_skills',None)
        packets.extend(tick_targets(self,entry))
        if self.wudu_tracking and not(entry and entry.profile.get('_description_semantics_enabled')is True and entry.profile['id']==5):
            packets.extend(self.wudu_tracking.poll())
        packets.extend(self._poll_feique_landing())
        if not self.rows:return packets
        sample=self._sample()
        if not sample:return packets
        now=self.clock();physical,wire=sample
        if self.yanwu_mode==2:
            packets.extend(self._yanwu_combo(entry,physical))
            if self.yanwu_returning:return packets
        if self.boss and self.boss['hp'][0]<=0:
            if self.yanwu_deadline is None:self.yanwu_deadline=self.next_stage or now+RESPAWN_SECONDS
            if now<self.yanwu_deadline:return packets
            packets.extend(self.select_yanwu_mode(self.yanwu_mode))
        if self.boss:return packets
        row=self.rows[0]
        if self.pending_height:
            result=self.terrain.take(self.pending_height['id'])
            if result is None and now>=self.pending_height['deadline']:result=dict(points=[])
            if result is not None:
                pending=self.pending_height;self.pending_height=None;self.retry_height=now+1
                if result.get('scene',self.scene)==self.scene:
                    point=next((p for p in result.get('points',[]) if p.get('ok') and p['key']==pending['key']),None)
                    if point:packets.extend(self._spawn(row,point))
        if not self.boss and not self.pending_height and now>=self.retry_height:
            p=row['position']
            if math.hypot(p['x']-physical[0],p['y']-physical[1])<=20000:
                self._height('spawn',p['x'],p['y'],wire[2],p['layer'])
        return packets
