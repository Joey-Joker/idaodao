"""Explicit offline encounter authority, scoped to five private instance maps.

Original attributes/skills/terrain/wire formats; reconstructed scheduler,
phase ordering, arithmetic and loot sampling. Never runs on public maps.
All disk changes go through the role's single PurchaseStore transaction.
"""
import copy,hashlib,json,math,random,struct,time,uuid
from contextlib import contextmanager
from pathlib import Path
from dataclasses import replace
from native_dungeon_content import content,reward_quote
from native_dungeon_damage import (POLICY,DamageRejected,player_from_profile,
    npc_from_node,quote_player_attack,quote_npc_attack,skill_metadata,
    catalog_from_profile,npc_basic_skill)
from native_dungeon_packets import (append_damage_feedback,build_unit_powers,
    build_unit_dead,build_npc_attack,build_npc_move,build_npc_stop,build_npc_walk_speed,
    build_same_scene_revive)
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from skill_protocol import decode_cast_request,build_cast_visual_probe
from skill_support import build_cast_failure
import dungeon_journal
from native_dungeon_azhu import Azhu,resources as azhu_resources
from native_purchase_store import copy_store_draft
from native_system_chat import build_system_chat
from native_skill_cooldowns import binding as skill_cd_binding,build_skill_cooldown
from native_wudu_advanced import QIANXING

MAPS=frozenset((10940,10906,10924,10352,10353))
# Explicit offline dispatch, not a recovered original server child relation.
# Original17104101->behavior171042 FallDown leftTime (retained205835 audit).
#17104001/17104101/17104201 themselves have no damage coefficients.
FEIQUE=17104001;FEIQUE_LANDING=17104301;FEIQUE_MARKER=171041
FEIQUE_LANDING_DELAY=0.6039999723434448
FEIQUE_LANDING_POLICY='offline-feique-authored-fall-fresh-range600-v1'
BOSS_WALK_SEGMENT=1.25
BOSS_WALK_LOOKAHEAD=.30
BOSS_WALK_RETRY=.25

def enabled(root):
    path=Path(root)/'offline_dungeon_rules.json'
    if not path.exists():return False
    d=json.loads(path.read_text(encoding='utf8'))
    if d.get('enabled') is not True or d.get('policy')!=POLICY:return False
    if d.get('version')==1:return set(d.get('maps',[]))==MAPS
    if d.get('version')==2 and d.get('content')=='all65':
        from native_all_dungeon_content import supported_maps
        return set(d.get('maps',[]))==supported_maps()
    return False

def expanded_enabled(root):
    path=Path(root)/'offline_dungeon_rules.json'
    return path.exists() and json.loads(path.read_text(encoding='utf8')).get('content')=='all65' and enabled(root)

def actor_id(instance,boss):
    return (2<<48)|int.from_bytes(hashlib.sha256(f'offline-boss:{instance}:{boss}'.encode()).digest()[:6],'big')

class DungeonRuntime:
    def __init__(self,coordinator,terrain,emit,*,clock=time.monotonic,rng=None,content_provider=content,reward_provider=reward_quote,supported_maps=None,attack_provider=None,introductions=False):
        self.c=coordinator;self.terrain=terrain;self.emit=emit;self.clock=clock
        self.rng=rng or random.Random();self.content_provider=content_provider;self.reward_provider=reward_provider
        self.maps=frozenset(MAPS if supported_maps is None else supported_maps);self.attack_provider=attack_provider
        if not self.maps or any(type(mid)is not int or mid<=0 for mid in self.maps):raise ValueError('Explicit private dungeon map set required')
        from native_dungeon_barrier import BossBarrier
        self.barrier=BossBarrier(self)
        self._leizang_final_timing=None
        self.intros=None;self.reset();self.claim_at=0;self.shewang_buff_serial=0x554D0000
        if introductions:
            from native_dungeon_intros import BossIntroductions
            self.intros=BossIntroductions(self,terrain,emit)
        from native_wudu_dungeon import WuduDungeonTracking
        self.wudu_tracking=WuduDungeonTracking(self) if self.c.profile.get('id')==5 else None
        wudu=getattr(self.c.active[0],'wudu_advanced',None)
        if wudu is not None and self.wudu_tracking:
            wudu.bind_feique_planner(self.wudu_tracking.plan)
        gaibang=getattr(self.c.active[0],'gaibang_xp',None)
        if gaibang is not None:gaibang.bind_authority(self._gaibang_entry)
        entry=getattr(self.c.active[0],'entry_skills',None)
        if entry is not None:
            entry._dungeon_control_owner=self
            from native_entry_runtime import authority
            entry.bind_authority(lambda action,proposal:authority(self,action,proposal))

    @property
    def mall(self):return self.c.active[2]
    @property
    def store(self):return self.mall.store
    @property
    def effect(self):return self.c.active[1].bag.effect_handler
    @property
    def context(self):return self.store.state.travel.get('instance')
    def reset(self):
        if type(getattr(self,'document_mechanics',None))is Azhu:self.c.scene_cleanup.extend(self.document_mechanics.cleanup('scene-reset'))
        from native_dungeon_leizang import Leizang
        if type(getattr(self,'document_mechanics',None)) is Leizang:
            self.c.scene_cleanup.extend(self.document_mechanics.cleanup())
        if self._leizang_final_timing is not None:
            context=self.context or (self.store.state.travel.get('pending') or {}).get('previous_instance')
            if context is None or (context['id'],context.get('leizang',{}).get('token')) != self._leizang_final_timing[:2]:
                self._leizang_final_timing=None
        self._cancel_followups('scene_reset')
        if getattr(self,'intros',None):self.intros.reset_scene()
        tracking=getattr(self,'wudu_tracking',None)
        if tracking:tracking.reset()
        self.instance=None;self.scene=None;self.rows=[];self.index=0;self.boss=None;self.shared_npc=None
        self.pending_height=None;self.retry_height=0;self.casts={};self.cooldowns={};self.active_cd_bindings={}
        self.dead_at=None;self.checkpoint=None;self.flow=0;self.next_stage=0
        self.reference_run_started=None
        self.dungeon_units={}
        self.document_mechanics=None
        from native_dungeon_control import DungeonControl
        self.document_control=DungeonControl(self)
        self.npc_catalog=None;self.recommendations=None;self.notified_pending=set()
        self.feique_landed=set()

    def _notice(self,text):
        return [build_system_chat('【离线话本】'+text,server_time=int(time.time()))]

    def _cd_key(self,spell):
        row=skill_cd_binding(spell)
        return row['cd_id'] if row else spell

    def _clear_casts(self):
        self._cancel_followups('cast_state_cleared')
        skills=self.c.active[0];skills.pending=[];skills.seen.clear()
        gaibang=getattr(skills,'gaibang_xp',None)
        if gaibang is not None:gaibang.cancel('cast_state_cleared')
        packets=list(skills.clear_wudu_state())
        if self.wudu_tracking:packets.extend(self.wudu_tracking.clear())
        window=getattr(skills,'zhenwu_window',None)
        if window:
            window.driver_tail=None;packets.extend(window.clear_window())
        return packets

    def _player_defeated(self,*,now=None):
        """原成功Store后的唯一死亡反馈与五秒复起登记。"""
        packets=list(self._clear_casts());packets.extend(self.barrier.sync())
        from native_dungeon_shewang import Shewang
        if type(self.document_mechanics)is Shewang:packets.extend(self.document_mechanics.cleanup())
        packets.append(build_unit_dead(self.mall.actor,timestamp=int(time.time())))
        self.dead_at=(self.clock()if now is None else now)+5
        self.emit('dungeon_player_defeated',instance=self.instance,retry_seconds=5)
        return packets

    def recover_disconnected_death(self):
        """New login already returns to origin. Do not strand a saved death."""
        previous=getattr(self.c.travel,'disconnected_instance',None)
        if not previous or self.store.state.powers[0][0]>0:return
        if previous['map_id'] not in self.maps and not {'yulingong','shensi'}.intersection(previous):return
        if self.context is not None and ('mechanics' in self.context or 'yulingong' in self.context):return
        proposed=copy.deepcopy(self.store.state)
        for index in (0,1):proposed.powers[index]=(proposed.powers[index][1],proposed.powers[index][1])
        self._commit(proposed)
        self.emit('dungeon_disconnect_death_recovered',actor=self.mall.actor,old_instance=previous['id'])

    def disconnect(self):
        if type(self.document_mechanics)is Azhu:self.document_mechanics.cleanup('disconnect')

    def azhu_interact(self,command):
        from native_dungeon_azhu_portal import resolve
        from native_dungeon_azhu_combat import Combat,validate,installed,finish_targets
        from native_career_action_read import active as action_read
        mechanic=self.document_mechanics
        if type(mechanic)is not Azhu or not mechanic.ready:raise ValueError('阿筑机关尚未就绪')
        capability=action_read(self)
        if capability is None:raise ValueError('阿筑机关操作缺少已结清历史的原动作边界')
        mechanic.check_time()
        kind,request=resolve(mechanic,command)
        draft=copy.deepcopy(self.store.state);combat=Combat(mechanic,draft)
        if not combat.control(draft,kind,command=request):raise ValueError('阿筑机关操作已经执行')
        transition=combat.seal(draft);validate(transition,draft);packets=[]
        def after_store():
            packets.extend(installed(transition));packets.extend(finish_targets(transition))
        self._commit(draft,after_store=after_store)
        capability.record_control(transition)
        return packets+self._notice('已拾取本轮金扇。'if kind=='pickup'else'金扇已投向阿筑，1秒后抵达。')

    def azhu_engage(self):
        from native_dungeon_azhu_combat import Combat,validate,installed,finish_targets
        from native_career_action_read import active as action_read
        mechanic=self.document_mechanics;capability=action_read(self)
        if type(mechanic)is not Azhu or not mechanic.ready or capability is None:
            raise ValueError('阿筑开战须已就绪原场与认证动作边界')
        draft=copy.deepcopy(self.store.state);combat=Combat(mechanic,draft)
        if not combat.control(draft,'engage'):return []
        transition=combat.seal(draft);validate(transition,draft);packets=[]
        def after_store():
            packets.extend(installed(transition));packets.extend(finish_targets(transition))
            self.boss['aggro']=True
        self._commit(draft,after_store=after_store);capability.record_control(transition)
        return packets

    def before_leave(self):
        from native_dungeon_shewang import Shewang
        from native_dungeon_bloodtower_yuhudie import BloodTowerButterfly
        # 退出仍待Store提交；存活蛇王战的施法/挂伞由成功transfer_scene统一清理。
        if type(self.document_mechanics)is Shewang and self.store.state.powers[0][0]>0:return []
        from native_dungeon_leizang import Leizang
        if type(self.document_mechanics) is Leizang and self.store.state.powers[0][0]>0:
            # 退出写盘失败保留本轮期限；成功transfer_scene的reset才关闭旧owner。
            return []
        if type(self.document_mechanics)is Azhu:
            # 原成功transfer_scene会reset并清理；退出Store失败须保留当前窗口。
            if self.active()and self.store.state.powers[0][0]<=0 and self.checkpoint:
                from native_dungeon_azhu_exit import ExitRecovery
                return ExitRecovery(self)
            return []
        self._cancel_followups('exit')
        self.document_control.clear()
        # 地图墙由成功提交后的 transfer_scene 清理；退出失败时仍保留原墙。
        packets=self.cancel_intro('exit')
        if type(self.document_mechanics)is BloodTowerButterfly:self.document_mechanics.prepare_exit()
        elif self.document_mechanics is not None:packets.extend(self.document_mechanics.cleanup())
        packets.extend(build_npc_leave(actor)for actor,node in self.dungeon_units.items()if node.get('visible',True))
        entry=getattr(self.c.active[0],'entry_skills',None)
        if entry:packets.extend(entry.clear())
        if self.active() and self.store.state.powers[0][0]<=0 and self.checkpoint:
            packets.extend(self._retry(preserve_encounter=self.shared_npc is not None))
        return packets

    def cancel_intro(self,reason):
        return self.intros.cancel(reason) if self.intros else []

    def debug_defeat(self,command):
        from native_dungeon_debug import defeat
        return defeat(self,command)

    def debug_preview(self,command):
        from native_dungeon_preview import preview
        return preview(self,command)

    def debug_cast(self,command):
        from native_dungeon_debug_cast import cast
        return cast(self,command)

    def active(self):
        ctx=self.context
        return bool(ctx and ctx['id']==self.instance and ctx['map_id'] in self.maps and ctx['phase'] in ('active','complete') and self.scene==self.c.npcs.scene and self.c.scene_ready)

    def scene_loaded(self,map_id):
        from native_dungeon_shewang import Shewang
        cleared=self.document_mechanics.cleanup()if type(self.document_mechanics)is Shewang else []
        self.reset();ctx=self.context
        if not ctx or map_id not in self.maps or ctx['map_id']!=map_id:return cleared
        self.instance=ctx['id'];self.scene=self.c.npcs.scene
        self.reference_run_started=self.clock()
        self.rows=self.content_provider(map_id)['bosses']
        from heart_sword_content import MAPS as HEART_MAPS,plan as heart_plan,encounters as heart_encounters
        if map_id in HEART_MAPS:
            if 'heart_sword'not in ctx and not(ctx['hp']or ctx['dead']):
                proposed=copy.deepcopy(self.store.state)
                proposed.travel['instance']['heart_sword']=heart_plan(self.instance,self.c.profile['level'])
                self._commit(proposed);ctx=self.context
            if 'heart_sword'in ctx:self.rows=heart_encounters(ctx,self.rows)
        from native_longshou_party import loaded as shared_loaded
        self.shared_npc=shared_loaded(self)
        if self.shared_npc is not None and self.shared_npc.encounter.boss_id==3:
            self.index=2
        while self.index<len(self.rows) and actor_id(self.instance,self.rows[self.index]['boss_id']) in ctx['dead']:self.index+=1
        if map_id in(11611,11612,11613,11614)and self.index==3:
            from native_dungeon_sisters import resources as sisters_resources
            if sisters_resources()['runtime_enabled']:self.index=2
        self.emit('dungeon_rules_enabled',instance=self.instance,map_id=map_id,policy=POLICY,bosses=len(self.rows),stage=self.index+1)
        message='战斗采用离线重建规则，击杀和掉落自动保存。'
        if self.shared_npc is not None:
            message+=('本次加入团长当前阿筑场次，个人记录与返回位置沿本人存档。'
                if self.shared_npc.encounter.azhu_admission else'本次加入团长当前雷藏场次，掉落按原队长个人记录结算。'
                if self.shared_npc.encounter.boss_id==3 else'本次队伍共享谢晋；离线首片掉落归队长，击败后可各自退出。')
        if self.index<len(self.rows):
            row=self.rows[self.index];p=row['position']
            message+='下一位首领：'+row['name']+'，地图约（'+str(round(p['x']/100))+'，'+str(round(p['y']/100))+'），靠近后出现。'
        message+='退出本图：打开游戏目录中的“打开离线话本导航.cmd”，选择“退出当前话本”。'
        return [*cleared,self._camp(),*self._notice(message)]

    def _camp(self, rows=None):
        from camp_protocol import build_camp_info
        vals=[0]*256;flags=bytearray(32)
        for row in self.rows if rows is None else rows:
            camp=int(row['original_definition']['attributes'].get('dwGang',9))
            if not 0<=camp<256:raise ValueError('Boss camp outside original snapshot')
            vals[camp]=-1200;flags[camp//8]|=1<<(camp%8)
        return build_camp_info(vals,bytes(flags),required_camp_ids=range(256))

    def _final_boss(self):
        # 资料 m0646/m0654：前三首领30分钟内才出现信娘。
        # 未注明走图是否计时，离线从本次地图加载开始；死亡复起不重置。
        from native_dungeon_units import final_boss
        return final_boss(self)

    def _sample(self):
        if self.terrain is None:return None
        sample=self.entry_sample(self.scene,self.mall.actor,self.context['map_id'])
        if sample:
            physical=tuple(sample['physical_position'])+(sample['position'][3],)
            if self.checkpoint is None:self.checkpoint=tuple(round(v) for v in physical)
            return physical,sample['position']
        return None

    def entry_sample(self,scene,actor,map_id):
        from native_career_action_read import active as action_read
        boundary=action_read(self)
        if boundary is not None:return boundary.sample(scene,actor,map_id)
        pose=getattr(self,'_wudu_entry_pose',None)
        scope=(scene,actor,map_id)
        if pose is not None:
            return copy.deepcopy(pose[1]) if pose[0]==scope else None
        return self.terrain.player_sample(*scope) if self.terrain else None

    @contextmanager
    def wudu_entry_pose(self):
        if getattr(self,'_wudu_entry_pose',None) is not None:
            yield
            return
        scope=(self.scene,self.mall.actor,self.context['map_id'])
        self._wudu_entry_pose=(scope,self.entry_sample(*scope))
        try:yield
        finally:self._wudu_entry_pose=None

    def _player(self,position,*,context=None):
        player=player_from_profile(self.c.profile,self.mall.actor,hp=self.store.state.powers[0],dingli=self.effect.powers.get(3,(0,0)),position=position)
        entry=getattr(self.c.active[0],'entry_skills',None)
        from native_dungeon_mechanics import project
        player=project(self,entry.modify_combatant(player,context=context)if entry else player)
        ctx=self.context
        if ctx and 'yulingong' in ctx and ctx['phase'] in ('active','complete'):
            from yulingong_imprints import combat_bonuses
            from yulingong_growth import combat_bonuses as growth_combat_bonuses
            challenge=ctx['yulingong']
            bonus=combat_bonuses(self.store.state.travel,challenge['level'],challenge['camp_pos']-1)
            growth=growth_combat_bonuses(self.store.state,ctx)
            player=replace(player,outgoing_hp_multiplier=player.outgoing_hp_multiplier*bonus['outgoing_damage_multiplier']*growth['outgoing_damage_multiplier'],
                           hp_damage_multiplier=player.hp_damage_multiplier*bonus['incoming_damage_multiplier']*growth['incoming_damage_multiplier'])
        return player

    def _npc(self,node=None,*,context=None):
        b=self.boss if node is None else node
        from native_career_action_read import active as action_read,now as action_now
        from native_dungeon_units import position as unit_position
        boundary=action_read(self)
        position=None if boundary is None else unit_position(b,boundary.at)[0]
        npc=npc_from_node(b,position=position,now=action_now(self))
        entry=getattr(self.c.active[0],'entry_skills',None)
        from native_dungeon_mechanics import project
        return project(self,entry.modify_combatant(npc,context=context)if entry else npc)

    def _commit(self,proposed,*,after_store=None,resetting_encounter=False):
        from native_dungeon_miaotianwang import MiaoTianwang
        if type(self.document_mechanics) is MiaoTianwang:
            self.document_mechanics.stage_boundary(proposed, resetting=resetting_encounter)
        from native_dungeon_haochuzi import Haochuzi
        if type(self.document_mechanics) is Haochuzi:
            self.document_mechanics.stage_boundary(proposed,resetting=resetting_encounter)
        from native_dungeon_leizang import Leizang
        leizang = self.document_mechanics if type(self.document_mechanics) is Leizang else None
        leizang_timing = None
        leizang_resume = None
        if leizang is not None:
            from native_career_action_read import now as action_now
            if not resetting_encounter:
                leizang_timing = leizang.final.prepare_store(proposed, action_now(self))
                if leizang_timing is not None:
                    leizang_resume = (self.instance, leizang.token, *leizang_timing)
            leizang.stage_boundary(proposed)
        from native_dungeon_conglongyu import Conglongyu
        from native_dungeon_sisters import Sisters
        from native_dungeon_heloumingyue import Heloumingyue
        if type(self.document_mechanics)in(Conglongyu,Sisters,Heloumingyue)and not resetting_encounter:
            self.document_mechanics.validate_store(proposed)
        from native_dungeon_jiaowang import Jiaowang
        if type(self.document_mechanics)is Jiaowang and not resetting_encounter:
            # 以进入原Store前的检查为截止边界，已报价但跨截止的伤害不能写盘。
            self.document_mechanics.validate_store(proposed)
        reward_packets=[]
        current_instance=self.store.state.travel.get('instance')
        proposed_instance=proposed.travel.get('instance')
        if (proposed_instance and 'fire' in proposed_instance.get('yulingong',{})
                and (not current_instance or current_instance['id']!=proposed_instance['id'])):
            raise DamageRejected('yulingong_fire_ended')
        if (current_instance and proposed_instance and 'fire' in current_instance.get('yulingong',{})
                and current_instance['id']==proposed_instance['id'] and not resetting_encounter):
            from yulingong_fire import TIME_LIMITS
            fire=current_instance['yulingong']['fire']
            ended=(current_instance['phase']!='active' or fire['phase'] in ('complete','failed')
                   or fire['started_at'] is not None and
                   self.store.wall_clock()-fire['started_at']>=TIME_LIMITS[fire['plane_id']])
            combat_changed=any(current_instance[key]!=proposed_instance[key] for key in ('hp','dead','casts'))
            combat_changed=combat_changed or any(proposed.powers[key][0]<self.store.state.powers[key][0]
                                                for key in (0,1) if key in proposed.powers)
            proposed_fire=proposed_instance['yulingong']['fire']
            late_action=proposed_fire!=fire and proposed_fire['phase']!='failed'
            if ended and (combat_changed or late_action):raise DamageRejected('yulingong_fire_ended')
        if (current_instance and proposed_instance and 'shensi' in proposed_instance
                and proposed_instance['phase']=='complete' and current_instance['id']==proposed_instance['id']
                and current_instance['phase']!='complete'):
            from native_shensi import commit_victory
            reward_packets=commit_victory(self,proposed)
        else:
            if current_instance and 'wood' in current_instance.get('yulingong', {}):
                from native_yulingong import validate_wood_commit
                validate_wood_commit(self,proposed)
            self.store._commit(proposed)
        if leizang_timing is not None:
            leizang.final.entered_at, leizang.final.deadline = leizang_timing
            self._leizang_final_timing = leizang_resume
        if type(self.document_mechanics)is Conglongyu:self._conglongyu_committed_store=(self.store.state,self.clock())
        if type(self.document_mechanics)is Sisters:self._sisters_committed_store=(self.store.state,self.clock())
        if type(self.document_mechanics)is Heloumingyue:self._heloumingyue_committed_store=(self.store.state,self.clock())
        if type(self.document_mechanics)is Jiaowang and not resetting_encounter:
            self._jiaowang_committed_store=(self.store.state,self.clock())
            self.document_mechanics.store_committed()
        from native_dungeon_jiuchi import Jiuchi
        if type(self.document_mechanics)is Jiuchi:self._jiuchi_committed_store=(self.store.state,self.clock())
        from native_dungeon_yeer import Yeer
        from native_dungeon_mingyuexin import Mingyuexin
        from native_dungeon_yekai import Yekai
        from native_dungeon_liyutang import Liyutang
        from native_dungeon_yezhiqiu import Yezhiqiu
        from native_dungeon_quwuyi import Quwuyi
        from native_dungeon_tangqingfeng import Tangqingfeng
        from native_dungeon_guibuyang import Guibuyang
        from native_dungeon_guibuyin import Guibuyin
        from native_dungeon_conglonghuang import Conglonghuang
        from native_dungeon_shenguhong import Shenguhong
        from native_dungeon_situyin import Situyin
        from native_dungeon_tangxuanling import Tangxuanling
        if not resetting_encounter and type(self.document_mechanics)in(Yeer,Mingyuexin,Yekai,Liyutang,Yezhiqiu,Quwuyi,Tangqingfeng,Guibuyang,Guibuyin,Conglonghuang,Shenguhong,Situyin,Tangxuanling):self.document_mechanics.store_committed()
        if after_store is not None:after_store()
        self.mall._restore()
        return reward_packets

    def _spawn(self,row,ground,*,reset_health=False,store_draft=None):
        self._cancel_followups('boss_spawn_or_reset')
        cleared=self.wudu_tracking.clear() if self.wudu_tracking else []
        rid=actor_id(self.instance,row['boss_id']);attrs=row['original_definition']['attributes']
        context=self.context if store_draft is None else store_draft.travel['instance']
        maximum=row['max_hp'];hp=[maximum,maximum]if reset_health else context['hp'].get(str(rid),[maximum,maximum])
        azhu_start=self.context['map_id']in(11617,11618)and row['boss_id']==1 and azhu_resources()['runtime_enabled']
        from native_tianfeng_rules import MAP_ID
        if self.context['map_id']in(MAP_ID,11605,11607,11611,11612,11613,11614)and row['boss_id']==1 and hp[1]!=maximum:
            hp=[hp[0]*maximum//hp[1],maximum]
        wire=(row['position']['x'],row['position']['y'],ground['wire_z'],row['position']['layer'])
        physical=(wire[0],wire[1],ground['physical_z'],wire[3])
        md=max(0,int(attrs.get('nMAX_DINGLI',0)))
        current_dp=md
        if 'mechanics'in self.context and row['boss_id']==self.context['mechanics']['boss_id']:
            current_dp=self.context['mechanics']['state']['dp']
        cleared.extend(build_npc_leave(actor)for actor,node in self.dungeon_units.items()if node.get('visible',True))
        proposed=copy.deepcopy(self.store.state if store_draft is None else store_draft);proposed.travel['instance']['hp'][str(rid)]=list(hp)
        if self.context['map_id']in(11611,11612,11613,11614)and row['boss_id']==2:
            from native_dungeon_heloumingyue import resources as heloumingyue_resources
            if heloumingyue_resources()['runtime_enabled']:
                hp=[maximum,maximum];proposed.travel['instance']['hp'][str(rid)]=list(hp)
        if self.context['map_id']in(11608,11609)and row['boss_id']==3:
            from native_dungeon_jiuchi import resources as jiuchi_resources
            if jiuchi_resources()['runtime_enabled']:
                # 离线阶段状态未持久化；重连/重启统一重新开始本场，清除旧附属血池。
                known={str(actor_id(self.instance,v['boss_id']))for v in self.rows}
                ctx=proposed.travel['instance'];ctx['hp']={key:value for key,value in ctx['hp'].items()if key in known}
                ctx['dead']=[actor for actor in ctx['dead']if str(actor)in known and actor!=rid]
                hp=[maximum,maximum];ctx['hp'][str(rid)]=hp
        if self.context['map_id']in(11611,11612,11613,11614)and row['boss_id']==3:
            from native_dungeon_sisters import resources as sisters_resources
            if sisters_resources()['runtime_enabled']:
                # 机关进度仅在当前进程内；新场恢复完整配对，保留旧版已登记战绩/奖励。
                known={str(actor_id(self.instance,v['boss_id']))for v in self.rows}
                companion=actor_id(self.instance,4);ctx=proposed.travel['instance']
                ctx['hp']={key:value for key,value in ctx['hp'].items()if key in known and key!=str(companion)}
                ctx['dead']=[actor for actor in ctx['dead']if str(actor)in known and actor not in(rid,companion)]
                hp=[maximum,maximum];ctx['hp'][str(rid)]=hp
        for actor in self.dungeon_units:
            proposed.travel['instance']['hp'].pop(str(actor),None)
        proposed.travel['instance']['dead']=[a for a in proposed.travel['instance']['dead']if a not in self.dungeon_units]
        from native_dungeon_dingqiu import Dingqiu
        if type(self.document_mechanics) is Dingqiu:
            proposed.travel['instance'].pop('dingqiu',None)
        from native_dungeon_zhaoyunbi import Zhaoyunbi
        from native_dungeon_leizang import Leizang
        if type(self.document_mechanics) in (Zhaoyunbi, Leizang):
            self.document_mechanics.clear_saved(proposed.travel['instance'])
        if not azhu_start:self._commit(proposed,resetting_encounter=True)
        cleared.extend(self.barrier.clear('boss_spawn_or_reset'))
        self.document_control.clear()
        if type(self.document_mechanics)is Azhu:cleared.extend(self.document_mechanics.cleanup('boss-reset'))
        elif self.document_mechanics is not None:cleared.extend(self.document_mechanics.cleanup())
        self.dungeon_units={};self.document_mechanics=None
        # Combat transactions snapshot the live boss. Full authored descriptors
        # remain on self.rows for encounter and preview readers.
        combat_row=dict({key:row[key] for key in ('boss_id','template_id','name','level','max_hp','position','skills')},
                        original_definition=dict(attributes=attrs),basic_attack_skill=row.get('basic_attack_skill'))
        self.boss=dict(row=combat_row,actor=rid,hp=tuple(hp),dingli=(current_dp,md),wire=wire,physical=physical,
            spawn_wire=wire,spawn_physical=physical,aggro=False,phase=0,next_attack=0,skill_ready={},last_move=self.clock(),step=None,skill_index=0)
        if azhu_start:self.boss.update(enemy=True,visible=True)
        n=NpcSpawn(rid,row['template_id'],*wire[:3],layer=wire[3],name=row['name'],level=row['level'],
            instance_id=self.intros.spawn_identity(row) if self.intros else row['boss_id'],hp=tuple(hp),camp=int(attrs.get('dwGang',9)),nature=int(attrs.get('dwAttitude',3)))
        self.boss.update(owned_facing_radians=float(n.direction),owned_facing_verified=True,
            owned_facing_origin='server-authored original NpcSpawn direction;not client observation')
        self.document_control.actor=rid
        from native_dungeon_control import MAPS as CONTROL_MAPS,KNEE,WATER
        if self.context['map_id']in CONTROL_MAPS:
            controlled_skills=KNEE if row['boss_id']==1 else(WATER,)if row['boss_id']==3 else()
            self.boss['attack_facts']={str(s):dict(attack_has_control=True)for s in controlled_skills}
        from native_dungeon_mechanics import create as create_document_mechanics
        self.document_mechanics=create_document_mechanics(self)
        def publish_spawn():
            if azhu_start:self.boss['aggro']=self.context['mechanics']['state']['started']
            if self.intros:self.intros.spawned(row,rid)
            self.emit('dungeon_boss_spawned',instance=self.instance,stage=row['boss_id'],actor=rid,template=row['template_id'],name=row['name'],hp=hp,position=list(wire))
            if 'heart_sword'in self.context:
                return [*cleared,*self._notice(f'心剑第{row["boss_id"]}场：靠近场地后清除两波心魔，再挑战{row["name"]}。')]
            return [*cleared,build_npc_spawn(n),build_unit_powers(rid,hp=hp,dingli=(current_dp,md)),*self._notice(f'第{row["boss_id"]}位首领：{row["name"]}，地图约（{round(wire[0]/100)}，{round(wire[1]/100)}）。')]
        if azhu_start:return self.document_mechanics.begin_initialize(draft=proposed,after_store=publish_spawn)
        return publish_spawn()

    def dispatch_cast_request(self,inner,dispatch):
        """撤销本次被拒绝、尚未提交的 preflight 预约。"""
        req=decode_cast_request(inner);key=(req['spell_id'],req['request_flow'])
        duplicate_feique=(key[0]==FEIQUE
            and self.c.profile.get('_description_semantics_enabled')is not True
            and key in self.c.active[0].seen)
        previous=self.casts.get(key);order=tuple(self.casts)
        oldest=(order[0],self.casts[order[0]])if len(order)==256 and key not in self.casts else None
        store=self.store.state;rejected=False
        try:
            packets=dispatch()
            rejected=(duplicate_feique and not packets)or any(len(p)>=18 and int.from_bytes(p[4:8],'big')==0x17d
                and (int.from_bytes(p[12:16],'big'),int.from_bytes(p[16:18],'big'))==key
                for p in packets or ())
            return packets
        except (ValueError,OSError):
            rejected=True
            raise
        finally:
            current=self.casts.get(key)
            if (rejected and self.store.state is store
                    and (current is not previous or oldest is not None and oldest[0]not in self.casts)
                    and (current is None or not current['charged']and not current['accepted'])):
                if previous is None:self.casts.pop(key,None)
                else:self.casts[key]=previous
                if oldest is not None and oldest[0]not in self.casts:self.casts[oldest[0]]=oldest[1]
                # 保留被替换预约和容量淘汰前的原顺序，其他键仍使用当前对象。
                restored={k:self.casts[k]for k in order if k in self.casts}
                restored.update(self.casts)
                self.casts.clear();self.casts.update(restored)

    def preflight(self,mid,inner):
        """None allows upstream Skills; []/17D consumes only a dungeon cast."""
        if mid==0x138e and self.intros:return self.intros.handle_skip(inner)
        if mid!=0x172 or not self.active():return None
        req=decode_cast_request(inner)
        if type(self.document_mechanics)is Azhu and not self.document_mechanics.ready:
            return [build_cast_failure(req['spell_id'],req['request_flow'])]
        if int.from_bytes(inner[16:24],'big')!=self.mall.actor:return []
        if 'wood' in self.context.get('yulingong', {}):
            from native_dungeon_units import request_target
            from native_yulingong import WOOD_CAPTURE_TEMPLATES
            wood=self.context['yulingong']['wood']
            if req['spell_id'] in (341009,341015,341017,341019) and wood['phase']!='capture':
                return [build_cast_failure(req['spell_id'],req['request_flow'])]
            if req['spell_id'] in (341015,341017,341019) and not wood['rings']:
                return [build_cast_failure(req['spell_id'],req['request_flow'])]
            target=request_target(req)
            unit=self.dungeon_units.get(target) if target else self.boss
            if req['spell_id'] not in (341009,341015,341017,341019) and unit and unit['row']['template_id'] in WOOD_CAPTURE_TEMPLATES:
                return [build_cast_failure(req['spell_id'],req['request_flow'])]
        from native_zhenwu_self_request import project as project_self_request
        entry=getattr(self.c.active[0],'entry_skills',None)
        try:req=project_self_request(req,inner,self.mall.actor,entry)
        except ValueError as error:
            self.emit('career_self_request_rejected',spell=req['spell_id'],reason=str(error))
            return [build_cast_failure(req['spell_id'],req['request_flow'])]
        if self.shared_npc is not None:
            from native_dungeon_units import request_target
            from native_raid_team import TeamRejected
            selected=request_target(req)
            if selected and(selected>>48)&15==2:
                try:self.shared_npc.target(None,selected)
                except (ValueError,TeamRejected)as error:
                    self.emit('shared_xiejin_cast_rejected',spell=req['spell_id'],reason=str(error))
                    return [build_cast_failure(req['spell_id'],req['request_flow'])]
        from native_jump_request import normalize_self_jump_request
        req=normalize_self_jump_request(req,inner,self.mall.actor,self.c.profile)
        if req['spell_id'] in (17109010,17101009,17104001,17104404):
            from native_wudu_description_source import replacement_request
            try:req=replacement_request(req,self.c.active[0])
            except ValueError:return [build_cast_failure(req['spell_id'],req['request_flow'])]
        from native_dungeon_shenwumen_bamen import ShenwumenBamen
        bamen=self.document_mechanics if type(self.document_mechanics)is ShenwumenBamen else None
        if bamen is not None:
            from native_dungeon_units import request_target
            target=request_target(req)
            node=bamen.nodes.get(target)
            if node is not None and (not node['visible'] or node['hp'][0]<=0):
                reason='八门护法已离场，不能继续作为攻击目标'
                self.emit('dungeon_cast_rejected',spell=req['spell_id'],flow=req['request_flow'],reason=reason)
                return [build_cast_failure(req['spell_id'],req['request_flow'])]
        key=(req['spell_id'],req['request_flow'])
        if key in self.casts:
            entry=getattr(self.c.active[0],'entry_skills',None)
            ground=getattr(entry,'_feique_ground',None)
            if ground is not None and ground['cast'] is self.casts[key]:return []
            if entry and entry.handles(key[0])and not self.casts[key]['accepted']:self.casts.pop(key)
            else:return []  # no replayed hit/animation or resource charge
        from native_career_action_read import now as action_now
        reason=None;now=action_now(self);meta=skill_metadata(req['spell_id'],self.c.profile)
        from native_bianfu_entry import allows_recast
        entry=getattr(self.c.active[0],'entry_skills',None)
        scope=(self.mall.actor,self.context['map_id'],self.c.npcs.scene,self.context['id'])
        from native_career_image_entry import preflight as image_preflight
        try:image_alias,resolved_request=image_preflight(self,entry,inner,req)
        except ValueError as error:
            self.emit('career_image_request_rejected',spell=key[0],reason=str(error));return [build_cast_failure(*key)]
        owned_recast=allows_recast(entry,scope,req['spell_id'])
        from native_career_sequence import allows_recast as career_recast
        owned_recast=owned_recast or career_recast(entry,scope,req['spell_id'])
        from native_career_dedicated_bridge import allows_recast as dedicated_recast
        owned_recast=owned_recast or dedicated_recast(entry,req['spell_id'])
        from native_zhenpai_recast import allows_recast as town_recast
        owned_recast=owned_recast or town_recast(entry,scope,req['spell_id'])
        if self.intros and self.boss and self.intros.blocked(self.boss['row']['boss_id']):reason='boss_introduction'
        elif self.store.state.powers[0][0]<=0:reason='player_dead'
        elif now<self.cooldowns.get(self._cd_key(req['spell_id']),0)and not owned_recast:reason='cooldown'
        elif meta['mp_cost']>self.store.state.powers[1][0]and not owned_recast:reason='insufficient_mp'
        elif req['spell_id']==13400001 and self.c.profile.get('id')==3:
            from native_power4 import validated_pair,original_spec
            try:
                xp=validated_pair(self.store.state.powers.get(4));maximum,_=original_spec(self.c.profile)
                if xp[1]!=maximum:reason='xp_maximum_mismatch'
                elif xp[0]<500:reason='xp_below_500'
            except ValueError:reason='xp_unavailable'
        if reason:
            self.emit('dungeon_cast_rejected',spell=req['spell_id'],flow=req['request_flow'],reason=reason)
            return [build_cast_failure(req['spell_id'],req['request_flow'])]
        restriction=self.document_control.reject_cast(req['spell_id'])
        from native_dungeon_jiuchi import Jiuchi
        if type(self.document_mechanics)is Jiuchi and not(entry is not None and entry.handles(req['spell_id'])):
            from native_dungeon_units import request_target
            try:self.document_mechanics.gate_action(request_target(req),displacement=self.document_control.jumping(req['spell_id']))
            except ValueError as error:restriction=str(error)
        if restriction:
            self.emit('dungeon_cast_rejected',spell=req['spell_id'],flow=req['request_flow'],reason=restriction)
            return [build_cast_failure(req['spell_id'],req['request_flow']),*self._notice(restriction)]
        # Store the selection at cast time; a later selection cannot redirect it.
        cast=dict(request=req,charged=False,hit=False,accepted=False,created=now,instance=self.instance,scene=self.scene)
        if owned_recast:cast['owned_recast']=owned_recast
        if image_alias is not None:cast.update(image_alias=image_alias,resolved_request=resolved_request)
        from native_career_image_remote import lock_candidates as lock_remote_images
        lock_remote_images(self,entry,cast)
        from native_zhenwu_dungeon import admission
        admitted=admission(self,req)
        if admitted is not None:cast['driver_admission']=admitted
        self.casts[key]=cast
        while len(self.casts)>256:del self.casts[next(iter(self.casts))]
        return None

    def accepted(self,packets,request=None):
        # 延迟驱影、飞雀落地与怒扫也必须共用本次同步结算的位置。
        if packets and self.active():
            with self.wudu_entry_pose():
                result=self._accepted(packets,request)
        else:result=self._accepted(packets,request)
        for key,cast in self.casts.items():
            if cast['charged']and cast['accepted']:
                result.extend(self.document_control.accepted(key,cast))
                from native_dungeon_mechanics import accepted as mechanic_accepted
                result.extend(mechanic_accepted(self,key,cast))
        result.extend(self.barrier.sync())
        return self.shared_npc.broadcast(result)if self.shared_npc is not None and self.shared_npc.is_owner and not self.shared_npc.closed else result

    def _accepted(self,packets,request=None):
        from native_career_action_read import now as action_now
        from native_entry_runtime import accept as accept_entry,owns_visual as owns_entry_visual
        routed=[];ordinary=[]
        world=getattr(self.c,'world_mobs',None)
        delegate_entry_world=world is not None and world.active()
        for p in packets:
            from native_career_image_transfer import accepted_feedback as remote_image_feedback
            image_feedback=remote_image_feedback(self,p)
            if image_feedback is not None:routed.extend(image_feedback);continue
            from native_tianxiang_follow_motion import accepted as accept_tianxiang_follow
            follow=accept_tianxiang_follow(self,p)
            if follow is not None:routed.extend(follow);continue
            from native_yihua_return_owner import accepted as accept_yihua_return
            yihua_return=accept_yihua_return(self,p)
            if yihua_return is not None:routed.extend(yihua_return);continue
            from native_taibai_return_owner import accepted as accept_taibai_return
            owned_return=accept_taibai_return(self,p)
            if owned_return is not None:routed.extend(owned_return);continue
            from native_career_tangmen_owned_channel import owns as owns_baoyu,accept as accept_baoyu
            if owns_baoyu(self,p):
                routed.extend(accept_baoyu(self,p)or[]);continue
            from native_shendao_fenghuo_owner import owns as owns_fenghuo,accept as accept_fenghuo
            if owns_fenghuo(self,p):
                routed.extend(accept_fenghuo(self,p)or[]);continue
            from native_career_driver_parent import owns as owns_driver,accept as accept_driver
            if owns_driver(self,p):
                routed.extend(accept_driver(self,p)or[]);continue
            if not delegate_entry_world and owns_entry_visual(self,p):routed.extend(accept_entry(self,p)or[])
            else:ordinary.append(p)
        packets=ordinary
        if not self.active():
            self._cancel_followups('inactive_scene')
            return [*routed,*[p for p in packets if not self._gaibang_visual(p)]]
        result=[];cooldown_packets=[]
        for packet in packets:
            if len(packet)<46 or int.from_bytes(packet[4:8],'big')!=0x15f or int.from_bytes(packet[16:24],'big')!=self.mall.actor:
                result.append(packet);continue
            count=packet[32];off=33+8*count
            if len(packet)<off+4:result.append(packet);continue
            flow,routine=struct.unpack_from('>HH',packet,off)
            spell=int.from_bytes(packet[12:16],'big')
            if self._gaibang_visual(packet):
                gx=self.c.active[0].gaibang_xp
                if gx.authorize(packet)is None:
                    self.emit('dungeon_hit_rejected',spell=13400001,reason='xp_unissued_or_cancelled_visual');continue
            candidates=[(k,v) for k,v in self.casts.items() if k[1]==flow and not v['hit']]
            if len(candidates)!=1:result.append(packet);continue
            key,cast=candidates[0]
            if cast.get('entry_controller')is not None:
                # Entry phases are admitted only by their exact issued token
                # above. A retired generation, altered reply or dropped token
                # must never fall back to generic root aggregation.
                self.emit('dungeon_hit_rejected',spell=key[0],reason='entry_visual_without_issued_token');continue
            gaibang_default=False;gaibang_phase=None
            if key[0]==13400001:
                gaibang_phase=self._gaibang_phase(key,cast,packet)
                if gaibang_phase is None:
                    self.emit('dungeon_hit_rejected',spell=key[0],reason='xp_phase_without_owned_controller');continue
                gaibang_default=gaibang_phase['kind']=='stage_default'
            driver_impact=False
            if key[0]==18102001:
                from native_zhenwu_dungeon import arm,impact_reason
                if 'driver'not in cast:
                    planned=arm(self,key,cast,packet)
                    if planned is None:
                        self.emit('dungeon_hit_rejected',spell=key[0],reason='driver_without_normal_entry_provenance')
                        result.append(packet);continue
                    cast['driver']=planned
                    self.emit('dungeon_driver_admitted',spell=key[0],flow=flow,child=18101501,due=planned['due'],range_cm=400)
                driver=cast['driver']
                if spell==18101501 and routine&0x100:
                    reason=impact_reason(self,driver,packet)
                    if reason:
                        if reason in ('driver_scope_or_cancelled','driver_tail_expired','driver_tail_replaced'):
                            from native_zhenwu_dungeon import cancel
                            cancel(self,cast)
                        self.emit('dungeon_hit_rejected',spell=key[0],reason=reason);result.append(packet);continue
                    driver_impact=True
                elif packet not in (self.c.active[0].seen.get(key,())):
                    self.emit('dungeon_hit_rejected',spell=key[0],reason='driver_packet_not_from_normal_controller');result.append(packet);continue
            ordinary_transition=None;entry=getattr(self.c.active[0],'entry_skills',None)
            wood_root=('wood' in self.context.get('yulingong', {}) and
                       key[0] in (341009,341015,341017,341019))
            if not cast['charged']and entry and entry.common and entry.state:
                try:
                    from native_entry_runtime import _snapshot as entry_snapshot
                    event_context=entry_snapshot(self,dict(spell=key[0],flow=flow,target=0,observe_only=True))
                    ordinary_transition=entry.common.quote_skill_out(entry,key[0],event_context)
                except ValueError as error:
                    self.emit('dungeon_cast_rejected',spell=key[0],flow=flow,reason=str(error));cast['hit']=True
                    result.append(build_cast_failure(key[0],flow));continue
            if not cast['accepted']:self._cancel_followups('superseded',except_key=key)
            if (not cast['charged'] and not cast.get('owned_recast') and
                    action_now(self) < self.cooldowns.get(self._cd_key(key[0]), 0)):
                self.emit('dungeon_cast_rejected',spell=key[0],flow=flow,reason='cooldown')
                cast['hit']=True
                self.casts.pop(key, None)
                result.append(build_cast_failure(key[0], flow))
                continue
            cast['accepted']=True
            # Entry acceptance pays once, DEFAULT alone resolves damage.
            if not cast['charged']:
                meta=skill_metadata(key[0],self.c.profile);proposed=copy.deepcopy(self.store.state)
                mp,maximum=proposed.powers[1]
                if mp<meta['mp_cost']:result.append(build_cast_failure(key[0],flow));cast['hit']=True;continue
                # Zero-MP entries (including Feique) have no durable change.
                # A needless I/O failure here would swallow an already planned
                # career resource/Buff response and strand the accepted flow.
                changes={}
                if meta['mp_cost']:
                    proposed.powers[1]=(mp-meta['mp_cost'],maximum);changes[1]=proposed.powers[1]
                from native_shenbing_ordinary import prepare as prepare_god_root,validate as validate_god_root,installed as installed_god_root
                try:
                    god_root=prepare_god_root(self,key,cast,packet,proposed,changes)
                    if god_root is not None:proposed=god_root['plan'].after_state;changes=god_root['plan'].changes
                    validate_god_root(self,god_root)
                except ValueError as error:
                    self.emit('shenbing_ordinary_root_rejected',spell=key[0],reason=str(error))
                    result.append(build_cast_failure(key[0],flow));cast['hit']=True;continue
                if meta['mp_cost']or god_root is not None:self._commit(proposed)
                result.extend(installed_god_root(self,god_root))
                if not wood_root:
                    binding=skill_cd_binding(key[0]);cd_key=binding['cd_id'] if binding else key[0]
                    self.cooldowns[cd_key]=action_now(self)+meta['cooldown_ms']/1000
                    if binding and meta['cooldown_ms']:
                        cooldown_packets.append(build_skill_cooldown(binding,total_ms=meta['cooldown_ms']))
                        self.active_cd_bindings[cd_key]=binding
                    cast['charged']=True
                if ordinary_transition:
                    if entry.fresh_state(ordinary_transition['scope'])['version']!=ordinary_transition['expected_version']:
                        raise ValueError('Ordinary SkillOut ledger version changed on owner')
                    ordinary_transition['state']['version']+=1;entry.scope=ordinary_transition['scope'];entry.state=ordinary_transition['state']
                    result.extend(ordinary_transition['packets'])
                if meta['mp_cost']:result.append(build_unit_powers(self.mall.actor,powers={1:proposed.powers[1]}))
                from native_skills_pending_action import capture_root
                capture_root(self,key,cast,packet,proposed,ordinary_transition)
                from native_entry_feique_action import capture_root as capture_feique_root
                capture_feique_root(self,key,cast,packet,proposed,ordinary_transition)
            if wood_root:
                from native_yulingong import wood_cast
                result.extend(wood_cast(self,cast['request'],packet,cast))
                if not cast['hit']:
                    cast['hit']=True
                    self.casts.pop(key, None)
                    continue
                if not cast['charged']:
                    meta=skill_metadata(key[0],self.c.profile)
                    binding=skill_cd_binding(key[0]);cd_key=binding['cd_id'] if binding else key[0]
                    self.cooldowns[cd_key]=action_now(self)+meta['cooldown_ms']/1000
                    if binding and meta['cooldown_ms']:
                        cooldown_packets.append(build_skill_cooldown(binding,total_ms=meta['cooldown_ms']))
                        self.active_cd_bindings[cd_key]=binding
                    cast['charged']=True
                continue
            if not routine&0x100:result.append(packet);continue
            if key[0]==spell==QIANXING:result.append(packet);continue
            if key[0]==13400001 and not gaibang_default:result.append(packet);continue
            if key[0]==18102001 and not driver_impact:result.append(packet);continue
            if key[0]==FEIQUE and spell in (FEIQUE,17104101,17104201):
                if spell!=FEIQUE:self._schedule_feique_landing(key,cast,spell)
                result.append(packet);continue
            from native_dungeon_units import target as unit_target,request_target
            target=request_target(cast['request'])
            gaibang_wave=gaibang_default and cast.get('gaibang_wave') is not None
            sample=self._sample()
            b=self._gaibang_cast_target(cast) if gaibang_wave else unit_target(self,target)
            if gaibang_wave:
                target=cast['gaibang_wave']
            if not b or b['hp'][0]<=0 or not sample or (not gaibang_wave and (not self.boss or self.boss['hp'][0]<=0)):
                if driver_impact and b and b['hp'][0]>0:self._finish_driver_without_hit(key,cast,'native_sample_unavailable')
                if gaibang_default and b and b['hp'][0]>0:self._finish_gaibang_without_hit(key,cast,gaibang_phase,'native_sample_unavailable')
                result.append(packet);continue
            if self.intros and self.intros.blocked(b['row']['boss_id']):result.append(packet);continue
            # Explicit offline melee convenience: no selection resolves only to
            # the current visible hostile; original scalar range still applies.
            landing=cast.get('landing')
            internal_landing=bool(key[0]==FEIQUE and spell==FEIQUE_LANDING and landing and landing.get('emitting'))
            landing_marker=self._feique_marker() if spell==FEIQUE_LANDING else None
            if spell==FEIQUE_LANDING:
                if landing_marker is None or landing_marker in self.feique_landed:result.append(packet);continue
                if key[0]!=FEIQUE_LANDING and not internal_landing:result.append(packet);continue
            if not (internal_landing or key[0]==FEIQUE_LANDING) and target not in (0,b['actor']):
                if driver_impact:self._finish_driver_without_hit(key,cast,'selected_target_not_current_boss')
                if gaibang_default:self._finish_gaibang_without_hit(key,cast,gaibang_phase,'selected_target_not_current_boss')
                result.append(packet);continue
            receipt=(self._gaibang_receipt(cast,gaibang_phase) if gaibang_default else self._driver_receipt(key) if driver_impact else f'{self.instance}:{key[0]}:{flow}')
            if receipt in self.context['casts']:result.append(packet);continue
            from native_dungeon_tengyuan import Tengyuan
            if (b is self.boss and type(self.document_mechanics) is Tengyuan
                    and self.document_mechanics.shielded()):
                result.extend(self.document_mechanics.absorb_hit(receipt))
                cast['hit']=True
                result.append(packet)
                continue
            if gaibang_default and not gaibang_phase['damage']:
                self._finish_gaibang_without_hit(key,cast,gaibang_phase,'original_visual_only_stage');result.append(packet);continue
            dedicated_phase=None;dedicated=None;quote_rng=self.rng
            try:
                caster=self._player(sample[0]);quote_skill=gaibang_phase['skill_id']if gaibang_default else 18101501 if driver_impact else FEIQUE_LANDING if internal_landing else key[0]
                # Skills already authenticated/gated these original hidden
                # followups. They are cast permissions, not learned UI entries.
                permitted=set(self.c.profile.get('script_casts',()))
                if internal_landing:permitted.add(FEIQUE_LANDING)
                if gaibang_default:permitted.add(quote_skill)
                if quote_skill in permitted and quote_skill not in caster.learned_skills:
                    caster=replace(caster,learned_skills=(*caster.learned_skills,quote_skill))
                npc=self._npc(b)
                if (driver_impact or gaibang_default or internal_landing) and b.get('step'):
                    from native_dungeon_units import position as unit_position
                    npc=replace(npc,position=unit_position(b,action_now(self))[0])
                from native_shenbing_hit import quote_player as quote_shenbing_hit
                from native_normal_event_bridge import arguments as event_arguments
                import native_career_dedicated_bridge as career_dedicated
                from native_career_phase_bridge import quote_owner as phase_owner,quote_rng as phase_rng
                if career_dedicated.enabled(entry,key[0]):
                    dedicated_context=career_dedicated.snapshot(self,entry,*key,target=target if gaibang_wave else 0)
                    dedicated_phase=career_dedicated.prepare_phase(self,entry,key,cast,packet,dedicated_context)
                quote_runtime=phase_owner(dedicated_phase,self)
                quote_rng=phase_rng(dedicated_phase,self)if dedicated_phase is not None else copy.deepcopy(self.rng)
                if dedicated_phase is None:quote_runtime=copy.copy(self);quote_runtime.rng=quote_rng
                plan=quote_shenbing_hit(quote_runtime,quote_skill,caster,npc,root=key[0],flow=flow,policy=POLICY,rng=quote_rng,resolved_spell=spell if spell!=quote_skill else None,
                    **career_dedicated.quote_arguments(dedicated_phase,event_arguments(self,key,cast,spell,npc.actor_id)))
            except (DamageRejected,ValueError) as exc:
                rejected=getattr(exc,'code',str(exc))
                if driver_impact:self._finish_driver_without_hit(key,cast,rejected)
                if gaibang_default:self._finish_gaibang_without_hit(key,cast,gaibang_phase,rejected)
                self.emit('dungeon_hit_rejected',spell=key[0],reason=rejected);result.append(packet);continue
            if plan['non_damaging']:
                if driver_impact:self._finish_driver_without_hit(key,cast,'original_child_has_no_damage')
                if gaibang_default:self._finish_gaibang_without_hit(key,cast,gaibang_phase,'original_child_has_no_damage')
                result.append(packet);continue
            # Validate feedback BEFORE mutating authoritative HP or reward roll.
            replacement=packet
            if plan['damage']:
                try:replacement=append_damage_feedback(packet,[(b['actor'],plan['damage'],plan['new_hp'][0],int(any(h['critical'] for h in plan['hits'])))])
                except ValueError as exc:
                    self.emit('dungeon_feedback_rejected',reason=str(exc));result.append(packet);continue
            proposed=copy.deepcopy(self.store.state);ctx=proposed.travel['instance']
            from native_dungeon_combat import begin as begin_jiuchi,validate as validate_jiuchi,installed as install_jiuchi
            jiuchi=begin_jiuchi(self,proposed)
            if ctx['hp'].get(str(b['actor']))!=list(plan['expected_hp']):raise ValueError('Dungeon HP compare and set failed')
            if (ctx['map_id'],ctx['plane_id'])==(10324,501327):
                self.school_event.reflect(proposed,plan)
            ctx['hp'][str(b['actor'])]=list(plan['new_hp']);ctx['casts']=(ctx['casts']+[receipt])[-256:]
            if jiuchi is not None:
                from native_dungeon_combat import advance
                advance(jiuchi,proposed,receipt,[plan],quote_rng)
            death_at=None
            if plan['killed']:
                from native_dungeon_units import prepare_death
                death_at=int(time.time())
                prepare_death(self,proposed,b,quote_rng,at=death_at)
            from native_wudu_chuanfeng import quote_owner,install_owner
            wind=None;wind_extra=[]
            if dedicated_phase is not None:
                from native_wudu_chuanfeng import propose_hit
                worker=copy.copy(entry);worker._career_mirror_source=entry
                wind_state,wind_extra,wind_meta=propose_hit(worker,key[0],plan,dedicated_context,
                    entry.fresh_state(dedicated_context['scope']),'dungeon:'+receipt)
                dedicated=career_dedicated.finish_phase(dedicated_phase,wind_state,
                    dedicated_context,plan,{},proposed,allocator_start=worker.serial,
                    primary_deaths=(b['actor'],)if plan['killed']else(),jiuchi=jiuchi)
                proposed=dedicated.store
            else:wind=quote_owner(self,key[0],[plan],'dungeon:'+receipt)
            from native_career_target_runtime import phase_prepare as prepare_target_motion,pending as target_pending,installed as install_target_motion
            target_move=prepare_target_motion(self,entry,dedicated,packet,dedicated_phase.issued if dedicated_phase else None)
            if target_pending(target_move):
                cast['_career_target_ground_pending']=packet
                continue
            jiuchi_transition=jiuchi.seal(proposed)if jiuchi is not None and dedicated is None else None
            validate_jiuchi(jiuchi_transition,proposed)
            from native_career_speed_runtime import prepare as prepare_speed,validate as validate_speed,installed as install_speed
            direct_speed=prepare_speed(self,entry,entry.fresh_state(jiuchi.scope),dict(scope=jiuchi.scope,position=caster.position,now=action_now(self)),proposed)if jiuchi_transition is not None and entry is not None else None
            validate_speed(direct_speed)
            from native_dungeon_shenwumen_bamen import ShenwumenBamen
            bamen=self.document_mechanics if type(self.document_mechanics)is ShenwumenBamen else None
            bamen_transition=bamen.stage_hits(proposed,({'target':b['actor'],'damage_plan':plan},)) if bamen is not None else None
            if bamen_transition is not None and bamen_transition['failed']:
                proposed=bamen.prepare_failure(proposed,bamen_transition)
            if gaibang_default:
                from native_entry_gaibang_action import prepare_stage
                prepare_stage(self,cast,gaibang_phase,proposed,receipt,commit=dedicated,quote=plan,death_at=death_at)
            result.extend(self._commit(proposed))
            if dedicated is None:self.rng.setstate(quote_rng.getstate())
            from native_dungeon_mechanics import action_committed as document_action_committed
            result.extend(document_action_committed(self))
            career_result=None
            if dedicated is not None:
                from native_career_phase_bridge import installed as install_phase
                career_result=install_phase(dedicated)
                self.c.active[1].bag.effect_handler.powers.update(career_result['changes'])
                result.extend(career_result['packets'])
                if career_result['changes']:result.append(build_unit_powers(entry.actor,powers=career_result['changes']))
            result.extend(install_jiuchi(jiuchi_transition))
            from native_dungeon_units import committed_hp
            b['hp']=committed_hp(self,b,plan);b['dingli']=tuple(plan['new_dingli']);b['aggro']=True
            if bamen_transition is not None:result.extend(bamen.install_hits(bamen_transition))
            else:
                from native_dungeon_mechanics import hit_committed
                result.extend(hit_committed(self,b))
            from native_dungeon_jiaowang_combat import installed as install_jiaowang
            result.extend(install_jiaowang(self,[plan]))
            result.extend(install_speed(self,entry,direct_speed,())[0])
            cast.pop('_career_target_ground_pending',None)
            result.extend(install_target_motion(self,entry,target_move))
            from native_dungeon_combat import finish_targets
            result.extend(finish_targets(dedicated.action.jiuchi if dedicated is not None else jiuchi_transition))
            wind_packets=[*wind_extra,*install_owner(self,wind)]
            if gaibang_default:cast.setdefault('gaibang_applied',[]).append(gaibang_phase['ordinal'])
            else:cast['hit']=True
            if driver_impact:cast['driver']['status']='committed'
            from native_skills_pending_action import capture_hit as capture_pending_hit
            capture_pending_hit(self,key,cast,packet,plan,dedicated.action.jiuchi if dedicated is not None else jiuchi_transition)
            if spell==FEIQUE_LANDING:
                from native_entry_feique_action import capture_hit,retire
                if internal_landing:capture_hit(self,key,cast,landing,packet,dedicated,plan,
                    transition=jiuchi_transition,wind=wind,rng_after=quote_rng.getstate())
                self.feique_landed.add(landing_marker)
                retire(self,key,cast,landing,landing_marker)
            result.extend([replacement,build_unit_powers(b['actor'],hp=b['hp'],dingli=b['dingli']),*wind_packets])
            if replacement is not packet:
                from npc_terrain import show_native_damage_if_missing
                show_native_damage_if_missing(self.terrain,(self.mall.actor,ctx['map_id'],self.scene,self.instance),replacement)
            if b is self.boss and self.wudu_tracking and not(dedicated is not None and dedicated.action.external_wudu):
                result.extend(self.wudu_tracking.after_hit(key[0],plan))
            self.emit('dungeon_player_hit',instance=self.instance,stage=self.index+1,spell=key[0],resolved=spell,damage=plan['damage'],hp=b['hp'],dingli=b['dingli'],policy=POLICY)
            if plan['killed']:
                result.append(build_unit_dead(b['actor'],timestamp=int(time.time())))
                if b is not self.boss:
                    self.emit('dungeon_auxiliary_defeated',instance=self.instance,actor=b['actor'],name=b['row']['name'])
                    continue
                self.emit('dungeon_boss_defeated',instance=self.instance,stage=self.index+1,complete=self.context['phase']=='complete',pending_loot=len(dungeon_journal.journal(self.store.state)['pending']))
                if self.context['phase']=='complete':result.extend(self._notice('本次话本已通关，奖励已保存。可用屏幕顶部“退出”返回入口。'))
                else:
                    upcoming=next((row for row in self.rows[self.index+1:] if actor_id(self.instance,row['boss_id']) not in self.context['dead']),None)
                    if upcoming:
                        point=upcoming['position']
                        result.extend(self._notice(f'已击败{b["row"]["name"]}。下一位：{upcoming["name"]}，约（{round(point["x"]/100)}，{round(point["y"]/100)}）。'))
                self.next_stage=action_now(self)+3
                if gaibang_default:
                    self.c.active[0].gaibang_xp.cancel('boss_defeated');cast['hit']=True
        return [*routed,*result,*cooldown_packets]

    def _gaibang_cast_target(self,cast):
        if 'gaibang_wave' in cast:
            return self.dungeon_units.get(cast['gaibang_wave'])
        return self.boss

    def _gaibang_entry(self,proposal):
        from native_career_action_read import now as action_now
        """One XP500/MP/root-receipt transaction before Skills emits any ACK."""
        from native_power4 import validated_pair,original_spec
        from native_zhenwu_dungeon import signature
        from native_gaibang_xp import ROOT,POLICY as XP_POLICY
        key=(ROOT,proposal['flow']);cast=self.casts.get(key);b=self.boss
        def reject(message):
            if cast is not None and not cast.get('accepted'):self.casts.pop(key,None)
            raise ValueError(message)
        gx=getattr(self.c.active[0],'gaibang_xp',None)
        if (not self.active() or self.context['phase']!='active' or self.c.profile.get('id')!=3 or gx is None or
            gx.actor!=self.mall.actor or not cast or cast['accepted']or cast['charged']or
            cast['instance']!=self.instance or cast['scene']!=self.scene or self.store.state.powers[0][0]<=0
            or (sample:=self._sample()) is None):reject('xp_dungeon_scope_unavailable')
        wave=(self.context['map_id'],self.context['plane_id'])==(11901,513301)
        if wave:
            from native_dungeon_units import request_target
            b=self.school_event.practice_target(request_target(cast['request']),sample[0])
        if not b or b['hp'][0]<=0:reject('xp_dungeon_scope_unavailable')
        if self.intros and self.intros.blocked(b['row']['boss_id']):reject('boss_introduction')
        if any(k!=key and k[1]==key[1]and not v['hit']for k,v in self.casts.items()):reject('xp_flow_conflict')
        if signature(proposal['ack'])!=(ROOT,self.mall.actor,key[1],1):reject('xp_root_ack_identity')
        pair=validated_pair(self.store.state.powers.get(4));maximum,_=original_spec(self.c.profile)
        if pair!=tuple(proposal['expected_xp'])or pair[1]!=maximum or pair[0]<500:reject('xp_pair_or_threshold_changed')
        meta=skill_metadata(ROOT,self.c.profile);mp,mmax=self.store.state.powers[1]
        if mp<meta['mp_cost']or action_now(self)<self.cooldowns.get(self._cd_key(ROOT),0):reject('xp_mp_or_cooldown')
        generation=proposal['generation'];prefix=f'{self.instance}:{ROOT}:{key[1]}:xp:{generation}:{self.scene}'
        cost_receipt=prefix+':cost'
        if cost_receipt in self.context['casts']:reject('xp_root_cost_already_committed')
        new_xp=(pair[0]-500,pair[1]);new_mp=(mp-meta['mp_cost'],mmax)
        powers={4:new_xp}
        if meta['mp_cost']:powers[1]=new_mp
        packets=[build_unit_powers(self.mall.actor,powers=powers)]
        binding=skill_cd_binding(ROOT)
        if binding:packets.append(build_skill_cooldown(binding,total_ms=meta['cooldown_ms']))
        proposed=copy.deepcopy(self.store.state);proposed.powers[4]=new_xp;proposed.powers[1]=new_mp
        proposed.travel['instance']['casts']=(proposed.travel['instance']['casts']+[cost_receipt])[-256:]
        from native_entry_gaibang_action import prepare_root
        prepare_root(self,proposal,proposed,cost_receipt,packets)
        try:self._commit(proposed)
        except (OSError,ValueError):
            self.casts.pop(key,None);raise
        self._cancel_followups('new_gaibang_xp',except_key=key)
        if wave:
            cast['gaibang_wave']=b['actor']
        cast.update(accepted=True,charged=True,gaibang_generation=generation,gaibang_controller=id(gx),gaibang_prefix=prefix,
            gaibang_scope=dict(actor=self.mall.actor,instance=self.instance,scene=self.scene,map_id=self.context['map_id'],boss=b['actor']))
        cd_key=self._cd_key(ROOT);self.cooldowns[cd_key]=action_now(self)+meta['cooldown_ms']/1000
        if binding:self.active_cd_bindings[cd_key]=binding
        self.emit('dungeon_xp_cost_committed',spell=ROOT,flow=key[1],before=pair[0],after=new_xp[0],maximum=pair[1],
            cost=500,receipt=cost_receipt,policy=XP_POLICY,original_cost_direction_recovered=False)
        return dict(cast['gaibang_scope']),packets

    def _gaibang_visual(self,packet):
        """Only this role's dedicated root/stages;ordinary careers unchanged."""
        active=getattr(self.c,'active',())or[]
        gx=getattr(active[0],'gaibang_xp',None)if active else None
        if gx is None or len(packet)<24 or int.from_bytes(packet[4:8],'big')!=0x15f or int.from_bytes(packet[16:24],'big')!=gx.actor:return False
        from native_gaibang_xp import ROOT,CHILDREN
        return int.from_bytes(packet[12:16],'big')in(ROOT,*CHILDREN)

    def _gaibang_phase(self,key,cast,packet):
        gx=getattr(self.c.active[0],'gaibang_xp',None)
        if gx is None or id(gx)!=cast.get('gaibang_controller'):return None
        if self.c.profile.get('id')!=3:gx.cancel('career_changed');cast['hit']=True;return None
        phase=gx.authorize(packet);scope=cast.get('gaibang_scope');b=self._gaibang_cast_target(cast)
        if not phase:return None # An unrelated/forged packet cannot cancel a valid sequence.
        if (not scope or phase['flow']!=key[1]or phase['generation']!=cast.get('gaibang_generation')or
            scope!=dict(actor=self.mall.actor,instance=self.instance,scene=self.scene,map_id=self.context['map_id'],boss=b['actor']if b else None)or
            not b or b['hp'][0]<=0 or self.store.state.powers[0][0]<=0):gx.cancel('scope_changed');cast['hit']=True;return None
        if self.intros and self.intros.blocked(b['row']['boss_id']):gx.cancel('boss_introduction');cast['hit']=True;return None
        return phase

    def _gaibang_receipt(self,cast,phase):
        return cast['gaibang_prefix']+f':phase:{phase["ordinal"]}:{phase["skill_id"]}'

    def _finish_gaibang_without_hit(self,key,cast,phase,reason):
        receipt=self._gaibang_receipt(cast,phase)
        if receipt not in self.context['casts']:
            proposed=copy.deepcopy(self.store.state);ctx=proposed.travel['instance'];b=self._gaibang_cast_target(cast)
            if not b or ctx['hp'].get(str(b['actor']))!=list(b['hp']):raise ValueError('XP phase HP identity changed')
            ctx['casts']=(ctx['casts']+[receipt])[-256:]
            from native_entry_gaibang_action import prepare_stage
            prepare_stage(self,cast,phase,proposed,receipt)
            self._commit(proposed)
        if phase['ordinal']not in cast.setdefault('gaibang_applied',[]):cast['gaibang_applied'].append(phase['ordinal'])
        self.emit('dungeon_xp_phase_skipped',spell=key[0],flow=key[1],child=phase['skill_id'],ordinal=phase['ordinal'],reason=reason,receipt=receipt)

    def _driver_receipt(self,key):
        return f'{self.instance}:{key[0]}:{key[1]}:driver:18101501:default'

    def _finish_driver_without_hit(self,key,cast,reason):
        """The real DEFAULT happened but missed/was unresolvable: consume once.

        Recording a whiff never fabricates damage or changes a resource. A
        later movement sample/replayed old tail cannot turn it into a hit.
        """
        receipt=self._driver_receipt(key)
        if receipt not in self.context['casts']:
            proposed=copy.deepcopy(self.store.state);ctx=proposed.travel['instance'];b=self.boss
            if not b or ctx['hp'].get(str(b['actor']))!=list(b['hp']):raise ValueError('Driver miss HP identity changed')
            ctx['casts']=(ctx['casts']+[receipt])[-256:];self._commit(proposed)
        cast['hit']=True;cast['driver']['status']='completed_without_hit'
        self.emit('dungeon_driver_phase_skipped',spell=key[0],flow=key[1],child=18101501,reason=reason,receipt=receipt)

    def _feique_marker(self):
        from native_entry_feique_action import marker
        return marker(self)

    def _cancel_followups(self,reason,*,except_key=None):
        active=getattr(self.c,'active',())or[];entry=getattr(active[0],'entry_skills',None)if active else None
        if entry is not None and entry.pending:
            p=entry.pending['plan']
            if (p['spell'],p['flow'])!=except_key and reason!='inactive_scene':entry.cancel(reason)
        for key,cast in getattr(self,'casts',{}).items():
            if key!=except_key and cast.get('gaibang_generation'):
                active=getattr(self.c,'active',())or[];gx=getattr(active[0],'gaibang_xp',None)if active else None
                if gx is not None and id(gx)==cast.get('gaibang_controller'):gx.cancel(reason)
                cast['hit']=True
            if key!=except_key:
                from native_zhenwu_dungeon import cancel
                if cancel(self,cast):self.emit('dungeon_followup_cancelled',spell=key[0],flow=key[1],reason=reason)
            if key!=except_key and cast.pop('landing',None) is not None:
                cast['hit']=True
                self.emit('dungeon_followup_cancelled',spell=key[0],flow=key[1],reason=reason)

    def _schedule_feique_landing(self,key,cast,spell):
        """One approved offline landing; original visual IDs are not damage.

        Native has no proven parent CastSkill dispatch. Use the authored local
        FallDown time as an explicit offline due time, then require a fresh
        physical sample inside the original600cm sphere before the owned
        original marker expires. Never hit at the pursuit endpoint by fiat.
        """
        from native_career_action_read import now as action_now
        wudu=getattr(self.c.active[0],'wudu_advanced',None);last=getattr(wudu,'last_result',None)or{}
        marker=self._feique_marker();b=self.boss
        if (not b or b['hp'][0]<=0 or marker is None or marker in self.feique_landed or
            last.get('accepted')is not True or last.get('spell')!=FEIQUE or last.get('flow')!=key[1] or
            last.get('visual_branch')!=spell or cast.get('landing')):return
        cast['landing']=dict(instance=self.instance,scene=self.scene,boss=b['actor'],marker=marker,
            due=action_now(self)+FEIQUE_LANDING_DELAY,deadline=marker[1],emitting=False)
        self.emit('dungeon_followup_scheduled',spell=FEIQUE,flow=key[1],child=FEIQUE_LANDING,
            due=cast['landing']['due'],deadline=marker[1],range_cm=600,policy=FEIQUE_LANDING_POLICY)

    def _poll_feique_landing(self):
        packets=[];now=self.clock()
        for key,cast in list(self.casts.items()):
            pending=cast.get('landing')
            if not pending:continue
            b=self.boss
            entry=getattr(self.c.active[0],'entry_skills',None)
            from native_career_dedicated_bridge import enabled as dedicated_enabled
            import native_career_feique_landing as career_feique
            if now>=pending['deadline']and dedicated_enabled(entry,FEIQUE):
                try:empty=career_feique.prepare_private_empty(self,key,cast,pending)
                except ValueError:empty=None
                if empty is not None:
                    career_feique.validate(empty);self._commit(empty.store)
                    extra,_,_=career_feique.installed(empty);packets.extend(extra)
                    cast.pop('landing',None);cast['hit']=True;continue
            if (not self.active() or self.store.state.powers[0][0]<=0 or not b or b['hp'][0]<=0 or
                (self.instance,self.scene,b['actor'])!=(pending['instance'],pending['scene'],pending['boss']) or
                self._feique_marker()!=pending['marker'] or now>=pending['deadline'] or
                (self.intros and self.intros.blocked(b['row']['boss_id']))):
                cast.pop('landing',None);cast['hit']=True
                self.emit('dungeon_followup_cancelled',spell=key[0],flow=key[1],reason='landing_scope_or_window')
                continue
            if now<pending['due']:continue
            if cast.get('_career_target_ground_pending')is not None:continue
            sample=self._sample()
            from native_dungeon_units import target as unit_target,request_target,position as unit_position
            landing_target=unit_target(self,request_target(cast['request']))
            if not sample or not landing_target or landing_target['hp'][0]<=0:continue
            landing_position=unit_position(landing_target,now)[0]
            if sample[0][3]!=landing_position[3]or math.dist(sample[0][:3],landing_position[:3])>600:continue
            pending['emitting']=True
            packet=build_cast_visual_probe(FEIQUE_LANDING,self.mall.actor,key[1],routine=0x101,
                caster_direction=cast['request']['caster_direction'])
            packets.extend(self.accepted([packet]))
            if cast.get('_career_target_ground_pending')is not None:continue
            # A dispatched attempt (including miss) cannot be replayed. Failed
            # persistence propagates above and never consumes this marker.
            cast.pop('landing',None);cast['hit']=True
        return packets

    def _reward_poll(self):
        if self.clock()<self.claim_at:return []
        self.claim_at=self.clock()+2
        claimed=dungeon_journal.claim(self.store)
        return self._reward_packets(claimed)

    def _reward_packets(self,claimed):
        pending=self.store.state.travel.get('dungeons',{}).get('pending',{})
        fresh=set(pending)-self.notified_pending
        packets=self._notice('背包空间不足或物品暂不可交付，掉落已保存；腾出空间后会自动入包。') if fresh else []
        self.notified_pending=set(pending)
        if not claimed:return packets
        self.mall._restore()
        self.emit('dungeon_rewards_delivered',actor=self.mall.actor,rewards=claimed)
        count=sum(item['count'] for row in claimed for item in row['items'])
        return [*packets,*self.mall.snapshot_packets(),*self._notice('掉落已放入背包。' if count else '本次掉落结算完成，无实物奖励。')]

    def _reset_leash(self,physical):
        """脱战的原暂停存档先成功，再更换位置代际并重新出生。"""
        b=self.boss;row=self.rows[self.index]
        packets=[build_npc_leave(b['actor'])];proposed=copy.deepcopy(self.store.state)
        proposed.travel['instance']['hp'][str(b['actor'])]=[b['hp'][1],b['hp'][1]]
        proposed.travel['instance'].pop('haochuzi',None)
        if type(self.document_mechanics)is Azhu:
            from native_dungeon_azhu_state import initial as initial_azhu
            prior=self.document_mechanics.state
            fresh=initial_azhu(prior['ground'],physical,generation=uuid.uuid4().hex)
            fresh['state'].update(epoch=prior['epoch']+1,serial=prior['serial']+1,paused=True)
            proposed.travel['instance']['mechanics']=fresh
            self.terrain.restart_player_history(self.terrain.player_history,lambda:self._commit(proposed))
            from native_azhu_shared_admission import retire_for_reset
            packets=retire_for_reset(self,packets)
        else:self._commit(proposed)
        packets.extend(self._spawn(row,dict(wire_z=b['spawn_wire'][2],physical_z=b['spawn_physical'][2])))
        self.pending_height=None;self.emit('dungeon_boss_reset',instance=self.instance,stage=self.index+1,reason='leash')
        return packets

    def _npc_data(self):
        if self.attack_provider is not None:return self.attack_provider.damage_catalog()
        if self.npc_catalog is None:
            self.npc_catalog=catalog_from_profile()
            path=Path(__file__).resolve().parent/'static/combat/dungeon_npc_skills.json'
            if path.exists():
                source=json.loads(path.read_text(encoding='utf8'))
                self.npc_catalog=catalog_from_profile(source)
        return self.npc_catalog

    def _npc_phase(self):
        from native_dungeon_mechanics import event_phase
        value=event_phase(self)
        if value is not None:return value
        from native_dungeon_reference import phase
        return phase(self.context['map_id'],self.boss['row']['boss_id'],*self.boss['hp'])

    def _phase_packets(self):
        b=self.boss;phase=self._npc_phase()
        if phase==b['phase']:return []
        from native_dungeon_reference import thresholds as phase_thresholds,phase_label,POLICY as REFERENCE_POLICY
        thresholds=[p/100 for p in phase_thresholds(self.context['map_id'],b['row']['boss_id'])]
        from native_dungeon_mechanics import event_phase
        if event_phase(self)is not None:thresholds=[]
        b['phase']=phase
        self.emit('dungeon_boss_phase',instance=self.instance,stage=self.index+1,phase=phase+1,
            thresholds=thresholds,policy=REFERENCE_POLICY)
        label=phase_label(self.context['map_id'],b['row']['boss_id'],phase)
        if self.context['map_id']in(10352,10353)and b['row']['boss_id']==4 and phase==1:
            label='30%六剑验收与四轮剑雨'
        return self._notice(f'{b["row"]["name"]}进入{label}阶段。')

    def _phase_attack_choices(self,phase=None):
        """One unlocked provider list shared by spacing and actual casts."""
        from native_dungeon_heart_sword import HeartSword
        if type(self.document_mechanics)is HeartSword:return self.document_mechanics.options()
        if self.attack_provider is None:return []
        phase=self._npc_phase() if phase is None else phase
        choices=self.attack_provider.rotation(self.context['map_id'],self.boss['row']['boss_id'],phase)
        from native_dungeon_jianfeng import Jianfeng
        mechanic=self.document_mechanics
        from native_dungeon_leizang import Leizang
        if type(mechanic) is Leizang and mechanic.offline_attacks.active():
            return [row for row in choices if row['skill_id'] == 234380]
        if type(mechanic)is Jianfeng:
            return [row for row in choices if row['skill_id'] not in (mechanic.fly_skill,mechanic.sweep_skill)]
        from native_dungeon_zhaoyunbi import Zhaoyunbi
        if type(mechanic) is Zhaoyunbi:
            return [row for row in choices if row['skill_id'] not in mechanic.rain_roots]
        from native_dungeon_zongjing import Zongjing
        if type(mechanic) is Zongjing:
            return [row for row in choices if row['skill_id'] != mechanic.carrier]
        return choices

    def _open_boss_stage(self,b,job,position,now):
        stage=job['stages'][job['index']]
        dx,dy=position[0]-b['physical'][0],position[1]-b['physical'][1]
        job.update(open=True,direction=math.atan2(dy,dx))
        notices=[]
        if self.document_mechanics is not None and type(self.document_mechanics)is not Azhu:
            direction,notices=self.document_mechanics.open_stage(job,position)
            if direction is not None:job['direction']=direction
        b['next_attack']=now+stage['cast_ms']/1000
        if stage['skill_id']!=job['root']:
            from native_dungeon_voice import attack as voice_attack
            voice_attack(self,b,stage['skill_id'],exact_only=True)
        if not stage['cast_ms']:return notices
        return [*notices,build_cast_visual_probe(stage['skill_id'],b['actor'],(self.flow+1)&65535,
                                        routine=0x21,caster_direction=job['direction'])]

    def _finish_boss_stage(self,b,job,now,phase):
        from native_dungeon_mechanics import attack_pace
        stage=job['stages'][job['index']]
        job['index']+=1
        if job['index']<len(job['stages']) and b['hp'][0]>0:
            job['open']=False
            gap=stage['after_ms']/1000 if 'after_ms'in stage else .35/attack_pace(self)
            b['next_attack']=max(now+gap,b.get('bianfu_control_until',0))
        else:
            del b['battle_sequence']
            gap=max(1.2,2.5-.5*phase)/attack_pace(self)
            b['next_attack']=max(now+gap,b.get('bianfu_control_until',0))
            b['skill_ready'][job['root']]=now+max(gap,job['cooldown_ms']/1000)
            b['skill_index']=job['next_skill_index']

    def _finish_direct_boss_attack(self,b,now,phase,job,node,offset,skill_count):
        if job is not None:
            self._finish_boss_stage(b,job,now,phase)
            return
        from native_dungeon_mechanics import attack_pace
        cd=node.get('cooldown',{}).get('length_ms') or 0
        if self.context and 'shensi' in self.context:
            think_interval=float(b['row']['original_definition']['attributes']['fThinkInterval'])
            gap=max(think_interval/attack_pace(self),cd/1000)
        else:
            gap=max(1.2,2.5-.5*phase)/attack_pace(self)
        b['next_attack']=max(now+gap,b.get('bianfu_control_until',0),b['next_attack'])
        b['skill_ready'][node['id']]=now+max(gap,cd/1000)
        b['skill_index']=(b['skill_index']+offset+1)%skill_count

    def _interrupt_boss_stage(self,b,now):
        job=b.pop('battle_sequence',None)
        if job is None:return []
        b['next_attack']=max(now+.35,b.get('bianfu_control_until',0))
        stage=job['stages'][job['index']]
        if not job['open'] or not stage['cast_ms']:return []
        return [self._cancel_npc_cast(stage['skill_id'],b['actor'],job['direction'])]

    def _cancel_npc_cast(self,skill,actor,direction=None):
        self.flow=(self.flow+1)&65535
        return build_cast_visual_probe(skill,actor,self.flow,routine=0x200,caster_direction=direction)

    def _attack_spacing(self,distance):
        """Choose an actual current-phase interval, not the hull of all phases.

        Tolerance must itself fit inside that interval; a fixed50-unit deadband
        could otherwise strand an NPC just outside a narrow original range.
        Legacy five-map behavior stays at its existing200/3500/50 defaults.
        """
        choices=self._phase_attack_choices()
        if not choices:return 200.,3500.,50.
        choice=min(enumerate(choices),key=lambda pair:(
            max(pair[1]['minimum_range']-distance,0,distance-pair[1]['maximum_range']),pair[0]))[1]
        low,high=choice['minimum_range'],choice['maximum_range']
        desired=min(low+200 if low>0 else 150,(low+high)/2)
        tolerance=min(50,desired-low,high-desired)
        return desired,max(r['maximum_range'] for r in choices),tolerance

    def _cancel_walk_query(self):
        if self.pending_height and self.pending_height['kind']=='move':
            self.pending_height=None

    def _walk(self,b,player,entry,now,*,ground=None):
        from native_career_action_read import active as action_read
        capability=action_read(self)
        if capability is not None:
            from native_azhu_npc_step import Captured
            if type(ground)is not Captured or now!=capability.at or tuple(player)!=capability.position:
                raise ValueError('原动作追击须使用其时刻、位置与捕获地面结果')
            ground.validate(capability)
        from native_zhenwu_visual_resources import npc_shangshan_move_until
        if now<npc_shangshan_move_until(b):
            self._cancel_walk_query()
            return []
        step=b['step']
        if step and now<step['end_at']-BOSS_WALK_LOOKAHEAD:return []
        start=step['end'] if step else b['physical']
        wire=step['wire_end'] if step else b['wire']
        distance=math.dist(start[:3],player[:3])
        desired,_,tolerance=self._attack_spacing(distance)
        retreat=self.attack_provider is not None and distance<desired-tolerance
        if not retreat and distance<=desired+tolerance:
            self._cancel_walk_query()
            return []
        if player[3]!=start[3]:
            self._cancel_walk_query()
            return []
        dx,dy=player[0]-start[0],player[1]-start[1]
        horizontal=math.hypot(dx,dy)
        stand_off=math.sqrt(max(0,desired**2-(player[2]-start[2])**2))
        gap=stand_off-horizontal if retreat else horizontal-stand_off
        if gap<=1:
            self._cancel_walk_query()
            return []
        slow=b.get('heguang_slow_until',0)
        if self.pending_height and self.pending_height['kind']=='move' and bool(now<slow)!=self.pending_height.get('heguang_slow',False):
            self._cancel_walk_query()
        if self.pending_height:
            pending=self.pending_height
            if step or pending['kind']!='move':return []
            result=(self.terrain.take(pending['id'])if capability is None else ground.take(capability,pending['id']))
            if result is None and now<pending['deadline']:return []
            self.pending_height=None
            if pending['boss'] is b and pending['origin']==wire and pending['retreat']==retreat:
                if result is None or result.get('scene',self.scene)!=self.scene:
                    self.retry_height=now+BOSS_WALK_RETRY
                    return []
                point=next((p for p in result.get('points',[]) if p.get('ok') and p.get('key')==pending['key']),None)
                if point is None:
                    self.retry_height=now+BOSS_WALK_RETRY
                    return []
                x,y=point['x'],point['y']
                remaining=math.hypot(x-player[0],y-player[1])
                # A moving player may have crossed the prefetched endpoint.
                # Only reuse a segment that still closes the current spacing gap.
                improves=(remaining>horizontal and remaining<=stand_off+tolerance+1 if retreat
                          else remaining<horizontal and remaining>=stand_off-tolerance-1)
                length=math.hypot(x-wire[0],y-wire[1])
                forward=(x-wire[0])*dx+(y-wire[1])*dy
                direction_valid=forward<=0 if retreat else 0<forward<=horizontal*(horizontal+1)
                if improves and direction_valid and length>0:
                    end=(x,y,point['wire_z'],wire[3]);direction=math.atan2(y-wire[1],x-wire[0])
                    speed=pending['speed']
                    packet=build_npc_move(b['actor'],wire,end,direction,speed=speed)
                    packets=[]
                    if b.get('walk_speed')!=speed:
                        packets.append(build_npc_walk_speed(b['actor'],speed))
                        b['walk_speed']=speed
                    b.update(owned_facing_radians=direction,owned_facing_verified=True,
                             owned_facing_origin='server-authored original NPC ground Move direction;not client observation')
                    b['step']=dict(start=start,end=(x,y,point['physical_z'],wire[3]),wire_end=end,
                                   begin=now,end_at=now+length/speed)
                    return [*packets,packet]
        if now<self.retry_height:return []
        attrs=b['row']['original_definition']['attributes']
        speed=max(0,min(900,int(attrs.get('nBattleSpeed',300))))
        from native_dungeon_mechanics import pace
        speed=int(speed*pace(self))
        if not speed:return []
        if entry is not None:
            from native_career_tangmen_channels import npc_speed as tangmen_npc_speed
            from native_career_target_conditions import npc_speed as condition_npc_speed
            speed=tangmen_npc_speed(self,entry,b['actor'],speed)
            speed=condition_npc_speed(self,entry,b['actor'],speed)
        duration=BOSS_WALK_SEGMENT
        if now<slow:
            from native_player_combat_heguang import FIRST_SLOW_SPEED_WALK,FIRST_SLOW_SPEED_BACK
            speed=max(1,int(speed*(1+(FIRST_SLOW_SPEED_BACK if retreat else FIRST_SLOW_SPEED_WALK))))
            duration=min(duration,slow-now)
        length=min(gap,speed*duration)
        if horizontal:
            scale=length/horizontal*(-1 if retreat else 1)
            x,y=round(start[0]+dx*scale),round(start[1]+dy*scale)
        else:
            x,y=round(start[0]+length),round(start[1])
        slow_request={'heguang_slow':True} if now<slow else {}
        self._height('move',x,y,wire[2],wire[3],speed=speed,boss=b,origin=wire,retreat=retreat,**slow_request)
        return []

    def _prepare_incoming_deaths(self,defence,transition,proposed):
        """Existing private death/reward journal, before the shared Store."""
        action=transition.effects;deaths=[]
        if action.death_requests:
            import native_career_action_owner as career_actions
            rng=career_actions.staged_owner_rng(action)
            for death in action.death_requests:
                if not death['private']:raise ValueError('Private incoming received a public death')
                from native_dungeon_units import target,prepare_death
                unit=target(self,death['target'])
                if unit is None:raise ValueError('Incoming counter death target changed')
                prepare_death(self,proposed,unit,rng.rng)
                deaths.append(death['receipt'])
            transition=defence.with_reward_rng(transition,rng)
        from native_dungeon_shichenzhou import Shichenzhou
        if type(self.document_mechanics)is Shichenzhou:
            transition=defence.precompose_shichenzhou_death(transition,proposed)
        if type(self.document_mechanics)is Azhu and transition.effects.jiuchi is not None:
            from native_career_state_patch import make,apply
            effect=transition.effects;composed=copy.deepcopy(proposed)
            composed.travel=apply({'travel':composed.travel},make({'travel':effect.store_patch_base.travel},
                {'travel':effect.after_store_state.travel}))['travel']
            transition=defence.precompose_jiuchi_death(transition,composed)
        proposed=defence.merge_store_proposal(transition,proposed,death_owner_prepared=deaths)
        return transition,proposed,tuple(deaths)

    def _attack(self,position,*,environment=None):
        # Failed quotes/writes cannot consume an incoming event or RNG roll.
        # A completed Store is never undone for a later packet/install fault.
        from native_career_incoming import Deferred
        from native_career_action_owner import StaleOwnerPosition
        entry=getattr(self.c.active[0],'entry_skills',None)
        from native_career_counter_motion import incoming_ready as counter_incoming_ready,discard as discard_counter
        from native_career_action_read import active as action_read
        if self.shared_npc is None and entry is not None and not counter_incoming_ready(self,entry):
            if action_read(self) is not None:
                from native_career_counter_motion import AwaitCounterGround
                marker=getattr(entry,'_wudu_baohun_incoming_ground' if entry.profile['id']==5 else '_career_counter_ground')
                raise AwaitCounterGround(marker)
            return []
        before_store=self.store.state;before_flow=self.flow
        before_boss=self.boss;before_phase=before_boss.get('phase')if before_boss else None
        rng_before=self.rng.getstate()if hasattr(self.rng,'getstate')else None
        from native_career_motion_bridge import capture_incoming,discard_incoming
        capture=capture_incoming(self,entry)if self.shared_npc is None and entry is not None and environment is None else None
        had_counter_rng=hasattr(self,'_career_counter_rng_before')
        old_counter_rng=getattr(self,'_career_counter_rng_before',None)
        self._career_counter_rng_before=rng_before
        had_counter_boss=hasattr(self,'_career_counter_before_boss')
        old_counter_boss=getattr(self,'_career_counter_before_boss',None)
        self._career_counter_before_boss=(before_boss,copy.deepcopy(before_boss))
        try:return self._attack_career_inner(position,motion_capture=capture,environment=environment)
        except Exception as error:
            if self.store.state is before_store:
                self.flow=before_flow
                if self.boss is before_boss and self.boss is not None:self.boss['phase']=before_phase
                if rng_before is not None:self.rng.setstate(rng_before)
            from native_career_target_runtime import AwaitIncomingGround
            from native_dungeon_control import AwaitGround
            if isinstance(error,AwaitGround)and self.store.state is before_store:return []
            from native_career_counter_motion import AwaitCounterGround
            if isinstance(error,AwaitCounterGround)and self.store.state is before_store:
                if action_read(self) is not None:raise
                return []
            if isinstance(error,AwaitIncomingGround)and self.store.state is before_store:
                if action_read(self) is not None:raise
                self._career_target_incoming_pending=error.marker
                return []
            if isinstance(error,StaleOwnerPosition) and self.store.state is before_store:
                self.emit('dungeon_npc_attack_resampled',instance=self.instance,reason=str(error))
                return []
            if not isinstance(error,Deferred):raise
            if self.store.state is not before_store:raise
            if self.boss and environment is None:
                from native_career_action_read import now as action_now
                self.boss['next_attack']=action_now(self)+1
            self.emit('career_incoming_deferred',reason=str(error))
            return []
        finally:
            discard_incoming(capture)
            if entry is not None and self.store.state is not before_store:discard_counter(self,entry)
            if had_counter_rng:self._career_counter_rng_before=old_counter_rng
            else:self.__dict__.pop('_career_counter_rng_before',None)
            if had_counter_boss:self._career_counter_before_boss=old_counter_boss
            else:self.__dict__.pop('_career_counter_before_boss',None)

    def _attack_career_inner(self,position,*,motion_capture=None,environment=None):
        from native_dungeon_heloumingyue import HeloumingyueHit
        from native_dungeon_bloodtower_yuhudie import ButterflyPillarHit
        from native_career_action_read import active as action_read,now as action_now
        capability=action_read(self)
        if capability is not None and tuple(position)!=capability.position:
            raise ValueError('普通首领攻击位置与原动作边界不一致')
        if self.intros and self.boss and self.intros.blocked(self.boss['row']['boss_id']):return []
        entry=getattr(self.c.active[0],'entry_skills',None)
        b=environment.source if environment is not None else self.boss
        now=action_now(self)
        from native_leizang_stacks_read import bind as bind_stack_read
        stack_read=bind_stack_read(self,entry,environment) if entry is not None else None
        if stack_read is not None:now=stack_read.at
        defense_read=capability if stack_read is None else stack_read
        if entry is not None and (environment.ordinary_skill if environment is not None else self.shared_npc is None):
            from native_conglong_targetability import active_entry
            scope=(self.mall.actor,self.context['map_id'],self.c.npcs.scene,self.context['id'])
            if active_entry(entry,scope,now):return []
        if environment is None and b and (entry and entry.controlled(b['actor'],include_npc_suppression=False)
            or self.shared_npc is not None and now<b.get('career_control_until',0)):return []
        row=b['row'];data=self._npc_data()
        from native_zhenwu_visual_resources import npc_shangshan_skill_out
        phase=self._npc_phase()
        job=b.get('battle_sequence');options={}
        if environment is not None:
            from native_dungeon_hazard import HazardHit
            from native_dungeon_leizang import LeizangHit
            from native_dungeon_miaotianwang import MiaoHit
            from native_leizang_seals import SealHit
            from native_dungeon_leizang_offline_attacks import FinalHit
            from native_dungeon_zongjing import GunHit
            from native_dungeon_zhaoyunbi import ZhaoHit
            from native_dungeon_jianfeng import JianfengHit
            from native_dungeon_cangwu import ChenfengStomp
            from native_dungeon_duyunsong import DuyunsongHit
            from native_dungeon_mafangling import MaHit
            from native_dungeon_murongying import MurongHit
            from native_dungeon_xiaosiwu import XiaoHit
            from native_dungeon_jiangshan import JiangshanHit
            from native_dungeon_bailuzhou import BaiHit
            from native_dungeon_tangqingrong import TangHit
            from native_dungeon_xiaodaoren import DaoHit
            from native_dungeon_gongsunjian import GongsunHit
            from native_dungeon_yaoshi import YaoshiHit,WrongTransferHit
            from native_dungeon_shilouyun import ShilouyunHit
            from native_dungeon_hewang import HewangHit
            from native_dungeon_baixiaosheng import BaixiaoshengHit
            from native_dungeon_qinmo import QinmoHit
            from native_dungeon_lanfengyue import LanfengyueHit
            from native_dungeon_anuan import AnuanHit
            from native_dungeon_hanyingying import HanyingyingHit
            from native_dungeon_luxiaojia import LuxiaojiaHit
            from native_dungeon_chunyumodi import ChunyumodiHit
            from native_dungeon_yeer import YeerHit
            from native_dungeon_puppet_xiaosiwu import PuppetXiaoHit
            from native_dungeon_mingyuexin import MingyuexinHit
            from native_dungeon_yekai import YekaiHit
            from native_dungeon_liyutang import LiyutangHit
            from native_dungeon_yezhiqiu import YezhiqiuHit
            from native_dungeon_quwuyi import QuwuyiHit
            from native_dungeon_tangqingfeng import TangqingfengHit
            from native_dungeon_guibuyang import GuibuyangHit
            from native_dungeon_guibuyin import GuibuyinHit
            from native_dungeon_conglonghuang import ConglonghuangHit
            from native_dungeon_shenguhong import ShenguhongHit
            from native_dungeon_situyin import SituyinHit
            from native_dungeon_tangxuanling import TangxuanlingHit
            from native_dungeon_jiuchi import JiuchiHit
            from native_dungeon_shichenzhou import ShichenzhouHit
            from native_dungeon_jiaowang import JiaowangHit
            from native_dungeon_conglongyu import ConglongyuHit
            from native_dungeon_sisters import SistersHit
            from native_dungeon_heloumingyue import HeloumingyueHit
            from native_dungeon_jumorenou import JumorenouHit
            from native_dungeon_tengyuan import DashHit,HesitationHit,FalseCloneHit,PaperDollHit
            if type(environment)not in(MiaoHit,SealHit,FinalHit,LeizangHit,HazardHit,DashHit,HesitationHit,FalseCloneHit,PaperDollHit,ButterflyPillarHit,GunHit,ZhaoHit,JianfengHit,ChenfengStomp,DuyunsongHit,MaHit,MurongHit,XiaoHit,JiangshanHit,BaiHit,TangHit,DaoHit,GongsunHit,YaoshiHit,WrongTransferHit,ShilouyunHit,HewangHit,JumorenouHit,BaixiaoshengHit,QinmoHit,LanfengyueHit,AnuanHit,HanyingyingHit,LuxiaojiaHit,ChunyumodiHit,YeerHit,PuppetXiaoHit,MingyuexinHit,YekaiHit,LiyutangHit,YezhiqiuHit,QuwuyiHit,TangqingfengHit,GuibuyangHit,GuibuyinHit,ConglonghuangHit,ShenguhongHit,SituyinHit,TangxuanlingHit,JiuchiHit,ShichenzhouHit,JiaowangHit,ConglongyuHit,SistersHit,HeloumingyueHit):raise ValueError('话本机关伤害提案类型不符')
            environment.validate()
            if environment.receipt in self.context['casts']:return []
            if type(environment) in (HazardHit, ZhaoHit) and environment.ordinary_skill:
                node=data['nodes'][str(environment.ordinary_skill)]
                mode,_=npc_shangshan_skill_out(b,node,now)
                if mode=='All':return []
                if mode=='OnlyEffect':
                    from native_dungeon_damage import _reach
                    minimum,maximum=_reach(node,())
                    origin=b['physical']
                    if origin[3]!=position[3] or not minimum<=math.dist(origin[:3],position[:3])<=maximum:
                        return []
                    flow=(self.flow+1)&65535
                    direction=math.atan2(position[1]-origin[1],position[0]-origin[0])
                    visual=build_cast_visual_probe(environment.ordinary_skill,b['actor'],flow,
                                                  routine=0x101,caster_direction=direction)
                    self.flow=flow
                    environment.controller.next_damage=now+environment.interval
                    return [visual]
            job=None;skills=[environment.skill_id]
        elif self.attack_provider is not None:
            options={r['skill_id']:r for r in self._phase_attack_choices(phase)}
            if job is not None:
                if now<b['next_attack']:return []
                skills=[job['stages'][job['index']]['skill_id']]
                if not job['open']:
                    if npc_shangshan_skill_out(b,data['nodes'].get(str(skills[0])),now)[0]=='All':
                        return self._interrupt_boss_stage(b,now)
                    return self._open_boss_stage(b,job,position,now)
            else:skills=list(options)
        else:
            skills=[sid for sid in row['skills'] if str(sid) in data['nodes']]
            if self.recommendations is None:
                path=Path(__file__).resolve().parent/'static/combat/dungeon_npc_attack_recommendations.json'
                self.recommendations=json.loads(path.read_text(encoding='utf8'))['bosses'] if path.exists() else []
            recommendation=next((r for r in self.recommendations if r['map_id']==self.context['map_id'] and r['boss_id']==row['boss_id']),None)
            basic=recommendation['basic']['skill_id'] if recommendation else npc_basic_skill(row)
            if basic and basic not in skills:skills.insert(0,basic)
            elif basic:skills.remove(basic);skills.insert(0,basic)
            if not skills:skills=[62105]
            from native_dungeon_reference import thresholds
            count=len(thresholds(self.context['map_id'],row['boss_id']))+1
            skills=skills[:max(1,math.ceil(len(skills)*(phase+1)/count))]
        phase_packets=self._phase_packets()if environment is None else []
        retry_at=now+1
        # Rebuilt HP phases unlock progressively more of the original skill
        # list. Unknown summon/buff-only expressions are never damage skills.
        for offset in range(len(skills)):
            sid=skills[(b['skill_index']+offset)%len(skills)]
            if environment is None and job is None and now<b['skill_ready'].get(sid,0):continue
            node=data['nodes'].get(str(sid))
            mode,until=npc_shangshan_skill_out(b,node,now) if environment is None else (None,0)
            if mode=='All':
                if job is not None:return [*phase_packets,*self._interrupt_boss_stage(b,now)]
                retry_at=min(retry_at,until)
                continue
            if job is None and sid in options:
                option=options[sid]
                if b['physical'][3]!=position[3] or not option['minimum_range']<=math.dist(
                    b['physical'][:3],position[:3])<=option['maximum_range']:
                    continue
                stages=option.get('stages')
                delay=self.attack_provider.windup(sid) if not stages else 0
                if stages or delay:
                    if stages:
                        stage_mode,stage_until=npc_shangshan_skill_out(b,data['nodes'].get(str(stages[0]['skill_id'])),now)
                        if stage_mode=='All':
                            retry_at=min(retry_at,stage_until)
                            continue
                    job=dict(root=sid,index=0,open=False,cooldown_ms=option['cooldown_ms'] or 0,
                        next_skill_index=(b['skill_index']+offset+1)%len(skills),
                        stages=stages or (dict(skill_id=sid,cast_ms=delay,damaging=True),))
                    b['battle_sequence']=job
                    from native_dungeon_voice import attack as voice_attack
                    voice_attack(self,b,sid,sequence=job['stages'])
                    return [*phase_packets,*self._open_boss_stage(b,job,position,now)]
            routine=0x101
            if job and not job['stages'][job['index']]['damaging']:
                self.flow=(self.flow+1)&65535
                visual=build_cast_visual_probe(sid,b['actor'],self.flow,routine=routine,caster_direction=job['direction'])
                self._finish_boss_stage(b,job,now,phase)
                return [*phase_packets,visual]
            if environment is None and not data['nodes'][str(sid)].get('behavior_id'):continue
            if mode=='OnlyEffect':
                if job is None and sid not in options:
                    selection=node['selection']
                    distance=math.dist(b['physical'][:3],position[:3])
                    if b['physical'][3]!=position[3] or not selection['distanceMin']<=distance<=(selection['distanceMax'] or selection['range']):
                        continue
                direction=job['direction'] if job is not None else math.atan2(
                    position[1]-b['physical'][1],position[0]-b['physical'][0])
                flow=(self.flow+1)&65535
                visual=build_cast_visual_probe(sid,b['actor'],flow,routine=routine,caster_direction=direction)
                self.flow=flow
                b.update(owned_facing_radians=direction,owned_facing_verified=True,
                    owned_facing_origin='server-authored original NPC attack direction;not client observation')
                self._finish_direct_boss_attack(b,now,phase,job,node,offset,len(skills))
                if job is None:
                    from native_dungeon_voice import attack as voice_attack
                    voice_attack(self,b,sid)
                return [*phase_packets,visual]
            if self.shared_npc is not None and environment is None:
                from native_longshou_party_incoming import begin as shared_incoming
                return [*phase_packets,*shared_incoming(self,sid,phase,job,offset,len(skills),data,position)]
            entry=getattr(self.c.active[0],'entry_skills',None)
            from native_career_sister_incoming import prepare_attack as prepare_sister_attack,validate as validate_sister_attack,installed as install_sister_attack
            selection=(data['nodes'][str(sid)].get('selection')or{})if environment is None else {}
            area_kind=(selection.get('method')in(2,5)and selection.get('modelType')in(2,3,4))
            from native_dungeon_shewang import Shewang,ROOTS as SHEWANG_THUNDER
            thunder=type(self.document_mechanics)is Shewang and job is not None and job['root']in SHEWANG_THUNDER
            sister_attack=prepare_sister_attack(self,entry,sid,(self.flow+1)&65535,position,is_area_damage=area_kind)if environment is None and not thunder else None
            if sister_attack is not None:
                validate_sister_attack(sister_attack)
                self._commit(sister_attack.proposal.after_store_state)
                settled=install_sister_attack(sister_attack,committed_store=self.store.state)
                self.flow=sister_attack.flow
                b.update(owned_facing_radians=sister_attack.direction,owned_facing_verified=True,
                    owned_facing_origin='server-authored original NPC attack direction at actual owned sister')
                self._finish_direct_boss_attack(b,now,phase,job,node,offset,len(skills))
                self.emit('dungeon_npc_hit_sister',instance=self.instance,stage=self.index+1,spell=sid,
                    damage=sister_attack.proposal.applied[0]['damage'],recipient_policy=settled['recipient_policy'])
                from native_dungeon_voice import attack as voice_attack
                if not job:voice_attack(self,b,sid)
                if capability is not None:
                    capability.record_sister_incoming(sister_attack)
                return [*phase_packets,*settled['packets']]
            shield=getattr(entry,'bianfu_controller',None)
            god=getattr(self.c,'shenbing_combat',None)
            scope=(self.mall.actor,self.context['map_id'],self.c.npcs.scene,self.context['id'])
            career_context=dict(scope=scope,position=position,private=True,now=now,
                powers={**self.effect.powers,**self.store.state.powers})
            if capability is not None:career_context=capability.context(career_context)
            if stack_read is not None:career_context['_leizang_stack_read']=stack_read
            career_defence=None;defender=self._player(position,context=career_context)
            from native_entry_skills import EntrySkills
            if isinstance(entry,EntrySkills)and entry.profile.get('_description_semantics_enabled')is True:
                import native_career_incoming as career_incoming
                import native_career_action_owner as career_actions
                if type(environment)is HeloumingyueHit:career_context['_heloumingyue_hit']=environment
                career_defence=career_incoming.bind(self,entry,career_context,
                    attacker=b['actor'],skill=sid,flow=(self.flow+1)&65535,action_owner=career_actions,
                    environment_source=environment if environment is not None and(type(environment)is QuwuyiHit and not environment.ordinary_skill or type(environment)is LiyutangHit and environment.kind in('bleed','teleport','bomb','flash')or type(environment)is GuibuyangHit and environment.kind=='trap'or type(environment)in(GuibuyinHit,ConglonghuangHit,ShenguhongHit,SituyinHit,ShichenzhouHit,JiaowangHit,ConglongyuHit,SistersHit,HeloumingyueHit)and not environment.ordinary_skill or type(environment)is ShenguhongHit and environment.unblockable_basic_chain or type(environment)is TangxuanlingHit and environment.kind=='sweep')else None)
                defender=career_defence.pre_quote_stats(defender)
            document_support=environment.controller.support_controller(environment)if environment is not None and type(environment)is ConglonghuangHit else None
            if defense_read is not None:
                full_incoming=bool(career_defence or document_support or(shield and shield.can_cancel(scope,action_read=defense_read))
                    or(god and god.can_defend(scope,action_read=defense_read)))
            else:full_incoming=bool(career_defence or document_support or(shield and shield.can_cancel(scope))or(god and getattr(god,'can_defend',lambda scope:True)(scope)))
            incoming_args={'incoming':True}if full_incoming else{}
            if career_defence is not None:incoming_args.update(career_defence.quote_arguments())
            mechanic_inside=self.document_mechanics.inside(job,position)if self.document_mechanics is not None and type(self.document_mechanics)is not Azhu and environment is None else None
            try:
                if environment is None:self.document_control.avoid(sid,position)
                if mechanic_inside is False or (mechanic_inside is None and job and job['stages'][job['index']]['cast_ms'] and not
                    self.attack_provider.inside_windup(sid,b['physical'],position,job['direction'])):
                    raise DamageRejected('outside_original_aim_at_impact')
                plan=(environment.quote(defender,incoming=full_incoming,incoming_modifiers=incoming_args.get('incoming_modifiers'))if environment is not None else
                    self.document_control.quote_knee(sid,self._npc(),defender,policy=POLICY,rng=self.rng,now=now,**incoming_args)if self.document_control.knee(sid)else
                    self.document_mechanics.quote(sid,self._npc(),defender,policy=POLICY,rng=self.rng,now=now,**incoming_args)if mechanic_inside is not None else
                    self.attack_provider.quote_npc_attack(self.context['map_id'],row['boss_id'],sid,self._npc(),defender,policy=POLICY,rng=self.rng,now=now,**incoming_args)
                    if self.attack_provider is not None else quote_npc_attack(sid,self._npc(),defender,policy=POLICY,rng=self.rng,catalog_data=data,**incoming_args))
            except DamageRejected as error:
                if not job:continue
                self.flow=(self.flow+1)&65535
                visual=build_cast_visual_probe(sid,b['actor'],self.flow,routine=routine,caster_direction=job['direction'])
                self._finish_boss_stage(b,job,now,phase)
                self.emit('dungeon_npc_stage_missed',spell=sid,root=job['root'],reason=error.code)
                return [*phase_packets,visual]
            if plan['non_damaging']:
                if not job:continue
                self.flow=(self.flow+1)&65535
                visual=build_cast_visual_probe(sid,b['actor'],self.flow,routine=routine,caster_direction=job['direction'])
                self._finish_boss_stage(b,job,now,phase)
                return [*phase_packets,visual]
            original_motion_npc_quote=plan
            if career_defence is not None:
                if environment is not None and not environment.ordinary_skill:career_defence.attach_environment_quote(plan)
                else:career_defence.attach_npc_quote(plan)
            document_shield=self.document_mechanics.block(job,position,plan)if self.document_mechanics is not None and type(self.document_mechanics)is not Azhu else None
            if full_incoming and plan.get('incoming_complete')is not True:raise ValueError('Complete pre-HP-clamp incoming quote required')
            self.flow=(self.flow+1)&65535
            from native_combat_effect_pipeline import quote as quote_incoming,validate as validate_incoming,committed as commit_incoming
            powers=dict(self.effect.powers);powers.update(self.store.state.powers)
            from native_dungeon_puppet_xiaosiwu import PuppetXiaosiwu
            puppet_mechanic=self.document_mechanics if type(self.document_mechanics)is PuppetXiaosiwu else None
            fourth=puppet_mechanic is not None and puppet_mechanic.would_fourth(plan,environment)
            incoming=quote_incoming(scope,f'npc:{scope[2]}:{self.instance}:{b["actor"]}:{sid}:{self.flow}',
                powers[0][0]if fourth else 0 if document_shield is not None else plan['incoming_damage']if full_incoming else plan['damage'],
                powers,()if fourth or document_shield is not None else(career_defence,document_support,shield,god),action_read=defense_read)
            import native_bianfu_local_bridge as bianfu_bridge
            local_fx=bianfu_bridge.prepare_incoming(self,entry,incoming,
                dict(career_context,scope=scope,position=position,private=True),action_read=defense_read)if entry is not None and not fourth else ()
            career_transition=next((s.transition for s in incoming.stages if s.controller is career_defence),None)
            if career_transition is not None and local_fx:
                career_transition=career_defence.compose_auxiliary(career_transition,local_fx)
                incoming=replace(incoming,stages=tuple(replace(stage,transition=career_transition)
                    if stage.controller is career_defence else stage for stage in incoming.stages))
            # Preserve the original NPC DingLi debit and combine only the
            # career's separately quoted restore/debit. Absorbing HP damage
            # alone does not silently grant DingLi immunity.
            from native_career_incoming import protect_incoming_dingli
            plan=protect_incoming_dingli(plan,career_transition)
            changes=incoming.power_changes()
            final_dingli=plan['expected_dingli']if document_shield is not None else plan['new_dingli']
            if 3 in changes:
                cur,maximum=changes[3]
                loss=plan['expected_dingli'][0]-plan['new_dingli'][0]
                final_dingli=(max(0,min(maximum,cur-loss)),maximum)
                changes[3]=final_dingli
            plan=dict(plan,damage=incoming.feedback_damage,new_hp=incoming.hp_after,
                new_dingli=final_dingli,killed=incoming.killed)
            document_control=self.document_control.prepare(sid,plan,incoming,position,environment=environment)
            from native_dungeon_zongjing import GunHit, Zongjing
            if type(environment) is GunHit:
                if type(self.document_mechanics) is not Zongjing:
                    raise ValueError('赵宗景来袭与当前话本机制不符')
                if environment.kind == 'gun':
                    document_control=self.document_mechanics.control_proposal(position,incoming,plan)
            damage=plan['damage']
            direction=job['direction'] if job else math.atan2(position[1]-b['physical'][1],position[0]-b['physical'][0])
            if environment is not None and type(environment)is DuyunsongHit and environment.kind in('wave','fan'):
                direction=environment.controller.direction
            if environment is not None and type(environment)is JiangshanHit and environment.kind not in('frost','array_failure'):
                direction=environment.controller.direction
            if environment is not None and type(environment)is GongsunHit and environment.kind!='unit':
                direction=environment.controller.direction
            if environment is not None and type(environment)is JumorenouHit:
                direction=environment.controller.direction
            if environment is not None and type(environment)is QinmoHit and environment.kind=='basic':direction=environment.controller.basic['direction']
            if environment is not None and type(environment)is LanfengyueHit and environment.kind=='fan':direction=environment.controller.direction
            if environment is not None and type(environment)is PuppetXiaoHit and environment.kind in('basic','full'):direction=environment.controller.basic['direction']
            if environment is not None and type(environment)is MingyuexinHit and environment.job_id:direction=environment.controller.jobs[environment.job_id]['direction']
            if environment is not None and type(environment)is YekaiHit and environment.kind=='basic':direction=environment.controller.jobs[environment.job_id]['direction']
            if environment is not None and type(environment)is LiyutangHit and environment.kind in('basic','shield','elite'):direction=environment.controller.jobs[environment.job_id]['direction']
            if environment is not None and type(environment)is YezhiqiuHit and environment.kind=='basic':direction=environment.controller.jobs[environment.job_id]['direction']
            if environment is not None and type(environment)is QuwuyiHit and environment.kind in('basic','clone_basic'):direction=environment.controller.jobs[environment.job_id]['direction']
            if environment is not None and type(environment)in(TangqingfengHit,GuibuyangHit,GuibuyinHit,ConglonghuangHit,ShenguhongHit,SituyinHit)and environment.ordinary_skill:direction=environment.controller.jobs[environment.job_id]['direction']
            if environment is not None and not environment.ordinary_skill:
                packets=[build_unit_powers(self.mall.actor,hp=plan['new_hp'])]
                if type(environment)in(MiaoHit,SealHit,FinalHit,LeizangHit,GunHit,JianfengHit,AnuanHit,HanyingyingHit,LuxiaojiaHit,ChunyumodiHit,YeerHit,PuppetXiaoHit,MingyuexinHit,YekaiHit,LiyutangHit,YezhiqiuHit,QuwuyiHit,TangqingfengHit,GuibuyangHit,GuibuyinHit,ConglonghuangHit,ShenguhongHit,SituyinHit,JiaowangHit,ConglongyuHit,SistersHit,HeloumingyueHit)or type(environment)in(JumorenouHit,LanfengyueHit)and document_control is not None and document_control.path:
                    packets.insert(0,build_cast_visual_probe(sid,b['actor'],self.flow,routine=routine,caster_direction=direction))
            elif damage:
                packets=list(build_npc_attack(sid,b['actor'],self.flow,routine=routine,direction=direction,target=self.mall.actor,
                    damage=damage,current_hp=plan['new_hp'][0],maximum_hp=plan['new_hp'][1],critical=int(any(h['critical'] for h in plan['hits']))))
            else:packets=[build_cast_visual_probe(sid,b['actor'],self.flow,routine=routine,caster_direction=direction)]
            packets.append(build_unit_powers(self.mall.actor,dingli=plan['new_dingli']))
            if document_control is not None:packets=document_control.feedback(packets)
            proposed=god.replace_state(self.store.state,incoming)if god and not fourth else copy_store_draft(self.store.state)
            proposed.powers[0]=tuple(plan['new_hp'])
            for index,pair in changes.items():
                if index in(0,1,4):proposed.powers[index]=pair
            actual=dict(self.effect.powers);actual.update(self.store.state.powers)
            career_deaths=()
            heloumingyue_incoming=None
            if type(environment)is HeloumingyueHit:
                from native_dungeon_heloumingyue_source import prepare_incoming as prepare_heloumingyue_source
                proof=prepare_heloumingyue_source(self,environment,career_defence,career_transition,original_motion_npc_quote)
                if career_transition is not None:
                    career_transition,proposed=career_defence.precompose_heloumingyue(career_transition,proposed,environment,proof)
                    incoming=replace(incoming,stages=tuple(replace(stage,transition=career_transition)
                        if stage.controller is career_defence else stage for stage in incoming.stages))
                else:
                    from native_dungeon_heloumingyue_combat import compose_incoming
                    heloumingyue_incoming,proposed=compose_incoming(self,None,proposed,environment,proof)
                incoming=replace(incoming,packets=tuple(packet for stage in incoming.stages for packet in stage.transition.packets))
                if proposed.powers[0][0]<=0:
                    plan=dict(plan,new_hp=tuple(proposed.powers[0]),damage=actual[0][0],killed=True)
                    changes[0]=tuple(proposed.powers[0])
                    incoming=replace(incoming,after=tuple((i,0,mx)if i==0 else(i,v,mx)for i,v,mx in incoming.after))
                    damage=plan['damage'];packets=[build_unit_powers(self.mall.actor,hp=plan['new_hp'])]
            if career_transition is not None:
                career_transition,proposed,career_deaths=self._prepare_incoming_deaths(career_defence,career_transition,proposed)
                incoming=replace(incoming,stages=tuple(replace(stage,transition=career_transition)
                    if stage.controller is career_defence else stage for stage in incoming.stages))
            if environment is not None:
                environment.validate()
                if type(environment) in (MiaoHit, LeizangHit, SealHit):
                    environment.stage(proposed, document_control)
                if type(environment) is ZhaoHit:
                    environment.stage(proposed.travel['instance'])
                if environment.receipt not in proposed.travel['instance']['casts']:
                    proposed.travel['instance']['casts']=(proposed.travel['instance']['casts']+[environment.receipt])[-256:]
            from native_dungeon_yaoshi_lifesteal import prepare as prepare_yaoshi_lifesteal,installed as install_yaoshi_lifesteal
            incoming,career_transition,proposed,yaoshi_heal=prepare_yaoshi_lifesteal(
                self,environment,incoming,career_transition,proposed,death_owner_prepared=career_deaths)
            if environment is not None and type(environment)in(LiyutangHit,GuibuyangHit,GuibuyinHit,ConglonghuangHit,ShenguhongHit,SituyinHit,TangxuanlingHit,JiuchiHit,ShichenzhouHit,JiaowangHit,ConglongyuHit,SistersHit,HeloumingyueHit):packets.extend(environment.prepare_shared(proposed))
            if environment is not None and type(environment)is ShichenzhouHit and career_transition is not None and proposed.powers[0][0]<=0:
                career_transition=career_defence.precompose_shichenzhou_death(career_transition,proposed)
                incoming=replace(incoming,stages=tuple(replace(stage,transition=career_transition)
                    if stage.controller is career_defence else stage for stage in incoming.stages))
            from native_dungeon_jiuchi import Jiuchi
            from native_dungeon_conglongyu import Conglongyu
            from native_dungeon_sisters import Sisters
            from native_dungeon_heloumingyue import Heloumingyue
            from native_dungeon_combat import finish_incoming as finish_jiuchi_incoming,validate as validate_jiuchi,installed as install_jiuchi
            jiuchi_incoming=heloumingyue_incoming
            if type(self.document_mechanics)in(Jiuchi,Conglongyu,Sisters,Heloumingyue,Azhu)and proposed.powers[0][0]<=0:
                if career_transition is not None:
                    career_transition=career_defence.precompose_jiuchi_death(career_transition,proposed)
                    proposed=copy.deepcopy(career_transition.effects.after_store_state)
                    incoming=replace(incoming,stages=tuple(replace(stage,transition=career_transition)
                        if stage.controller is career_defence else stage for stage in incoming.stages))
                else:jiuchi_incoming=finish_jiuchi_incoming(self,jiuchi_incoming,proposed)
            from native_dungeon_leizang import Leizang
            if type(self.document_mechanics) is Leizang:
                self.document_mechanics.stage_boundary(proposed)
            from native_dungeon_miaotianwang import MiaoTianwang
            if type(self.document_mechanics) is MiaoTianwang:
                self.document_mechanics.stage_boundary(proposed)
            from native_career_sister_incoming import prepare_owner_death
            sister_death=prepare_owner_death(self,entry,proposed,
                state=career_transition.effects.state if career_transition is not None else entry.state if entry else None,
                event_id=incoming.event_id)
            if sister_death is not None:
                proposed=sister_death.after_store_state
                sister_death.service.validate(sister_death)
                if career_transition is not None:
                    career_transition=career_defence.precompose_sister_death(career_transition,sister_death)
                    incoming=replace(incoming,stages=tuple(replace(stage,transition=career_transition)
                        if stage.controller is career_defence else stage for stage in incoming.stages))
            from native_changsheng_fusion_puppet import prepare_owner_death as prepare_fusion_puppet_death
            puppet_death=prepare_fusion_puppet_death(self,entry,proposed,career_transition.effects if career_transition is not None else None)
            if puppet_death is not None:proposed=puppet_death.after_store_state
            from native_career_target_runtime import incoming_prepare as prepare_target_incoming,installed as install_target_motion
            target_motion=prepare_target_incoming(self,entry,career_transition,proposed)
            from native_career_speed_runtime import incoming as prepare_speed_incoming,installed as install_speed
            speed_override=environment.speed_override()if environment is not None and type(environment)in(JiangshanHit,QuwuyiHit)else None
            incoming_speed=prepare_speed_incoming(self,entry,career_transition,proposed,document_override=speed_override)
            if jiuchi_incoming is not None and entry is not None:
                from native_career_speed_runtime import prepare as prepare_speed,validate as validate_speed
                incoming_speed=prepare_speed(self,entry,entry.fresh_state(jiuchi_incoming.scope),dict(scope=jiuchi_incoming.scope,position=position,now=now),proposed)
                validate_speed(incoming_speed)
            from native_career_self_conditions import prepare_incoming as prepare_self_break,validate as validate_self_break,installed as install_self_break
            self_break=prepare_self_break(self,entry,incoming,original_motion_npc_quote,plan,proposed,final_dingli=final_dingli)if career_transition is not None else None
            validate_self_break(self_break)
            if type(self.document_mechanics)in(Jiuchi,Conglongyu,Sisters,Heloumingyue,Azhu):
                if career_transition is not None:
                    from native_career_action_owner import validate_store_draft
                    validate_store_draft(career_transition.effects,proposed,death_owner_prepared=career_deaths)
                else:validate_jiuchi(jiuchi_incoming,proposed)
            validate_incoming(incoming,scope,actual)
            for support in local_fx:bianfu_bridge.validate(support,support.before_powers)
            jiuchi_feedback=[]
            def commit_defences():
                commit_incoming(incoming)
                for support in local_fx:bianfu_bridge.committed(support,support.before_powers)
                if career_transition is not None:
                    result=career_defence.install_after_store(career_transition,death_owner_prepared=career_deaths)
                    if type(self.document_mechanics)in(Jiuchi,Conglongyu,Sisters,Heloumingyue,Azhu):jiuchi_feedback.extend(result['document_packets'])
                if sister_death is not None:
                    sister_death.service.install_after_store(sister_death,committed_store=self.store.state,
                        action=career_transition.effects if career_transition is not None else None)
                if puppet_death is not None:puppet_death.service.install(puppet_death)
            if incoming.stages:self._commit(proposed,after_store=commit_defences)
            else:self._commit(proposed)
            jiuchi_feedback.extend(install_jiuchi(jiuchi_incoming))
            from native_dungeon_combat import finish_targets
            jiuchi_feedback.extend(finish_targets(jiuchi_incoming))
            if puppet_mechanic is not None:puppet_mechanic.incoming_committed(plan,environment)
            if document_shield is not None:packets.extend(self.document_mechanics.blocked(document_shield,job))
            if environment is not None:
                if type(environment)in(GongsunHit,GuibuyinHit,ConglonghuangHit,ShenguhongHit,SituyinHit,TangxuanlingHit,JiuchiHit,ShichenzhouHit,JiaowangHit,ConglongyuHit,SistersHit,HeloumingyueHit):environment.committed(plan)
                else:environment.committed()
            else:b.update(owned_facing_radians=direction,owned_facing_verified=True,
                    owned_facing_origin='server-authored original NPC attack direction;not client observation')
            from native_dungeon_jiangshan import Jiangshan
            if isinstance(self.document_mechanics,Jiangshan)and plan['damage']>0:
                packets.extend(self.document_mechanics.drop_carry('实际受到伤害'))
            if career_deaths:
                for death in career_transition.effects.death_requests:
                    if death['receipt']not in career_deaths:continue
                    packets.append(build_unit_dead(death['target'],timestamp=int(time.time())))
                    if death['target']==self.boss['actor']:self.next_stage=now+3
            for support in local_fx:packets.extend(support.packets)
            if sister_death is not None:packets.extend(sister_death.packets)
            if puppet_death is not None:packets.extend(puppet_death.packets)
            self.effect.powers.update(changes)
            packets.extend(incoming.packets)
            packets.extend(jiuchi_feedback)
            packets.extend(install_yaoshi_lifesteal(yaoshi_heal))
            if changes:packets.append(build_unit_powers(self.mall.actor,powers=changes))
            self.effect.powers[3]=tuple(plan['new_dingli'])
            install_self_break(self_break,committed_store=self.store.state)
            speed_packets,_=install_speed(self,entry,incoming_speed,())
            packets.extend(speed_packets)
            packets.extend(install_target_motion(self,entry,target_motion))
            if environment is None:
                self._finish_direct_boss_attack(b,now,phase,job,node,offset,len(skills))
            from native_career_motion_bridge import committed_incoming as record_motion_incoming
            record_motion_incoming(motion_capture if document_shield is None else None,incoming,original_motion_npc_quote)
            packets.extend(self.document_control.installed(document_control))
            hit=plan['hits'][0]
            self.emit('dungeon_npc_hit',instance=self.instance,stage=self.index+1,phase=phase+1,
                spell=sid,damage=damage,player_hp=plan['new_hp'],hit=hit['hit'],
                hit_chance=hit['hit_chance'],incoming_damage=incoming.original_damage)
            from native_dungeon_voice import attack as voice_attack
            if environment is not None:
                self.emit('dungeon_environment_hit',instance=self.instance,receipt=environment.receipt,
                    hazards=environment.actors,damage=damage,player_hp=plan['new_hp'],policy='offline-document-hazard-v1')
            elif not job:voice_attack(self,b,sid)
            if plan['killed']:
                packets.extend(self._player_defeated(now=now))
            if capability is not None and environment is None:
                capability.record_incoming(incoming,original_motion_npc_quote)
            return [*phase_packets,*packets]
        if environment is None:b['next_attack']=retry_at
        return phase_packets

    def _retry(self,*,preserve_encounter=False):
        from native_dungeon_leizang import Leizang
        b=self.boss;proposed=copy.deepcopy(self.store.state)
        leizang_restart=(type(self.document_mechanics) is Leizang and b is not None
                         and b['hp'][0]>0 and not preserve_encounter)
        for i in (0,1):proposed.powers[i]=(proposed.powers[i][1],proposed.powers[i][1])
        context=proposed.travel['instance']
        azhu_restart='mechanics'in context and context['mechanics']['state']['reason']=='player-death'
        if azhu_restart:
            from native_dungeon_azhu_state import initial as initial_azhu
            prior=context['mechanics']['state']
            fresh=initial_azhu(prior['ground'],self.checkpoint,generation=uuid.uuid4().hex)
            fresh['state'].update(epoch=prior['epoch']+1,serial=prior['serial']+1,paused=True)
            context['mechanics']=fresh
            boss_hp=context['hp'][str(actor_id(context['id'],1))];boss_hp[0]=boss_hp[1]
        packets=[]
        if b and b['hp'][0]>0 and not preserve_encounter:
            context.pop('haochuzi',None)
            context.pop('miaotianwang',None)
            proposed.travel['instance']['hp'][str(b['actor'])]=[b['hp'][1],b['hp'][1]]
            packets.append(build_npc_leave(b['actor']))
        if azhu_restart and self.terrain.player_history is not None:
            self.terrain.restart_player_history(self.terrain.player_history,lambda:self._commit(proposed))
        elif not leizang_restart:self._commit(proposed)
        if b and b['hp'][0]>0 and not preserve_encounter:
            if azhu_restart:
                from native_azhu_shared_admission import retire_for_reset
                packets=retire_for_reset(self,packets)
            row=b['row'];ground=dict(wire_z=b['spawn_wire'][2],physical_z=b['spawn_physical'][2])
            # 雷藏复起的HP恢复与旧机制清理共用_spawn的原Store提交。
            packets.extend(self._spawn(row,ground,store_draft=proposed if leizang_restart else None))
        if preserve_encounter and self.shared_npc is None:
            self.document_control.clear();self.document_control.actor=b['actor'];self._cancel_walk_query()
            packets.extend(self._interrupt_boss_stage(b,self.clock()));b['next_attack']=self.clock()+2
            self.document_mechanics.preserve_after_holder_death=False
        md=max(0,self.c.profile['fight'][62]);self.effect.powers[3]=(md,md)
        packets.extend(build_same_scene_revive(self.mall.actor,hp=self.store.state.powers[0],mp=self.store.state.powers[1],dingli=(md,md),position=self.checkpoint))
        packets.extend(build_skill_cooldown(row,remaining_ms=0,total_ms=0) for row in self.active_cd_bindings.values())
        self.dead_at=None;self.casts.clear();self.cooldowns.clear();self.active_cd_bindings.clear()
        packets.extend(self._clear_casts())
        # Native53D relocates the actor; an old TCP start must not seed the
        # next rush skill before the client reports its new ground position.
        movement=getattr(self.c,'movement',None)
        if movement is not None:movement.sampled=False
        self.emit('dungeon_player_retried',instance=self.instance,checkpoint=self.checkpoint,cleared_stages=self.index)
        return [*packets,*self._notice('已在本图入口复起，当前首领与六剑进度保留。'if preserve_encounter else'已在本图入口复起，当前首领重置；已击败的首领和奖励保留。')]

    def poll_replies(self):
        from native_longshou_party import publish_leizang
        publish_leizang(self)
        packets=self._poll_replies()
        publish_leizang(self)
        if type(self.document_mechanics)is not Azhu or self.document_mechanics.ready:packets.extend(self.barrier.sync())
        return self.shared_npc.broadcast(packets)if self.shared_npc is not None and self.shared_npc.is_owner and not self.shared_npc.closed else packets

    def _poll_replies(self):
        from native_dungeon_shewang import Shewang
        if type(self.document_mechanics)is Azhu and not self.document_mechanics.ready:
            return self.document_mechanics.poll()
        if type(self.document_mechanics)is Azhu and self.document_mechanics.active():
            # 活场由 Actions 逐个 owner 调度；死亡复起与离场继续走下面原流程。
            return []
        packets=self._reward_poll()
        if self.shared_npc is not None:
            self.shared_npc.publish()
            if self.shared_npc.closed or not self.shared_npc.is_owner:return packets
            if self.shared_npc.combat is not None and self.shared_npc.combat.owner_busy:return packets
            from native_dungeon_leizang import Leizang
            if type(self.document_mechanics) is Leizang and not self.document_mechanics.offline_attacks.active():
                packets.extend(self.document_mechanics.offline_attacks.cleanup())
        if self.intros:packets.extend(self.intros.poll())
        entry=getattr(self.c.active[0],'entry_skills',None)
        if self.wudu_tracking and not(entry and entry.profile.get('_description_semantics_enabled')is True and entry.profile['id']==5):
            packets.extend(self.wudu_tracking.poll())
        from native_entry_motion import poll as poll_entry_motion
        packets.extend(poll_entry_motion(self))
        if not self.active():
            self._cancel_followups('inactive_scene')
            if type(self.document_mechanics)is Shewang:packets.extend(self.document_mechanics.cleanup())
            return packets
        from native_career_action_read import now as action_now
        now=action_now(self);sample=self._sample()
        if self.shared_npc is not None:
            selected=self.shared_npc.choose()
            if selected is None:return packets+self.shared_npc.reset_if_inactive()
            self.shared_npc.encounter.inactive_at=None
            sample=(selected['position'],selected['wire'])
        entry=getattr(self.c.active[0],'entry_skills',None)
        from native_career_target_runtime import tick as poll_target_motion,blocks_ai as target_motion_blocks,incoming_ready
        packets.extend(poll_target_motion(self,entry))
        # 挂伞期限、P1结束与死亡清理不能被后面的缺失位置/五秒复起提前返回跳过。
        if type(self.document_mechanics)is Shewang:packets.extend(self.document_mechanics.maintain())
        from native_dungeon_leizang import Leizang
        if type(self.document_mechanics) is Leizang:
            final_packets = self.document_mechanics.final.poll()
            if final_packets:
                final_packets.extend(self.document_mechanics.offline_attacks.cleanup())
                return packets + final_packets
        if self.store.state.powers[0][0]<=0 and self.shared_npc is None:
            if self.dead_at is None:self.dead_at=now+5
            from native_dungeon_mechanics import preserve_after_death
            return packets+self._retry(preserve_encounter=preserve_after_death(self)) if now>=self.dead_at and self.checkpoint else packets
        if not sample:return packets
        physical,wire=sample
        if entry is not None and not incoming_ready(self,entry):return packets
        if self.boss and self.boss['hp'][0]<=0:
            if self.shared_npc is not None:return packets
            self._cancel_walk_query()
            if now<self.next_stage:return packets
            packets.append(build_npc_leave(self.boss['actor']))
            if type(self.document_mechanics)is Azhu:packets.extend(self.document_mechanics.cleanup('boss-death'))
            elif self.document_mechanics is not None:packets.extend(self.document_mechanics.cleanup())
            for actor,node in self.dungeon_units.items():
                if node.get('visible',True):packets.append(build_npc_leave(actor));node['visible']=False
            self.boss=None;self.document_mechanics=None;self.index+=1
            while self.index<len(self.rows)and actor_id(self.instance,self.rows[self.index]['boss_id'])in self.context['dead']:self.index+=1
        if self.context['phase']=='complete':return packets
        if self.index>=len(self.rows):return packets
        row=self.rows[self.index]
        if self.pending_height and self.pending_height['kind']=='spawn':
            result=self.terrain.take(self.pending_height['id'])
            if result is None and self.clock()>=self.pending_height['deadline']:result=dict(points=[])
            if result is not None:
                pending=self.pending_height;self.pending_height=None;self.retry_height=now+1
                valid=(result.get('scene',self.scene)==self.scene)
                point=next((p for p in result.get('points',[]) if p.get('ok') and p.get('key')==pending['key']),None) if valid else None
                if point:
                    packets.extend(self._spawn(row,point))
                    self.retry_height=now
        if type(self.document_mechanics)is Azhu and not self.document_mechanics.ready:return packets
        if not self.boss:
            p=row['position']
            if math.hypot(p['x']-physical[0],p['y']-physical[1])<=20000 and not self.pending_height and now>=self.retry_height:
                self._height('spawn',p['x'],p['y'],wire[2],p['layer'])
            return packets
        if self.shared_npc is not None and self.shared_npc.encounter.npc_identity!=id(self.boss):return packets
        if self.intros and self.intros.blocked(self.boss['row']['boss_id']):return packets
        leash=max(3000,int(row['original_definition']['attributes'].get('nChaseRange',8000)))
        outside_leash=(self.boss['aggro'] and
                       math.dist(physical[:3],self.boss.get('leash_center',self.boss['spawn_physical'])[:3])>leash)
        if self.document_mechanics is not None:
            from native_dungeon_leizang import Leizang
            from native_dungeon_haochuzi import Haochuzi
            from native_dungeon_miaotianwang import MiaoTianwang
            mechanic_packets=[] if type(self.document_mechanics) in (Leizang,Haochuzi,MiaoTianwang) and outside_leash else self.document_mechanics.poll()
            packets.extend(mechanic_packets)
            if type(self.document_mechanics) is MiaoTianwang and self.document_mechanics.pending is not None:
                return packets
            if type(self.document_mechanics) is Leizang and self.document_mechanics.stacks.holds_npc():return packets
            if self.shared_npc is not None and self.shared_npc.combat is not None and self.shared_npc.combat.owner_busy:return packets
            from native_dungeon_tengyuan import Tengyuan
            from native_dungeon_baixiaosheng import Baixiaosheng
            from native_dungeon_qinmo import Qinmo
            from native_dungeon_lanfengyue import Lanfengyue
            from native_dungeon_anuan import Anuan
            from native_dungeon_hanyingying import Hanyingying
            from native_dungeon_luxiaojia import Luxiaojia
            from native_dungeon_chunyumodi import Chunyumodi
            from native_dungeon_yeer import Yeer
            from native_dungeon_mingyuexin import Mingyuexin
            from native_dungeon_yekai import Yekai
            from native_dungeon_liyutang import Liyutang
            from native_dungeon_yezhiqiu import Yezhiqiu
            from native_dungeon_quwuyi import Quwuyi
            from native_dungeon_tangqingfeng import Tangqingfeng
            from native_dungeon_guibuyang import Guibuyang
            from native_dungeon_guibuyin import Guibuyin
            from native_dungeon_conglonghuang import Conglonghuang
            from native_dungeon_shenguhong import Shenguhong
            from native_dungeon_situyin import Situyin
            from native_dungeon_tangxuanling import Tangxuanling
            from native_dungeon_shichenzhou import Shichenzhou
            from native_dungeon_jiaowang import Jiaowang
            from native_dungeon_conglongyu import Conglongyu
            from native_dungeon_sisters import Sisters
            from native_dungeon_heloumingyue import Heloumingyue
            from native_dungeon_zhaoyunbi import Zhaoyunbi
            from native_dungeon_zongjing import Zongjing
            from native_dungeon_bloodtower_yuhudie import BloodTowerButterfly
            from native_dungeon_leizang import Leizang
            if mechanic_packets and isinstance(self.document_mechanics,(MiaoTianwang,Haochuzi,Leizang,Tengyuan,Zongjing,BloodTowerButterfly,Zhaoyunbi,Conglongyu,Sisters,Heloumingyue,Baixiaosheng,Qinmo,Lanfengyue,Anuan,Hanyingying,Luxiaojia,Chunyumodi,Yeer,Mingyuexin,Yekai,Liyutang,Yezhiqiu,Quwuyi,Tangqingfeng,Guibuyang,Guibuyin,Conglonghuang,Shenguhong,Situyin,Tangxuanling,Shichenzhou,Jiaowang)) and not (isinstance(self.document_mechanics,BloodTowerButterfly) and outside_leash):return packets
        if self.store.state.powers[0][0]<=0 and self.shared_npc is None:return packets
        if target_motion_blocks(self,entry,self.boss['actor']):
            self._cancel_walk_query()
            return packets
        b=self.boss;step=b['step']
        if b['hp'][0]>0:
            packets.extend(self._phase_packets())
        if step and 'wires'in step:
            from native_dungeon_units import position as unit_position
            b['physical'],b['wire']=unit_position(b,now)
            if now>=step['end_at']:b['step']=None
            if 'career_gather_direction'in step:
                if b['step']is None:packets.append(build_npc_stop(b['actor'],b['wire'],step['career_gather_direction']))
                return packets
        elif step:
            ratio=max(0,min(1,(now-step['begin'])/(step['end_at']-step['begin'])))
            b['physical']=tuple(step['start'][i]+(step['end'][i]-step['start'][i])*ratio for i in range(3))+(step['start'][3],)
            if ratio>=1:b['wire']=step['wire_end'];b['step']=None
        packets.extend(self._poll_feique_landing())
        if b['hp'][0]<=0:return packets
        entry=getattr(self.c.active[0],'entry_skills',None)
        if (entry and entry.controlled(b['actor'],include_npc_suppression=False)
            or self.shared_npc is not None and now<b.get('career_control_until',0)):
            self._cancel_walk_query()
            return packets+self._interrupt_boss_stage(b,now)
        distance=math.dist(physical[:3],b['physical'][:3]);attrs=row['original_definition']['attributes']
        if not b['aggro'] and distance<=max(1000,int(attrs.get('nAlertRange',1000))):
            if type(self.document_mechanics)is Azhu:packets.extend(self.azhu_engage())
            else:b['aggro']=True
            from native_dungeon_qinmo import Qinmo
            if isinstance(self.document_mechanics,Qinmo)and self.document_mechanics.started is None:self.document_mechanics.started=now
        if b['aggro'] and math.dist(physical[:3],b.get('leash_center',b['spawn_physical'])[:3])>leash:
            from native_dungeon_jiuchi import Jiuchi
            from native_dungeon_conglongyu import Conglongyu
            from native_dungeon_sisters import Sisters
            from native_dungeon_heloumingyue import Heloumingyue
            if type(self.document_mechanics)in(Jiuchi,Conglongyu,Sisters,Heloumingyue):
                packets.extend(self.document_mechanics._reset('leash'))
                packets.extend(self.barrier.clear('leash'));b['aggro']=False;self.pending_height=None
                self.emit('dungeon_boss_reset',instance=self.instance,stage=self.index+1,reason='leash');return packets
            return packets+self._reset_leash(physical)
        if not b['aggro']:return packets
        from native_dungeon_leizang import Leizang
        if type(self.document_mechanics) is Leizang:
            local_attacks = self.document_mechanics.offline_attacks.poll(physical)
            if local_attacks is not None:
                self._cancel_walk_query()
                return packets + local_attacks
        from native_dungeon_mechanics import holding
        if holding(self):return packets
        if b.get('battle_sequence') is not None:
            self._cancel_walk_query()
            return packets+(self._attack(physical) if now>=b['next_attack'] else [])
        _,maximum_reach,_=self._attack_spacing(distance)
        if distance<=maximum_reach and not b['step'] and now>=b['next_attack']:
            attacks=self._attack(physical)
            if attacks or b.get('battle_sequence') is not None:
                self._cancel_walk_query()
                return packets+attacks
        return packets+self._walk(b,physical,entry,now)

    def _height(self,kind,x,y,z,layer,**extra):
        from native_career_action_read import now as action_now
        now=action_now(self)
        key=f'{self.instance}:{self.index+1}:{kind}'
        rid=self.terrain.request(self.scene,self.mall.actor,self.context['map_id'],[dict(key=key,x=x,y=y,layer=layer)],z)
        if rid:self.pending_height=dict(id=rid,key=key,kind=kind,deadline=now+(.65 if kind=='move' else 9),**extra)
        else:self.retry_height=now+(BOSS_WALK_RETRY if kind=='move' else 1)
