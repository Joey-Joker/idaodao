"""Original-map service NPCs, bounded visibility and native basic interaction."""
import hashlib,json,math,time,uuid
from pathlib import Path
from npc_protocol import (NpcSpawn,build_npc_spawn,build_npc_leave,build_npc_turn,
                          decode_npc_talk_request,build_npc_talk_response,build_npc_leave_talk)
HERE=Path(__file__).resolve().parent
ROOT=HERE/'static/npc'
VIEW_RADIUS=20000
MAX_VISIBLE=64
# Explicit local policy for reconstructed noncombat service actors. These are
# original named resources, not recovered per-instance server battle settings.
SERVICE_CAMP=10 # FORCE_wildness: original friendly wilderness camp
SERVICE_NATURE=5 # MOLD_neutral: original action table permits conversation

def initial_camp_info():
    from camp_protocol import build_camp_info
    resources=json.loads((ROOT/'original_camp_resources.json').read_text(encoding='utf-8'))
    camps={int(r['id']):r for r in resources['prestige_camps']}
    nature=next(r for r in resources['camp_actions'] if int(r['m_dwID'])==SERVICE_NATURE)
    if camps[SERVICE_CAMP]['idName']!='FORCE_wildness' or nature['m_dwIDName']!='MOLD_neutral':
        raise ValueError('Original service camp resources changed')
    if any(v!='E_CA_TALK' for k,v in nature.items() if k not in ('m_dwID','m_dwIDName')):
        raise ValueError('Original service nature actions changed')
    # New local-session default: zero prestige and no declared hostilities.
    # Do not manufacture friendly reputation values or alter the native matrix.
    return build_camp_info([0]*256,bytes(32),required_camp_ids=camps)

def npc_actor_id(map_id,instance_id):
    key=f'original-service-npc:{map_id}:{instance_id}'.encode('ascii')
    return (2<<48)|int.from_bytes(hashlib.sha256(key).digest()[:6],'big')

class WorldNpcs:
    def __init__(self,role,terrain,emit,*,manifest=None,functions=None,clock=time.monotonic,expanded=False):
        self.owner=role['actor_id'];self.role=role;self.terrain=terrain;self.emit=emit;self.clock=clock
        self.force_assignment_visible=None
        self.deer_remedy_option=None
        self.family_wine=None
        self.haihe_shipyard_access=None
        self.tongxin_entry = None
        self.child_adoption_available = None
        self.achievement_talk = None
        self.story_quest_status = None
        self.story_stage=None
        self.expanded=expanded
        self.resource=manifest or json.loads((ROOT/'jiuhua_world_npcs.json').read_text(encoding='utf-8'))
        self.functions=functions or json.loads((ROOT/'npc_service_functions.json').read_text(encoding='utf-8'))
        self.catalog={self.resource['map_id']:(self.resource,self.functions)}
        if manifest is None:
            folder=HERE/'static/dungeons'
            for region in ('jiangnan','yanyun'):
                entry=folder/(region+'_entry_world_npcs.json');bindings=folder/(region+'_entry_functions.json')
                if entry.exists() and bindings.exists():
                    extra=json.loads(entry.read_text(encoding='utf-8'));extra_functions=json.loads(bindings.read_text(encoding='utf-8'))
                    self.catalog[extra['map_id']]=(extra,extra_functions)
        if expanded:
            from native_dungeon_entry_npcs import merge_expanded_world_catalog
            self.catalog=merge_expanded_world_catalog(self.catalog)
        if manifest is None:
            from native_yanwu import merge_world_catalog
            self.catalog=merge_world_catalog(self.catalog)
            from force_ordinary_npcs import merge_world_catalog as merge_force
            self.catalog=merge_force(self.catalog)
            from housing_deed_exchange import add_world_npcs as add_house_deed_npcs
            self.catalog=add_house_deed_npcs(self.catalog)
            from gift_targeted_npc_rules import worlds as npc_gift_worlds
            from static.dungeons.build_all_entry_world import merge_world_catalog as merge_npc_gift_worlds
            self.catalog=merge_npc_gift_worlds(self.catalog,npc_gift_worlds())
            from rare_merchant_rules import worlds as rare_merchant_worlds
            self.catalog=merge_npc_gift_worlds(self.catalog,rare_merchant_worlds())
            from housing_land_directory import add_world_npcs as add_land_auction_npcs
            self.catalog=add_land_auction_npcs(self.catalog)
            from native_ship_refit import add_world_npcs as add_shipyard_npcs
            self.catalog=add_shipyard_npcs(self.catalog)
            from native_sailing_access import add_world_npcs as add_sailing_port_npcs
            self.catalog=add_sailing_port_npcs(self.catalog)
            from native_tongxin_ceremony import CARVE_MENU, CARVE_NPC, GUIDE_MAP, GUIDE_NPC, PLANE
            from static.dungeons.build_all_entry_world import merge_world_catalog

            # The original public and ceremony DesignerStats use distinct templates at instance 4.
            worlds = {}
            for mid, template, roots in ((GUIDE_MAP, GUIDE_NPC, []), (PLANE, CARVE_NPC, [CARVE_MENU])):
                point = dict(instance_id=4, template_id=template, position=dict(x=49852, y=47387))
                definition = dict(id=template, name='楚洛书', type=1, level=120, avatar_id=160032520, selectable=1)
                key = str(template)
                worlds[mid] = (dict(map_id=mid, npcs=[point], definitions={key: definition}),
                               dict(npcs={key: dict(unconditional_roots=roots)}))
            adoption_template = 20300025
            adoption_point = dict(instance_id=5213, template_id=adoption_template,
                                  position=dict(x=256487, y=97679, z=3834),
                                  fixed_height=True, fixed_height_z_factor=2, view_radius=30000)
            adoption_definition = dict(id=adoption_template, name='教养嬷嬷', type=1, level=50,
                                       avatar_id=90001481, selectable=1)
            worlds[10012] = (dict(map_id=10012, npcs=[adoption_point],
                                  definitions={str(adoption_template): adoption_definition}),
                             dict(npcs={}))
            if expanded:
                from native_dungeon_heart_sword_guide import add_kaifeng_entries
                add_kaifeng_entries(worlds[10012][0])
            # 薛无泪的「衍武」「照性」由客户端从 NpcFuncEntryTable 读取，补发会重复。
            for mid, instance, x, y, direction in ((10010, 14421, 174582, 74247, 316),
                                                    (10012, 5406, 240399, 177191, 0)):
                manifest, _ = worlds.setdefault(mid, (dict(map_id=mid, npcs=[], definitions={}), dict(npcs={})))
                manifest['npcs'].append(dict(instance_id=instance, template_id=2338026,
                                             position=dict(x=x, y=y), heading=math.radians(direction)))
                manifest['definitions']['2338026'] = dict(id=2338026, name='薛无泪', type=1, level=100,
                                                         avatar_id=770001462, selectable=1)
            self.catalog.update(merge_world_catalog({mid: self.catalog[mid] for mid in worlds if mid in self.catalog}, worlds))
            from achievement_visits import merge as merge_achievement_visits
            self.catalog=merge_achievement_visits(self.catalog)
        self._select_resource(self.resource['map_id'])
        self.reset()

    def bind_family_wine(self,service):
        from family_wine_rewards import resources
        data=resources()[3]
        row=data['attendant']
        map_id=data['cellar_region']['map_id']
        manifest,_=self.catalog.setdefault(map_id,(dict(map_id=map_id,npcs=[],definitions={}),dict(npcs={})))
        manifest['npcs'].append(dict(row,family_wine_attendant=True))
        manifest['definitions'][str(row['template_id'])]=row['definition']
        self.family_wine=service

    def bind_family_warehouse(self):
        from static.dungeons.build_all_entry_world import merge_world_catalog

        # Original DesignerStats MonsterPoint and NpcFuncTreeCfg (type 111).
        rows = ((10010, 12003, 10104557, '黎小璐', 90001937, 215132, 119942, 1010455700),
                (10012, 590, 10104558, '雅馨管家', 90002836, 252401, 86981, 1010455800))
        worlds = {}
        for map_id, instance, template, name, avatar, x, y, root in rows:
            point = dict(instance_id=instance, template_id=template, position=dict(x=x, y=y))
            definition = dict(id=template, name=name, type=1, level=50, avatar_id=avatar, selectable=1)
            worlds[map_id] = (dict(map_id=map_id, npcs=[point], definitions={str(template): definition}),
                              dict(npcs={str(template): dict(unconditional_roots=[root])}))
        self.catalog = merge_world_catalog(self.catalog, worlds)

    def bind_family_resource_donation(self):
        from family_resource_donation import NPC_POINTS, NPC_TEMPLATE
        from static.dungeons.build_all_entry_world import merge_world_catalog

        template = NPC_TEMPLATE
        definition = dict(id=template, name='帮派资源管理员', type=1, level=100, avatar_id=90002864, selectable=1)
        worlds = {}
        for (map_id, instance), (x, y) in NPC_POINTS.items():
            point = dict(instance_id=instance, template_id=template, position=dict(x=x, y=y))
            worlds[map_id] = (dict(map_id=map_id, npcs=[point], definitions={str(template): definition}), dict(npcs={}))
        self.catalog = merge_world_catalog(self.catalog, worlds)

    def bind_family_foresters(self):
        import family_farm as farm
        from static.dungeons.build_all_entry_world import merge_world_catalog

        template = str(farm.FORESTER_TEMPLATE)
        definition = dict(id=farm.FORESTER_TEMPLATE, name='驻地守林人', type=1, level=50, avatar_id=90001645, selectable=1)
        points = [dict(instance_id=instance, template_id=farm.FORESTER_TEMPLATE, position=dict(x=x, y=y))
                  for instance, x, y in farm.FORESTER_POINTS]
        self.catalog = merge_world_catalog(self.catalog, {
            farm.MAP: (dict(map_id=farm.MAP, npcs=points, definitions={template: definition}),
                       dict(npcs={template: dict(unconditional_roots=[farm.FORESTER_MENU])})),
        })

    def bind_haihe_boat(self, ready):
        import family_haihe as haihe

        definition = dict(id=haihe.BOAT_TEMPLATE, name='帮派船夫', type=1, level=20, avatar_id=90001628, selectable=1)
        manifest, _ = self.catalog.setdefault(haihe.MAP, (dict(map_id=haihe.MAP, npcs=[], definitions={}), dict(npcs={})))
        manifest['npcs'].append(dict(instance_id=haihe.BOAT_POINT, template_id=haihe.BOAT_TEMPLATE,
                                     position=dict(x=94676, y=167130), heading=math.radians(150), haihe_boat=True))
        template = str(haihe.BOAT_TEMPLATE)
        manifest['definitions'][template] = definition
        # 船夫及车夫的静态根由客户端 NpcFuncEntryTable 读取。
        self.haihe_boat_ready = ready

    def bind_family_union_official(self):
        from family_union import CITY, OFFICIAL_POINT, OFFICIAL_ROOT, OFFICIAL_TEMPLATE
        from static.dungeons.build_all_entry_world import merge_world_catalog

        template = str(OFFICIAL_TEMPLATE)
        point = dict(instance_id=OFFICIAL_POINT, template_id=OFFICIAL_TEMPLATE, position=dict(x=214587, y=135526))
        definition = dict(id=OFFICIAL_TEMPLATE, name='天波府执事', type=1, level=25, avatar_id=90002511, selectable=1)
        self.catalog = merge_world_catalog(self.catalog, {
            CITY: (dict(map_id=CITY, npcs=[point], definitions={template: definition}),
                   dict(npcs={template: dict(unconditional_roots=[OFFICIAL_ROOT])}))
        })

    def bind_league_coaches(self):
        import family_league as league
        from static.dungeons.build_all_entry_world import merge_world_catalog

        template = str(league.COACH)
        definition = dict(id=league.COACH, name='帮派车夫', type=1, level=65, avatar_id=90001628, selectable=1)
        points = [dict(instance_id=instance, template_id=league.COACH, position=dict(x=x, y=y))
                  for instance, x, y in league.COACH_POINTS]
        self.catalog = merge_world_catalog(self.catalog, {
            league.MAP: (dict(map_id=league.MAP, npcs=points, definitions={template: definition}),
                         dict(npcs={template: dict(unconditional_roots=[league.COACH_RETURN])}))
        })

    def bind_feitian_guides(self):
        from family_feitian import ENTRANCES, GUIDE, GUIDE_MENU, MAX_LEVEL, MIN_LEVEL
        from static.dungeons.build_all_entry_world import merge_world_catalog

        definition = dict(id=GUIDE, name='钟舒文', type=1, level=120, avatar_id=90002528, selectable=1)
        roots = [GUIDE_MENU] if MIN_LEVEL <= self.role['level'] <= MAX_LEVEL else []
        worlds = {}
        for map_id, (point, x, y, heading) in ENTRANCES.items():
            placed = dict(instance_id=point, template_id=GUIDE, position=dict(x=x, y=y), heading=math.radians(heading))
            worlds[map_id] = (dict(map_id=map_id, npcs=[placed], definitions={str(GUIDE): definition}),
                              dict(npcs={str(GUIDE): dict(unconditional_roots=roots)}))
        self.catalog = merge_world_catalog(self.catalog, worlds)

    def bind_family_transport(self, available, member):
        from native_family import HOME_MAP, HOME_TRANSPORTS

        manifest, _ = self.catalog.setdefault(HOME_MAP, (dict(map_id=HOME_MAP, npcs=[], definitions={}), dict(npcs={})))
        for template, point, x, y, degrees, _ in HOME_TRANSPORTS:
            manifest['npcs'].append(dict(instance_id=point, template_id=template, position=dict(x=x, y=y),
                                         heading=math.radians(degrees), home_transporter=True))
            manifest['definitions'][str(template)] = dict(id=template, name='帮派车夫', type=1, level=65,
                                                           avatar_id=90001628, selectable=1)
        self.home_transport_available = available
        self.home_transport_member = member

    def bind_story(self,career,stage_provider,progress_provider=None,wanxiang_progress=None,quest_status=None,modern_progress=None,school_state=None):
        self.story_stage=stage_provider
        self.story_progress=progress_provider
        self.wanxiang_progress=wanxiang_progress
        self.modern_progress=modern_progress
        self.story_quest_status=quest_status
        from story_opening import add_jiuhua_points, add_school_points, SCHOOLS
        add_jiuhua_points(self.catalog[10001][0])
        for mid in (10043,10044):
            self.catalog.setdefault(mid,(dict(map_id=mid,npcs=[],definitions={}),dict(npcs={})))
        water, _ = self.catalog.setdefault(10041, (dict(map_id=10041, npcs=[], definitions={}), dict(npcs={})))
        for instance, tid, avatar, x, y in ((238,10101031,90001738,270473,328515),
                                            (237,10101018,90001736,271317,315263)):
            water['npcs'].append(dict(instance_id=instance,template_id=tid,position=dict(x=x,y=y),story_stage=4))
            water['definitions'][str(tid)]=dict(id=tid,name='家仆',type=1,level=5,avatar_id=avatar,selectable=1)
        temple,_ = self.catalog.setdefault(10045,(dict(map_id=10045,npcs=[],definitions={}),dict(npcs={})))
        temple['npcs'].append(dict(instance_id=211,template_id=10101041,position=dict(x=299432,y=262933),story_stage=10))
        temple['definitions']['10101041']=dict(id=10101041,name='燕南飞',type=1,level=120,avatar_id=90001952,selectable=1)
        # 云城剧情位面复用雪衣母图的 DesignerStats 点位。
        cloud, _ = self.catalog.setdefault(13950, (dict(map_id=13950, npcs=[], definitions={}), dict(npcs={})))
        cloud['npcs'].append(dict(instance_id=40,template_id=10160046,position=dict(x=131898,y=283434),story_stage=16819))
        cloud['definitions']['10160046']=dict(id=10160046,name='风妪',type=1,level=30,avatar_id=160032781,selectable=1)
        cloud['npcs'].append(dict(instance_id=30,template_id=10160035,position=dict(x=175371,y=283446),story_stage=16819))
        cloud['definitions']['10160035']=dict(id=10160035,name='薛无眉',type=1,level=30,avatar_id=160032606,selectable=1)
        for instance, tid, name, avatar, x, y in ((29,10160034,'薛杏',160000045,138058,273885),
                                                  (45,10160010,'薛桃',160000043,163943,269250)):
            cloud['npcs'].append(dict(instance_id=instance,template_id=tid,position=dict(x=x,y=y)))
            cloud['definitions'][str(tid)]=dict(id=tid,name=name,type=1,level=10,avatar_id=avatar,selectable=1)
        from xinfa_tengxin_intro import add_npcs as add_tengxin_intro_npc
        add_tengxin_intro_npc(self.catalog)
        if career in SCHOOLS:
            add_school_points(self.catalog,SCHOOLS[career])
            if school_state and career in (6, 10):
                from native_school_events import add_points, available
                add_points(self.catalog, career)
                self.school_visible = lambda plot: available(school_state(), career, plot)
            if career in (2,4):
                from story_meditation_branch import add_npcs as add_meditation_npcs
                add_meditation_npcs(self.catalog)
            from story_wanxiang_main import add_npcs
            add_npcs(self.catalog)
            from story_modern_entry import add_npcs as add_modern_npcs
            add_modern_npcs(self.catalog)
        elif career==11:
            from story_cloud_village import add_npcs as add_village_npcs
            add_village_npcs(self.catalog)
            manifest,_=self.catalog.setdefault(10038,(dict(map_id=10038,npcs=[],definitions={}),dict(npcs={})))
            manifest['npcs'].append(dict(instance_id=249,template_id=10160048,position=dict(x=321548,y=267092),story_stage=2665))
            manifest['definitions']['10160048']=dict(id=10160048,name='信娘',type=1,level=10,avatar_id=90001329,selectable=1)
            manifest['npcs'].append(dict(instance_id=250,template_id=10160051,position=dict(x=321549,y=266992),story_stage=2666))
            manifest['definitions']['10160051']=dict(id=10160051,name='咒哥',type=1,level=10,avatar_id=90001330,selectable=1)
            lesson,_=self.catalog.setdefault(13952,(dict(map_id=13952,npcs=[],definitions={}),dict(npcs={})))
            for slot,tid,x,y,direction in ((2,10160049,321549,267092,135),(3,10160052,321550,266993,135),
                                           (4,10160050,299543,280333,227),(5,10160053,299669,280359,234)):
                source=manifest['definitions']['10160048' if slot in (2,4) else '10160051']
                lesson['definitions'][str(tid)]=dict(source,id=tid)
                visibility=dict(story_before_progress=2) if slot in (2,3) else dict(story_min_progress=2)
                lesson['npcs'].append(dict(instance_id=slot,template_id=tid,position=dict(x=x,y=y),
                    heading=math.radians(direction),story_stage=2666,**visibility))

    def _select_resource(self,map_id):
        if map_id not in self.catalog:return False
        self.resource,self.functions=self.catalog[map_id]
        self.supported_map=self.resource['map_id'];self.points={};self.by_actor={}
        for row in self.resource['npcs']:
            definition=self.resource['definitions'][str(row['template_id'])]
            decision=None
            if self.expanded:
                from native_dungeon_entry_npcs import entry_definition_policy
                decision=entry_definition_policy(definition,map_id,row['instance_id'])
            if decision is not None:
                if not decision['allowed_spawn']:continue
            elif definition['type'] not in (1,2) or not definition['avatar_id']:continue
            elif definition.get('hide_condition'):
                from force_ordinary_npcs import conditional_definition_allowed
                quest_gate = row.get('hide_if_quest_accepted') or row.get('hide_if_quest_committed')
                if (not row.get('story_stage') and not row.get('story_stages') and not quest_gate
                        and not conditional_definition_allowed(row,definition)):
                    continue
            if not definition.get('selectable') and not (row.get('story_stage') or row.get('story_stages') or row.get('wanxiang_stages')):continue
            self._register_point(row,definition)
        return True

    def _register_point(self,row,definition):
        if 'heart_sword_map' in row:
            definition=dict(definition,name=row['display_name'])
        point=dict(row,x=int(row['position']['x']),y=int(row['position']['y']),layer=row.get('layer',0),definition=definition)
        point['actor']=npc_actor_id(self.supported_map,row['instance_id'])
        key=str(row['instance_id'])
        if key in self.points or point['actor'] in self.by_actor:raise ValueError('Duplicate world NPC identity')
        self.points[key]=point;self.by_actor[point['actor']]=point

    def attach_service_point(self,row,definition):
        packets=[]
        if not self.ready:
            self.supported_map=self.map_id
            self.points={};self.by_actor={};self.functions={'npcs':{}}
            self.ready=True
            if self.terrain and hasattr(self.terrain,'activate'):
                self.terrain.activate(self.scene,self.owner,self.map_id)
            packets.append(initial_camp_info())
        self._register_point(row,definition)
        return packets

    def reset(self):
        self.scene=uuid.uuid4().hex;self.map_id=None;self.ready=False;self.position=None
        self.heights={};self.height_details={};self.visible=set();self.pending=None;self.retry_at=0;self.talking=None
        self.physical_position=None;self.z_factor=None;self.pending_talk=None;self.native_position_seen=False

    def scene_ready(self,map_id):
        if type(map_id) is not int:raise ValueError('NPC scene map')
        if self.map_id==map_id:return []
        leaves=[build_npc_leave(rid) for rid in sorted(self.visible)]
        self.reset();self.map_id=map_id;self.ready=self._select_resource(map_id)
        if self.ready and self.terrain and hasattr(self.terrain,'activate'):
            self.terrain.activate(self.scene,self.owner,map_id)
        self.emit('npc_scene_ready',map_id=map_id,owner=self.owner,supported=self.ready,definitions=len(self.points))
        return [*leaves,initial_camp_info()] if self.ready else leaves

    def observe_movement(self,movement):
        if movement.actor!=self.owner:raise ValueError('NPC visibility owner')
        if self.ready and movement.sampled:self.position=tuple(movement.position)
        return self.poll_replies()

    def _story_visible(self, point):
        if 'school_plot' in point:
            if self.school_visible(point['school_plot']):
                return True
            if not point.get('story_stages'):
                return False
        if point.get('modern_stages'):
            row = self.modern_progress() if self.modern_progress else None
            if not row or row['quest'] not in point['modern_stages']:
                return False
        if point.get('wanxiang_stages'):
            row = self.wanxiang_progress() if self.wanxiang_progress else None
            if not row or row['quest'] not in point['wanxiang_stages']:
                return False
            if 'wanxiang_steps' in point and row['bits'] not in point['wanxiang_steps']:
                return False
        if point.get('hide_if_quest_accepted') or point.get('hide_if_quest_committed') or point.get('show_if_quest_accepted'):
            if self.story_quest_status is None:
                raise RuntimeError('Quest-gated NPC visibility has no quest-state provider')
            status = self.story_quest_status()
            required=point.get('show_if_quest_accepted')
            if required and required not in status['accepted']:return False
            for field, kind in (('hide_if_quest_accepted', 'accepted'),
                                ('hide_if_quest_committed', 'committed')):
                quest_id = point.get(field)
                if quest_id and (quest_id not in status['known'] or quest_id in status[kind]):
                    return False
        return (
            (not point.get('story_stage') or self.story_stage and self.story_stage() == point['story_stage'])
            and (not point.get('story_stages') or self.story_stage and self.story_stage() in point['story_stages'])
            and (not point.get('story_min_progress') or self.story_progress and self.story_progress() >= point['story_min_progress'])
            and ('story_before_progress' not in point or self.story_progress and self.story_progress() < point['story_before_progress'])
            and ('story_steps' not in point or self.story_progress and self.story_progress() in point['story_steps'])
        )

    def _nearby(self):
        x,y,_,_=self.position
        family_available=True
        if self.family_wine is not None and self.map_id==250014:
            from native_family import active_home
            family_available=active_home(self.family_wine.c) is not None
        rows=[(key,p) for key,p in self.points.items()
              if (p['x']-x)**2+(p['y']-y)**2<=p.get('view_radius',VIEW_RADIUS)**2
              and (not p.get('family_wine_attendant') or family_available)
              and (not p.get('home_transporter') or self.home_transport_available() is not None)
              and (not p.get('haihe_boat') or self.haihe_boat_ready())
              and (not p.get('force_task') or self.force_assignment_visible is not None and self.force_assignment_visible(p))
              and self._story_visible(p)]
        rows.sort(key=lambda pair:(not pair[1].get('story_priority'),
                                   (pair[1]['x']-x)**2+(pair[1]['y']-y)**2))
        return rows[:MAX_VISIBLE]

    def poll_replies(self):
        if not self.ready or self.terrain is None:return []
        native=self._refresh_native_position()
        packets=[]
        if self.pending_talk and (native is not None or self.clock()>=self.pending_talk['deadline']):
            actor=self.pending_talk['actor'];self.pending_talk=None
            if native is None:
                self.emit('npc_talk_rejected',actor=actor,reason='current physical position timed out')
                packets.append(build_npc_talk_response(actor,error=-1))
            else:packets.extend(self._talk_response(actor))
        if self.position is None:return packets
        if self.pending:
            result=self.terrain.take(self.pending)
            if result is not None:
                self.pending=None
                if result.get('scene',self.scene)==self.scene:
                    for row in result.get('points',[]):
                        if row.get('ok') and row['key'] in self.points:
                            point = self.points[row['key']]
                            if point.get('fixed_height'):
                                z = point['position']['z']
                                z_factor = point.get('fixed_height_z_factor', row['z_factor'])
                                row = dict(row,physical_z=z,wire_z=round(z/z_factor),z_factor=z_factor)
                            self.heights[row['key']]=row['wire_z']
                            self.height_details[row['key']]=dict(row)
                            self.emit('npc_height_resolved',instance=row['key'],wire_z=row['wire_z'],
                                      physical_z=row['physical_z'],z_factor=row['z_factor'])
                self.retry_at=self.clock()+2
        nearby=self._nearby()
        for key,point in nearby:
            if point.get('fixed_height') and key not in self.heights:
                z_factor=point.get('fixed_height_z_factor', self.z_factor)
                if z_factor is not None:
                    physical_z=point['position']['z']
                    wire_z=round(physical_z/z_factor)
                    self.heights[key]=wire_z
                    self.height_details[key]=dict(wire_z=wire_z,physical_z=physical_z,z_factor=z_factor)
        wanted={p['actor'] for _,p in nearby}
        for actor in sorted(self.visible-wanted):
            packets.append(build_npc_leave(actor));self.visible.remove(actor)
            self.emit('npc_left_visibility',actor=actor)
        for key,point in nearby:
            actor=point['actor']
            if actor in self.visible or key not in self.heights:continue
            definition=point['definition']
            npc=NpcSpawn(actor,point['template_id'],point['x'],point['y'],self.heights[key],
                         layer=point['layer'],name=definition['name'],level=definition['level'],
                         direction=point.get('heading') or 0.0,instance_id=point['instance_id'],hp=point.get('story_hp',(1,1)),
                         camp=SERVICE_CAMP,nature=SERVICE_NATURE)
            # Offline noncombat service-NPC policy, not recovered battle stats.
            # Native1D0C56F explicitly enters STATE_DYING for initial HP<=0;
            # populate positive HP before that original lifecycle decision.
            packets.append(build_npc_spawn(npc));self.visible.add(actor)
            if buff := definition.get('born_buff'):
                from native_buff_protocol import build_buff_add
                packets.append(build_buff_add(actor,buff,actor,buff,0,run_forever=True))
            if 'medicine_mark' in point and not self.story_progress() & point['medicine_mark']:
                from story_blood_tower_rescue import captive_buffs
                packets.extend(captive_buffs(actor))
            self.emit('npc_spawned',actor=actor,template=point['template_id'],name=definition['name'],
                      instance=point['instance_id'],map_id=self.map_id,position=[point['x'],point['y'],self.heights[key],point['layer']])
        missing=[dict(key=key,x=p['x'],y=p['y'],layer=p['layer']) for key,p in nearby if key not in self.heights]
        if missing and not self.pending and self.clock()>=self.retry_at:
            self.pending=self.terrain.request(self.scene,self.owner,self.map_id,missing,self.position[2])
            if not self.pending:self.retry_at=self.clock()+1
        return packets

    def interaction_point(self,actor):
        sample=self._refresh_native_position()
        if self.native_position_seen and sample is None:return None
        point=self.by_actor.get(actor)
        if not self.ready or actor not in self.visible or self.position is None or point is None:return None
        if not point['definition'].get('selectable'):return None
        if point.get('home_transporter') and self.home_transport_available() is None:return None
        if point.get('haihe_boat') and not self.haihe_boat_ready():return None
        if point.get('force_task') and (self.force_assignment_visible is None or not self.force_assignment_visible(point)):return None
        if not self._story_visible(point):return None
        ground=self.height_details.get(str(point['instance_id']))
        if ground is None:return None
        x,y,z,layer=self.position
        if layer!=point['layer']:return None
        # Original1A73F74..1A74002 compares three physical coordinate axes
        # against300cm. The movement wire's Z is half physical Z on this map.
        if self.physical_position is not None:x,y,physical_z=self.physical_position
        else:physical_z=z*ground['z_factor']
        distance2=(x-point['x'])**2+(y-point['y'])**2+(physical_z-ground['physical_z'])**2
        return point if distance2<300**2 else None

    def family_resource_npc(self, actor):
        from family_resource_donation import NPC_POINTS, NPC_TEMPLATE

        point = self.interaction_point(actor)
        return (point is not None and point['template_id'] == NPC_TEMPLATE
                and (self.map_id, point['instance_id']) in NPC_POINTS)

    def _refresh_native_position(self):
        reader=getattr(self.terrain,'player_sample',None)
        sample=reader(self.scene,self.owner,self.map_id) if reader and self.ready else None
        self.physical_position=None
        if sample is not None:
            self.native_position_seen=True
            self.position=tuple(sample['position']);self.physical_position=tuple(sample['physical_position'])
            self.z_factor=sample['z_factor']
        return sample

    def _talk_response(self,actor):
        point=self.interaction_point(actor)
        if point is None:
            self.emit('npc_talk_rejected',actor=actor,reason='outside native interaction distance',position=self.position)
            return [build_npc_talk_response(actor,error=-1)]
        binding=self.functions['npcs'].get(str(point['template_id']),{})
        functions=binding.get('unconditional_roots',[])
        if (self.map_id, point['instance_id'], point['template_id']) == (10012, 5213, 20300025):
            from child_adoption import ADOPT_MENU
            functions = [ADOPT_MENU] if self.child_adoption_available and self.child_adoption_available() else []
        if self.map_id==10021 and self.haihe_shipyard_access:
            from native_ship_refit import HAIHE_YARD_MENU, HAIHE_YARD_NPC
            if point['template_id']==HAIHE_YARD_NPC:
                functions=[HAIHE_YARD_MENU] if self.haihe_shipyard_access() else []
        from native_sailing_access import outbound_menu
        port_menu = outbound_menu(self, point)
        if port_menu is not None and port_menu not in functions:
            functions = [*functions, port_menu]
        from native_tongxin_ceremony import GUIDE_HELP, GUIDE_MAP, GUIDE_NPC, GUIDE_OPEN, GUIDE_UNAVAILABLE

        if (self.map_id, point['instance_id'], point['template_id']) == (GUIDE_MAP, 4, GUIDE_NPC):
            functions = [GUIDE_OPEN if self.tongxin_entry and self.tongxin_entry() else GUIDE_UNAVAILABLE, GUIDE_HELP]
        from story_places import BY_QUEST,QUEST_TRANSPORTS,TOUR_DIALOGUES,ZHUXIAN_STAGES
        if self.story_stage:
            stage=self.story_stage()
            from story_fanghua_items import MENUS, at_guide
            if stage in MENUS and at_guide(stage,self,point):
                functions=[MENUS[stage]] if self.story_progress()==0 else []
            if (stage,self.map_id,point['instance_id'],point['template_id']) in (
                    (18141,13971,13,10128113),(18143,13973,14,10128085),(18143,13973,15,10128086),
                    (18144,13974,6,10128094),(18145,10010,14459,10128131),
                    (18146,10010,14460,10128132),(18147,10010,14461,10128133),(18148,10002,6024,10128134)):
                # 原客户端读取模板的静态根菜单，并把 CE5 中的选项附加到原菜单。
                functions = []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(18518,10010,14451,10128106):
                functions = [1012810600] if self.story_progress()==0 else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(17980,13962,19,10128033):
                from story_changsheng_audience import TRIAL, CORE
                functions = [1012803300] if TRIAL<=self.story_progress()<=CORE else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(17985,10091,72,10128060):
                functions = [1012806000] if self.story_progress()<BY_QUEST[17985][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(17970,10039,4517,10128064):
                functions = [1012806400] if self.story_progress()<BY_QUEST[17970][1].done else []
            if self.map_id in (10012,10013,11312):
                from story_xuhai_tokens import menu
                options = menu(stage,self,point)
                if options is not None:
                    functions = options
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(14410,10013,410,10109107):
                functions = [1010910700] if self.story_progress()<BY_QUEST[14410][1].done else []
            if stage in ZHUXIAN_STAGES and (self.map_id,point['instance_id'],point['template_id'])==(10012,5,10112010):
                functions = [1011201000]
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(19814,10012,9,10112004):
                functions = [1011200400] if self.story_progress()<BY_QUEST[19814][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(19820,10012,856,10112111):
                functions = [1011211132] if self.story_progress()<BY_QUEST[19820][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(19827,10012,295,10112096):
                functions = [1011209600] if self.story_progress()<BY_QUEST[19827][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(20470,10012,294,10112011):
                functions = [1011201100] if self.story_progress()<BY_QUEST[20470][1].done else []
            if stage in (2043,2044) and (self.map_id,point['instance_id'],point['template_id'])==(10004,1585,10102109):
                root = 1010210900 if stage==2043 else 1010210906
                functions = [root] if self.story_progress()<BY_QUEST[stage][1].done else []
            if stage in (2065,2075) and (self.map_id,point['instance_id'],point['template_id'])==(10004,1610,10102128):
                root = 1010212800 if stage==2065 else 1010212804
                functions = [root] if self.story_progress()<BY_QUEST[stage][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(2038,10004,1837,10102147):
                functions = [1010214700] if self.story_progress()<BY_QUEST[2038][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(2003,10004,1601,10102125):
                functions = [1010212500] if self.story_progress()<BY_QUEST[2003][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(25565,10072,3,20220077):
                functions = [2022007700] if self.story_progress()<BY_QUEST[25565][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(25566,10072,4,20220081):
                functions = [2022008100] if self.story_progress()<BY_QUEST[25566][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(25567,10072,5,20220085):
                functions = [2022008500] if self.story_progress()<BY_QUEST[25567][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(25568,10072,6,20220089):
                functions = [2022008900] if self.story_progress()<BY_QUEST[25568][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(25569,10072,7,20220091):
                functions = [2022009100] if self.story_progress()<BY_QUEST[25569][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(25571,10072,8,20220095):
                functions = [2022009500] if self.story_progress()<BY_QUEST[25571][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(2146,10004,1621,10102130):
                functions = [1010213010] if self.story_progress()<BY_QUEST[2146][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(2135,10004,1621,10102130):
                functions = [1010213000] if self.story_progress()<BY_QUEST[2135][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(2125,10004,1627,10102132):
                functions = [1010213200] if self.story_progress()<BY_QUEST[2125][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(26046,10038,56,20240044):
                functions = [2024004400] if self.story_progress()<BY_QUEST[26046][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(26041,10038,49,20240030):
                functions = [2024003000] if self.story_progress()<BY_QUEST[26041][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(26027,10038,42,20240037):
                functions = [2024003700] if self.story_progress()<BY_QUEST[26027][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(2604,10038,25,20240022):
                functions = [2024002200] if self.story_progress()<BY_QUEST[2604][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(2603,13887,4,20240082):
                from story_qin_youth import DECIDE
                functions = [2024008200] if self.story_progress()==DECIDE else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(25563,13877,5,20220112):
                from story_tianlei_search import DECIDE, CHOICES
                functions = list(CHOICES) if self.story_progress()==DECIDE else []
            if (stage,self.map_id)==(25562,13875):
                from story_tianlei_inquiry import MENUS
                menu = MENUS.get(point['instance_id'])
                if menu:
                    step,template,roots = menu
                    functions = roots if (self.story_progress(),point['template_id'])==(step,template) else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(18026,10009,560,10111009):
                functions = [1011100900] if self.story_progress()<BY_QUEST[18026][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(18026,10513,1130,10108886):
                from story_qinchuan_lake import MEET
                functions = [1010888600] if self.story_progress()==MEET else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(25560,13873,34,20220046):
                from story_tianlei_night_raid import QUESTION, ROOT
                functions = [ROOT] if self.story_progress()==QUESTION else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(18023,10009,557,10111007):
                functions = [1011100700] if self.story_progress()<BY_QUEST[18023][1].done else []
            if (stage,self.map_id)==(25559,13872) and point['instance_id'] in (3,4):
                from story_tianlei_double import MENUS
                step,template,roots = MENUS[point['instance_id']]
                functions = roots if (self.story_progress(),point['template_id'])==(step,template) else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(18015,10009,531,10111012):
                functions = [1011101200] if self.story_progress()<BY_QUEST[18015][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(19835,10012,24,10112008):
                functions = [1011200800] if self.story_progress()<BY_QUEST[19835][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(25408,13823,4,20130420):
                from story_shaolin_hidden_dragon import SECRET
                functions = [2013042000] if self.story_progress()==SECRET else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(25410,13824,42,20130459):
                from story_shaolin_mountain import REPORT
                functions = [2013045900] if self.story_progress()==REPORT else []
            if (stage,self.map_id)==(25412,13825) and point['instance_id'] in (47,55,56):
                from story_shaolin_visitors import NPC_MENUS
                step,root = NPC_MENUS[point['instance_id']]
                functions = [root] if self.story_progress()==step else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(19814,11502,1689,10112118):
                functions = [1011211800]
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(14429,10013,511,10109117):
                functions = [1010911700] if self.story_progress()<BY_QUEST[14429][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(14423,10013,644,10109133):
                functions = [1010913300] if self.story_progress()<BY_QUEST[14423][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(14423,11311,696,10109136):
                functions = [1010913600] if self.story_progress()==0 else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(14418,10013,108,10109030):
                functions = [1010903000] if self.story_progress()<BY_QUEST[14418][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(14416,10013,656,10109142):
                functions = [1010914200] if self.story_progress()<BY_QUEST[14416][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(14517,10013,646,10109137):
                functions = [1010913700] if self.story_progress()<BY_QUEST[14517][1].done else []
            if stage==12653 and at_guide(stage,self,point):
                functions=[1010802204] if self.story_progress()<BY_QUEST[12653][1].done else []
            if stage in TOUR_DIALOGUES:
                from story_opening import SCHOOL_OF, SCHOOLS
                _, tour = BY_QUEST[stage]
                guide = SCHOOLS[SCHOOL_OF[stage]]['stages'][str(stage)]['guide']
                if (self.map_id, point['instance_id'], point['template_id']) == (tour.world, guide['instance'], guide['target']):
                    functions = [TOUR_DIALOGUES[stage][0]] if self.story_progress() == 0 else []
            for stages,mid,identity,root,_ in QUEST_TRANSPORTS.values():
                if stage in stages and (mid,identity)==(self.map_id,(point['instance_id'],point['template_id'])):
                    functions=[root]
                    break
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(10820,10010,10642,10107034):
                functions=[1010703400] if self.story_progress()<BY_QUEST[10820][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(11052,10010,10109,10107025):
                functions=[1010702500] if self.story_progress()==0 else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(10808,10010,10262,10107029):
                functions=[1010702900] if self.story_progress()<BY_QUEST[10808][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(9140,10002,2122,10106152):
                functions=[1010615201] if self.story_progress()<BY_QUEST[9140][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(9107,10002,1908,10106095):
                if self.story_progress()<BY_QUEST[9107][1].done:
                    functions=list(dict.fromkeys((1010609502,*functions)))[:3]
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(28812,10003,13,10117017):
                functions=[1011701700] if self.story_progress()<BY_QUEST[28812][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(28817,10003,15,10117023):
                functions=[1011702300] if self.story_progress()<BY_QUEST[28817][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(28819,10003,17,10117029):
                functions=[1011702900] if self.story_progress()<BY_QUEST[28819][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(28829,10003,20,10117042):
                functions=[1011704200] if self.story_progress()<BY_QUEST[28829][1].done else []
            if stage==39618:
                if (self.map_id,point['instance_id'],point['template_id'])==(10013,2299,10123072):
                    functions=[1012307203] if self.story_progress()<BY_QUEST[39618][1].done else []
                elif self.map_id==14605:
                    from story_shendao_fengyu import OPTIONS
                    match = point['instance_id'],point['template_id'],self.story_progress()
                    functions=[fn for fn,state in OPTIONS.items() if state==match]
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(39623,10013,2263,10123000):
                functions=[1012300003] if self.story_progress()<BY_QUEST[39623][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(39624,10013,2305,10123073):
                functions=[1012307303] if self.story_progress()<BY_QUEST[39624][1].done else []
            if stage in (28848,28849,28821) and (self.map_id,point['instance_id'],point['template_id'])==(10003,220,10117098):
                # 原28848领取鱼饵；后续交付前遗失仍可补领，由实际背包拒绝重复发放。
                functions=[1011709807] if stage!=28848 or not self.story_progress()&1 else []
            if (self.map_id,point['instance_id'],point['template_id'])==(10005,8,10116006):
                functions=[1011600600] if stage==27035 else []
            if (self.map_id,point['instance_id'],point['template_id'])==(10005,24,10116027):
                functions=[1011602700] if stage==27090 and self.story_progress()==0 else []
            if (self.map_id,point['instance_id'],point['template_id'])==(10005,28,10116028):
                functions=[1011602800] if stage==27080 else []
            if (self.map_id,point['instance_id'],point['template_id'])==(10005,21,10116033):
                if stage==27135 and self.story_progress()<BY_QUEST[27135][1].done:
                    functions=[1011603302]
                elif stage==27143:
                    functions=[1011603300]
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(36023,10006,1441,10121008):
                functions=[1012100800] if self.story_progress()<BY_QUEST[36023][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(36017,10006,1193,10121035):
                functions=[1012103500] if self.story_progress()<BY_QUEST[36017][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(32421,10002,2407,10119019):
                functions=[1011901900] if self.story_progress()<BY_QUEST[32421][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(32423,10002,2400,10119008):
                functions=[1011900800] if self.story_progress()<BY_QUEST[32423][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(32416,10002,2419,10119017):
                functions=[1011901700] if self.story_progress()<BY_QUEST[32416][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(32414,10002,2414,10119045):
                functions=[1011904500] if self.story_progress()<BY_QUEST[32414][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(35026,10031,50,10120038):
                functions=[1012003800,1012003801] if self.story_progress()<BY_QUEST[35026][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(35021,10031,531,10120113):
                functions=[1012011300] if self.story_progress()<BY_QUEST[35021][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(35073,10031,40,10120041):
                functions=[1012004100] if self.story_progress()<BY_QUEST[35073][1].done else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(7416,10011,959,10105543):
                if self.story_progress()<BY_QUEST[7416][1].done:
                    functions=list(dict.fromkeys((1010554300,*functions)))[:3]
            if (self.map_id,point['instance_id'],point['template_id'])==(10005,25,10116034):
                if stage==27145 and self.story_progress()<BY_QUEST[27145][1].done:
                    functions=[1011603400]
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(1872,10004,20,10102017):
                functions=[1010201700]
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(1871,10004,191,10102015):
                functions=[1010201500]
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(19402,10004,687,10102060):
                functions=[1010206000]
            if stage==19402 and self.map_id==10305:
                step=self.story_progress()
                if (point['instance_id'],point['template_id'],step)==(771,10102064,0):functions=[1010206400]
                if (point['instance_id'],point['template_id'])==(749,10102014):
                    functions=[1010201401] if step==16 else []
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(1917,10004,150,10102031):
                functions=[1010203100]
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(1909,10004,75,10102006):
                functions=[1010200600]
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(1808,10004,8,10102003):
                functions=[1010200300]
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(7225,10011,873,10105070):
                functions=[1010507000]
            if stage in (7241,7242) and (self.map_id,point['instance_id'],point['template_id'])==(10011,958,10105019):
                functions=[1010501900]
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(7242,10011,333,10105007):
                functions=[1010500700]
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(7452,10011,1267,10105149):
                functions=[1010514900]
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(7236,10011,464,20105525):
                functions=[2010552500]
            if (stage,self.map_id,point['instance_id'],point['template_id'])==(5457,10010,9776,10104043):
                functions=[1010404300]
        if (self.map_id,point['template_id'],point['instance_id'])==(10009,80003,350) and self.story_stage and self.story_stage()==3628:
            functions=[8000300]
        if (self.map_id,point['template_id'],point['instance_id'])==(10007,10118049,82) and self.story_stage and self.story_stage()==30630:
            if 1011804901 not in functions:functions=[*functions,1011804901]
        if (self.map_id,point['template_id'],point['instance_id'])==(10007,10118048,79):
            functions=[1011804800] if self.story_stage and self.story_stage()==31228 else functions
        if (self.map_id,point['template_id'],point['instance_id'])==(10007,10118021,50):
            functions=[1011802100] if self.story_stage and self.story_stage()==30617 else functions
        if (self.map_id,point['template_id'],point['instance_id'])==(10007,10118005,7):
            functions=[1011800500] if self.story_stage and self.story_stage()==30609 else functions
        if (self.map_id,point['template_id'],point['instance_id'])==(13701,10118065,433):
            functions=[1011806500] if self.story_stage and self.story_stage()==30609 and self.story_progress()==0 else []
        if (self.map_id,point['template_id'],point['instance_id'])==(10031,10120068,79) and self.deer_remedy_option:
            option=self.deer_remedy_option()
            functions=[option] if option else []
        if self.map_id==10002 and self.story_stage:
            if (self.story_stage(),point['instance_id'],point['template_id'])==(32600,3513,10119077) and self.story_progress()==0:
                functions=[1011907700]
            elif (self.story_stage(),point['instance_id'],point['template_id'])==(32605,2383,10119031) and self.story_progress()==0:
                functions=[1011903100]
        if (self.map_id,point['template_id'],point['instance_id'])==(10031,10120065,16):
            functions=[1012006500] if self.story_stage and self.story_stage()==35058 and self.story_progress()==0 else functions
        if (self.map_id,point['template_id'],point['instance_id'])==(10031,10120025,210):
            functions=[1012002500] if self.story_stage and self.story_stage()==35060 and self.story_progress()==0 else functions
        if self.map_id==13557 and self.story_stage()==35076:
            from story_jinghua import QUESTIONS
            question=QUESTIONS.get(self.story_progress())
            if question and (point['instance_id'],point['template_id'])==(question[0],question[1]//100):
                functions=[question[1]]
        if (self.map_id,point['template_id'],point['instance_id'])==(10031,10120009,68):
            functions=[1012000900] if self.story_stage and self.story_stage()==35061 and self.story_progress()==0 else functions
        if (self.map_id,point['template_id'],point['instance_id'])==(13818,20130107,25) and self.story_stage:
            from story_shaolin_discipline import HUNTER
            if (self.story_stage(),self.story_progress())==(25088,HUNTER):
                functions=[2013010700]
        if (self.map_id,point['template_id'],point['instance_id'])==(13812,20130049,2):
            functions=[2013004900] if self.story_stage()==25220 and self.story_progress()==3 else []
        if (self.map_id,point['template_id'],point['instance_id']) == (10013,10123011,2196):
            if self.story_stage and self.story_stage()==39606 and self.story_progress()==0:
                functions=[1012301100]
        if (self.map_id,point['template_id'],point['instance_id']) == (10034,20130007,64) and self.story_stage:
            from story_places import NIGHT_VISIT
            if self.story_stage()==NIGHT_VISIT.quest and self.story_progress()<NIGHT_VISIT.done:
                functions = [2013000700]
        if (self.map_id,point['template_id'],point['instance_id']) == (10034,20130045,66) and self.story_stage:
            from story_places import SHAOLIN_DOUBT
            if self.story_stage()==SHAOLIN_DOUBT.quest and 0<self.story_progress()<SHAOLIN_DOUBT.done:
                functions = [2013004500]
        if (self.map_id,point['template_id'],point['instance_id']) == (10034,20130077,67) and self.story_stage:
            from story_places import SHAOLIN_ABBOT
            from story_shaolin_abbot import HISTORY
            if self.story_stage()==SHAOLIN_ABBOT.quest:
                functions = [2013007700] if HISTORY<=self.story_progress()<SHAOLIN_ABBOT.done else []
        if (self.map_id,point['template_id'],point['instance_id']) == (10034,20130190,121):
            functions = [2013019000] if self.story_stage and self.story_stage()==25266 and self.story_progress()<2 else functions
        if (self.map_id,point['template_id'],point['instance_id']) == (10038,10160051,250):
            functions = [1016005100] if self.story_stage and self.story_stage()==2666 and self.story_progress()<3 else []
        if (self.map_id,point['template_id'],point['instance_id'])==(10011,10105003,186) and self.story_stage and self.story_stage()==7222:
            functions=[1010500300]
        if (self.map_id,point['template_id'],point['instance_id'])==(10009,10103007,323) and self.story_stage and self.story_stage()==3936:
            functions=[1010300700]
        if (self.map_id,point['template_id'],point['instance_id'])==(10009,10103038,169) and self.story_stage and self.story_stage()==3617:
            functions=[1010303800]
        if (self.map_id,point['template_id'],point['instance_id'])==(10009,10103003,11) and self.story_stage and self.story_stage()==3606:
            functions=[1010300300,1010300303]
        if (self.map_id,point['template_id'],point['instance_id']) == (10010,10104155,14343):
            functions = [1010415500] if self.story_stage and self.story_stage()==5661 else []
        if (self.map_id,point['template_id'],point['instance_id']) == (10010,10104011,56) and self.story_stage and self.story_stage()==5409:
            functions=[1010401100]
        if (self.map_id,point['template_id'],point['instance_id'])==(10010,10104020,91) and self.story_stage and self.story_stage()==5427:
            functions=[1010402000]
        if (self.map_id,point['template_id'],point['instance_id']) == (10010,10104504,9848):
            functions = [1010450400] if self.story_stage and self.story_stage()==5416 and self.story_progress()<31 else []
        if (self.map_id,point['template_id'],point['instance_id']) == (10755,20104550,9752):
            functions = [2010455000] if self.story_stage()==5416 and self.story_progress()==30 else []
        if (self.map_id,point['template_id'],point['instance_id']) in ((10012,10112318,4998),(11610,10112319,2)):
            # 原生2468530先构建静态根菜单；CE5补充项不去重。
            functions=[]
        if point['template_id']==2338026 and not functions:
            # 薛无泪（开封/杭州）：补齐 NpcFuncListTable 原生无条件根菜单（衍武 / 照性）。
            functions=[233802600,233802601]
        if len(functions)>3:
            self.emit('npc_functions_unresolved',template=point['template_id'],reason='conditional selection not recovered')
            functions=[]
        self.talking=actor
        direction=math.atan2(self.position[1]-point['y'],self.position[0]-point['x'])
        home=None
        if 'housekeeper' in point:
            land, house, owner, furniture_menu, wallpaper_menu = point['housekeeper']
            home=(land,house)
            functions=[furniture_menu,wallpaper_menu] if owner==self.owner else [furniture_menu+7]
        packets=[build_npc_turn(actor,direction),
                 build_npc_talk_response(actor,functions,npc_type=point['definition']['type'],home=home)]
        if 'heart_sword_map' in point:
            from native_system_chat import build_system_chat
            packets.append(build_system_chat(point['display_name']+'，106级起可单人进入。选择「燕大哥……」→「我已准备好。」入场。',server_time=int(time.time())))
        if point.get('family_wine_attendant'):
            packets.extend(self.family_wine.score_notice())
        if self.achievement_talk:
            packets.extend(self.achievement_talk(point))
        self.emit('npc_talk',actor=actor,template=point['template_id'],functions=functions,
                  has_conditional_functions=bool(binding.get('excluded')))
        return packets

    def handle_request(self,mid,inner):
        if mid not in (0xcdc,0xcf0):return None
        request=decode_npc_talk_request(inner,self.owner);actor=request['npc']
        point=self.by_actor.get(actor)
        if mid==0xcf0:
            # The panel may close after its NPC left visibility or the map.
            # End that known conversation even when the entity is now absent.
            if self.talking==actor:self.talking=None
            if self.pending_talk and self.pending_talk['actor']==actor:self.pending_talk=None
            return [build_npc_leave_talk(actor)] if point is not None else []
        if self.pending_talk and self.pending_talk['actor']==actor:
            if self.clock()<self.pending_talk['deadline']:return []
            self.pending_talk=None
            return [build_npc_talk_response(actor,error=-1)]
        self.pending_talk=None # A newer target supersedes any pending request.
        if not self.ready or actor not in self.visible or point is None or not self._story_visible(point):
            self.emit('npc_talk_rejected',actor=actor,reason='not present in current scene')
            return [build_npc_talk_response(actor,error=-1)] if mid==0xcdc else []
        if self.interaction_point(actor) is None:
            if self.terrain and hasattr(self.terrain,'activate'):
                self.pending_talk=dict(actor=actor,deadline=self.clock()+2)
                self.terrain.activate(self.scene,self.owner,self.map_id)
                self.emit('npc_talk_wait_position',actor=actor,position=self.position)
                return []
        return self._talk_response(actor)
