"""天波府场景复用现有职业伤害、地形和死亡事务。"""
import copy,hashlib,math,re
from select import select
from socket import socket
from time import perf_counter
from intro_protocol import build_generic_event
from native_dungeon_runtime import actor_id
from native_purchase_store import copy_store_draft
from native_system_chat import build_system_chat
from story_dungeon import StoryDungeon
from static.dungeons.designer_event_protocol import full_data,actor_membership
from tianbofu_state import progress
from native_tianbofu import MAPS,NAMES,encounter,battle_rows
from native_dungeon_units import position as unit_position
from npc_protocol import build_npc_leave
from story_dialogue import SceneWave
import tianbofu_protocol as wire
import yulingong_protocol as yulingong_wire
from yulingong_catalog import scene as yulingong_scene, wood_event
from yulingong_state import progress as yulingong_progress
from native_yulingong import wood_remaining,forge_snapshot

EVENTS=(70101,70102)
START=((717240,716690),(717269,716690))
WIN=((717438,717440,717442),(717418,717420,717422))
STOP=((717422,717424,717426),(717450,717452,717454))
LEAVE=((717242,717244),(717271,717273,717464))

# 原 Common 回调；调度时机和锻炉数值由 local_fire_v1 决定。
FIRE_EVENTS={
    43001:dict(logic=44301,enter=796908,panel=797000,show=802285,start=802287,hide=796398),
    43002:dict(logic=44302,enter=797266,panel=772680,show=802511,start=802513,hide=798165),
    43003:dict(logic=44303,enter=780951,panel=772685,show=802285,start=802287,hide=798074),
    43004:dict(logic=44304,enter=737200,panel=772955),
}

class TianbofuDungeon(StoryDungeon):
    yulingong_transaction=None

    def _commit(self,proposed,*,after_store=None,resetting_encounter=False,yulingong_prepared=False):
        profile=None
        context=proposed.travel.get('instance')
        if not yulingong_prepared and context and 'yulingong' in context and self.yulingong_transaction is not None:
            profile=self.yulingong_transaction[0](proposed)
        packets=super()._commit(proposed,after_store=after_store,resetting_encounter=resetting_encounter)
        if profile is not None:packets.extend(self.yulingong_transaction[1](profile))
        return packets

    def reset(self):
        super().reset()
        self.tianbofu_notified=False
        self.tianbofu_wave=None
        self.tianbofu_walks={}
        self.tianbofu_ai_cursor=0
        self._deferred_wave_attack=False
        self._deferred_wave_phase=None
        self.yulingong_event_status=None
        self.yulingong_phase_notice=None
        self.yulingong_reward_wave=None
        self.yulingong_reward_spawned=False
        self.claim_at=0

    def _fire_event_packets(self,*names):
        event=FIRE_EVENTS[self.context['plane_id']]
        return [build_generic_event(0,event['logic'],event[name]) for name in names if name in event]

    def _fire_ui(self,*,initial=False,force=False):
        from yulingong_fire import event_values
        ctx=self.context;fire=ctx['yulingong']['fire'];event=FIRE_EVENTS[ctx['plane_id']]
        status=(fire['temp'],fire['quality'])
        phase='closed' if ctx['phase']=='complete' else fire['phase']
        packets=[]
        if force or initial or status!=self.yulingong_event_status:
            slots=[0]*32
            for slot,value in event_values(ctx).items():slots[slot]=value
            started=fire['started_at'] if fire['started_at'] is not None else ctx['created']
            packets.append(full_data(event['logic'],int(started),event_ints=slots))
            self.yulingong_event_status=status
        if initial:
            packets.append(actor_membership(self.mall.actor,event['logic']))
            packets.extend(self._fire_event_packets('enter'))
        if initial or phase!=self.yulingong_phase_notice:
            if phase=='closed':
                packets.extend(self._fire_event_packets('hide'))
                packets.append(actor_membership(self.mall.actor,event['logic'],leave=True))
            else:
                packets.extend(self._fire_event_packets('panel','show'))
                if phase=='forging':packets.extend(self._fire_event_packets('start'))
            self.yulingong_phase_notice=phase
        return packets

    def fire_action(self,operation,request_id=None,expected_instance=None):
        from native_purchase_store import transaction_lock
        from native_yulingong import prepare_victory,prepare_failure
        from yulingong_fire import action
        from yulingong_state import ensure_local
        if request_id is not None and (type(request_id)is not str or re.fullmatch('[0-9a-f]{32}',request_id)is None):
            raise ValueError('离火请求编号须为32位小写十六进制')
        from native_yulingong_team_run import saved_team_entry
        team_entry=saved_team_entry(self.store)
        if team_entry is not None:
            ctx=self.context
            if (not self.active() or 'fire' not in ctx['yulingong']
                    or expected_instance is not None and ctx['id']!=expected_instance):
                raise ValueError('请在已加载的离火实例中操作')
            fire=ctx['yulingong']['fire']
            if request_id is None:
                request_id=hashlib.sha256(
                    f'yulingong-team-fire:{self.c.session_nonce}:{ctx["id"]}:{operation}:{fire["updated_at"]}'.encode()
                ).hexdigest()[:32]
            self.c.team.registry.yulingong_runs.act(self.c,team_entry[0],
                dict(operation='fire',action=operation),request_id)
            packets=[build_system_chat('【本地离火】队伍锻炉操作已共同提交。',server_time=int(self.store.wall_clock()))]
            packets.extend(self._fire_ui(force=True))
            return packets
        transaction_packets=[]
        with transaction_lock(self.store):
            if (not self.active() or 'fire' not in self.context.get('yulingong',{})
                    or self.store.state.travel.get('pending')):
                raise ValueError('请在已加载的离火实例中操作')
            ctx=self.context
            if expected_instance is not None and ctx['id']!=expected_instance:
                raise ValueError('离火实例已变更，请刷新后重新操作')
            command=dict(action='yulingong_fire',operation=operation,instance=str(ctx['id']))
            old=self.store.state.gm_history.get(request_id) if request_id is not None else None
            if old is not None:
                self.store.assert_current_save()
                if old['command']!=command:raise ValueError('离火请求编号已用于其他操作或实例')
                message=old['result']['message']
            else:
                if self.store.state.powers[0][0]<=0:raise ValueError('角色死亡时不能操作离火锻炉')
                if request_id is not None and len(self.store.state.gm_history)>=4096:
                    raise ValueError('GM操作记录已满')
                proposed=copy.deepcopy(self.store.state)
                message=action(proposed,operation,self.store.wall_clock())
                prepare_victory(proposed,self.rows,now=self.store.wall_clock())
                if (proposed.travel['instance']['phase']=='complete'
                        and proposed.travel['instance']['yulingong']['fire']['phase']=='failed'):
                    prepare_failure(proposed,now=int(self.store.wall_clock()))
                ensure_local(proposed.travel)
                if request_id is not None:
                    proposed.gm_history[request_id]=dict(command=command,result=dict(message=message))
                transaction_packets=self._commit(proposed)
        packets=[*transaction_packets,build_system_chat(message,server_time=int(self.store.wall_clock())),
                 *self._fire_ui(force=old is not None)]
        if old is None and self.context['phase']=='complete':packets.extend(self._poll_yulingong())
        return packets

    def fire_npc(self,inner):
        from npc_protocol import decode_npc_function_request,build_npc_function_response,build_npc_leave_talk
        request=decode_npc_function_request(inner,self.mall.actor)
        npc,function=request['npc'],request['function_id']
        try:
            if (function!=269405100 or request['params'] or not self.active()
                    or 'fire' not in self.context.get('yulingong',{})
                    or self.context['plane_id'] not in (43001,43002,43003)
                    or self.context['phase']!='active' or self.c.npcs.map_id!=self.context['map_id']
                    or self.c.npcs.talking!=npc):
                raise ValueError('请在离火锻炉前与锻造大师交谈')
            point=self.c.npcs.interaction_point(npc)
            if point is None or (point['template_id'],point['instance_id'])!=(2694051,4):
                raise ValueError('离火锻造大师RID或距离不符')
            token=hashlib.sha256(self.c.session_nonce.encode()+inner).hexdigest()[:32]
            packets=self.fire_action('start',token)
        except ValueError:
            return [build_npc_function_response(npc,function,error=-1)]
        return [build_npc_function_response(npc,function,error=0),build_npc_leave_talk(npc),*packets]

    def _wood_event_packets(self,*callbacks):
        event=wood_event(self.context['plane_id'])
        return [build_generic_event(0,event['logic_id'],event['callbacks'][name])
                for name in callbacks]

    def _wood_event_sync(self):
        challenge=self.context['yulingong'];wood=challenge['wood']
        if wood['phase']=='complete':
            remaining=max(0,int(wood.get('reward_until',0))-int(self.store.wall_clock()))
        else:
            remaining=max(0,math.ceil(wood_remaining(self)))
        status=(remaining,wood['score'],wood['rings'])
        if status==self.yulingong_event_status:return []
        self.yulingong_event_status=status
        slots=[0]*32
        slots[2],slots[19],slots[22]=status
        event=wood_event(self.context['plane_id'])
        return [full_data(event['logic_id'],self.context['created'],event_ints=slots)]

    def _notice(self,text):
        if self.context and self.context['map_id']in MAPS:return []
        return super()._notice(text)

    def scene_loaded(self,map_id):
        ctx=self.context
        if ctx and 'yulingong' in ctx:
            from native_yulingong_team_run import saved_team_entry
            team_entry=saved_team_entry(self.store)
            from native_raid_team import RaidTeam
            if team_entry is not None and (type(self.c.team)is not RaidTeam
                    or not self.c.team.registry.yulingong_runs.has_run(self.c,team_entry[0])):
                self.reset()
                return [build_system_chat(
                    '【本地组队规则】多人羽林宫的共享运行记录已失效；为避免拆成单人场次，当前存档保持原样。',
                    server_time=int(self.store.wall_clock()))]
            if self.active() and ctx['map_id']==map_id:return []
            self.reset();ctx=self.context
            if not ctx or ctx['map_id']!=map_id:return []
            from native_yulingong import battle_rows as yulingong_battle_rows
            ylg_scene=yulingong_scene(ctx['yulingong']['level'],ctx['plane_id'])
            self.maps=self.regular_maps|{map_id};self.intros=self.attack_provider=None
            self.instance=ctx['id'];self.scene=self.c.npcs.scene
            elapsed=max(0,int(self.store.wall_clock())-ctx['created'])
            self.reference_run_started=self.clock()-elapsed;self.rows=yulingong_battle_rows(ctx)
            self.tianbofu_wave=SceneWave(self,0)
            if 'fire' in ctx['yulingong']:
                packets=[]
                if ctx['plane_id']!=43004:
                    # 三份离火 Designer 的 MonsterPoint=4；定义见 fire_npc_definitions_20261126.json。
                    npcs=self.c.npcs
                    if not npcs.ready or '4' not in npcs.points:
                        packets.extend(npcs.attach_service_point(
                            dict(instance_id=4,template_id=2694051,position=dict(x=210078,y=294136)),
                            dict(id=2694051,name='天工阁锻造大师',type=1,level=150,avatar_id=770000109,selectable=1)))
                    npcs.functions['npcs']['2694051']=dict(unconditional_roots=[269405100])
                return [*packets,self._camp(),*self._fire_ui(initial=True),
                        *self._notice('【本地离火】与锻造大师交互开炉；击败场内敌人补充铁料，控温锻造至品质100完成。'
                            if ctx['plane_id']!=43004 else '【本地离火】600秒内击败首领。')]
            if 'wood' in ctx['yulingong']:
                event=wood_event(ctx['plane_id'])
                wood_phase=ctx['yulingong']['wood']['phase']
                notice={
                    'capture':'震木：在300秒内使用5枚乾金环捕捉树灵；小树苗加3分，树人宝宝加20分，随后击败大树人。',
                    'boss':'震木：捕捉阶段已完成，击败大树人完成挑战。',
                    'complete':'震木：树人已被击败，请在剩余时间内领取奖励。',
                    'failed':'震木：挑战已结束，可离场后重新挑战。',
                }[wood_phase]
                packets=[self._camp(),*self._notice(notice)]
                if wood_phase!='complete':
                    packets.extend(self._wood_event_sync())
                packets.append(actor_membership(self.mall.actor,event['logic_id']))
                if wood_phase=='capture':
                    packets.extend(self._wood_event_packets(
                        'enter','capture_panel','show_capture_bar','capture_start'))
                    self.yulingong_phase_notice='capture'
                elif wood_phase=='complete':
                    from native_yulingong import wood_reward_claimed, wood_reward_open
                    if (wood_reward_open(ctx, self.store.wall_clock())
                            and not wood_reward_claimed(ctx,self.store.state.travel)):
                        packets.extend(self._wood_event_packets('enter','reward_panel'))
                        packets.extend(self._wood_event_sync())
                        self.yulingong_phase_notice='complete'
                    else:
                        packets.extend(self._wood_event_packets('leave'))
                        self.yulingong_phase_notice='closed'
                elif wood_phase=='boss':
                    packets.extend(self._wood_event_packets('enter','boss_start','show_capture_bar'))
                    self.yulingong_phase_notice='boss'
                else:
                    packets.extend(self._wood_event_packets('leave'))
                    self.yulingong_phase_notice='closed'
                return packets
            wave_count=1+max(group['wave'] for group in ylg_scene['groups'])
            self.emit('yulingong_battle_ready',instance=self.instance,node=ctx['yulingong']['node_id'],
                      waves=wave_count,
                      enemies=len(self.rows))
            return [self._camp(),*self._notice(
                f"{ylg_scene['title']}：按区域顺序清剿{wave_count}波敌人；"
                f"击败全部{len(self.rows)}名敌人即可通关。")]
        if ctx and 'shensi' in ctx:
            if self.active()and ctx['map_id']==map_id:return []
            self.reset();ctx=self.context
            if not ctx or ctx['map_id']!=map_id:return []
            from native_shensi import battle_rows as shensi_rows
            self.maps=self.regular_maps|{map_id}
            self.intros=self.attack_provider=None
            self.instance=ctx['id'];self.scene=self.c.npcs.scene
            self.reference_run_started=self.clock();self.rows=shensi_rows(ctx['shensi']['season'],ctx['shensi']['level'])
            self.tianbofu_wave=SceneWave(self,0)
            self.emit('shensi_battle_ready',instance=self.instance,season=ctx['shensi']['season'],
                      level=ctx['shensi']['level'],enemies=len(self.rows))
            return [self._camp(),*self._notice(
                f"神思之战第{ctx['shensi']['level']}关：击败本关全部敌人即可通关。")]
        if map_id not in MAPS:
            return super().scene_loaded(map_id)
        if self.active()and self.context['map_id']==map_id:return []
        self.reset();ctx=self.context
        if not ctx or ctx['map_id']!=map_id:return []
        mode,round_no=encounter(ctx)
        self.maps=self.regular_maps|MAPS;self.intros=self.attack_provider=None
        self.instance=ctx['id'];self.scene=self.c.npcs.scene
        self.reference_run_started=self.clock();self.rows=battle_rows(ctx)
        self.tianbofu_wave=SceneWave(self,0)
        self.emit('tianbofu_battle_ready',instance=self.instance,mode=mode,round=round_no,enemies=len(self.rows))
        packets=[self._camp(),full_data(EVENTS[mode],ctx['created']),actor_membership(self.mall.actor,EVENTS[mode])]
        if ctx['phase']=='active':packets.extend(build_generic_event(0,EVENTS[mode],cue)for cue in START[mode])
        return packets

    def preflight(self,mid,inner):
        from native_yulingong_team_run import saved_team_entry
        if saved_team_entry(self.store) is not None:
            from native_purchase_store import purchase_save_guard
            with self.c.team.registry.lock,purchase_save_guard:
                self._sync_yulingong_team_battle()
                return self._preflight_yulingong(mid,inner)
        return self._preflight_yulingong(mid,inner)

    def _preflight_yulingong(self,mid,inner):
        if mid==0x172 and self.active()and(self.context['map_id']in MAPS or 'shensi'in self.context or 'yulingong'in self.context):
            expired=self.context['phase']=='complete'
            if 'wood' in self.context.get('yulingong', {}):
                expired=expired or wood_remaining(self)<=0
            if 'fire' in self.context.get('yulingong',{}):
                from yulingong_fire import TIME_LIMITS
                fire=self.context['yulingong']['fire']
                expired=expired or fire['phase'] in ('complete','failed') or (fire['started_at'] is not None
                    and self.store.wall_clock()-fire['started_at']>=TIME_LIMITS[fire['plane_id']])
            if 'shensi'not in self.context and 'yulingong' not in self.context:
                mode,_=encounter(self.context)
                expired=expired or self.clock()-self.reference_run_started>=(61,181)[mode]
            if expired:
                from skill_protocol import decode_cast_request
                from skill_support import build_cast_failure
                req=decode_cast_request(inner)
                return [build_cast_failure(req['spell_id'],req['request_flow'])]
        return super().preflight(mid,inner)

    def before_leave(self):
        if self.context and 'yulingong' in self.context:
            from native_yulingong_team_run import saved_team_entry
            if saved_team_entry(self.store) is not None:return []
            event=wood_event(self.context['plane_id']) if 'wood' in self.context['yulingong'] else None
            packets=[]
            if event and self.context['phase']!='complete' and wood_remaining(self)<=0:
                packets.extend(self.poll_replies())
            if self.context['phase']!='complete':
                from native_yulingong import prepare_failure
                proposed=copy.deepcopy(self.store.state)
                context=proposed.travel['instance'];context['phase']='complete'
                if event:context['yulingong']['wood']['phase']='failed'
                if 'fire' in context['yulingong']:
                    fire=context['yulingong']['fire']
                    fire.update(phase='failed',updated_at=self.store.wall_clock())
                    if fire['started_at'] is None:fire['started_at']=fire['updated_at']
                prepare_failure(proposed,now=int(self.store.wall_clock()))
                packets.extend(self._commit(proposed))
            packets.extend(super().before_leave())
            if 'fire' in self.context['yulingong']:
                packets.extend(self._fire_event_packets('hide'))
                packets.append(actor_membership(self.mall.actor,FIRE_EVENTS[self.context['plane_id']]['logic'],leave=True))
            if event:
                if not self.tianbofu_notified:packets.extend(self._wood_event_packets('leave'))
                packets.append(actor_membership(self.mall.actor,event['logic_id'],leave=True))
            return packets
        packets=super().before_leave()
        pair=encounter(self.context)
        if pair is not None:
            mode,_=pair
            packets.extend(self._clear_casts())
            packets.extend(build_generic_event(0,EVENTS[mode],cue)for cue in LEAVE[mode])
            packets.append(actor_membership(self.mall.actor,EVENTS[mode],leave=True))
        return packets

    def _retry(self,*,preserve_encounter=False):
        context=self.context
        is_shensi='shensi' in context
        if not is_shensi and 'yulingong' not in context and encounter(context)is None:
            return super()._retry(preserve_encounter=preserve_encounter)
        from native_dungeon_packets import build_same_scene_revive
        proposed=copy_store_draft(self.store.state)
        for index in (0,1):proposed.powers[index]=(proposed.powers[index][1],proposed.powers[index][1])
        md=self.c.profile['fight'][62]
        revive=build_same_scene_revive(self.mall.actor,hp=proposed.powers[0],mp=proposed.powers[1],
            dingli=(md,md),position=self.checkpoint)
        self._commit(proposed)
        self.effect.powers[3]=(md,md)
        self.dead_at=None
        if is_shensi:
            self.c.movement.sampled=False
            self.emit('dungeon_player_retried',instance=self.instance,checkpoint=self.checkpoint)
        return [*self._clear_casts(),*revive]

    def accepted(self,packets,request=None):
        from native_yulingong_team_run import saved_team_entry
        if saved_team_entry(self.store) is not None:
            from native_purchase_store import purchase_save_guard
            with self.c.team.registry.lock,purchase_save_guard:
                shared=self._sync_yulingong_team_battle()
                return [*shared,*self._accepted_yulingong(packets,request)]
        return self._accepted_yulingong(packets,request)

    def _accepted_yulingong(self,packets,request=None):
        from native_dungeon_damage import DamageRejected
        try:
            if self.active() and 'wood' in self.context.get('yulingong', {}):
                wood=self.context['yulingong']['wood']
                if wood['phase']=='failed' or self.context['phase']!='complete' and wood_remaining(self)<=0:
                    return self.poll_replies()
            return super().accepted(packets,request)
        except DamageRejected as error:
            if error.code not in ('tianbofu_challenge_ended','yulingong_wood_expired','yulingong_fire_ended'):raise
            return self.poll_replies()
        finally:
            if self.active()and(self.context['map_id']in MAPS or 'shensi'in self.context or 'yulingong'in self.context):self._living_primary()

    def _sync_yulingong_team_battle(self):
        from native_yulingong_team_run import saved_team_entry
        if (saved_team_entry(self.store) is None or not self.active()
                or 'yulingong' not in self.context or self.instance!=self.context['id']):
            return []
        from native_dungeon_packets import build_unit_dead,build_unit_powers
        packets=[]
        context=self.context
        for node in self.dungeon_units.values():
            hp=context['hp'].get(str(node['actor']))
            if hp is None or tuple(hp)==tuple(node['hp']):continue
            node['hp']=tuple(hp)
            packets.append(build_unit_powers(node['actor'],hp=node['hp']))
            if node['hp'][0]==0 and not node.get('yulingong_team_death_sent'):
                node['yulingong_team_death_sent']=True
                packets.append(build_unit_dead(node['actor'],timestamp=int(self.store.wall_clock())))
        self._living_primary()
        return packets

    def _living_primary(self):
        fallback=None if 'yulingong' in self.context else self.boss
        self.boss=next((node for node in self.dungeon_units.values()if node['hp'][0]>0),fallback)

    def _poll_wave(self):
        from native_entry_motion import poll as poll_motion
        from native_career_target_runtime import tick,blocks_ai,incoming_ready
        entry=self.c.active[0].entry_skills
        packets=poll_motion(self)
        if self.wudu_tracking and not(entry and entry.profile.get('_description_semantics_enabled')is True and entry.profile['id']==5):
            packets.extend(self.wudu_tracking.poll())
        packets.extend(tick(self,entry))
        sample=self._sample()
        if sample is None:return packets
        player,wire=sample;now=self.clock()
        may_spawn='yulingong' not in self.context or self.context['phase']=='active'
        if may_spawn and (not self.dungeon_units or 'yulingong' in self.context):
            remaining=[row for row in self.rows
                       if actor_id(self.instance,row['boss_id'])not in self.context['dead']
                       and actor_id(self.instance,row['boss_id'])not in self.dungeon_units]
            if 'yulingong' in self.context:
                from native_yulingong import rows_for_wave
                remaining=rows_for_wave(remaining,self.context)
            if remaining:
                existing_units=self.dungeon_units
                spawned=self.tianbofu_wave.spawn(remaining[:64],wire[2])
                if not spawned:return packets
                if existing_units:
                    self.dungeon_units={**existing_units,**self.dungeon_units}
                for node in self.dungeon_units.values():
                    if 'spawn_wire' in node:continue
                    node.update(spawn_wire=node['wire'],spawn_physical=node['physical'],phase=0,next_attack=now+1,
                        skill_ready={},last_move=now,skill_index=0,
                        target_is_boss=self.context['map_id']in(754000,756000))
                    if 'yulingong' in self.context:
                        from native_yulingong import npc_spawn_buffs
                        spawned.extend(npc_spawn_buffs(node['actor'],node['row']))
                    import native_pve_boss_engine as pve_engine
                    spawned.extend(pve_engine.init_unit(self,node,now))
                self._living_primary()
                self.checkpoint=tuple(round(v) for v in player)
                packets.extend(spawned)
                event='shensi_wave_spawned'if 'shensi'in self.context else'tianbofu_wave_spawned'
                self.emit(event,instance=self.instance,enemies=len(self.dungeon_units))
        packets.extend(self._poll_feique_landing())
        if not self.dungeon_units or not incoming_ready(self,entry):return packets
        nodes=tuple(self.dungeon_units.values());cursor=self.tianbofu_ai_cursor%len(nodes)
        deadline=perf_counter()+.01
        for offset,node in enumerate(nodes[cursor:]+nodes[:cursor]):
            # 完整处理当前单位事务后让出线程，下一轮从后继继续，给技能收发留出机会。
            if offset and perf_counter()>=deadline:break
            self.tianbofu_ai_cursor=(cursor+offset+1)%len(nodes)
            if self.store.state.powers[0][0]<=0 or self.context['phase']!='active':break
            if node['hp'][0]<=0:continue
            node['physical'],node['wire']=unit_position(node,now)
            if node['step']and now>=node['step']['end_at']:node['step']=None
            # 旧话本普攻/寻路以 boss 表示当前攻击者；目标集合始终由 dungeon_units 提供。
            primary=self.boss;self.boss=node
            self.pending_height,self.retry_height=self.tianbofu_walks.get(node['actor'],(None,0))
            try:
                import native_pve_boss_engine as pve_engine
                packets.extend(pve_engine.tick_unit(self,node,now))
                if blocks_ai(self,entry,node['actor'])or entry and entry.controlled(node['actor'],include_npc_suppression=False):
                    self._cancel_walk_query()
                    packets.extend(self._interrupt_boss_stage(node,now))
                    continue
                attrs=node['row']['original_definition']['attributes']
                distance=math.dist(player[:3],node['physical'][:3])
                if player[3]!=node['physical'][3]:continue
                if distance<=int(attrs['nAlertRange']):node['aggro']=True
                if not node['aggro']:continue
                if node.get('battle_sequence') is not None:
                    self._cancel_walk_query()
                    if now>=node['next_attack']:
                        attacks=self._attack(player);packets.extend(attacks)
                    continue
                _,reach,_=self._attack_spacing(distance)
                if distance<=reach and not node['step']and now>=node['next_attack']:
                    if not self._deferred_wave_attack:
                        connection=getattr(self.c,'connection',None)
                        input_ready=isinstance(connection,socket) and select([connection],[],[],0)[0]
                        delay=entry.next_paid_phase_delay(include_due=True)if entry is not None else None
                        phase=None
                        if delay is not None and delay<=.02:
                            pending=entry.pending
                            phase=(entry.generation,pending['index'],pending['mode'],pending['next_at'])
                        phase_due=phase is not None and phase!=self._deferred_wave_phase
                        if input_ready or phase_due:
                            # 给已到达的请求和应在下一轮处理的施法阶段让出当前攻击槽位。
                            if phase_due:self._deferred_wave_phase=phase
                            self._deferred_wave_attack=True
                            self.tianbofu_ai_cursor=(cursor+offset)%len(nodes)
                            break
                    self._deferred_wave_attack=False
                    attacks=self._attack(player);packets.extend(attacks)
                    if attacks:self._cancel_walk_query();continue
                packets.extend(self._walk(node,player,entry,now))
            finally:
                self.tianbofu_walks[node['actor']]=self.pending_height,self.retry_height
                self.pending_height=None;self.retry_height=0;self.boss=primary
        self._living_primary()
        return packets

    def poll_replies(self):
        if self.active() and 'yulingong' in self.context:
            from native_dungeon_damage import DamageRejected
            from native_yulingong_team_run import saved_team_entry
            if saved_team_entry(self.store) is not None:
                from native_purchase_store import purchase_save_guard
                with self.c.team.registry.lock,purchase_save_guard:
                    packets=self._sync_yulingong_team_battle()
                    try:packets.extend(self._poll_yulingong())
                    except DamageRejected as error:
                        if error.code not in ('yulingong_wood_expired','yulingong_fire_ended'):raise
                        packets.extend(self._poll_yulingong())
                    return packets
            try:return self._poll_yulingong()
            except DamageRejected as error:
                if error.code not in ('yulingong_wood_expired','yulingong_fire_ended'):raise
                return self._poll_yulingong()
        if not self.active()or(self.context['map_id']not in MAPS and 'shensi'not in self.context):return super().poll_replies()
        is_shensi='shensi'in self.context
        packets=[];now=self.clock()
        for node in tuple(self.dungeon_units.values()):
            if node['hp'][0]>0 or not node['visible']:continue
            self.tianbofu_walks.pop(node['actor'],None)
            # 与既有话本一致，死亡表现保留3秒；通关后仍清理尸体。
            if now>=node.setdefault('corpse_remove_at',now+3):
                packets.append(build_npc_leave(node['actor']));node['visible']=False
        if is_shensi and self.store.state.powers[0][0]<=0:
            if self.dead_at is None:self.dead_at=now+5
            if self.checkpoint is None:self._sample()
            if now>=self.dead_at and self.checkpoint is not None:
                packets.extend(self._retry())
            return packets
        if not is_shensi:mode,round_no=encounter(self.context)
        if not is_shensi and self.context['phase']=='active'and(self.store.state.powers[0][0]<=0 or self.clock()-self.reference_run_started>=(61,181)[mode]):
            proposed=copy_store_draft(self.store.state);proposed.travel['instance']['phase']='complete'
            self._commit(proposed)
        if self.context['phase']=='complete':
            if self.tianbofu_notified:return packets
            won=len(self.context['dead'])==len(self.rows)
            self.tianbofu_notified=True
            if is_shensi:
                level_no=self.context['shensi']['level']
                text=f'神思之战第{level_no}关'+('挑战成功，下一关已解锁。'if won else'挑战结束，可离场后重新挑战。')
                self.emit('shensi_battle_finished',instance=self.instance,season=self.context['shensi']['season'],
                          level=level_no,won=won)
                rewards=[]
                if won:
                    self.claim_at=0
                    rewards=self._reward_poll()
                return [*packets,*self._clear_casts(),*rewards,
                        *([self.c.active[2].money()]if won else []),
                        build_system_chat(text,server_time=int(self.store.wall_clock()))]
            if 'tianbofu_expedition' in self.context:
                text=f'天波府远征第{round_no}层'+('挑战成功。'if won else'挑战结束，可退出后重新挑战。')
                self.emit('tianbofu_expedition_finished',instance=self.instance,round=round_no,won=won)
                return [*packets,*self._clear_casts(),build_system_chat(text,server_time=int(self.store.wall_clock()))]
            row=progress(self.store.state.travel)['modes'][mode]
            cues=WIN[mode]if won else STOP[mode]
            text=f'天波府{NAMES[mode]}第{round_no}层'+('挑战成功，奖励可在天波府面板领取。'if won else'挑战结束，可退出后重新挑战。')
            self.emit('tianbofu_battle_finished',instance=self.instance,mode=mode,round=round_no,won=won)
            return [*packets,*self._clear_casts(),wire.finished(won,min(row['cleared']+1,(500,95)[mode]),row),self.c.tianbofu.snapshot(),
                *(build_generic_event(0,EVENTS[mode],cue)for cue in cues),
                build_system_chat(text,server_time=int(self.store.wall_clock()))]
        return [*packets,*self._poll_wave()]

    def _poll_yulingong(self):
        from native_dungeon_packets import build_npc_leave
        from native_yulingong import prepare_failure
        packets=self._reward_poll();now=self.clock()
        challenge=self.context['yulingong'];wood=challenge.get('wood')
        if 'fire' in challenge:
            from native_purchase_store import transaction_lock
            from native_yulingong import prepare_victory
            from yulingong_fire import tick,won
            with transaction_lock(self.store):
                proposed=copy.deepcopy(self.store.state)
                changed=tick(proposed,self.store.wall_clock())
                if self.context['phase']=='active' and won(proposed.travel['instance']):
                    prepare_victory(proposed,self.rows,now=self.store.wall_clock());changed=True
                elif changed and proposed.travel['instance']['phase']=='complete':
                    prepare_failure(proposed,now=int(self.store.wall_clock()))
                if changed:packets.extend(self._commit(proposed))
            packets.extend(self._fire_ui())
        for node in tuple(self.dungeon_units.values()):
            if node['hp'][0]<=0 and node['visible'] and now>=node.setdefault('corpse_remove_at',now+3):
                packets.append(build_npc_leave(node['actor']));node['visible']=False
                self.tianbofu_walks.pop(node['actor'],None)
                self.dungeon_units.pop(node['actor'])
        if wood and self.context['phase']!='complete' and wood_remaining(self)<=0:
            proposed=copy.deepcopy(self.store.state)
            proposed.travel['instance']['phase']='complete'
            proposed.travel['instance']['yulingong']['wood']['phase']='failed'
            prepare_failure(proposed,now=int(self.store.wall_clock()))
            packets.extend(self._commit(proposed))
            wood=self.context['yulingong']['wood']
            packets.extend(self._wood_event_packets('time_expired'))
        if wood and wood['phase']=='boss' and self.context['phase']=='active':
            stale=[node for node in self.dungeon_units.values()
                   if node['row']['wave']==0 and node['hp'][0]>0]
            if stale:
                proposed=copy_store_draft(self.store.state)
                for node in stale:
                    proposed.travel['instance']['hp'].pop(str(node['actor']),None)
                self._commit(proposed)
                for node in stale:
                    packets.append(build_npc_leave(node['actor']))
                    self.dungeon_units.pop(node['actor'])
                    self.tianbofu_walks.pop(node['actor'],None)
                self._living_primary()
            if self.yulingong_phase_notice!='boss':
                if self.tianbofu_wave.ground_query is not None:
                    self.terrain.cancel_height(self.tianbofu_wave.ground_query[0])
                    self.tianbofu_wave.ground_query=None
                self.yulingong_phase_notice='boss'
                packets.extend(self._wood_event_packets('boss_start','show_capture_bar'))
        if wood and self.context['phase']!='complete':
            packets.extend(self._wood_event_sync())
        if self.context['phase']=='active' and self.store.state.powers[0][0]<=0:
            if self.dead_at is None:self.dead_at=now+5
            if now>=self.dead_at and self.checkpoint:
                proposed=copy.deepcopy(self.store.state)
                proposed.travel['instance']['phase']='complete'
                if wood:
                    proposed.travel['instance']['yulingong']['wood']['phase']='failed'
                if 'fire' in challenge:
                    fire=proposed.travel['instance']['yulingong']['fire']
                    fire.update(phase='failed',updated_at=self.store.wall_clock())
                    if fire['started_at'] is None:fire['started_at']=fire['updated_at']
                prepare_failure(proposed,now=int(self.store.wall_clock()))
                packets.extend(self._commit(proposed));self.dead_at=None
                if 'fire' in challenge:packets.extend(self._fire_ui())
        if self.context['phase']=='complete':
            reward_open=False
            if wood and wood['phase']=='complete' and not self.context['yulingong']['training']:
                from native_yulingong import wood_reward_claimed, wood_reward_open, wood_reward_row
                reward_open=(wood_reward_open(self.context, self.store.wall_clock())
                             and not wood_reward_claimed(self.context,self.store.state.travel))
                if not reward_open:
                    reward=wood_reward_row(self.context)
                    reward_actor=actor_id(self.instance,reward['boss_id'])
                    node=self.dungeon_units.pop(reward_actor,None)
                    if node and node.get('visible'):
                        packets.append(build_npc_leave(reward_actor))
                    if node:self._living_primary()
                    self.yulingong_reward_spawned=True
                    if self.yulingong_phase_notice!='closed':
                        packets.extend(self._wood_event_packets('leave'))
                        self.yulingong_phase_notice='closed'
                elif self.yulingong_phase_notice=='complete':
                    packets.extend(self._wood_event_sync())
            if reward_open and not self.yulingong_reward_spawned:
                from native_yulingong import wood_reward_buffs, wood_reward_row
                sample=self._sample()
                if sample is not None:
                    if self.yulingong_reward_wave is None:
                        self.yulingong_reward_wave=SceneWave(self,0)
                    existing=self.dungeon_units
                    reward=wood_reward_row(self.context)
                    reward_packets=self.yulingong_reward_wave.spawn([reward],sample[1][2])
                    if reward_packets:
                        spawned=self.dungeon_units
                        for node in spawned.values():
                            if 'spawn_wire' in node:continue
                            node.update(spawn_wire=node['wire'],spawn_physical=node['physical'],
                                phase=0,next_attack=now+1,skill_ready={},last_move=now,
                                skill_index=0,target_is_boss=False)
                        self.dungeon_units={**existing,**spawned}
                        self.yulingong_reward_spawned=True
                        self._living_primary()
                        packets.extend(reward_packets)
                        packets.extend(wood_reward_buffs(actor_id(self.instance,reward['boss_id'])))
            if self.tianbofu_notified:return packets
            self.tianbofu_notified=True
            challenge=self.context['yulingong']
            if 'fire' in challenge:
                from yulingong_fire import won as fire_won
                won=fire_won(self.context)
            else:won=(wood['phase']=='complete' if wood else len(self.context['dead'])==len(self.rows))
            elapsed=max(0,int(self.store.wall_clock())-self.context['created'])
            self.emit('yulingong_battle_finished',instance=self.instance,node=challenge['node_id'],
                      won=won,kills=len(self.context['dead']),elapsed=elapsed,
                      score=wood['score'] if wood else None,
                      reward_tier=wood['reward_tier'] if wood else None)
            if wood and won and reward_open and self.yulingong_phase_notice!='complete':
                packets.extend(self._wood_event_packets('boss_reveal','reward_panel'))
                self.yulingong_event_status=None
                packets.extend(self._wood_event_sync())
                self.yulingong_phase_notice='complete'
            if wood and not won:
                packets.extend(self._wood_event_packets('leave'))
            return [*packets,*self._clear_casts(),yulingong_wire.finished(challenge['level'],challenge['camp_pos'],
                challenge['node_pos'],won,elapsed,len(self.context['dead']),challenge['double_drop'],challenge['training']),
                *([self.mall.money(), forge_snapshot(self.store.state.travel)]
                  if won and not challenge['training'] else [])]
        packets.extend(self._poll_wave())
        if self.context['phase']=='complete' and not self.tianbofu_notified:
            packets.extend(self._poll_yulingong())
        return packets
