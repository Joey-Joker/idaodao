"""Validated original dungeon entry/return over the shared map transaction.

Only an explicit local admission policy enables unrecovered NPC condition37.
It is scoped to exact original leaf153/plane matches, never a global pass.
Weekly periods use an exposed offline Monday00:00 Asia/Shanghai policy; this
is not a claim about missing original server reset time. No rewards or combat
are implied by an admitted map; those are separate encounter responsibilities.
"""
import copy,datetime,hashlib,time,re,struct
import family_feitian as feitian
import family_farm as farm
import family_wish as wish
import family_haihe as haihe
import family_league as league
import family_league_playoffs as playoffs
import family_manor_battle as manor_battle
import family_manor_bids as manor_bids
import family_manor_raid as manor_raid
import family_manor_guards as manor_guards
import family_manor_raid_guards as raid_guards
from native_manor_raid_loot import RaidLoot
from family_league_schedule import first_pairs
import family_xiaoye as xiaoye
from story_places import QUEST_TRANSPORTS,TOUR_DIALOGUES,SYSTEM_STORY_PARENTS,ZHUXIAN_STAGES
from static.dungeons.entry_protocol import (decode_enter_plane,decode_enter_by_npc,
    decode_waypoint_instance,response)
from static.travel.travel_protocol import (
    ISLAND_TELEPORT_REQ,decode_island_teleport,decode_return,island_teleport_response,return_response,
)
import native_instance_catalog as catalog

ADMISSION_POLICY='offline-audited-plane-admission-v1'
WEEKLY_POLICY='offline-monday-0000-asia-shanghai-v1'
STORY_DIALOGUE_ENTRIES={1010802204:12653,1010702902:10808,1010703402:10820,1010615201:9140,1010609502:9107,1011701700:28812,1011702300:28817,1011702900:28819,1011704200:28829,1010507000:7225,2010552501:7236,1010514900:7452,1010200300:1808,1010200600:1909,1010203100:1917,1010206000:19402,1010201500:1871,1010201700:1872,1010404302:5457,1010303801:3617,1010300301:3606,1010402000:5427,1010401101:5409,1016005102:2666,2013019004:25266,2013000704:25081,2013004501:25082,2013007700:25084,1012301105:39606,1012307203:39618,1012300003:39623,1012307303:39624,1011907702:32600,1011800501:30609,1011802100:30617,1011600600:27035,1011602800:27080,1011603302:27135,1011603400:27145,1010554301:7416,1012004101:35073,1012011301:35021,1012003800:35026,1011904502:32414,1011901702:32416,1011901903:32421,1011900801:32423,1012103501:36017,1012100801:36023}
STORY_DIALOGUE_ENTRIES.update({1010913701:14517,1010908202:14577,1010910701:14410,1010914200:14416,1010903001:14418,1010913300:14423,1010911703:14429})
STORY_DIALOGUE_ENTRIES.update({leaf: quest for quest, (_, leaf) in TOUR_DIALOGUES.items()})
STORY_DIALOGUE_ENTRIES[1011200401] = 19814
STORY_DIALOGUE_ENTRIES[1011211133] = 19820
STORY_DIALOGUE_ENTRIES[1011209601] = 19827
STORY_DIALOGUE_ENTRIES[1011201100] = 20470
STORY_DIALOGUE_ENTRIES[1011200801] = 19835
STORY_DIALOGUE_ENTRIES[1011101201] = 18015
STORY_DIALOGUE_ENTRIES[1011100701] = 18023
STORY_DIALOGUE_ENTRIES[1011100901] = 18026
STORY_DIALOGUE_ENTRIES[1010212502] = 2003
STORY_DIALOGUE_ENTRIES[2022007700] = 25565
STORY_DIALOGUE_ENTRIES[2022008100] = 25566
STORY_DIALOGUE_ENTRIES[2022008500] = 25567
STORY_DIALOGUE_ENTRIES[2022008900] = 25568
STORY_DIALOGUE_ENTRIES[2022009100] = 25569
STORY_DIALOGUE_ENTRIES[2022009511] = 25571
STORY_DIALOGUE_ENTRIES[1010214701] = 2038
STORY_DIALOGUE_ENTRIES[1010210902] = 2043
STORY_DIALOGUE_ENTRIES[1010210907] = 2044
STORY_DIALOGUE_ENTRIES[1012806402] = 17970
STORY_DIALOGUE_ENTRIES[1012806001] = 17985
STORY_DIALOGUE_ENTRIES.update({1012813101:18145,1012813201:18146,1012813301:18147,1012813401:18148})
STORY_DIALOGUE_ENTRIES[1010212801] = 2065
STORY_DIALOGUE_ENTRIES[1010212805] = 2075
STORY_DIALOGUE_ENTRIES[1010213201] = 2125
STORY_DIALOGUE_ENTRIES[1010213003] = 2135
STORY_DIALOGUE_ENTRIES[1010213011] = 2146
STORY_DIALOGUE_ENTRIES[2024002201] = 2604
STORY_DIALOGUE_ENTRIES[2024003703] = 26027
STORY_DIALOGUE_ENTRIES[2024003001] = 26041
STORY_DIALOGUE_ENTRIES[2024004404] = 26046

def entry_key(plane_id,timestamp):
    stamp=datetime.datetime.fromtimestamp(timestamp,datetime.timezone(datetime.timedelta(hours=8)))
    year,week,_=stamp.isocalendar()
    return f'{plane_id}:{year:04d}-W{week:02d}'

class Instances:
    def __init__(self,mall,role,travel,npcs,nonce,emit,*,admission_policy=None,inspection=False,wall_clock=time.time,team_provider=None,gameplay=False,before_leave=None,admission_catalog=None,expanded=False,social=None,manor_profile_refresh=None,farm_rating=None):
        self.mall=mall;self.role=role;self.travel=travel;self.npcs=npcs;self.nonce=nonce;self.emit=emit
        self.admission_policy=admission_policy;self.wall_clock=wall_clock
        self.inspection=inspection
        self.gameplay=gameplay
        self.before_leave=before_leave
        self.catalog=catalog if admission_catalog is None else admission_catalog;self.expanded=expanded
        self.team_provider=team_provider
        self.social=social
        self.manor_profile_refresh=manor_profile_refresh
        self.designer_instance=None
        self.designer_logic=None
        self.school_scene=None
        self.camp_scope=None
        self.next_feitian_check=0
        self.next_xiaoye_check=0
        self.xiaoye_announcements=(0, set())
        self.xiaoye_bloodmoon = False
        self.league_event_tick = None
        self.league_cannon_batch = -1
        self.league_event_phase = None
        self.manor_event_tick = None
        self.manor_event_panel = None
        self.manor_short_since = (0, 0)
        self.manor_raid_guard_kills = -1
        self.manor_raid_loot = RaidLoot(self)
        self.yulingong_reward_claimed = set()
        self.manor_commander_defeats = (0, 0)
        self.exited_tour_area=None
        previous = travel.disconnected_instance
        if previous and (previous['map_id'],previous['plane_id']) == (12314,515314):
            self.exited_tour_area = 27203
        self.last_exit_scope=(0, '')
        self.farm_scene=None
        self.farm_tick=None
        self.farm_slots=frozenset()
        self.farm_crops={}
        self.farm_rating=farm_rating
        if role['actor_id']!=mall.actor:raise ValueError('Instance actor mismatch')
    @property
    def context(self):return self.mall.store.state.travel.get('instance')
    def _exit_token(self,inner):
        # 原返回按钮的请求体可完全相同，每次进入位面后都应能独立退出。
        context = self.context
        instance, admission = (context['id'], context.get('admission', '')) if context else self.last_exit_scope
        return hashlib.sha256(self.nonce.encode()+instance.to_bytes(8,'big')+admission.encode()+inner).hexdigest()
    def _seen(self,inner,*,exiting=False):
        token=self._exit_token(inner) if exiting else hashlib.sha256(self.nonce.encode()+inner).hexdigest()
        progress=self.mall.store.state.travel
        seen = progress['history'].get(token)=='complete' if exiting else token in progress['history']
        return seen or (progress['pending'] is not None and progress['pending']['token']==token)
    def _reservation(self,plane_id,target,inner):
        token=hashlib.sha256(self.nonce.encode()+inner).hexdigest()
        instance_id=int.from_bytes(hashlib.sha256(b'local-instance\0'+token.encode()).digest()[:8],'big') or 1
        context=dict(id=instance_id,plane_id=plane_id,map_id=target['map_id'],origin=self.travel.current_location(),
            location=target,created=int(self.wall_clock()),phase='loading',session=self.nonce,hp={},dead=[],casts=[])
        return token,context

    def _enter(self,plane_id,inner,ack):
        from native_tianbofu import routes as tianbofu_routes
        from native_school_events import PLANES
        if plane_id in PLANES:
            raise ValueError('请从门派见闻对话进入。')
        if plane_id in tianbofu_routes():
            raise ValueError('请从天波府面板开始逐层挑战。')
        if plane_id == haihe.PLANE:
            raise ValueError('请从帮派活动面板参加血战海河洲。')
        if plane_id == 515314:
            raise ValueError('请从当前巴蜀主线的双月桥入口进入。')
        if plane_id == feitian.PLANE:
            raise ValueError('请在杭州或开封与钟舒文交谈进入非天之境。')
        if plane_id in xiaoye.routes()[0] or plane_id in xiaoye.routes(xiaoye.FINAL)[0]:
            raise ValueError('请从枭野地图面板入场。')
        if plane_id == league.PLANE:
            raise ValueError('请从天地风云联赛面板入场。')
        if 600200 <= plane_id <= 600223:
            raise ValueError('请从盟会地盘争夺面板入场。')
        if plane_id in (500305,500308,500309,500310,500312,500314,500316,501300,501301,501302,501303,501304,501305,501306,501332,501335,502300,502301,502302,502303,502304,502308,502309,502310,502311,502312,502313,502314,503356,503354,503301,503302,503303,503304,503305,503306,503361,504300,504301,504303,504310,504312,505305,506300,506301,508300,508301,508302,508311,508312,508313,508316,511306,511307,511308,511309,511310,515300,515303,515304,517300,517301,517302,517303,517304,517305,517306,517307,517309,518300,518316,521500,521501,521502,521503,521504,521653,620522,517210,517211,517212,517223,517224,517225,517226,517227,517239,517240,620536,620538,521722,521723,521724,521725,521726,521727,521728,521729,521730,521742,521743,521744,260810,517250,517251,517252,517270,517271,517272,517273,517274,517275,517277,517278,517279,517286,522300,522301,522302,522311):
            raise ValueError('请从当前主线任务的剧情入口进入。')
        if self.admission_policy!=ADMISSION_POLICY and not self.inspection and not self.gameplay:raise ValueError('Dungeon entry mechanism is not fully restored')
        if self.context:raise ValueError('Already in a private instance')
        if self.mall.store.state.powers[0][0]<=0:raise ValueError('Cannot enter while dead')
        key=entry_key(plane_id,self.wall_clock());role=dict(self.role)
        role['instance_entries']={plane_id:0 if self.gameplay else self.mall.store.state.travel.get('entries',{}).get(key,0)}
        from native_longshou_party import party_mode,admission
        team=self.team_provider()if self.team_provider else None
        mode=party_mode(team,plane_id)if self.gameplay else'solo'
        plan=self.catalog.quote_entry(role,plane_id,party_mode=mode)
        if not plan['allowed']:raise ValueError('Instance requirements: '+str(plan['blockers']))
        target=copy.deepcopy(plan['location']);target['z']=0 # native3FD loading, then actual terrain verification
        token,context=self._reservation(plane_id,target,inner)
        shared=admission(team,plane_id)if mode in('shared_longshou','shared_leizang','shared_azhu','shared_bamen','shared_miaotianwang')else None
        if shared is not None:
            context['id']=shared.instance
            if mode in('shared_leizang','shared_azhu','shared_bamen','shared_miaotianwang'):
                context['created']=shared.encounter.created
                context['admission']=token
        limit_key=key if plan['limit']['type']=='E_PELT_WEEKLY' and not self.inspection and not self.gameplay else None
        acknowledgements=[ack] if type(ack) is bytes else list(ack)
        try:packets=self.travel.change_instance(target,context,token,acknowledgements,entry_key=limit_key)
        except Exception:
            if shared is not None:
                if self.context and self.context['id']==shared.instance:shared.committed()
                else:shared.abort()
            raise
        if shared is not None:shared.committed()
        self.emit('instance_admitted',actor=self.mall.actor,plane_id=plane_id,map_id=plan['map_id'],
            instance=context['id'],admission_policy='offline-dungeon-combat-v1' if self.gameplay else self.admission_policy if not self.inspection else 'original-scene-protocol-inspection-no-gameplay',
            weekly_policy='offline_unlimited_attempts' if self.gameplay else WEEKLY_POLICY if not self.inspection else 'not_consumed_during_scene_inspection',
            party_overrides=plan.get('policy_overrides',[]),rewards='persistent-offline-loot' if self.gameplay else 'not_applied')
        return packets
    def _npc_plane(self,npc,function):
        point=self.npcs.interaction_point(npc)
        if point is None:raise ValueError('Instance entry NPC is not in native interaction range')
        binding=self.catalog.resolve_npc_leaf(point['template_id'],function)
        # Explicit bounded local substitute, never reinterpret every unknown
        # condition as true. Extra variants/other predicates remain rejected.
        if self.admission_policy!=ADMISSION_POLICY and not self.inspection and not self.gameplay:raise ValueError('NPC condition37 semantics are not restored')
        allowed={'unknown_condition_type:37'}
        if set(binding.get('blockers',[]))-allowed:raise ValueError('Unsupported original NPC instance predicate/variant')
        # Actual auto-path position can be newer than last TCP move point.
        if self.npcs.position:self.travel.location.update(zip(('x','y','z','layer'),self.npcs.position))
        return binding['plane_id']
    def _leave(self,inner,ack=(),*,destination=None,voluntary=False,token=None):
        if self.context is None:raise ValueError('Not in a private instance')
        from native_longshou_party import session
        from native_raid_team import RaidTeam
        team=self.team_provider()if self.team_provider else None
        shared=session(team.c)if type(team)is RaidTeam else None
        recovery=self.before_leave() if self.before_leave and (self.gameplay or 'yulingong' in self.context or 'hunyuan' in self.context) else []
        if token is None:token=self._exit_token(inner)
        from story_places import BY_QUEST, SCHOOL_SCENES, SCENE_ENTRY_REGIONS, return_location
        context = self.context
        story_quest = self.mall.store.state.story_opening.get('quest')
        target = return_location(context,story_quest=story_quest) if destination is None else destination
        from native_dungeon_azhu_exit import ExitRecovery
        from native_dungeon_xianhe import XianheExitRecovery
        from native_dungeon_owner_exit import OwnerExitRecovery
        if type(recovery) in (ExitRecovery, XianheExitRecovery, OwnerExitRecovery):
            packets=self.travel.change_instance(target,None,token,ack,exit_recovery=recovery)
            recovery=[]
        elif voluntary and 'manor_match' in context and context['phase'] == 'active':
            import family_manor
            from native_purchase_store import purchase_save_guard, transaction_lock

            store = self.mall.store
            side = manor_battle.CombatSide.from_context(context)
            kind = manor_raid.KIND if side.raid else manor_bids.SITE_TYPES[family_manor.sites()[side.site]['kind']]
            with self.social.lock, transaction_lock(store), purchase_save_guard:
                admitted = self.social.manor_entrant(side.site, kind, int(store.wall_clock()))
                packets = self.travel.change_instance(target, None, token, ack,
                                                      manor_early_exit=admitted is not None and admitted[0] == side)
        else:
            food=None if shared is None or shared.encounter.bamen is None else shared.encounter.bamen.haochuzi
            packets=(self.travel.change_instance(target,None,token,ack) if food is None
                else food.leave(shared,self.travel,target,token,ack))
        self.last_exit_scope = context['id'], context.get('admission', '')
        tour = SCHOOL_SCENES.get(context['map_id'])
        if (context['map_id'],context['plane_id']) == (12314,515314):
            from story_places import SCENES
            tour = SCENES[12314]
        if (context['map_id'],story_quest)==(10318,2230):
            tour = BY_QUEST[story_quest][1]
        if (tour and context['phase']=='active' and
                (tour.area or story_quest==tour.quest and context['map_id'] in SCENE_ENTRY_REGIONS)):
            self.exited_tour_area = tour.quest
        if shared is not None:
            shared.close('instance_exit');shared.return_pending=False
        return [*recovery, *self._leave_designer(), *packets]

    def _leave_designer(self):
        from intro_protocol import build_generic_event
        from static.dungeons.designer_event_protocol import actor_membership

        if self.designer_instance is None:
            return []
        logic = self.designer_logic
        self.designer_instance = self.designer_logic = None
        if logic in (manor_battle.EVENT, manor_raid.EVENT):
            self.manor_event_panel = None
        callbacks = xiaoye.SCENE_LEAVE[xiaoye.EVENTS.index(logic)] if logic in xiaoye.EVENTS else ()
        weather = [xiaoye.build_prior_weather(moon=False, transition=0)] if self.xiaoye_bloodmoon else []
        self.xiaoye_bloodmoon = False
        return [*self.manor_raid_loot.clear(), *weather, *(build_generic_event(1, logic, callback) for callback in callbacks),
                actor_membership(self.mall.actor, logic, leave=True)]

    def close_family_battle_event(self):
        return self._leave_designer() if self.designer_logic in (*xiaoye.EVENTS, league.EVENT, manor_battle.EVENT, manor_raid.EVENT) else []

    def _enter_tianwu_island(self,inner):
        from uuid import uuid4
        from story_opening import SHARED_STAGES
        from story_places import TIANWU_RETURN
        from story_tianwu_island import checkpoint

        actor = self.mall.actor
        owner,ignore_check = decode_island_teleport(inner,actor)
        state = self.mall.store.state
        row = state.story_opening
        if owner!=actor or ignore_check:
            return [island_teleport_response(owner,-1)]
        if state.travel['pending']:
            return []
        if not self.gameplay or self.context or self.travel.scene is None or state.powers[0][0]<=0 or row['bits']==TIANWU_RETURN.done:
            return [island_teleport_response(owner,-1)]
        point = checkpoint(SHARED_STAGES['2639'],row['bits'])
        target = dict(x=point['x'],y=point['y'],z=0,layer=point['layer'],map_id=250020,direction=0.)
        token,context = self._reservation(TIANWU_RETURN.plane,target,uuid4().bytes)
        return self.travel.change_instance(target,context,token,[island_teleport_response(owner)])

    def enter_story_scene(self, *, npc_function=None, lixian_handoff=False, dream_handoff=False):
        import uuid
        from story_places import BY_QUEST, SCHOOL_SCENES, SCENE_ENTRY_LAYERS, SCENE_ENTRY_REGIONS
        state=self.mall.store.state
        if not self.gameplay or self.context or state.travel['pending'] or state.powers[0][0]<=0:
            return []
        mid,scene=BY_QUEST[state.story_opening['quest']]
        if scene.quest==25402 and state.story_opening['bits']<scene.done:
            from story_shaolin_upheaval import PHASE_MAPS
            mid = PHASE_MAPS[state.story_opening['bits']]
            scene = SCHOOL_SCENES[mid]
        if mid==10755 and npc_function!=1010450403:return []
        if mid==11511 and npc_function!=1011201001:return []
        if scene.quest in STORY_DIALOGUE_ENTRIES.values() and STORY_DIALOGUE_ENTRIES.get(npc_function)!=scene.quest:
            if not (scene.quest==17970 and lixian_handoff or scene.quest==18145 and dream_handoff):
                return []
        if scene.quest in (25082,25084):
            from story_opening import SCHOOL_TARGETS, objective_ready
            if not objective_ready(scene.quest,state.story_opening['bits'],SCHOOL_TARGETS[scene.quest][-1]):
                return []
        if state.story_opening['bits']==scene.done and mid not in SYSTEM_STORY_PARENTS:return []
        if mid==11312 and state.story_opening['bits']:return []
        if self.npcs.map_id != (scene.world if mid in SCHOOL_SCENES else 10001):return []
        if mid in SCHOOL_SCENES:
            if scene.area or mid in SCENE_ENTRY_REGIONS:
                from identity_fishing_waters import catalog as area_catalog
                sample = self.npcs._refresh_native_position()
                if not sample:
                    return []
                layer = self.npcs.position[3]
                gate = SCENE_ENTRY_REGIONS.get(mid)
                if mid==11103:
                    from story_opening import SHARED_STAGES
                    guide = SHARED_STAGES[str(scene.quest)]['guide']
                    actor = self.npcs.points[str(guide['instance'])]['actor']
                    inside = self.npcs.interaction_point(actor) is not None
                elif scene.quest==2230 or mid in (10110,10114,10116,10508,10509,10510,10514,13850,13851,13852,13870,13871,13872,13873,13874,13875,13877,13878,13887,13889,13890,13892,13893,13961,13962,13970,13971,13972,13973,13974,160104,160105,160106,160107,11300,11302,11500,11501,11503,11507,11510,13820,13821,13822,13823,13824,13825,13826,13838,13837,13839,13840,13841):
                    from identity_fishing_regions import contains_row
                    from story_opening import SHARED_STAGES
                    entrance = SHARED_STAGES[str(scene.quest)]['entrance_area']
                    inside = layer == entrance['layer'] and contains_row(entrance,sample['physical_position'])
                elif mid==11308:
                    from identity_fishing_regions import contains_row
                    from story_opening import SHARED_STAGES
                    entrance = SHARED_STAGES['14528']['targets'][0]['region']
                    inside = layer == entrance['layer'] and contains_row(entrance,sample['physical_position'])
                elif gate is not None:
                    from identity_fishing_regions import contains_row
                    inside = layer == gate['layer'] and contains_row(gate,sample['physical_position'])
                else:
                    entry_layer = SCENE_ENTRY_LAYERS.get(mid)
                    inside = (entry_layer is None or layer == entry_layer) and area_catalog().contains(
                        scene.world,scene.area,sample['physical_position'],layer=layer if entry_layer is None else None)
                if not inside:
                    self.exited_tour_area = None
                    return []
                if self.exited_tour_area == scene.quest:
                    return []
            elif scene.quest==17970 and lixian_handoff:
                from math import dist
                from story_opening import SHARED_STAGES

                p = SHARED_STAGES['17970']['handoff']
                sample = self.npcs._refresh_native_position()
                if (not sample or sample['position'][3]!=p['layer']
                        or dist(sample['physical_position'],(p['x'],p['y'],p['z']))>=300):
                    return []
            elif not (scene.quest==18145 and dream_handoff):
                from story_opening import SCHOOLS
                guide = (dict(target=10160051,instance=250) if mid==13952 else
                         SCHOOLS[self.role['career']]['stages'][str(scene.quest)]['guide'])
                point = self.npcs.interaction_point(self.npcs.talking) if self.npcs.talking else None
                if not point or (point['template_id'],point['instance_id']) != (guide['target'],guide['instance']):
                    return []
        elif scene.quest==10:
            point=self.npcs.interaction_point(self.npcs.talking) if self.npcs.talking else None
            if not point or (point['template_id'],point['instance_id'])!=(10101015,137):return []
        else:
            sample=self.npcs._refresh_native_position()
            if not sample:return []
            x,y=sample['physical_position'][:2]
            tx,ty=scene.entry
            if (x-tx)**2+(y-ty)**2>350**2:return []
        self.travel.location.update(zip(('x','y','z','layer'),self.npcs.position))
        if mid in SCHOOL_SCENES:
            from native_travel_catalog import tables, transfer_location
            target = transfer_location(tables()[1][scene.entrance])
            if scene.quest==2230:
                from story_opening import SHARED_STAGES
                p = SHARED_STAGES['2230']['landing']
                target.update(x=p['x'],y=p['y'],layer=p['layer'])
            if mid==250020 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_tianwu_crisis import checkpoint
                p = checkpoint(SHARED_STAGES['2632'],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],layer=p['layer'])
            if mid==13979:
                from story_opening import SHARED_STAGES
                from story_changsheng_dream import checkpoint
                p = checkpoint(SHARED_STAGES['18145'],scene.quest,state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],z=p['z'],layer=p['layer'])
            if mid==13974 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_hangzhou_mist import checkpoint
                p = checkpoint(SHARED_STAGES['18144'],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],z=0,layer=p['layer'])
            if mid==13973 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_hangzhou_cloud import checkpoint
                p = checkpoint(SHARED_STAGES['18143'],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],z=0,layer=p['layer'])
            if mid==13972 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_hangzhou_reunion import checkpoint
                p = checkpoint(SHARED_STAGES['18142'],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],z=0,layer=p['layer'])
            if mid==13971 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_hangzhou_stealth import checkpoint
                p = checkpoint(SHARED_STAGES['18141'],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],z=0,layer=p['layer'])
            if mid==13970 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_hangzhou_puzzle import checkpoint
                p = checkpoint(SHARED_STAGES['18140'],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],z=0,layer=p['layer'])
            if mid==13963 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_changsheng_fog import checkpoint
                p = checkpoint(SHARED_STAGES['17985'],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],z=0,layer=p['layer'])
            if mid==13962 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_changsheng_audience import checkpoint
                p = checkpoint(SHARED_STAGES['17980'],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],z=0,layer=p['layer'])
            if mid==13961 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_changsheng_arrival import checkpoint
                p = checkpoint(SHARED_STAGES['17975'],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],z=0,layer=p['layer'])
            if mid==13958 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_lixian import checkpoint
                p = checkpoint(SHARED_STAGES['17970'],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],z=0,layer=p['layer'])
            if mid in (160106,160107) and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_tianwu_residents import checkpoint as residents
                from story_tianwu_fireflies import checkpoint as fireflies
                checkpoint = residents if mid==160106 else fireflies
                p = checkpoint(SHARED_STAGES[str(scene.quest)],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],layer=p['layer'])
            if mid==160105 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_tianwu_cave import checkpoint
                p = checkpoint(SHARED_STAGES['16109'],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],layer=p['layer'])
            if mid==160104 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                p = SHARED_STAGES['16108']['meeting']
                target.update(x=p['x'],y=p['y'],layer=p['layer'])
            if mid==13895 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_youye_intrigue import checkpoint
                p = checkpoint(SHARED_STAGES['26046'],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],layer=p['layer'])
            if mid==13894 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_youye_cemetery import checkpoint
                p = checkpoint(SHARED_STAGES['26041'],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],layer=p['layer'])
            if mid==13893 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                p = SHARED_STAGES['26034']['areas']['300003']
                target.update(x=p['x'],y=p['y'],layer=p['layer'])
            if mid==13892:
                from story_opening import SHARED_STAGES
                from story_youye_banquet import checkpoint
                p = checkpoint(SHARED_STAGES['26031'],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],layer=p['layer'])
            if mid==13891:
                from story_opening import SHARED_STAGES
                from story_youye_jianlong import checkpoint
                p = checkpoint(SHARED_STAGES['26027'],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],layer=p['layer'])
            if mid==13890:
                from story_opening import SHARED_STAGES
                stations = SHARED_STAGES['26023']['stations']
                p = stations[min(state.story_opening['bits'],len(stations)-1)]
                target.update(x=p['x'],y=p['y'],layer=p['layer'])
            if mid==13889:
                from story_opening import SHARED_STAGES
                from story_youye_maze import checkpoint
                p = checkpoint(SHARED_STAGES['26017'],state.story_opening['bits'])
                target.update(x=p['x'],y=p['y'],layer=p['layer'])
            if mid==10305 and state.story_opening['bits']>=2:
                from story_opening import SCHOOLS
                route=SCHOOLS[2]['stages']['19402']['ride_path']
                point=route[min(state.story_opening['bits']-2,len(route)-1)]
                target=dict(target,x=point[0],y=point[1],layer=point[3])
            if mid==11102:
                from story_old_temple import AMBUSH, TEMPLE
                if state.story_opening['bits']>=AMBUSH:
                    target.update(x=TEMPLE['x'],y=TEMPLE['y'])
            if mid==11103:
                from story_ni_manor import DEMAND, WARNING
                from story_opening import SHARED_STAGES
                step = state.story_opening['bits']
                if step>=WARNING:
                    areas = SHARED_STAGES[str(scene.quest)]['areas']
                    area = areas['300049' if step>=DEMAND else '300096']
                    target.update(x=area['x'],y=area['y'])
            if mid==11104:
                from story_qinglong_pool import ASK, BRAVADO, BUNDLE_BANK, POOL
                step = state.story_opening['bits']
                if step>=ASK:
                    target.update(x=BUNDLE_BANK[0],y=BUNDLE_BANK[1])
                elif step>=BRAVADO:
                    target.update(x=POOL['x'],y=POOL['y'])
            if mid==10800 and state.story_opening['bits']:
                from story_lingfeng_bay import reentry
                from story_opening import SHARED_STAGES
                x,y,layer = reentry(state.story_opening['bits'],SHARED_STAGES['10813'])
                target.update(x=x,y=y,layer=layer)
            if mid==10801 and state.story_opening['bits']:
                from story_jiangwu_hall import reentry
                from story_opening import SHARED_STAGES
                x,y,layer = reentry(state.story_opening['bits'],SHARED_STAGES['10808'])
                target.update(x=x,y=y,layer=layer)
            if mid==10802 and state.story_opening['bits']:
                from story_tianjue_court import reentry
                from story_opening import SHARED_STAGES
                x,y,layer = reentry(state.story_opening['bits'],SHARED_STAGES['10820'])
                target.update(x=x,y=y,layer=layer)
            if mid==10803 and state.story_opening['bits']:
                from story_dongping_estate import reentry
                from story_opening import SHARED_STAGES
                x,y,layer = reentry(state.story_opening['bits'],SHARED_STAGES['10825'])
                target.update(x=x,y=y,layer=layer)
            if mid==10108 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                x,y,_,layer = SHARED_STAGES['12653']['dragon_routes']['94117'][0]
                target.update(x=x,y=y,layer=layer)
            if mid==10110 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_peacock_estate import reentry
                x,y,layer = reentry(state.story_opening['bits'],SHARED_STAGES['12655'])
                target.update(x=x,y=y,layer=layer)
            if mid==11300 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                hall = SHARED_STAGES['14593']['hall']
                target.update(x=hall['x'],y=hall['y'],layer=hall['layer'])
            if mid==11302 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                hall = SHARED_STAGES['14590']['hall']
                target.update(x=hall['x'],y=hall['y'],layer=hall['layer'])
            if mid==11311:
                from story_xuhai_cangyue import WIN
                if state.story_opening['bits'] >= WIN:
                    from story_opening import SHARED_STAGES
                    finish = SHARED_STAGES['14423']['finish']
                    target.update(x=finish['x'],y=finish['y'],layer=finish['layer'])
            if mid==11500 and state.story_opening['bits']:
                from story_kaifeng_bridge import reentry
                from story_opening import SHARED_STAGES
                x,y,_,layer = reentry(SHARED_STAGES['19804'],state.story_opening['bits'])
                target.update(x=x,y=y,layer=layer)
            if mid==11501:
                from story_opening import SHARED_STAGES
                # 原16201的Y值为11603，场内原入场区域300021在116134。
                entry = SHARED_STAGES['19811']['scene_entry']
                target.update(x=entry['x'],y=entry['y'],layer=entry['layer'])
            if mid==11502 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                court = SHARED_STAGES['19814']['courtyard']
                target.update(x=court['x'],y=court['y'],layer=court['layer'])
            if mid==11503 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                ring = SHARED_STAGES['19819']['ring_entrance']
                target.update(x=ring['x'],y=ring['y'],layer=ring['layer'])
            if mid==11504 and state.story_opening['bits']:
                from story_kaifeng_black_street import KING, REPORT
                from story_opening import SHARED_STAGES
                bits = state.story_opening['bits']
                point = SHARED_STAGES['19820']['report' if bits>=REPORT else 'king' if bits>=KING else 'meeting']
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==11506 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                point = SHARED_STAGES['20470']['finish']
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==11507 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                point = SHARED_STAGES['19831']['meeting']
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==11508 and state.story_opening['bits']:
                from story_kaifeng_painting import AUDIENCE, PAINTING
                from story_opening import SHARED_STAGES
                stage = SHARED_STAGES['19835']
                if state.story_opening['bits']>=PAINTING:
                    x,y,_,layer,*_ = stage['tracks']['90015'][-1]
                    target.update(x=x,y=y,layer=layer)
                else:
                    point = stage['audience' if state.story_opening['bits']>=AUDIENCE else 'scout']
                    target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==11510 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_kaifeng_palace import reentry
                x,y,_,layer = reentry(SHARED_STAGES['19838'],state.story_opening['bits'])
                target.update(x=x,y=y,layer=layer)
            if mid==10508 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_qinchuan_yuquan import checkpoint
                point = checkpoint(SHARED_STAGES['18006'],state.story_opening['bits'])
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==10510 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_qinchuan_summit import checkpoint
                point = checkpoint(SHARED_STAGES['18010'],state.story_opening['bits'])
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid in (10512,13872):
                from story_opening import SHARED_STAGES
                if mid==10512:
                    from story_qinchuan_dragon import checkpoint
                else:
                    from story_tianlei_double import checkpoint
                point = checkpoint(SHARED_STAGES[str(scene.quest)],state.story_opening['bits'])
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==10513 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_qinchuan_lake import checkpoint
                point = checkpoint(SHARED_STAGES['18026'],state.story_opening['bits'])
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==13873:
                from story_opening import SHARED_STAGES
                from story_tianlei_night_raid import checkpoint
                point = checkpoint(SHARED_STAGES['25560'],state.story_opening['bits'])
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==10319 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_yanyun_reward import checkpoint
                point = checkpoint(SHARED_STAGES['2075'],state.story_opening['bits'])
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==13884 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                point = SHARED_STAGES['25571']['shore']
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid in (13879,13880,13881,13882,13883):
                from story_opening import SHARED_STAGES
                if mid==13879:
                    from story_tianlei_fufeng import checkpoint
                elif mid==13880:
                    from story_tianlei_yunuan import checkpoint
                elif mid==13881:
                    from story_tianlei_shenwu import checkpoint
                elif mid==13882:
                    from story_tianlei_yucheng import checkpoint
                else:
                    from story_tianlei_buyun import checkpoint
                point = checkpoint(SHARED_STAGES[str(scene.quest)],state.story_opening['bits'])
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==13878 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                point = SHARED_STAGES['25564']['meeting']
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==13877 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_tianlei_search import checkpoint
                point = checkpoint(SHARED_STAGES['25563'],state.story_opening['bits'])
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==13875:
                from story_opening import SHARED_STAGES
                stage = SHARED_STAGES['25562']
                point = stage['meeting'] if state.story_opening['bits'] else stage['entrance_area']
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==13871 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_tianlei_scroll import RETURN, REPORT
                stage = SHARED_STAGES['25558']
                step = state.story_opening['bits']
                if step>=REPORT:
                    x,y,_ = stage['scroll_place']['position']
                    target.update(x=x,y=y,layer=stage['scroll_place']['layer'])
                else:
                    area = stage['areas']['300009' if step>=RETURN else '300006']
                    target.update(x=area['x'],y=area['y'],layer=area['layer'])
            if mid==13870:
                from story_opening import SHARED_STAGES
                point = SHARED_STAGES['25557']['entrance_area']
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==13852:
                from story_opening import SHARED_STAGES
                point = SHARED_STAGES['25595']['entrance_area']
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==13851:
                from story_opening import SHARED_STAGES
                point = SHARED_STAGES['25552']['entrance_area']
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==13850:
                from story_opening import SHARED_STAGES
                from story_tianlei_stranger import checkpoint
                point = checkpoint(SHARED_STAGES['25551'],state.story_opening['bits'])
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==13822 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                point = SHARED_STAGES['25406']['meeting']
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==13823 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_shaolin_hidden_dragon import DESCEND, LEDGE
                bits = state.story_opening['bits']
                point = SHARED_STAGES['25408']['valley_landing' if bits>=DESCEND else 'pavilion' if bits>=LEDGE else 'delivery']
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==13824:
                from story_opening import SHARED_STAGES
                from story_shaolin_mountain import reentry
                stage = SHARED_STAGES['25410']
                bits = state.story_opening['bits']
                point = reentry(stage,bits) if bits else stage['landing']
                target.update(x=point['x'],y=point['y'],layer=point['layer'])
            if mid==13821 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                region = SHARED_STAGES['25404']['approach']
                target.update(x=region['x'],y=region['y'],layer=region['layer'])
            if mid==13838:
                from story_opening import SHARED_STAGES
                from story_shaolin_upheaval import CHAMBER
                if state.story_opening['bits']==CHAMBER:
                    target.update(SHARED_STAGES['25402']['memory_room'])
            if mid==11303 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                guide = SHARED_STAGES['14429']['guide']
                target.update(x=guide['x'],y=guide['y'],layer=guide['layer'])
            if mid==11310 and state.story_opening['bits']:
                from story_xuhai_bailu import reentry
                from story_opening import SHARED_STAGES
                x,y,_,layer = reentry(SHARED_STAGES['14418'],state.story_opening['bits'])
                target.update(x=x,y=y,layer=layer)
            if mid==11307:
                from story_xuhai_du_manor import GATE_TALK, COURTYARD
                from story_opening import SHARED_STAGES
                step = state.story_opening['bits']
                if step >= GATE_TALK:
                    area = SHARED_STAGES['14410']['areas']['300015' if step>=COURTYARD else '300014']
                    target.update(x=area['x'],y=area['y'],layer=area['layer'])
            if mid in (10114,10116):
                # 原传送表落点远离本段演员，离线采用原引导区和已完成阶段的导航点。
                from story_jiuhua_finale import reentry
                from story_opening import SHARED_STAGES
                x,y,layer = reentry(SHARED_STAGES[str(scene.quest)],state.story_opening['bits'])
                target.update(x=x,y=y,layer=layer)
            if mid==10112 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                from story_zhegu_ridge import APPROACH
                area = SHARED_STAGES['12691']['areas']['300716' if state.story_opening['bits']>=APPROACH else '300096']
                target.update(x=area['x'],y=area['y'],layer=area['layer'])
            if mid==10109 and state.story_opening['bits']:
                from story_opening import SHARED_STAGES
                area = SHARED_STAGES['12637']['areas']['300081']
                target.update(x=area['x'],y=area['y'],layer=area['layer'])
            if mid==11105:
                from story_wanxiang_farewell import FAREWELL, GRAVE
                if state.story_opening['bits'] == FAREWELL:
                    target.update(zip(('x','y','layer'),GRAVE))
            if mid==11106:
                from story_treasure_pavilion import COURT_GATE, GUARDS, ROOF_APPROACH, ROOF_CALL, ROOF_WAIT
                from story_opening import SHARED_STAGES
                step = state.story_opening['bits']
                stage = SHARED_STAGES[str(scene.quest)]
                if step>=ROOF_WAIT:
                    area = stage['areas']['300880' if step>=COURT_GATE else '300877']
                    target.update(x=area['x'],y=area['y'],layer=area['layer'])
                elif step>=ROOF_APPROACH:
                    x,y,_,layer,*_ = stage['tracks']['90324' if step>=ROOF_CALL else '90384'][0]
                    target.update(x=x,y=y,layer=layer)
                elif step>=GUARDS:
                    x,y,layer = next(r[2:] for r in stage['combat_waves'][0] if r[0]==1973)
                    target.update(x=x,y=y,layer=layer)
            if mid==11107:
                from story_mountain_ambush import ELITE_INTRO, TRAIL
                from story_opening import SHARED_STAGES
                step = state.story_opening['bits']
                stage = SHARED_STAGES[str(scene.quest)]
                if step>=TRAIL:
                    area = stage['areas']['300633']
                    target.update(x=area['x'],y=area['y'],layer=area['layer'])
                elif step>=ELITE_INTRO:
                    x,y,_,layer,*_ = stage['wave_routes'][1]['1957'][-1]
                    target.update(x=x,y=y,layer=layer)
            if mid==11112:
                from story_opening import SHARED_STAGES
                from story_sanqing import AMBUSH, COURTYARD
                step = state.story_opening['bits']
                if step>=COURTYARD:
                    area = SHARED_STAGES['9013']['areas']['300868' if step>=AMBUSH else '300867']
                    target.update(x=area['x'],y=area['y'])
            if mid==11113:
                from story_lotus_pond import BANK, COMFORT, OBSERVE
                step = state.story_opening['bits']
                if step >= COMFORT:
                    target.update(x=BANK['x'],y=BANK['y'])
                elif step >= OBSERVE:
                    target.update(x=113977,y=324664)
            if mid==13816:
                from story_opening import SCHOOLS
                from story_shaolin_doubt import CROSS, WATCH
                step = state.story_opening['bits']
                if step >= CROSS:
                    route = SCHOOLS[6]['stages']['25082']['crossing']
                    x,y,_,layer = route[-1 if step>=WATCH else 0]
                    target.update(x=x,y=y,layer=layer)
            if mid==13818:
                from bisect import bisect_right
                from story_shaolin_discipline import REENTRY, SECTIONS
                position = REENTRY[bisect_right(SECTIONS,state.story_opening['bits'])-1]
                if position is not None:
                    target.update(x=position[0],y=position[1])
            if mid==13819:
                from story_shaolin_penance import REENTRY
                position = REENTRY.get(state.story_opening['bits'])
                if position is not None:
                    target.update(x=position[0],y=position[1])
            if mid==13836:
                from story_shaolin_abbot import HISTORY, HALL
                if state.story_opening['bits'] > HISTORY:
                    target.update(x=HALL['x'],y=HALL['y'])
            if mid==10504 and state.story_opening['bits']>=7:
                from story_places import ALTAR_SUMMIT
                target=dict(ALTAR_SUMMIT)
            if mid==11905:
                from story_gaibang import NIGHT_ENTRY,NIGHT_LANDING
                if state.story_opening['bits']<NIGHT_LANDING:
                    target.update(x=NIGHT_ENTRY['x'],y=NIGHT_ENTRY['y'])
            if mid==13701 and state.story_opening['bits']==2:
                from story_places import CLOUD_LANDING
                target=dict(CLOUD_LANDING)
            if mid==14605:
                from story_shendao_fengyu import ANUAN, AREAS, PLAZA
                step = state.story_opening['bits']
                if step>=ANUAN:
                    point = AREAS[PLAZA if step>=PLAZA else ANUAN]
                    target.update(x=point['x'],y=point['y'])
            if mid==13904:
                from story_miyun import ARRIVAL, ENEMY_CAMP, MEETING, OBSERVATORY
                step=state.story_opening['bits']
                if step>=MEETING:
                    area=ENEMY_CAMP if step>=ARRIVAL else OBSERVATORY
                    target.update(x=area['x'],y=area['y'])
            if mid==13901:
                from story_chonghua import FURTHER, LESSON, QUESTION, READ
                step=state.story_opening['bits']
                for threshold,x,y in ((READ,130787,97903),(LESSON,126108,102010),
                                      (FURTHER,128210,89243),(QUESTION,125941,84395)):
                    if step>=threshold:
                        target.update(x=x,y=y)
                        break
            if mid==13559:
                from story_kunyu import CHALLENGE, INTERCEPT, RESCUE, RESCUE_AREA
                step=state.story_opening['bits']
                if step>=CHALLENGE:
                    place=RESCUE_AREA if step>=RESCUE else INTERCEPT
                    target.update(x=place['x'],y=place['y'])
            if mid==13557:
                from story_jinghua import CLIFF, FLIGHT, LANDING, PAVILION, TAKEOFF
                step=state.story_opening['bits']
                if step>=PAVILION:
                    target.update(x=LANDING[0],y=LANDING[1])
                elif step in (CLIFF,FLIGHT):
                    target.update(x=TAKEOFF['x'],y=TAKEOFF['y'])
        else:
            target=dict(map_id=mid,x=scene.spawn[0],y=scene.spawn[1],z=0,layer=0,direction=0.)
        token,context=self._reservation(scene.plane,target,uuid.uuid4().bytes)
        return self.travel.change_instance(target,context,token)

    def enter_family_home(self, inner, family_id):
        from family_protocol import build_enter_home_result
        if self._seen(inner):
            return []
        if self.travel.scene is None:
            raise ValueError('请等待当前地图加载完成。')
        if self.context:
            raise ValueError('请先离开当前的独立场景。')
        if self.mall.store.state.powers[0][0] <= 0:
            raise ValueError('角色复活后才可进入帮派驻地。')
        # FamilyHomeTable 的驻地平面，以及 TransferTable 的对应进图位置。
        target = dict(map_id=250014, x=66088, y=155813, z=0, layer=0, direction=0.)
        token, context = self._reservation(74304, target, inner)
        context['id'] = family_id
        return self.travel.change_instance(target, context, token, [build_enter_home_result()])

    def rally_family_home(self, target, family_id, token):
        """Reserve a guild-home arrival after the summon service checks membership."""
        from native_family import HOME_MAP, HOME_PLANE

        previous = self.context
        if target['map_id'] != HOME_MAP:
            raise ValueError('召集目标不是帮派驻地。')
        if previous is None:
            _, context = self._reservation(HOME_PLANE, target, bytes.fromhex(token))
            context['id'] = family_id
        else:
            if ((previous['plane_id'], previous['map_id'], previous['id'], previous['phase'])
                    != (HOME_PLANE, HOME_MAP, family_id, 'active') or 'drunk_visit' in previous):
                raise ValueError('当前位面与召集驻地不符。')
            context = dict(previous, location=target, phase='loading')
        return self.travel.change_instance(target, context, token, replace_instance=previous is not None)

    def _family_farm_scene(self):
        context = self.context
        if (self.travel.scene is not None and context is not None
                and (context['plane_id'], context['map_id']) == (farm.PLANE, farm.MAP)
                and context['phase'] == 'active' and self.mall.store.state.travel['pending'] is None):
            guild = context['id']
            home = context['drunk_visit']['home'] if 'drunk_visit' in context else guild
            return self.travel.scene, guild, home
        return None

    def poll_family_farm(self):
        scene = self._family_farm_scene()
        if self.social is None or scene is None:
            self.farm_scene = None
            return []
        now = int(self.mall.store.wall_clock())
        entering = self.farm_scene != scene
        if not entering and self.farm_tick == now:
            return []
        _, guild, home = scene
        family = self.social.farm_family(guild, home)
        self.farm_tick = now
        if family is None:
            self.farm_scene, self.farm_slots, self.farm_crops = scene, frozenset(), {}
            return []
        try:
            self.social.settle_wish_tree(family, now)
        except (OSError, ValueError) as error:
            self.emit('family_wish_settlement_failed', family=guild, reason=str(error))
        slots = frozenset(farm.open_plots(family))
        changed = slots if entering else slots - self.farm_slots
        crops = {rid: (crop, farm.crop_info(guild, rid, crop, now))
                 for rid, crop in farm.active_crops(family, now).items() if crop['plot'] in slots}
        packets = [farm.opened(guild, sorted(changed), crops)] if changed else []
        if not entering:
            packets.extend(farm.removed(guild, rid, crop)
                           for rid, (crop, _) in self.farm_crops.items() if rid not in crops)
            packets.extend(farm.updated(wire) for rid, (crop, wire) in crops.items()
                           if crop['plot'] not in changed and self.farm_crops.get(rid) != (crop, wire))
        self.farm_scene, self.farm_slots = scene, slots
        self.farm_crops = crops
        return packets

    def _family_crop_request(self, mid, inner):
        from native_system_chat import build_system_chat

        actor = self.mall.actor
        try:
            args = farm.decode_request(mid, inner, actor)
        except ValueError:
            return []
        now = int(self.mall.store.wall_clock())
        if mid == farm.QUOTA_REQ:
            if args != (actor,):
                return []
            return [farm.quotas(self.mall.store.state.social['operations'], now)]
        scene = self._family_farm_scene()
        if mid in (farm.LIST_REQ, farm.DETAIL_REQ):
            if (mid == farm.LIST_REQ and args != (actor,)
                    or mid == farm.DETAIL_REQ and args[2] != farm.FAMILY):
                return []
            if mid == farm.DETAIL_REQ and scene is not None:
                family = self.social.farm_family(*scene[1:])
            else:
                family = self.social.family_for(actor)
            crops = farm.active_crops(family, now) if family is not None else {}
            guild = family['id'] if family else 0
            if mid == farm.DETAIL_REQ:
                return [farm.crop_details(guild, crops, args[0], args[1], now)]
            return [farm.owned_crops(guild, crops, actor, now)]
        try:
            if scene is None:
                raise ValueError('请在本帮驻地操作作物。')
            _, guild, home = scene
            token = hashlib.sha256(self.nonce.encode() + inner).hexdigest()
            rid, crop, now, packets = self.social.manage_family_crop(
                guild, home, mid, args, self.travel.current_location(), self.farm_rating(), token)
        except (ValueError, OSError) as error:
            failure = [farm.planted(0)] if mid == farm.PLANT_REQ else []
            if mid == farm.REMOVE_REQ:
                failure.append(farm.dug_up(*args[:5], success=False))
            if mid in farm.CARE_REQUESTS:
                failure.append(farm.cared(mid, actor, args[0], success=False))
            if mid == farm.HARVEST_REQ and args[0] == 1:
                failure.append(farm.harvested(actor, helper=True, success=False))
            if mid == farm.STEAL_REQ:
                failure.append(farm.stole(actor, success=False))
            if mid in (wish.BLESS_REQ, wish.WISH_REQ):
                cached = self.farm_crops.get(f'{args[0]:016x}')
                failure.append(farm.wish_result(mid, actor, cached is not None and cached[0]['owner'] != actor,
                                                success=False))
            return [*failure, build_system_chat(str(error), server_time=now)]
        if mid == farm.REMOVE_REQ:
            self.farm_crops.pop(rid, None)
            return [farm.dug_up(*args[:5], success=True), *packets]
        wire = farm.crop_info(guild, rid, crop, now)
        self.farm_crops[rid] = (crop, wire)
        if mid == farm.PLANT_REQ:
            replies = [farm.planted(guild, rid, crop, now), *packets]
            if crop['seed'] == wish.SEED:
                replies.append(farm.quotas(self.mall.store.state.social['operations'], now))
            return replies
        if mid in (wish.BLESS_REQ, wish.WISH_REQ):
            replies = [farm.wish_result(mid, actor, crop['owner'] != actor), farm.updated(wire), *packets]
            if mid == wish.BLESS_REQ:
                replies.append(farm.quotas(self.mall.store.state.social['operations'], now))
            return replies
        if mid == farm.STEAL_REQ:
            return [farm.stole(actor), farm.updated(wire), *packets]
        if mid in farm.CARE_REQUESTS:
            packets = [farm.cared(mid, actor, args[0], success=True), farm.updated(wire), *packets]
            if args[0]:
                packets.append(farm.quotas(self.mall.store.state.social['operations'], now))
            return packets
        helping = args[0] == 1
        replies = [farm.harvested(actor, helper=helping), farm.updated(wire), *packets]
        if helping:
            replies.append(farm.quotas(self.mall.store.state.social['operations'], now))
        return replies

    def enter_drunk_visit(self, inner, summon, cost, *, party=None, started=None):
        from family_drunk_protocol import challenge_result

        previous = self.context
        target = dict(map_id=250014, x=66088, y=155813, z=0, layer=0, direction=0.)
        token, context = self._reservation(74304, target, inner)
        context.update(id=summon['family'], admission=token, origin=previous['origin'],
                       created=int(self.mall.store.wall_clock()) if started is None else started,
                       drunk_visit=dict(home=previous['id'], started=summon['started'],
                                        **{'return': self.travel.current_location()}))
        if party is not None:
            context['drunk_visit']['party'] = party
        return self.travel.change_instance(target, context, token, [challenge_result(summon['family'])],
                                           replace_instance=True, bound_silver_cost=cost)

    def leave_drunk_visit(self, inner):
        from family_drunk_protocol import challenge_quit_result

        context = self.context
        visit = context['drunk_visit']
        ack = [challenge_quit_result()]
        if self.social.membership(self.mall.actor)['family_id'] != visit['home']:
            return self._leave(inner, ack)
        token = self._exit_token(inner)
        target = visit['return']
        home = dict(id=visit['home'], plane_id=context['plane_id'], map_id=target['map_id'],
                    origin=context['origin'], location=target, created=int(self.mall.store.wall_clock()),
                    phase='loading', session=self.nonce, hp={}, dead=[], casts=[])
        return self.travel.change_instance(target, home, token, ack, replace_instance=True)

    def _family_home_transport(self, inner, request, route):
        from native_purchase_store import transaction_lock
        from native_travel_catalog import tables, transfer_location
        from npc_protocol import build_npc_function_response, build_npc_leave_talk

        npc, function = request['npc'], request['function_id']
        template, instance, transfer_id = route
        if self._seen(inner, exiting=transfer_id is None):
            return []
        store = self.mall.store
        try:
            if self.social is None or request['params'] or self.npcs.talking != npc or not store.state.powers[0][0]:
                raise ValueError('请在帮派驻地与车夫交谈。')
            with self.social.lock, transaction_lock(store):
                store.assert_current_save()
                if self.npcs.home_transport_member() is None:
                    raise ValueError('当前角色无法使用帮派车夫。')
                point = self.npcs.interaction_point(npc)
                if point is None or (point['template_id'], point['instance_id']) != (template, instance):
                    raise ValueError('请靠近对应的帮派车夫。')
                ack = [build_npc_function_response(npc, function, error=0), build_npc_leave_talk(npc)]
                self.travel.location.update(self.travel.current_location())
                if transfer_id is None:
                    return self._leave(inner, ack)
                target = transfer_location(tables()[1][transfer_id])
                context = dict(self.context, phase='loading', location=target)
                token = hashlib.sha256(self.nonce.encode() + inner).hexdigest()
                return self.travel.change_instance(target, context, token, ack, replace_instance=True)
        except (OSError, ValueError) as error:
            self.emit('family_home_transport_rejected', actor=self.mall.actor, function=function, reason=str(error))
            return [build_npc_function_response(npc, function, error=-1)]

    def enter_haihe(self, inner, family, opened):
        from family_protocol import ACTIVITY_ENTER_RSP, build_activity_result
        from native_purchase_store import transaction_lock
        from native_travel_catalog import tables, transfer_location

        store = self.mall.store
        with transaction_lock(store):
            store.assert_current_save()
            if self._seen(inner):
                return []
            if self.travel.scene is None or store.state.travel['pending']:
                raise ValueError('请等待当前地图加载完成。')
            previous = self.context
            if previous and (previous['plane_id'], previous['id'], previous['phase']) != (74304, family, 'active'):
                raise ValueError('请先离开当前的独立场景。')
            if store.state.powers[0][0] <= 0:
                raise ValueError('角色复活后才可参加血战海河洲。')
            target = transfer_location(tables()[1][haihe.MAP])
            token, context = self._reservation(haihe.PLANE, target, inner)
            context.update(id=haihe.instance_id(family, opened), created=opened, admission=token)
            if previous:
                context['origin'] = previous['origin']
            ack = build_activity_result(ACTIVITY_ENTER_RSP, haihe.ACTIVITY)
            return self.travel.change_instance(target, context, token, [ack], replace_instance=previous is not None)

    def return_if_family_membership_lost(self):
        from family_drunk_state import pending_party
        from native_family import HOME_PLANE
        from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock
        from housing_villa_catalog import MAP as VILLA_MAP, PLANE as VILLA_PLANE

        store = self.mall.store
        context = self.context
        if context is not None and (context['map_id'], context['plane_id']) == (VILLA_MAP, VILLA_PLANE):
            from housing_villa_scene import visitable

            with transaction_lock(store), purchase_save_guard:
                if context['id'] in visitable(store):
                    return None
                try:
                    store.assert_current_save()
                    pending = store.state.travel['pending']
                    if pending is not None:
                        return self.travel.cancel_pending(leave_instance=pending.get('previous_instance') is not None)
                    return self._leave(b'villa-access-ended:' + store.persisted_sha256.encode('ascii'))
                except (PurchaseError, OSError) as error:
                    self.emit('villa_access_return_failed', actor=self.mall.actor, reason=str(error))
                    return []
        if self.social is None or context is None or context['plane_id'] not in (HOME_PLANE, haihe.PLANE):
            return None
        with self.social.lock, transaction_lock(store):
            context = self.context
            if context is None or context['plane_id'] not in (HOME_PLANE, haihe.PLANE):
                return None
            guild = self.social.membership(self.mall.actor)['family_id']
            if context['plane_id'] == HOME_PLANE:
                expected = context['drunk_visit']['home'] if 'drunk_visit' in context else context['id']
                if guild == expected:
                    return None
            elif guild and context['id'] == haihe.instance_id(guild, context['created']):
                return None
            progress = store.state.travel
            if pending_party(progress) is not None:
                return None  # The team admission owns its loading and refund transaction.
            try:
                store.assert_current_save()
                pending = progress['pending']
                if pending is not None:
                    return self.travel.cancel_pending(leave_instance=pending.get('previous_instance') is not None)
                return self._leave(b'family-membership-ended:' + store.persisted_sha256.encode('ascii'))
            except OSError as error:
                self.emit('family_membership_return_failed', actor=self.mall.actor, reason=str(error))
                return []

    def expire_haihe(self):
        from native_purchase_store import transaction_lock

        store = self.mall.store
        context = self.context
        if (context is None or context['plane_id'] != haihe.PLANE or store.state.travel['pending']
                or store.wall_clock() < context['created'] + haihe.DURATION):
            return []
        with transaction_lock(store):
            try:
                store.assert_current_save()
                return self._leave(b'haihe-expired')
            except OSError as error:
                self.emit('family_haihe_return_failed', actor=self.mall.actor, reason=str(error))
                return []

    def _manor_entry(self, inner):
        from actor_activity_state import day_start
        from native_purchase_store import transaction_lock
        from native_system_chat import build_system_chat
        from skill_protocol import request_body

        try:
            body = request_body(manor_battle.ENTER_REQ, inner)
        except ValueError:
            return []
        if len(body) != 5 or int.from_bytes(inner[16:24], 'big') != self.mall.actor:
            return []
        site, kind = struct.unpack('>iB', body)
        store = self.mall.store
        try:
            with self.social.lock, transaction_lock(store):
                now = int(store.wall_clock())
                admission = struct.pack('>i', day_start(now)) + inner
                if self._seen(admission):
                    return []
                store.assert_current_save()
                if self.travel.scene is None or store.state.travel['pending']:
                    raise ValueError('请等待当前地图加载完成。')
                if not store.state.powers[0][0]:
                    raise ValueError('请复活后再进入领地战。')
                entrant = self.social.manor_entrant(site, kind, now)
                if entrant is None:
                    raise ValueError('仅符合参战资格的帮众可在领地战时段入场。')
                side = entrant[0]
                previous = self.context
                if previous is not None and ((previous['plane_id'], previous['id'], previous['phase'])
                                             != (74304, side.guild, 'active') or 'drunk_visit' in previous):
                    raise ValueError('请先离开当前的独立场景。')
                self.travel.location.update(self.travel.current_location())
                target = manor_battle.destination(site, side.side)
                token, context = self._reservation(manor_battle.routes()[site]['plane'], target, admission)
                context.update(id=side.instance, created=side.day, admission=token,
                               manor_match=dict(site=site, pair=list(side.pair), side=side.side))
                if side.raid:
                    context['manor_match']['raid'] = True
                if previous is not None:
                    context['origin'] = previous['origin']
                return self.travel.change_instance(target, context, token, [manor_battle.enter_reply(site, kind)],
                                                   replace_instance=previous is not None)
        except (OSError, ValueError) as error:
            self.emit('family_manor_entry_failed', actor=self.mall.actor, site=site, reason=str(error))
            notice = '领地战传送暂时无法保存。' if isinstance(error, OSError) else str(error)
            return [manor_battle.enter_reply(site, kind, -120008),
                    build_system_chat(notice, server_time=int(store.wall_clock()))]

    def poll_manor(self, *, before_load=False):
        from actor_activity_state import DAY
        from intro_protocol import build_generic_event
        from native_purchase_store import transaction_lock
        import family_manor

        context = self.context
        if context is None or 'manor_match' not in context:
            return None
        store = self.mall.store
        now = int(store.wall_clock())
        if not before_load and self.manor_event_tick == now:
            return None
        try:
            with self.social.lock, transaction_lock(store):
                side = manor_battle.CombatSide.from_context(context)
                kind = manor_raid.KIND if side.raid else manor_bids.SITE_TYPES[family_manor.sites()[side.site]['kind']]
                admitted = self.social.manor_entrant(side.site, kind, now, closing=True)
                previous_tick = self.manor_event_tick
                self.manor_event_tick = now
                if admitted is not None and admitted[0] == side:
                    if before_load or store.state.travel['pending'] or self.designer_instance != side.instance:
                        return None
                    refreshed = self.manor_profile_refresh(admitted[1]) if self.manor_profile_refresh is not None else []
                    if side.raid:
                        panel = manor_raid.panel(side, admitted[1], admitted[2])
                        observed = tuple(admitted[2].get('short_since', (0, 0)))
                        notices = list(refreshed)
                        notices.extend(build_generic_event(1, manor_raid.EVENT, notice)
                                       for before, after, notice in zip(self.manor_short_since, observed,
                                                                        manor_raid.SHORTAGE_NOTICES)
                                       if after and before != after)
                        self.manor_short_since = observed
                        defeated = raid_guards.killed(manor_guards.totals(side.instance, side.pair, admitted[1]))
                        notices.extend(build_generic_event(1, manor_raid.EVENT, notice)
                                       for notice in raid_guards.notices(self.manor_raid_guard_kills, defeated))
                        self.manor_raid_guard_kills = defeated
                        notices.extend(self.manor_raid_loot.poll(*admitted))
                        if panel == self.manor_event_panel:
                            return notices or None
                        self.manor_event_panel = panel
                        return [panel, *notices]
                    panel = manor_battle.build_panel(side, admitted[1], now, store.state.social['manor_revive_at'])
                    defeats = manor_battle.commander_defeats(side, admitted[1], now)
                    previous_defeats, self.manor_commander_defeats = self.manor_commander_defeats, defeats
                    notices = [build_generic_event(1, manor_battle.EVENT, notice)
                               for before, after, notice in zip(previous_defeats, defeats, manor_battle.COMMANDER_NOTICES)
                               for _ in range(after-before)]
                    if panel == self.manor_event_panel and not notices:
                        return refreshed or None
                    self.manor_event_panel = panel
                    packets = [panel, build_generic_event(1, manor_battle.EVENT, manor_battle.UPDATE_BOARD), *notices]
                    start = side.day+DAY+manor_bids.FIGHT_START
                    if previous_tick is not None and (previous_tick-start)//60 < (now-start)//60:
                        packets.extend(build_generic_event(1, manor_battle.EVENT, hint)
                                       for hint in manor_battle.UNDERSTRENGTH_NOTICES)
                    return [*refreshed, *packets]
                store.assert_current_save()
                if store.state.travel['pending']:
                    return self.travel.cancel_pending()
                result = []
                if side.raid and self.designer_instance == side.instance:
                    world = family_manor.world(self.social.root, {}, now)
                    closed = world['raids'].get(str(side.instance))
                    if closed is not None and closed['closed']:
                        result.extend((manor_raid.panel(side, {}, closed),
                                       build_generic_event(1, manor_raid.EVENT, manor_raid.SHOW_RESULT)))
                return [*result, *self._leave(b'manor-raid-ended' if side.raid else b'manor-challenge-ended')]
        except (OSError, ValueError) as error:
            self.emit('family_manor_scene_failed', actor=self.mall.actor, reason=str(error))
            return []

    def _league_entry(self, inner):
        from native_purchase_store import transaction_lock
        from native_system_chat import build_system_chat
        from skill_protocol import request_body
        from weekly_calendar_state import week_start

        try:
            body = request_body(league.ENTER_REQ, inner)
            if len(body) != 1 or int.from_bytes(inner[16:24], 'big') != self.mall.actor:
                return []
        except ValueError:
            return []
        store = self.mall.store
        try:
            with self.social.lock, transaction_lock(store):
                now = int(store.wall_clock())
                week = week_start(now)
                round_no = 2 if now - week >= league.SECOND_EARLY_ENTRY else 1
                # Both rounds use the same request. Deduplicate within the selected round.
                admission = struct.pack('>IB', week, round_no) + inner
                if self._seen(admission):
                    return []
                store.assert_current_save()
                if body not in (b'\0', b'\1'):
                    raise ValueError('无效天地风云联赛赛程。')
                playoff = body == b'\1'
                if self.travel.scene is None or store.state.travel['pending']:
                    raise ValueError('请等待当前地图加载完成。')
                if self.role['level'] < league.MIN_LEVEL or not store.state.powers[0][0]:
                    raise ValueError('角色达到105级且存活后才可参加天地风云联赛。')
                clubs = {club['id']: club for club in self.social.families()}
                guild = self.social.membership(self.mall.actor)['family_id']
                if guild not in clubs:
                    raise ValueError('加入参赛帮派后才可进入战场。')
                member = next(row for row in clubs[guild]['members'] if row['id'] == self.mall.actor)
                if now - member['joined_at'] < league.MEMBER_AGE:
                    raise ValueError('加入帮派满6天后才可参加天地风云联赛。')
                early, normal, starts, _, _ = league.ROUND_WINDOWS[round_no - 1]
                opens = early if member['duty'] in league.EARLY_DUTIES else normal
                if not opens <= now - week < starts:
                    raise ValueError('当前不在天地风云联赛进场时间内。')
                previous = self.context
                if previous and (previous['plane_id'], previous['id'], previous['phase']) != (74304, guild, 'active'):
                    raise ValueError('请先离开当前的独立场景。')
                if playoff:
                    season = league.season_at(now)
                    if season is None or now < season.playoff_starts:
                        raise ValueError('当前未开放天地风云天阶赛。')
                    groups = self.social.league_playoff_groups(season)
                    own = next((group for group in groups if any(row['id'] == guild for row in group)), None)
                    if own is None:
                        raise ValueError('本帮没有获得本赛季的天阶赛资格。')
                    leg = 2 * ((week - season.playoff_starts) // (7 * league.DAY)) + round_no - 1
                    pairs = playoffs.fixtures(own, leg)
                    stage, zone = 0, playoffs.QUALIFIER_ZONE
                else:
                    draw_week, groups, own = self.social.league_draw()
                    if draw_week != week or own is None:
                        raise ValueError('本帮本周没有发布的风云赛对阵。')
                    pairs = (first_pairs(own['guilds']) if round_no == 1 else
                             tuple(match[:2] for match in self.social.league_rounds(week, groups)[groups.index(own)][1]))
                    stage, zone = own['stage'], own['zone']
                pair = next((p for p in pairs if guild in p), None)
                if pair is None:
                    raise ValueError('本帮本轮没有发布的联赛对阵。')
                side = pair.index(guild) + 1
                opponent = clubs.get(pair[2 - side])
                if pair[2 - side] and opponent is None:
                    raise ValueError('本帮本轮没有可入场的对手。')

                self.travel.location.update(self.travel.current_location())
                target = league.destination(side)
                token, context = self._reservation(league.PLANE, target, admission)
                context.update(id=league.round_id(week, pair, round_no, playoff=playoff), created=week, admission=token,
                               league_match=dict(pair=list(pair), side=side))
                if round_no == 2:
                    context['league_match']['round'] = 2
                if playoff:
                    context['league_match']['playoff'] = True
                if previous:
                    context['origin'] = previous['origin']
                ack = league.build_transport(0, opponent, stage=stage, zone=zone)
                return self.travel.change_instance(target, context, token, [ack], replace_instance=previous is not None)
        except (OSError, ValueError) as error:
            notice = '天地风云联赛传送暂时无法保存。' if isinstance(error, OSError) else str(error)
            return [league.build_transport(-120008), build_system_chat(notice, server_time=int(store.wall_clock()))]

    def poll_league(self, *, before_load=False):
        from intro_protocol import build_generic_event
        from native_purchase_store import transaction_lock

        context = self.context
        if context is None or 'league_match' not in context:
            return None
        from family_league_cannons import supply, supply_notices
        from family_league_shades import arrival_notices
        import family_league_siege as siege
        from family_league_rewards import result_notices

        store = self.mall.store
        now = int(store.wall_clock())
        if not before_load and self.league_event_tick == now:
            return None
        try:
            with self.social.lock, transaction_lock(store):
                match = context['league_match']
                round_no = match.get('round', 1)
                bye = not match['pair'][1]
                own = match['pair'][match['side'] - 1]
                pending = store.state.travel['pending']
                battle = self.social.league_battle(context['id'])
                phase, _, _ = league.battle_clock(context['created'], now, battle[1], round_no=round_no, bye=bye)
                if (phase and self.social.membership(self.mall.actor)['family_id'] == own
                        and (phase != 3 or pending is None)):
                    if before_load or pending is not None or self.designer_instance != context['id']:
                        return None
                    stock = supply(self.social, context, now) if phase == 2 else None
                    packets = [league.build_event(context['created'], now, battle, round_no=round_no,
                                                  cannon_points=stock.placed if stock is not None else (), bye=bye)]
                    if self.league_event_phase != phase and phase in (2, 3):
                        packets.append(build_generic_event(1, league.EVENT,
                                                           league.START_NOTICE if phase == 2 else league.RETURN_NOTICE))
                        if phase == 3:
                            if bye:
                                packets.append(build_generic_event(1, league.EVENT, league.BYE_NOTICE))
                            packets.extend(build_generic_event(1, league.EVENT, callback)
                                           for callback in result_notices(self.mall.actor, match, battle))
                    if stock is not None:
                        packets.extend(supply_notices(stock, self.league_cannon_batch, match['side']))
                        self.league_cannon_batch = stock.batch
                        packets.extend(build_generic_event(1, league.EVENT, callback) for callback in
                                       arrival_notices(context['created'], round_no, now, self.league_event_tick, battle[1]))
                        if siege.arriving(context['created'], round_no, now, self.league_event_tick, battle[1]):
                            packets.append(build_generic_event(1, league.EVENT, siege.ARRIVAL_NOTICE))
                    self.league_event_tick = now
                    self.league_event_phase = phase
                    return packets
                store.assert_current_save()
                if pending is not None:
                    return self.travel.cancel_pending()
                closing = [build_generic_event(1, league.EVENT, league.CLOSE_NOTICE)] if self.designer_instance == context['id'] else []
                return [*closing, *self._leave(b'family-league-closed')]
        except (OSError, ValueError) as error:
            self.emit('family_league_scene_failed', actor=self.mall.actor, reason=str(error))
            return []

    def _leave_league_by_coach(self, inner, request):
        from native_purchase_store import transaction_lock
        from npc_protocol import build_npc_function_response, build_npc_leave_talk

        npc = request['npc']
        store = self.mall.store
        try:
            with self.social.lock, transaction_lock(store):
                if self._seen(inner, exiting=True):
                    return []
                context = self.context
                if (context is None or 'league_match' not in context or context['phase'] != 'active'
                        or self.npcs.map_id != league.MAP or store.state.travel['pending']
                        or request['params'] or self.npcs.talking != npc):
                    raise ValueError('请在天火岛与帮派车夫交谈。')
                point = self.npcs.interaction_point(npc)
                if point is None or point['template_id'] != league.COACH:
                    raise ValueError('请靠近天火岛的帮派车夫。')
                store.assert_current_save()
                return self._leave(inner, [build_npc_function_response(npc, league.COACH_RETURN, error=0),
                                           build_npc_leave_talk(npc)])
        except (OSError, ValueError) as error:
            self.emit('family_league_coach_rejected', actor=self.mall.actor, reason=str(error))
            return [build_npc_function_response(npc, league.COACH_RETURN, error=-1)]

    def _xiaoye_damage_board(self, inner):
        try:
            battle, = xiaoye.decode_request(xiaoye.DAMAGE_REQ, inner, self.mall.actor)
        except ValueError:
            return []
        report = self.social.xiaoye_report(battle)
        context = self.context
        if (xiaoye.stage(battle, report.now) != 4 + 3 * battle or not report.joined
                or context is None or context['phase'] != 'active'
                or self.mall.store.state.travel['pending'] is not None or context['created'] != report.week
                or context.get('xiaoye_family') != report.family['id'] or xiaoye.battle_for_map(context['map_id']) != battle
                or battle == xiaoye.FINAL and context['map_id'] not in report.moon):
            return [xiaoye.build_damage_board(report, error=-1)]
        location = self.travel.current_location()
        map_id = context['map_id']
        area = xiaoye.region_at(map_id, location['x'], location['y'])
        return [xiaoye.build_damage_board(report, map_id, area)]

    def _xiaoye_map_population(self, inner):
        from native_raid_team import RaidTeam
        from weekly_calendar_state import week_start

        actor = self.mall.actor
        try:
            battle, map_id = xiaoye.decode_request(xiaoye.MAP_REQ, inner, actor)
        except ValueError:
            return []
        route = xiaoye.routes(battle)[0].get(map_id)
        alliance = self.social.membership(actor)['alliance_id']
        if route is None or not alliance or battle == xiaoye.PRIOR and route['alliance'] != alliance:
            return [xiaoye.build_map_population(battle, map_id, error=-1)]
        store = self.mall.store
        now = int(store.wall_clock())
        if not xiaoye.stage(battle, now):
            return [xiaoye.build_map_population(battle, map_id)]
        if battle == xiaoye.FINAL:
            now, _, moon = self.social.xiaoye_status(battle)
            if map_id not in moon:
                return [xiaoye.build_map_population(battle, map_id, error=-1)]
        week = week_start(now)
        instance = xiaoye.instance_id(map_id, week)
        team = self.team_provider() if self.team_provider else None
        context = self.context
        if isinstance(team, RaidTeam):
            present = team.registry.scene_actors(map_id, instance, week)
        elif (context is not None and context['id'] == instance and context['phase'] == 'active'
              and store.state.travel['pending'] is None):
            present = {actor}
        else:
            present = set()
        return [xiaoye.build_map_population(battle, map_id, self.social.xiaoye_population(
            alliance if battle == xiaoye.PRIOR else None, present))]

    def _xiaoye_request(self, mid, inner):
        from native_purchase_store import transaction_lock
        from native_system_chat import build_system_chat
        from weekly_calendar_state import week_start

        actor = self.mall.actor
        try:
            battle, *params = xiaoye.decode_request(mid, inner, actor)
        except ValueError:
            return []
        entering = mid == xiaoye.ENTER_REQ
        reply = xiaoye.build_enter_result if entering else xiaoye.build_leave_result
        store = self.mall.store
        try:
            with self.social.lock, transaction_lock(store):
                if self._seen(inner, exiting=not entering):
                    return []
                store.assert_current_save()
                if self.travel.scene is None or store.state.travel['pending']:
                    raise ValueError('请等待当前传送完成。')
                previous = self.context
                if not entering:
                    if previous is None or 'xiaoye_family' not in previous or xiaoye.battle_for_map(previous['map_id']) != battle:
                        raise ValueError('当前不在所选枭野位面。')
                    return self._leave(inner, [reply(battle)])
                now, family, moon = self.social.xiaoye_status(battle)
                if family is None:
                    if battle == xiaoye.FINAL and xiaoye.stage(battle, now) and not moon:
                        raise ValueError('本周枭野争锋没有激活月食地图，决战未开放。')
                    raise ValueError('本帮当前未开启枭野争锋。' if battle == xiaoye.PRIOR
                                     else '枭野决战开放后，争锋首领伤害第一的帮派精英方可入场。')
                if self.role['level'] < xiaoye.MIN_LEVEL or not store.state.powers[0][0]:
                    raise ValueError('角色达到70级并存活后可参加枭野活动。')
                week = week_start(now)
                guild = family['id']
                if previous is not None:
                    own_home = (previous['plane_id'], previous['id']) == (74304, guild)
                    same_event = (previous.get('xiaoye_family') == guild and previous['created'] == week
                                  and xiaoye.battle_for_map(previous['map_id']) == battle)
                    if not (own_home or same_event):
                        raise ValueError('请先离开当前的独立场景。')
                target = xiaoye.destination(battle, *params, family['alliance'])
                if battle == xiaoye.FINAL and target['map_id'] not in moon:
                    raise ValueError('枭野决战只能进入本周已激活的月食地图。')
                self.travel.location.update(self.travel.current_location())
                plane = target['map_id']
                token, context = self._reservation(plane, target, inner)
                context.update(id=xiaoye.instance_id(plane, week), created=week, admission=token, xiaoye_family=guild)
                if previous is not None:
                    context['origin'] = previous['origin']
                packets = self.travel.change_instance(target, context, token, [reply(battle)], replace_instance=previous is not None)
                return [*self.close_family_battle_event(), *packets] if packets else []
        except (OSError, ValueError) as error:
            notice = '枭野传送暂时无法保存。' if isinstance(error, OSError) else str(error)
            return [reply(battle, -1), build_system_chat(notice, server_time=int(store.wall_clock()))]

    def _xiaoye_gather(self, inner):
        from native_raid_team import RaidTeam
        from native_system_chat import build_system_chat
        from weekly_calendar_state import week_start

        actor = self.mall.actor
        try:
            battle, = xiaoye.decode_request(xiaoye.GATHER_REQ, inner, actor)
        except ValueError:
            return []
        store = self.mall.store
        try:
            with self.social.lock:
                now, family, moon = self.social.xiaoye_status(battle)
                if family is None or not any(row['id'] == actor and row['duty'] in xiaoye.GATHER_DUTIES
                                             for row in family['members']):
                    raise ValueError('须具有帮派召集权限和枭野入场资格。')
                context = self.context
                if (context is None or context.get('xiaoye_family') != family['id'] or context['phase'] != 'active'
                        or context['created'] != week_start(now) or xiaoye.battle_for_map(context['map_id']) != battle
                        or battle == xiaoye.FINAL and context['map_id'] not in moon
                        or store.state.travel['pending'] is not None):
                    raise ValueError('召集前须完成当前枭野位面加载。')
                team = self.team_provider() if self.team_provider else None
                if not isinstance(team, RaidTeam):
                    raise ValueError('当前没有可召集的在线帮众。')
                eligible = {member['id'] for member in family['members'] if member['level'] >= xiaoye.MIN_LEVEL}
                if battle == xiaoye.FINAL:
                    eligible.intersection_update(family['elites'])
                location = self.travel.current_location()
                transfer = xiaoye.nearest_transfer(battle, context['map_id'], location['x'], location['y'])
                packet = xiaoye.build_gather_notice(battle, actor, transfer)
                team.registry.xiaoye_gather(team.lease, instance=context['id'], guild=family['id'], battle=battle,
                                            eligible=eligible, packet=packet)
        except ValueError as error:
            return [xiaoye.build_gather_result(battle, -1),
                    build_system_chat(str(error), server_time=int(store.wall_clock()))]
        return [xiaoye.build_gather_result(battle)]

    def _xiaoye_remind(self, inner):
        from native_raid_team import RaidTeam
        from native_system_chat import build_system_chat
        from weekly_calendar_state import week_start

        actor = self.mall.actor
        try:
            xiaoye.decode_request(xiaoye.REMIND_REQ, inner, actor)
        except ValueError:
            return []
        store = self.mall.store
        try:
            with self.social.lock:
                now, opened, _ = self.social.xiaoye_status(xiaoye.PRIOR)
                if not xiaoye.stage(xiaoye.PRIOR, now) or opened is not None:
                    raise ValueError('当前没有待开启的枭野争锋。')
                family = self.social.family_for(actor)
                if family is None or family['leader'] == actor:
                    raise ValueError('只有本帮帮众可以提醒帮主开启枭野争锋。')
                team = self.team_provider() if self.team_provider else None
                if not isinstance(team, RaidTeam):
                    raise ValueError('帮主当前不在线。')
                team.registry.xiaoye_remind(team.lease, leader=family['leader'], guild=family['id'],
                                            week=week_start(now), packet=xiaoye.build_remind_notice())
        except ValueError as error:
            return [xiaoye.build_remind_result(-1), build_system_chat(str(error), server_time=int(store.wall_clock()))]
        return [xiaoye.build_remind_result()]

    def poll_xiaoye(self, *, before_load=False):
        from native_purchase_store import transaction_lock
        from weekly_calendar_state import week_start

        context = self.context
        if context is None or 'xiaoye_family' not in context:
            return None
        store = self.mall.store
        now, tick = int(store.wall_clock()), self.travel.clock()
        battle = xiaoye.battle_for_map(context['map_id'])
        open_this_week = week_start(now) == context['created'] and xiaoye.stage(battle, now)
        if not before_load:
            if open_this_week and tick < self.next_xiaoye_check:
                return None
            self.next_xiaoye_check = tick + 1
        try:
            with self.social.lock, transaction_lock(store):
                pending = store.state.travel['pending']
                if open_this_week:
                    if (not before_load and pending is None and context['phase'] == 'active'
                            and self.travel.scene is not None and xiaoye.stage(battle, now) == 4 + 3 * battle):
                        report = self.social.xiaoye_report(battle)
                        if (report.joined and report.family['id'] == context['xiaoye_family']
                                and (battle == xiaoye.PRIOR or context['map_id'] in report.moon)):
                            week, announced = self.xiaoye_announcements
                            if week != report.week:
                                announced = set()
                                self.xiaoye_announcements = report.week, announced
                            notices = []
                            map_id = context['map_id']
                            moon = ('moon', map_id)
                            if battle == xiaoye.PRIOR and map_id in report.moon:
                                if self.designer_instance == context['id'] and self.designer_logic == xiaoye.EVENTS[battle]:
                                    from intro_protocol import build_generic_event

                                    if not self.xiaoye_bloodmoon:
                                        notices.append(xiaoye.build_prior_weather(moon=True, transition=20))
                                        self.xiaoye_bloodmoon = True
                                    if moon not in announced:
                                        notices.append(build_generic_event(1, self.designer_logic, xiaoye.MOON_ACTIVATED))
                                if moon not in announced:
                                    notices.append(xiaoye.build_query(battle, report))
                                    announced.add(moon)
                            for area in xiaoye.routes(battle)[0][map_id]['areas']:
                                result = report.areas[area]
                                if result.owner is not None and area not in announced:
                                    notices.append(xiaoye.build_occupy_notice(area, result))
                                    announced.add(area)
                            return notices
                    else:
                        _, family, moon = self.social.xiaoye_status(battle)
                        if (family is not None and family['id'] == context['xiaoye_family']
                                and (battle == xiaoye.PRIOR or context['map_id'] in moon)):
                            return None
                store.assert_current_save()
                if pending is not None:
                    previous = pending.get('previous_instance')
                    return self.travel.cancel_pending(leave_instance=previous is not None and 'xiaoye_family' in previous)
                return self._leave(b'xiaoye-closed')
        except (OSError, ValueError) as error:
            self.emit('family_xiaoye_return_failed', actor=self.mall.actor, reason=str(error))
            return []

    def _feitian_team(self):
        from native_raid_team import RaidTeam

        team = self.team_provider() if self.team_provider else None
        if team is None or team.actor != self.mall.actor:
            return None
        identity, kind = team.own_membership() if isinstance(team, RaidTeam) else (team.team_id, team.team_type)
        return team if identity and kind == 2 else None

    def _enter_feitian(self, inner, request):
        from native_purchase_store import transaction_lock
        from native_raid_team import RaidTeam
        from native_system_chat import build_system_chat
        from native_travel_catalog import tables, transfer_location
        from npc_protocol import build_npc_function_response, build_npc_leave_talk

        npc, function = request['npc'], request['function_id']
        store = self.mall.store
        if self._seen(inner):
            return []
        try:
            if self.social is None or self.context or self.travel.scene is None or store.state.travel['pending']:
                raise ValueError('请在大世界地图加载完成后报名。')
            if not store.state.powers[0][0] or not feitian.MIN_LEVEL <= self.role['level'] <= feitian.MAX_LEVEL:
                raise ValueError('角色须在80至200级且存活才能进入非天之境。')
            if request['params'] or self.npcs.talking != npc:
                raise ValueError('请先与钟舒文交谈。')
            point = self.npcs.interaction_point(npc)
            entrance = feitian.ENTRANCES.get(self.npcs.map_id)
            if entrance is None or point is None or (point['template_id'], point['instance_id']) != (feitian.GUIDE, entrance[0]):
                raise ValueError('请靠近杭州或开封的报名 NPC 钟舒文。')
            with self.social.lock, transaction_lock(store):
                store.assert_current_save()
                team = self._feitian_team()
                if team is None:
                    raise ValueError('请先组建或加入团队。')
                opening, ended_instance = self.social.feitian_entry_status()
                if ended_instance is not None:
                    raise ValueError('本帮本周已通关非天之境，活动已结束。')
                if opening is None:
                    raise ValueError('请加入已开启非天之境的帮派。')
                instance, opened = opening
                if isinstance(team, RaidTeam) and team.registry.scene_population(feitian.MAP, instance) >= feitian.CAPACITY:
                    raise ValueError('本帮的非天之境已满。')
                target = transfer_location(tables()[1][feitian.ENTRY_TRANSFER])
                self.travel.location.update(self.travel.current_location())
                token, context = self._reservation(feitian.PLANE, target, inner)
                context.update(id=instance, created=opened, admission=token)
                ack = [build_npc_function_response(npc, function, error=0), build_npc_leave_talk(npc)]
                return self.travel.change_instance(target, context, token, ack)
        except (OSError, ValueError) as error:
            self.emit('family_feitian_entry_rejected', actor=self.mall.actor, reason=str(error))
            notice = '非天之境入场暂时无法保存。' if isinstance(error, OSError) else str(error)
            return [build_npc_function_response(npc, function, error=-1),
                    build_system_chat(notice, server_time=int(store.wall_clock()))]

    def expire_feitian(self, *, before_load=False):
        """Cancel pending entry or return admitted members when the event closes."""
        from intro_protocol import build_generic_event
        from native_purchase_store import transaction_lock
        from static.dungeons.designer_event_protocol import notify_section

        context = self.context
        if context is None or context['plane_id'] != feitian.PLANE:
            return None
        if not before_load:
            now = self.travel.clock()
            if now < self.next_feitian_check:
                return None
            self.next_feitian_check = now + 1
        store = self.mall.store
        try:
            with self.social.lock, transaction_lock(store):
                pending = store.state.travel['pending']
                opening, ended_instance = self.social.feitian_entry_status()
                if (opening == (context['id'], context['created'])
                        and (pending is None or self._feitian_team() is not None)):
                    return None
                store.assert_current_save()
                if pending is not None:
                    return self.travel.cancel_pending()
                announce = self.designer_instance == context['id']
                packets = self._leave(b'feitian-closed')
                if not announce:
                    return packets
                if ended_instance == context['id']:
                    return [notify_section(feitian.ENDED_SECTION, context['created']),
                            build_generic_event(1, feitian.EVENT, feitian.ENDED_CALLBACK), *packets]
                return [build_generic_event(1, feitian.EVENT, feitian.PAUSED_CALLBACK), *packets]
        except (OSError, ValueError) as error:
            self.emit('family_feitian_return_failed', actor=self.mall.actor, reason=str(error))
            return []

    def _leave_haihe_by_boat(self, inner, request):
        from native_purchase_store import transaction_lock
        from native_travel_catalog import tables, transfer_location
        from npc_protocol import build_npc_function_response, build_npc_leave_talk

        npc, function = request['npc'], request['function_id']
        store = self.mall.store
        if self._seen(inner, exiting=True):
            return []
        try:
            context = self.context
            if (self.social is None or context is None or context['plane_id'] != haihe.PLANE or context['phase'] != 'active'
                    or self.npcs.map_id != haihe.MAP or store.state.travel['pending'] or not store.state.powers[0][0]):
                raise ValueError('当前无法乘坐海河洲帮派船夫的船。')
            if request['params'] or self.npcs.talking != npc:
                raise ValueError('请先与帮派船夫交谈。')
            point = self.npcs.interaction_point(npc)
            if point is None or (point['template_id'], point['instance_id']) != (haihe.BOAT_TEMPLATE, haihe.BOAT_POINT):
                raise ValueError('请靠近海河洲的帮派船夫。')

            with self.social.lock, transaction_lock(store):
                store.assert_current_save()
                instance = context['id']
                battle = self.social.haihe_battle(instance)
                if battle is None or not haihe.cleared(battle[0], f'{instance:016x}', battle[1]):
                    raise ValueError('击败海河洲的全部首领后才可乘船。')
                target = transfer_location(tables()[1][haihe.BOAT_TRANSFERS[function]])
                self.travel.location.update(self.travel.current_location())
                return self._leave(inner, [build_npc_function_response(npc, function, error=0),
                                           build_npc_leave_talk(npc)], destination=target)
        except (OSError, ValueError) as error:
            self.emit('family_haihe_boat_rejected', actor=self.mall.actor, function=function, reason=str(error))
            return [build_npc_function_response(npc, function, error=-1)]

    def enter_offline(self,map_id,command_id):
        """Explicit local navigator action, distinct from a native NPC request."""
        if not self.expanded or not self.gameplay or type(command_id)is not str or not re.fullmatch('[0-9a-f]{32}',command_id):raise ValueError('Owned offline navigator command required')
        entry=self.catalog.resolve_map(map_id)
        from native_longshou_party import party_mode
        team=self.team_provider()if self.team_provider else None
        quote=self.catalog.quote_entry(self.role,entry['plane_id'],party_mode=party_mode(team,entry['plane_id']))
        if not quote['allowed']:raise ValueError('话本进入条件未满足：'+str(quote['blockers']))
        if self.context or self.mall.store.state.travel.get('pending'):raise ValueError('请先退出当前话本并等待加载完成')
        team=self.team_provider() if self.team_provider else None;packets=[]
        if entry['plane_type']!='E_PLANETYPE_SINGLE':
            if not team or team.actor!=self.mall.actor:raise ValueError('Owned local single-member team unavailable')
            def req(mid,body):return struct.pack('>IIIIQI',28+len(body),mid,0,0,self.mall.actor,mid)+body
            if not team.team_id:packets.extend(team.handle_request(0x23bd,req(0x23bd,b'\1')))
            if entry['plane_type'] in ('E_PLANETYPE_RAID','E_PLANETYPE_CT_OBSESSION') and team.team_type!=2:
                packets.extend(team.handle_request(0x235f,req(0x235f,struct.pack('>i',2))))
        token=b'offline-dungeon-enter:'+command_id.encode('ascii')
        packets.extend(self._enter(entry['plane_id'],token,[]))
        self.emit('offline_dungeon_navigation_enter',map_id=map_id,actor=self.mall.actor,command_id=command_id)
        return packets

    def leave_offline(self,command_id):
        if not self.expanded or not self.gameplay or type(command_id)is not str or not re.fullmatch('[0-9a-f]{32}',command_id):raise ValueError('Owned offline navigator command required')
        return self._leave(b'offline-dungeon-leave:'+command_id.encode('ascii'), voluntary=True)
    def handle_request(self,mid,inner):
        if self.expanded and self.gameplay and mid in (0x7d65,0x7d67,0x7d6d,0x7d72,0x7d89):
            from native_heart_sword_panel import handle_request
            return handle_request(self,mid,inner)
        if mid == 0xcdc:
            from native_yulingong_reward import handle_talk
            result = handle_talk(self, inner)
            if result is not None:
                return result
        if mid==ISLAND_TELEPORT_REQ and self.mall.store.state.story_opening.get('quest')==2639:
            return self._enter_tianwu_island(inner)
        if (mid in farm.REQUESTS or mid == farm.DETAIL_REQ) and self.social is not None:
            return self._family_crop_request(mid, inner)
        loot = self.manor_raid_loot.handle(mid, inner)
        if loot is not None:
            return loot
        if mid == manor_battle.ENTER_REQ and self.social is not None:
            return self._manor_entry(inner)
        if mid == league.ENTER_REQ and self.social is not None:
            return self._league_entry(inner)
        if mid == xiaoye.DAMAGE_REQ and self.social is not None:
            return self._xiaoye_damage_board(inner)
        if mid == xiaoye.MAP_REQ and self.social is not None:
            return self._xiaoye_map_population(inner)
        if mid == xiaoye.GATHER_REQ and self.social is not None:
            return self._xiaoye_gather(inner)
        if mid == xiaoye.REMIND_REQ and self.social is not None:
            return self._xiaoye_remind(inner)
        if mid in (xiaoye.ENTER_REQ, xiaoye.LEAVE_REQ) and self.social is not None:
            return self._xiaoye_request(mid, inner)
        if mid in (0x507a,0x507d) and (self.inspection or self.gameplay):
            from static.dungeons import fresh_records_protocol as records
            request=(records.decode_full_query if mid==0x507a else records.decode_member_query)(inner,self.mall.actor)
            # Current inspection has never run combat or created stage records.
            # Never let an empty query erase future nonzero progression.
            if not self.gameplay and (any(self.mall.store.state.travel.get('entries',{}).values()) or
                    self.mall.store.state.travel.get('dungeons',{}).get('records') or
                    self.context and any(self.context.get(k) for k in ('hp','dead','casts'))):
                self.emit('instance_record_query_deferred',mid=mid,reason='nonempty progress requires restored record backend')
                return []
            if mid==0x507a:
                if request['play_type']!=0:
                    self.emit('instance_record_query_deferred',mid=mid,reason='unrestored play type');return []
                self.emit('instance_fresh_record_reply',mid=mid,actor=self.mall.actor,records=0,progress='separate_offline_unlimited_runs' if self.gameplay else 'not_advanced')
                return [records.empty_full_response()]
            team=self.team_provider() if self.team_provider else None
            allowed_maps={e['map_id'] for e in self.catalog.all.data['entries']} if self.expanded else {10352,10353}
            if (request['map_id'] not in allowed_maps or request['members']!=(self.mall.actor,) or
                    request['team_server']!=0 or request['source'] not in (0,self.mall.actor) or
                    not team or not team.team_id or team.actor!=self.mall.actor or team.team_type!=2):
                self.emit('instance_record_query_deferred',mid=mid,reason='requires own audited single-member group')
                return []
            self.emit('instance_fresh_member_record_reply',actor=self.mall.actor,map_id=request['map_id'],record_id=0,stage=0)
            return [records.fresh_own_member_response(request['map_id'],self.mall.actor,request['source'],allowed_maps=allowed_maps)]
        if mid==0x507f:
            from static.dungeons.entry_protocol import decode_special_enter,special_enter_response
            from heart_sword_content import MAPS as HEART_SWORD_MAPS
            req=decode_special_enter(inner,self.mall.actor)
            heart_panel=self.expanded and req['map_id'] in HEART_SWORD_MAPS
            if not heart_panel and self._seen(inner):return []
            try:
                if req['play_type']!=0 or req['inviter']!=0:raise ValueError('Unaudited raid entry variant or inviter')
                if self.expanded:
                    if self.catalog.all.special_candidate(req['map_id'],play_type=req['play_type'],inviter=req['inviter']) is None:raise ValueError('No exact original UI entry for map')
                elif req['map_id'] not in (10352,10353):raise ValueError('Unaudited special instance map')
                team=self.team_provider() if self.team_provider else None
                if not team or not team.team_id or team.actor!=self.mall.actor or team.team_type!=2:
                    raise ValueError('Owned one-character group required')
                if not self.expanded and self.travel.location['map_id']!=10004:raise ValueError('Raid entry requires the original Yanyun NPC')
                templates=({r['npc_template_id'] for r in self.catalog.all.data['npc_routes'] if req['map_id'] in r['target_map_matches']} if self.expanded else {20110039})
                candidates=[p for p in self.npcs.points.values() if p['template_id'] in templates and self.npcs.interaction_point(p['actor']) is not None]
                # 原心剑面板不依赖开封新增的对话入口。
                if not candidates and not heart_panel:
                    raise ValueError('Raid entry NPC is not in native interaction range')
                if heart_panel:
                    if self.context and self.context['map_id']==req['map_id']:return []
                    # 原面板可重复发送相同报文；退出后按新挑战分配身份。
                    from uuid import uuid4
                    inner=b'heart-sword-panel:'+uuid4().bytes
                if self.npcs.position:self.travel.location.update(zip(('x','y','z','layer'),self.npcs.position))
                plan=self.catalog.resolve_map(req['map_id'])
                return self._enter(plan['plane_id'],inner,special_enter_response(req['map_id'],0))
            except ValueError as error:
                self.emit('instance_entry_rejected',mid=mid,error=str(error))
                return [special_enter_response(req['map_id'],-1,req['play_type'])]
        if mid==0x151a:
            from native_family import HOME_ROUTES
            from npc_protocol import decode_npc_function_request,build_npc_function_response,build_npc_leave_talk
            req=decode_npc_function_request(inner,self.mall.actor)
            from native_school_events import ENTRIES, handle as handle_school
            if req['function_id'] in ENTRIES:
                return handle_school(self, req)
            if req['function_id'] in (240096802, 240096900, 240097201):
                from story_school_powder import handle as handle_powder
                return handle_powder(self, req)
            if req['function_id']==1014037202:
                from story_wanxiang_visit import enter
                return enter(self,req)
            if req['function_id']==1014043301:
                from story_wanxiang_painting import enter
                return enter(self,req)
            if req['function_id']==1014064300:
                from story_wanxiang_debate import enter
                return enter(self,req)
            if req['function_id'] == feitian.ENTRY_FUNCTION:
                return self._enter_feitian(inner, req)
            if req['function_id'] in haihe.BOAT_TRANSFERS:
                return self._leave_haihe_by_boat(inner, req)
            if req['function_id'] == league.COACH_RETURN and self.social is not None:
                return self._leave_league_by_coach(inner, req)
            if req['function_id'] in HOME_ROUTES:
                return self._family_home_transport(inner, req, HOME_ROUTES[req['function_id']])
            from story_fanghua_items import EXCHANGES, exchange
            if req['function_id'] in EXCHANGES:
                return exchange(self,req)
            if req['function_id']==1011709807:
                from story_gaibang import give_taotao_bait
                return give_taotao_bait(self,req)
            if req['function_id'] in (1012006520,1011903107,1012002503):
                from story_opening import riddle_gift
                return riddle_gift(self,req)
            if req['function_id'] in (1012006800,1012006801,1012006802):
                from story_yihua import refill_remedy
                return refill_remedy(self,req)
            passage=QUEST_TRANSPORTS.get(req['function_id'])
            if req['function_id'] in (1011804801,1011804902,8000301) or (passage and self.mall.store.state.story_opening.get('quest') in passage[0]):
                from native_travel_catalog import tables,transfer_location
                npc,fn=req['npc'],req['function_id']
                point=self.npcs.interaction_point(npc)
                state=self.mall.store.state
                if passage:
                    stages,world,identity,_,transfer=passage
                else:
                    stages,world,identity,transfer={1011804801:((31228,),10007,(79,10118048),16107),
                        1011804902:((30630,),10007,(82,10118049),1031),8000301:((3628,),10009,(350,80003),1031)}[fn]
                if (not self.gameplay or req['params'] or self.npcs.talking!=npc or self.npcs.map_id!=world
                        or not point or (point['instance_id'],point['template_id'])!=identity
                        or state.story_opening.get('quest') not in stages or state.powers[0][0]<=0):
                    return [build_npc_function_response(npc,fn,error=-1)]
                packets=self.travel.story_transfer(transfer,transfer_location(tables()[1][transfer]))
                if not packets:return [build_npc_function_response(npc,fn,error=-1)]
                return [build_npc_function_response(npc,fn,error=0),build_npc_leave_talk(npc),*packets]
            if req['function_id']==1011806501:
                from story_zhenwu import start_cloud_flight
                return start_cloud_flight(self,req)
            if req['function_id']==2013010701:
                from story_shaolin_discipline import question_hunter
                return question_hunter(self,req)
            if req['function_id']==2013042006:
                from story_shaolin_hidden_dragon import reveal
                return reveal(self,req)
            if req['function_id']==2013045902:
                from story_shaolin_mountain import report
                return report(self,req)
            if req['function_id']==1010888600:
                from story_qinchuan_lake import acknowledge
                return acknowledge(self,req)
            if req['function_id'] in (2024008203,2024008204):
                from story_qin_youth import choose
                return choose(self,req)
            if req['function_id'] in (2022011200,2022011201):
                from story_tianlei_search import choose
                return choose(self,req)
            if req['function_id'] in (2022005401,2022005502,2022005601,2022005702,2022005801,2022011100,2022011101):
                from story_tianlei_inquiry import answer
                return answer(self,req)
            if req['function_id'] in (2022004602,2022004604,2022004605):
                from story_tianlei_night_raid import answer
                return answer(self,req)
            if req['function_id'] in (2022010401,2022010403,2022010404,2022010501,2022010502,2022010503):
                from story_tianlei_double import interact
                return interact(self,req)
            if req['function_id'] in (2013045701,2013045800,2013044602):
                from story_shaolin_visitors import interact
                return interact(self,req)
            if 2013004900<=req['function_id']<=2013004923:
                from story_shaolin_cave import answer
                return answer(self,req)
            if req['function_id'] in (1012307802,1012301002):
                from story_shendao_fengyu import guide_function
                return guide_function(self,req)
            if req['function_id'] in (1010206400,1010201401):
                from story_horse_chase import rider_function
                return rider_function(self,req)
            from story_xuhai_tokens import STORY_GIFTS, gift, leave_by_vendor
            if req['function_id'] in STORY_GIFTS:
                return gift(self,req)
            if req['function_id']==1010919100:
                return leave_by_vendor(self,req)
            if req['function_id']==1010913601 and self.npcs.map_id==11311:
                from story_xuhai_cangyue import ready_to_race
                return ready_to_race(self,req)
            if req['function_id'] in STORY_DIALOGUE_ENTRIES or req['function_id']==1011201001:
                npc=req['npc']
                packets=[]
                fn=req['function_id']
                allowed=ZHUXIAN_STAGES if fn==1011201001 else (STORY_DIALOGUE_ENTRIES[fn],)
                if (not req['params'] and self.npcs.talking==npc
                        and self.mall.store.state.story_opening.get('quest') in allowed):
                    packets=self.enter_story_scene(npc_function=req['function_id'])
                return [build_npc_function_response(npc,req['function_id'],error=0),build_npc_leave_talk(npc),*packets] if packets else [
                    build_npc_function_response(npc,req['function_id'],error=-1)]
            if req['function_id'] in (1010450403,2010455001):
                from story_hangzhou import sword_function
                return sword_function(self,req)
            if req['function_id'] in (1010415500,1012000900):
                from native_travel_catalog import tables,transfer_location
                state=self.mall.store.state
                point=self.npcs.interaction_point(req['npc'])
                # 原功能事件组114与415均调用41(TransferId)。
                stage,world,template,slot,transfer=((5661,10010,10104155,14343,200) if req['function_id']==1010415500
                                                   else (35061,10031,10120009,68,1000407))
                if (req['params'] or state.story_opening.get('quest')!=stage or self.context
                        or stage==35061 and state.story_opening['bits']
                        or state.travel['pending'] or state.powers[0][0]<=0 or self.npcs.map_id!=world
                        or self.npcs.talking!=req['npc'] or not point
                        or (point['template_id'],point['instance_id'])!=(template,slot)):
                    return [build_npc_function_response(req['npc'],req['function_id'],error=-1)]
                target=transfer_location(tables()[1][transfer])
                return [build_npc_function_response(req['npc'],req['function_id'],error=0),
                        build_npc_leave_talk(req['npc']),*self.travel.story_transfer(transfer,target)]
            if req['function_id']==1010100701:
                if self._seen(inner):return []
                point=self.npcs.interaction_point(req['npc'])
                state=self.mall.store.state
                if (not self.gameplay or req['params'] or state.story_opening.get('quest')!=2 or state.story_opening['bits'] or self.context
                        or state.travel['pending'] or state.powers[0][0]<=0
                        or self.npcs.map_id!=10001 or self.npcs.talking!=req['npc']
                        or not point or (point['template_id'],point['instance_id'])!=(10101007,117)):
                    return [build_npc_function_response(req['npc'],req['function_id'],error=-1)]
                # NpcFuncEventGroup 7 → Plane 10101 / Transfer 10101002.
                target=dict(map_id=10042,x=277413,y=358758,z=0,layer=0,direction=0.)
                self.travel.location.update(zip(('x','y','z','layer'),self.npcs.position))
                token,context=self._reservation(10101,target,inner)
                ack=[build_npc_function_response(req['npc'],req['function_id'],error=0),build_npc_leave_talk(req['npc'])]
                return self.travel.change_instance(target,context,token,ack)
            if self.expanded:
                point=self.npcs.by_actor.get(req['npc'])
                if point and 'heart_sword_map' in point:
                    from native_dungeon_heart_sword_guide import enter_from_kaifeng
                    return enter_from_kaifeng(self,point,req)
                route=self.catalog.all.npc_action(point['template_id'],req['function_id']) if point else None
                if not route or route['function_type']!=153:return None
            elif req['function_id'] not in (1010554305,1010554308,1010554311,1010554314):return None
            if self._seen(inner):return []
            try:
                if req['params']:raise ValueError('Unrestored additional NPC entry parameters')
                plane=self._npc_plane(req['npc'],req['function_id'])
                ack=[build_npc_function_response(req['npc'],req['function_id'],error=0),build_npc_leave_talk(req['npc'])]
                return self._enter(plane,inner,ack)
            except ValueError as error:
                self.emit('instance_entry_rejected',mid=mid,error=str(error))
                return [build_npc_function_response(req['npc'],req['function_id'],error=-1)]
        if mid==0x3f4:
            req=decode_enter_plane(inner,self.mall.actor)
            if self._seen(inner):return []
            try:return self._enter(req['plane_id'],inner,response(0x3f5,0))
            except ValueError as error:
                self.emit('instance_entry_rejected',mid=mid,error=str(error));return [response(0x3f5,-1)]
        if mid==0xcc8:
            req=decode_enter_by_npc(inner,self.mall.actor)
            if self._seen(inner):return []
            try:return self._enter(self._npc_plane(req['npc'],req['function_id']),inner,response(0xcc7,0))
            except ValueError as error:
                self.emit('instance_entry_rejected',mid=mid,error=str(error));return [response(0xcc7,-1)]
        if mid==0x4e2f:
            decode_return(inner,self.mall.actor)
            if self.context and 'drunk_visit' in self.context:return [return_response(-1)]
            if self._seen(inner,exiting=True):return []
            try:return self._leave(inner,[return_response(0)],voluntary=True)
            except ValueError as error:
                self.emit('instance_exit_rejected',mid=mid,error=str(error));return [return_response(-1)]
        if mid==0x5079:
            from static.dungeons.designer_event_protocol import decode_loadpro_exit
            decode_loadpro_exit(inner,self.mall.actor)
            if self._seen(inner,exiting=True):return []
            if self.context is None or 'drunk_visit' in self.context:return []
            return self._leave(inner, voluntary=True)
        if mid==0xcab and self.context:
            req=decode_waypoint_instance(inner,self.mall.actor,leave=True)
            if 'drunk_visit' in self.context or req['target_map_id'] not in (0,self.context['origin']['map_id']):return []
            return self._leave(inner, voluntary=True)
        return None

    def scene_loaded(self,map_id):
        from native_world_npcs import initial_camp_info

        packets = self.poll_family_farm() if map_id == farm.MAP else []
        context = self.context
        # 重复D47保留当前战斗阵营；新场景、实例、完成及退出仍初始化。
        camp_scope = ((self.npcs.scene,map_id,context['id'])
                      if context and context['map_id']==map_id and context['phase']=='active' else None)
        camp_packets = ([] if camp_scope is not None and camp_scope==self.camp_scope
                        else [initial_camp_info()])
        self.camp_scope = camp_scope
        if context:
            league_match = 'league_match' in context and (map_id, context['phase']) == (league.MAP, 'active')
            manor_match = 'manor_match' in context and (map_id, context['phase']) == (context['map_id'], 'active')
            combat = ('family-league-pvp' if league_match else 'family-manor-pvp' if manor_match
                      else 'offline-dungeon-combat-v1' if self.gameplay else 'not_enabled')
            self.emit('instance_scene_ready',actor=self.mall.actor,map_id=map_id,instance=context['id'],
                inspection=self.inspection,combat=combat,rewards='offline-dungeon-combat-v1' if self.gameplay else 'not_enabled')
            if manor_match:
                if self.designer_instance == context['id']:
                    return []
                from intro_protocol import build_generic_event
                from static.dungeons.designer_event_protocol import actor_membership
                import family_manor

                now = int(self.mall.store.wall_clock())
                side = manor_battle.CombatSide.from_context(context)
                kind = manor_raid.KIND if side.raid else manor_bids.SITE_TYPES[family_manor.sites()[side.site]['kind']]
                entrant = self.social.manor_entrant(side.site, kind, now)
                if entrant is None or entrant[0] != side:
                    return []
                event = manor_raid.EVENT if side.raid else manor_battle.EVENT
                self.designer_instance, self.designer_logic = side.instance, event
                self.manor_event_tick = now
                overview = self.social.family_manor_info(family_manor.INFO_REQ, site=side.site)
                if side.raid:
                    self.manor_event_panel = manor_raid.panel(side, entrant[1], entrant[2])
                    self.manor_short_since = (0, 0)
                    defeated = raid_guards.killed(manor_guards.totals(side.instance, side.pair, entrant[1]))
                    self.manor_raid_guard_kills = defeated
                    callbacks = (manor_raid.START_TIMER, manor_raid.SIDE_HELP[side.side-1], manor_raid.SHOW_BOARD,
                                 *raid_guards.notices(-1, defeated))
                    return [overview, self.manor_event_panel, actor_membership(self.mall.actor, event),
                            *(build_generic_event(1, event, callback) for callback in callbacks)]
                self.manor_commander_defeats = manor_battle.commander_defeats(side, entrant[1], now)
                self.manor_event_panel = manor_battle.build_panel(
                    side, entrant[1], now, self.mall.store.state.social['manor_revive_at'])
                return [overview, self.manor_event_panel, actor_membership(self.mall.actor, manor_battle.EVENT),
                        build_generic_event(1, manor_battle.EVENT, manor_battle.SHOW_RULES),
                        build_generic_event(1, manor_battle.EVENT, manor_battle.SHOW_BOARD)]
            if league_match:
                if self.designer_instance == context['id']:
                    return []
                from intro_protocol import build_generic_event
                from static.dungeons.designer_event_protocol import actor_membership
                from family_league_cannons import supply
                from family_league_rewards import result_notices
                from family_league_shades import arrival_notices
                import family_league_siege as siege

                now = int(self.mall.store.wall_clock())
                self.designer_instance, self.designer_logic = context['id'], league.EVENT
                self.league_event_tick = now
                callbacks = [league.SHOW_BASES, league.SHOW_TIMER]
                battle = self.social.league_battle(context['id'])
                match = context['league_match']
                round_no = match.get('round', 1)
                bye = not match['pair'][1]
                self.league_event_phase = league.battle_clock(context['created'], now, battle[1], round_no=round_no,
                                                             bye=bye)[0]
                self.league_cannon_batch = -1
                cannon_points = ()
                if self.league_event_phase == 2:
                    callbacks.append(league.START_NOTICE)
                    callbacks.extend(arrival_notices(context['created'], round_no, now, None, battle[1]))
                    if siege.arriving(context['created'], round_no, now, None, battle[1]):
                        callbacks.append(siege.ARRIVAL_NOTICE)
                    with self.social.lock:
                        stock = supply(self.social, context, now)
                        cannon_points = frozenset(stock.placed)
                        self.league_cannon_batch = stock.batch
                elif self.league_event_phase == 3:
                    callbacks.append(league.RETURN_NOTICE)
                    if bye:
                        callbacks.append(league.BYE_NOTICE)
                    callbacks.extend(result_notices(self.mall.actor, match, battle))
                return [league.build_event(context['created'], now, battle, round_no=round_no,
                                           cannon_points=cannon_points, bye=bye),
                        actor_membership(self.mall.actor, league.EVENT),
                        *(build_generic_event(1, league.EVENT, callback) for callback in callbacks)]
            if 'xiaoye_family' in context and context['map_id'] == map_id and context['phase'] == 'active':
                if self.designer_instance == context['id']:
                    return camp_packets
                from actor_activity_state import DAY
                from intro_protocol import build_generic_event
                from static.dungeons.designer_event_protocol import fresh_full_data, actor_membership

                battle = xiaoye.battle_for_map(map_id)
                event = xiaoye.EVENTS[battle]
                opened = context['created'] + 2 * DAY + xiaoye.WINDOWS[battle][0]
                if battle == xiaoye.PRIOR:
                    _, _, moon = self.social.xiaoye_status(battle)
                    if map_id in moon:
                        packets.append(xiaoye.build_prior_weather(moon=True, transition=0))
                        self.xiaoye_bloodmoon = True
                self.designer_instance, self.designer_logic = context['id'], event
                return [*camp_packets, fresh_full_data(event, opened), actor_membership(self.mall.actor, event),
                        *(build_generic_event(1, event, callback) for callback in xiaoye.SCENE_ENTER[battle]), *packets]
            if (context['plane_id'], map_id, context['phase']) == (feitian.PLANE, feitian.MAP, 'active'):
                if self.designer_instance == context['id']:
                    return []
                from static.dungeons.designer_event_protocol import fresh_full_data, actor_membership

                self.designer_instance, self.designer_logic = context['id'], feitian.EVENT
                return [fresh_full_data(feitian.EVENT, context['created']), actor_membership(self.mall.actor, feitian.EVENT)]
            from native_tongxin_ceremony import PLANE as TONGXIN_PLANE
            if (context['plane_id'], map_id, context['phase']) == (TONGXIN_PLANE, TONGXIN_PLANE, 'active'):
                if self.designer_instance == context['id']:
                    return []
                from native_tongxin_protocol import EVENT
                from static.dungeons.designer_event_protocol import actor_membership, fresh_full_data, notify_section

                self.designer_instance, self.designer_logic = context['id'], EVENT
                opened = context['created']
                return [fresh_full_data(EVENT, opened), actor_membership(self.mall.actor, EVENT), notify_section(1, opened)]
            if context['plane_id'] == haihe.PLANE and map_id == haihe.MAP and context['phase'] == 'active':
                if self.designer_instance == context['id']:
                    return []
                from intro_protocol import build_generic_event
                from static.dungeons.designer_event_protocol import full_data, actor_membership

                self.designer_instance, self.designer_logic = context['id'], haihe.EVENT
                opened = context['created']
                values = [0] * 32
                values[haihe.COUNTDOWN_SLOT - 1] = haihe.seconds_left(opened, self.mall.store.wall_clock())
                return [full_data(haihe.EVENT, opened, event_ints=values), actor_membership(self.mall.actor, haihe.EVENT),
                        build_generic_event(1, haihe.EVENT, haihe.START_COUNTDOWN)]
            # The original full-data event precedes ACTOR_JOIN. Only initialize
            # a genuinely untouched inspection instance: stage selection and
            # objective completion require their actual original triggers.
            from native_instance_events import SUPPORTED,logic_id
            if self.expanded:
                from native_all_instance_events import bindings,logic_id
                SUPPORTED=bindings()
            from story_places import SCENES
            spec=SCENES.get(map_id)
            story=spec.event if spec and spec.plane==context['plane_id'] else None
            from native_school_events import PLANES, MAPS
            if context['plane_id'] in PLANES and MAPS[PLANES[context['plane_id']]] == map_id:
                story=PLANES[context['plane_id']]
            if ((story or (self.inspection or self.gameplay) and map_id in SUPPORTED and logic_id(map_id) is not None)
                    and map_id==context['map_id']
                    and context['phase']=='active' and not context['hp']
                    and not context['dead'] and not context['casts']
                    and self.designer_instance!=context['id']):
                from static.dungeons.designer_event_protocol import fresh_full_data,actor_membership
                event=story or logic_id(map_id)
                packets.extend([fresh_full_data(event,context['created']),actor_membership(self.mall.actor,event)])
                self.designer_instance=context['id']
                self.designer_logic=event
                self.emit('instance_designer_initialized',instance=context['id'],logic_id=event,
                    progress='fresh_zero',objectives='not_advanced')
        # Clear temporary instance reputation on return, regardless of whether
        # the destination currently has a restored service-NPC manifest.
        return [*camp_packets,*packets]
