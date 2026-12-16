"""主线终章与万象并行边界；只使用既有临时角色和保存的客户端解码器。"""
import copy
import struct
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from static import test_story_opening as opening_fixture
from static.calendar import test_quest_protocol as original_protocol
from static.test_career_session_integration import op, partner_request
import quest_protocol as q
import story_opening as main
import story_wanxiang_main as branch


def main_progress(career, quest_id, bits=0):
    path = main.SCHOOL_PATHS[career]
    return dict(quest=quest_id, route=career, since=1760000000, bits=bits,
                receipt=[f"{'a'*32}.{qid:064x}"
                         for qid in path[:path.index(quest_id)] if qid in main.PAID])


class LateMainlinePersistenceTests(unittest.TestCase):
    def test_dialogue_tracks_finish_at_deadline_with_nonzero_clock(self):
        from math import inf, nextafter
        from story_dialogue import SceneDialogue, WaveDialogue
        from npc_protocol import build_npc_leave

        stage = main.SHARED_STAGES['18141']
        routes = {'5': stage['tracks']['90005'], '6': stage['tracks']['90020']}
        for started in (0., 100., 1000., 10000., 100000., 1234567.):
            with self.subTest(started=started):
                clock = SimpleNamespace(now=started)
                points = {slot: dict(actor=(2 << 48) | int(slot),
                                    x=route[0][0], y=route[0][1], layer=route[0][3],
                                    fixed_height=True,
                                    position=dict(zip(('x', 'y', 'z'), route[0][:3])))
                          for slot, route in routes.items()}
                world = SimpleNamespace(
                    points=points, visible={point['actor'] for point in points.values()},
                    height_details={slot: dict(z_factor=2, wire_z=round(route[0][2]/2),
                                               physical_z=route[0][2])
                                    for slot, route in routes.items()},
                    heights={slot: round(route[0][2]/2) for slot, route in routes.items()})
                dungeon = SimpleNamespace(clock=lambda: clock.now,
                                          c=SimpleNamespace(npcs=world))
                event = WaveDialogue.__new__(WaveDialogue)
                SceneDialogue.__init__(event, dungeon, SimpleNamespace(event=18949))
                event.stage, event.walks, event.line_index = stage, {}, 0
                event.begin_lines(((0, 794709, 0),), {794709: {5: 90005, 6: 90020}})
                track, origin = event.walks[5]
                self.assertEqual(event.next_line, origin + track.times['5'][-1])
                deadline = event.next_line
                clock.now = nextafter(deadline, -inf)
                event.play_due()
                self.assertEqual(set(event.walks), {5, 6})
                self.assertNotEqual(tuple(points['5']['position'][k] for k in ('x', 'y', 'z')),
                                    tuple(routes['5'][-1][:3]))
                world.visible.update(point['actor'] for point in points.values())
                event.play_due()
                clock.now = deadline
                self.assertIn(build_npc_leave(points['5']['actor']), event.play_due())
                for slot, route in routes.items():
                    self.assertEqual(tuple(points[slot]['position'][k] for k in ('x', 'y', 'z')),
                                     tuple(route[-1][:3]))
                    self.assertEqual(points[slot]['layer'], route[-1][3])
                    self.assertEqual(world.height_details[slot]['physical_z'], route[-1][2])
                    self.assertEqual(world.height_details[slot]['wire_z'], round(route[-1][2]/2))
                    self.assertEqual(world.heights[slot], round(route[-1][2]/2))
                self.assertFalse(event.walks)
                self.assertIsNone(event.play_due())

    def scene(self, cls, spec, bits, map_id, *, career=1, slots=()):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from native_purchase_store import PurchaseStore

        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        store = PurchaseStore(Path(temporary.name) / 'late-mainline.json', 1001, {},
                              wall_clock=lambda: 1760000100)
        state = copy.deepcopy(store.state)
        state.story_opening = main_progress(career, spec.quest, bits)
        if spec.quest in main.SCHOOL_OF:
            del state.story_opening['route']
        origin = dict(map_id=spec.world, x=0, y=0, z=0, layer=0, direction=0.0)
        location = dict(origin, map_id=map_id)
        state.travel['location'] = location
        state.travel['instance'] = dict(id=42, plane_id=spec.plane, map_id=map_id,
            origin=origin, location=location, created=1760000000, phase='active',
            session='late-mainline-test', hp={}, dead=[], casts=[])
        if career == 2:
            state.powers[4] = (500,500)
        store._commit(state)
        clock = SimpleNamespace(now=10)
        points = {slot: dict(actor=(2 << 48) | int(slot), x=0, y=0, layer=0,
                            position=dict(x=0, y=0, z=0), story_steps=())
                  for slot in {'696', '697', '698', '699', '702', '816'} | set(slots)}
        world = SimpleNamespace(points=points, talking=points['696']['actor'],
            visible={point['actor'] for point in points.values()},
            heights={slot: 0 for slot in points},
            height_details={slot: dict(z_factor=2, physical_z=0, wire_z=0) for slot in points})
        instances = SimpleNamespace(designer_instance=42, designer_logic=spec.event,
                                    _leave=lambda _: [b'leave'])
        dungeon = SimpleNamespace(store=store, clock=lambda: clock.now,
            c=SimpleNamespace(npcs=world, instances=instances), instance=42,
            context=store.state.travel['instance'], mall=SimpleNamespace(actor=store.actor),
            dungeon_units={}, boss=None, _camp=lambda _: b'camp', _sample=lambda: None)
        return cls(dungeon, spec), store, clock, world

    def test_mainline_full_dialogues_retry_without_replay(self):
        from native_purchase_store import PurchaseStore
        from story_places import DONGPING_ESTATE, DU_MANOR, SNAKE_RESCUE
        import story_dongping_estate as east
        import story_xuhai_du_manor as manor
        import story_xuhai_snake as snake
        import story_jiangwu_hall as hall
        import story_lingfeng_bay as bay
        import story_treasure_pavilion as pavilion
        from story_places import JIANGWU_HALL, LINGFENG_BAY, TREASURE_PAVILION
        from story_places import OLD_TEMPLE, NI_MANOR, QINGLONG_POOL, SANQING, LOTUS_POND, MOUNTAIN_AMBUSH, TIANJUE_COURT
        import story_old_temple as temple
        import story_ni_manor as ni
        import story_qinglong_pool as pool
        import story_sanqing as sanqing
        import story_lotus_pond as lotus
        import story_mountain_ambush as mountain
        import story_tianjue_court as court

        cases=((east.DongpingEstate,DONGPING_ESTATE,10803,
                {**east.LINES,east.MOVIE:((0,4233,0),(0,4213,0))}),
               (manor.DuManor,DU_MANOR,11307,manor.SPEECHES),
               (snake.SnakeRescue,SNAKE_RESCUE,11303,snake.SPEECHES),
               (hall.JiangwuHall,JIANGWU_HALL,10801,{hall.REPORT_TALK:hall.LINES[hall.REPORT_TALK]}),
               (bay.LingfengBay,LINGFENG_BAY,10800,{bay.START['intro']:bay.LINES['intro']}),
               (pavilion.TreasurePavilion,TREASURE_PAVILION,11106,
                {pavilion.ROOF_CALL:pavilion.LINES[pavilion.ROOF_CALL]}),
               (temple.OldTemple,OLD_TEMPLE,11102,temple.LINES),
               (ni.NiManor,NI_MANOR,11103,ni.LINES),
               (pool.QinglongPool,QINGLONG_POOL,11104,pool.LINES),
               (sanqing.SanqingTemple,SANQING,11112,sanqing.LINES),
               (lotus.LotusPond,LOTUS_POND,11113,lotus.LINES),
               (mountain.MountainAmbush,MOUNTAIN_AMBUSH,11107,mountain.LINES),
               (court.TianjueCourt,TIANJUE_COURT,10802,court.LINES))
        for cls,spec,map_id,speeches in cases:
            for bits,sequence in speeches.items():
                with self.subTest(quest=spec.quest,bits=bits):
                    slots=[str(p['instance_id']) for p in main.SHARED_STAGES[str(spec.quest)]['scene_npcs']['npcs']]
                    event,store,clock,world=self.scene(cls,spec,bits,map_id,slots=slots)
                    world.interaction_point=lambda actor: next(point for point in world.points.values()
                                                               if point['actor']==actor)
                    if cls is manor.DuManor and bits==manor.LISTEN:
                        world.talking=world.points['345']['actor']
                    event.d._sample=lambda: ((0,0,0,0),(0,0,0,0))
                    area=None
                    if cls is temple.OldTemple:
                        area=temple.TEMPLE
                    elif cls is ni.NiManor:
                        area=event.areas['300053']
                    elif cls is pool.QinglongPool:
                        area=pool.ENTRY
                    elif cls is lotus.LotusPond:
                        area=lotus.BANK if bits==lotus.COMFORT else lotus.POND
                    elif cls is mountain.MountainAmbush:
                        area=event.areas['300190']
                    if area:
                        position=(area['x'],area['y'],area.get('z',0),area.get('layer',0))
                        event.d._sample=lambda: (position,position)
                    delivered=event.poll(lambda: [])
                    self.assertGreater(event.next_line,0)
                    while event.lines:
                        clock.now=event.next_line
                        delivered+=event.poll(lambda: [])
                    deadline=event.next_line
                    started=event.started
                    track=(event.track if bits==pool.BOSS_INTRO else None) if cls is pool.QinglongPool else event.tracks.get(bits)
                    clock.now=deadline+.001
                    if track:
                        clock.now=max(clock.now,started+max(times[-1] for times in track.times.values())+.001)
                    before=copy.deepcopy(store.state)
                    saved=store.path.read_bytes()
                    for _ in range(2):
                        with patch('native_purchase_store.legacy.atomic_replace',side_effect=OSError('scene dialogue save failed')) as write:
                            with self.assertRaisesRegex(OSError,'scene dialogue save failed'):
                                event.poll(lambda: [])
                        write.assert_called_once()
                        self.assertEqual(store.state,before)
                        self.assertEqual(store.path.read_bytes(),saved)
                        self.assertEqual((event.next_line,event.started),(deadline,started))
                        self.assertFalse(event.lines)
                        self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,before)
                    with patch.object(store,'_commit',wraps=store._commit) as commit:
                        packets=event.poll(lambda: [])
                    commit.assert_called_once()
                    self.assertEqual((event.step,event.next_line,event.started),(bits+1,0,None))
                    cues={event.cue(code,world.points[court.GUARD]['actor'] if cls is court.TianjueCourt and slot
                                   else store.actor if cls is mountain.MountainAmbush and code in (166,1483)
                                   else world.points[str(slot)]['actor'] if slot else 0)
                          for _,code,slot in sequence}
                    self.assertTrue(cues<=set(delivered))
                    self.assertTrue(cues.isdisjoint(packets))
                    for field in ('wallets','actor_experience','items','powers'):
                        self.assertEqual(getattr(store.state,field),getattr(before,field))
                    self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,store.state)

    def test_mainline_finished_routes_retry_without_restarting(self):
        from native_purchase_store import PurchaseStore
        from story_places import DONGPING_ESTATE, DU_MANOR
        from story_dongping_estate import DongpingEstate, APPROACH
        from story_xuhai_du_manor import DuManor, FOLLOW
        import story_jiangwu_hall as hall
        import story_lingfeng_bay as bay
        import story_treasure_pavilion as pavilion
        from story_places import JIANGWU_HALL, LINGFENG_BAY, TREASURE_PAVILION
        from story_places import OLD_TEMPLE, NI_MANOR, SANQING, MOUNTAIN_AMBUSH, TIANJUE_COURT
        import story_old_temple as temple
        import story_ni_manor as ni
        import story_sanqing as sanqing
        import story_mountain_ambush as mountain
        import story_tianjue_court as court

        for cls,spec,map_id,bits in ((DongpingEstate,DONGPING_ESTATE,10803,APPROACH),
                                     (DuManor,DU_MANOR,11307,FOLLOW),
                                     (hall.JiangwuHall,JIANGWU_HALL,10801,hall.MAIN_ROUTE),
                                     (bay.LingfengBay,LINGFENG_BAY,10800,bay.START['guide_arrival']),
                                     (pavilion.TreasurePavilion,TREASURE_PAVILION,11106,pavilion.ROOF_FOLLOW),
                                     (temple.OldTemple,OLD_TEMPLE,11102,temple.APPROACH),
                                     *((ni.NiManor,NI_MANOR,11103,step) for step in (ni.EXPERTS_ARRIVE,ni.DEADSWORN_ARRIVE,ni.DEPARTURE)),
                                     *((sanqing.SanqingTemple,SANQING,11112,step) for step in (sanqing.FOLLOW,sanqing.REUNION)),
                                     *((mountain.MountainAmbush,MOUNTAIN_AMBUSH,11107,step) for step in (mountain.FIRST_ARRIVAL,mountain.ELITE_ARRIVAL,mountain.LEADER_ARRIVAL)),
                                     *((court.TianjueCourt,TIANJUE_COURT,10802,step) for step in (court.FOLLOW_ROUTE,court.CHASE_ROUTE,court.AMBUSH_DROP,court.COURT_DROP))):
            with self.subTest(quest=spec.quest,bits=bits):
                slots=[str(p['instance_id']) for p in main.SHARED_STAGES[str(spec.quest)]['scene_npcs']['npcs']]
                event,store,clock,world=self.scene(cls,spec,bits,map_id,slots=slots)
                if cls is DuManor:
                    area=event.areas['300014']
                    position=(area['x'],area['y'],area['z'],area['layer'])
                    event.d._sample=lambda: (position,position)
                elif cls in (temple.OldTemple,sanqing.SanqingTemple,court.TianjueCourt):
                    area=temple.TEMPLE if cls is temple.OldTemple else event.areas['300868' if cls is sanqing.SanqingTemple else '300120']
                    position=(area['x'],area['y'],area.get('z',0),area.get('layer',0))
                    event.d._sample=lambda: (position,position)
                event.poll(lambda: [])
                started=event.started
                track=event.tracks[event.name if cls is bay.LingfengBay else bits]
                clock.now=started+max(times[-1] for times in track.times.values())+.001
                before=copy.deepcopy(store.state)
                saved=store.path.read_bytes()
                for _ in range(2):
                    with patch('native_purchase_store.legacy.atomic_replace',side_effect=OSError('scene route save failed')) as write:
                        with self.assertRaisesRegex(OSError,'scene route save failed'):
                            event.poll(lambda: [])
                    write.assert_called_once()
                    self.assertEqual(event.started,started)
                    self.assertEqual(store.state,before)
                    self.assertEqual(store.path.read_bytes(),saved)
                    self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,before)
                with patch.object(store,'_commit',wraps=store._commit) as commit:
                    event.poll(lambda: [])
                commit.assert_called_once()
                self.assertEqual((event.step,event.started),(bits+1,None))
                self.assertEqual(store.state.wallets,before.wallets)
                self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,store.state)

    def test_xuhai_and_eastern_farewell_speeches_retry_without_replay(self):
        from native_purchase_store import PurchaseStore
        from story_places import JIANJUE_INNER, MOONLIT_DRINKING, WANXIANG_FAREWELL
        import story_xuhai_jianjue as inner
        import story_xuhai_rooftop as roof
        import story_wanxiang_farewell as farewell

        cases=((inner.JianjueInner,JIANJUE_INNER,11302,(inner.LISTEN,inner.DEPART)),
               (roof.MoonlitDrinking,MOONLIT_DRINKING,11301,(roof.ROOF,roof.DRINK)),
               (farewell.WanxiangFarewell,WANXIANG_FAREWELL,11105,(farewell.MOVIE,farewell.FAREWELL)))
        for cls,spec,map_id,steps in cases:
            for bits in steps:
                with self.subTest(quest=spec.quest,bits=bits):
                    slots=[str(p['instance_id']) for p in main.SHARED_STAGES[str(spec.quest)]['scene_npcs']['npcs']]
                    event,store,clock,world=self.scene(cls,spec,bits,map_id,slots=slots)
                    world.interaction_point=lambda actor: next(point for point in world.points.values()
                                                               if point['actor']==actor)
                    poll=(lambda: event.poll(lambda: [])) if cls is farewell.WanxiangFarewell else event.poll
                    if cls is inner.JianjueInner:
                        area=event.hall
                        position=(area['x'],area['y'],area['z'],area['layer'])
                    elif cls is roof.MoonlitDrinking:
                        area=event.roof
                        position=(area['x'],area['y'],area['z'],area['layer'])
                        world.talking=world.points['676']['actor']
                    else:
                        position=(*farewell.GRAVE[:2],0,farewell.GRAVE[2])
                        state=copy.deepcopy(store.state)
                        for location in (state.travel['location'],state.travel['instance']['location']):
                            location.update(x=position[0],y=position[1],layer=position[3])
                        store._commit(state)
                        event.d.context=store.state.travel['instance']
                    event.d._sample=lambda: (position,position)
                    if cls is inner.JianjueInner and bits==inner.DEPART:
                        delivered=poll()
                        clock.now=event.walk_started+event.departure.times['171'][-1]+.001
                        delivered+=poll()
                    elif cls is farewell.WanxiangFarewell and bits==farewell.MOVIE:
                        event.d._sample=lambda: None
                        delivered=event.start()
                    else:
                        delivered=poll()
                    self.assertGreater(event.next_line,0)
                    while event.lines:
                        clock.now=event.next_line
                        delivered+=poll()
                    clock.now=deadline=event.next_line
                    before=copy.deepcopy(store.state)
                    saved=store.path.read_bytes()
                    for _ in range(2):
                        with patch('native_purchase_store.legacy.atomic_replace',side_effect=OSError('farewell speech save failed')) as write:
                            with self.assertRaisesRegex(OSError,'farewell speech save failed'):
                                poll()
                        write.assert_called_once()
                        self.assertEqual(event.next_line,deadline)
                        self.assertEqual(store.state,before)
                        self.assertEqual(store.path.read_bytes(),saved)
                        self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,before)
                    with patch.object(store,'_commit',wraps=store._commit) as commit:
                        packets=poll()
                    commit.assert_called_once()
                    self.assertEqual((event.step,event.next_line),(bits+1,0))
                    self.assertTrue(set(delivered).isdisjoint(packets))
                    for field in ('wallets','actor_experience','items','powers'):
                        self.assertEqual(getattr(store.state,field),getattr(before,field))
                    self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,store.state)

    def test_wave_dialogue_full_speeches_retry_without_replay_or_skipping_next_scene(self):
        from native_purchase_store import PurchaseStore
        from story_places import YANYUN_CAMP, TIANLEI_DEPARTURE
        from story_yanyun_camp import YanyunCamp, LINES as CAMP_LINES
        from story_tianlei_departure import TianleiDeparture, LINES as DEPARTURE_LINES, MOVES, PLAN, BOARD

        cases=((YanyunCamp,YANYUN_CAMP,120004,0,CAMP_LINES,{}),
               (TianleiDeparture,TIANLEI_DEPARTURE,13852,PLAN,DEPARTURE_LINES[PLAN],MOVES.get(PLAN,{})))
        for cls,spec,map_id,bits,lines,moves in cases:
            with self.subTest(quest=spec.quest,bits=bits):
                slots=[str(p['instance_id']) for p in main.SHARED_STAGES[str(spec.quest)]['scene_npcs']['npcs']]
                event,store,clock,world=self.scene(cls,spec,bits,map_id,career=6 if cls is TianleiDeparture else 1,slots=slots)
                began=clock.now
                delivered=event.begin_lines(lines,moves)
                while event.lines:
                    clock.now=event.next_line
                    delivered+=event.poll()
                clock.now=deadline=event.next_line
                self.assertEqual(deadline-began,sum(duration for duration,_,_ in lines))
                cues=[event.cue(code,world.points[str(slot)]['actor'] if slot else 0) for _,code,slot in lines]
                self.assertEqual(delivered,cues)
                before=copy.deepcopy(store.state)
                saved=store.path.read_bytes()
                for _ in range(2):
                    with patch('native_purchase_store.legacy.atomic_replace',side_effect=OSError('wave dialogue save failed')) as write:
                        with self.assertRaisesRegex(OSError,'wave dialogue save failed'):
                            event.poll()
                    write.assert_called_once()
                    self.assertEqual(store.state,before)
                    self.assertEqual(store.path.read_bytes(),saved)
                    self.assertEqual(event.next_line,deadline)
                    self.assertFalse(event.lines)
                    self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,before)
                with patch.object(store,'_commit',wraps=store._commit) as commit:
                    packets=event.poll()
                commit.assert_called_once()
                self.assertEqual((event.step,event.next_line),(bits+1,0))
                self.assertTrue(set(cues).isdisjoint(packets))
                self.assertIsNone(world.talking)
                for field in ('wallets','actor_experience','items','powers'):
                    self.assertEqual(getattr(store.state,field),getattr(before,field))
                self.assertEqual(store.state.story_opening['receipt'],before.story_opening['receipt'])
                self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,store.state)
                with patch.object(store,'_commit',wraps=store._commit) as commit:
                    following=event.poll()
                commit.assert_not_called()
                self.assertEqual(event.step,bits+1)
                if cls is TianleiDeparture:
                    self.assertEqual(event.step,BOARD)
                    first=DEPARTURE_LINES[BOARD][0]
                    self.assertIn(event.cue(first[1],0),following)
                    self.assertGreater(event.next_line,deadline)
                else:
                    self.assertEqual(following,[b'leave'])
                    self.assertEqual(store.state.travel['instance']['phase'],'complete')

    def test_wave_custom_advances_clear_finished_deadline_only_after_committing(self):
        from importlib import import_module
        from native_purchase_store import PurchaseStore
        from story_dialogue import SceneDialogue, WaveDialogue
        from story_places import YANYUN_CAMP
        from story_tianlei_double import SPAR_REPORT, DONE as DOUBLE_DONE
        from story_tianlei_search import SAFE, EXPOSED, DONE as SEARCH_DONE, DECIDE, SEARCH, APPROACH, MARKS
        from story_wanxiang_strategy import DISCUSS, BOTH, FINALE, DONE as STRATEGY_DONE
        from story_youye_jianlong import INSPECT, INSPECTION

        cases=[('story_'+name,cls,row,0,1) for name,cls,row in (
            ('changsheng_dream','ChangshengDream',None),
            ('modern_shuangyue','ModernShuangyue','modern'),
            ('tianlei_double','TianleiDouble',None),('tianlei_search','TianleiSearch',None),
            ('wanxiang_strategy','WanxiangStrategy','wanxiang'),
            ('wanxiang_visit','WanxiangVisit','wanxiang'),
            ('wanxiang_inquiry','WanxiangInquiry','wanxiang'),
            ('wanxiang_union','WanxiangUnion','wanxiang'),
            ('wanxiang_painting','WanxiangPainting','wanxiang'),
            ('wanxiang_drunken','WanxiangDrunken','wanxiang'),
            ('wanxiang_trial','WanxiangTrial','wanxiang'),
            ('wanxiang_debate','WanxiangDebate','wanxiang'),
            ('wanxiang_cloudsea','WanxiangCloudsea','wanxiang'),
            ('wanxiang_daqian','WanxiangDaqian','wanxiang'),
            ('youye_jianlong','YouyeJianlong',None))]
        cases.extend((('story_tianlei_double','TianleiDouble',None,SPAR_REPORT,DOUBLE_DONE),
                      ('story_tianlei_search','TianleiSearch',None,SAFE,SEARCH_DONE),
                      ('story_tianlei_search','TianleiSearch',None,EXPOSED,DECIDE),
                      ('story_youye_jianlong','YouyeJianlong',None,INSPECT,INSPECT+1)))
        cases.extend((('story_wanxiang_strategy','WanxiangStrategy','wanxiang',DISCUSS,BOTH),
                      ('story_wanxiang_strategy','WanxiangStrategy','wanxiang',FINALE,STRATEGY_DONE)))
        cases.extend(('story_tianlei_search','TianleiSearch',None,SEARCH,SEARCH+mark)
                     for mark in MARKS.values())
        for module,name,row,bits,expected in cases:
            with self.subTest(scene=name,bits=bits,expected=expected):
                import story_places as places
                import story_modern_entry as modern
                base,store,clock,world=self.scene(SceneDialogue,YANYUN_CAMP,0,120004)
                state=copy.deepcopy(store.state)
                spec=YANYUN_CAMP
                if row:
                    state.story_opening=main_progress(6,3476,2)
                    if row=='wanxiang':
                        spec=getattr(places,module.removeprefix('story_').upper())
                        state.story_opening[row]=dict(quest=spec.quest,since=1760000000,bits=bits)
                    else:
                        state.story_opening=main_progress(1,2201,0)
                        state.story_opening[row]=dict(quest=27203,since=1760000000,bits=bits,
                            receipt=[f"{'b'*32}.{qid:064x}" for qid in modern.PATH[:modern.PATH.index(27203)]
                                     if qid in modern.PAID])
                else:
                    qid={'ChangshengDream':18145,'TianleiDouble':25559,
                         'TianleiSearch':25563,'YouyeJianlong':26027}[name]
                    career=next(c for c,path in main.SCHOOL_PATHS.items() if qid in path)
                    state.story_opening=main_progress(career,qid,bits)
                    spec=places.BY_QUEST[qid][1]
                store._commit(state)
                cls=getattr(import_module(module),name)
                event=object.__new__(cls)
                WaveDialogue.__init__(event,base.d,spec,(),stage=dict(battle_waves=[]))
                if name=='YouyeJianlong':
                    event.finish_at=1 if bits==INSPECT else None
                    event.entity=SimpleNamespace(instance=INSPECTION[0])
                if name=='TianleiSearch' and SEARCH<=bits<APPROACH:
                    event.entity=SimpleNamespace(instance=next(slot for slot,mark in MARKS.items()
                                                               if mark==expected-bits))
                arguments=(expected,) if name=='WanxiangStrategy' and bits else ()
                self.assertEqual(event.begin_lines(((5,0,0),),{}),[])
                clock.now=deadline=event.next_line
                self.assertIsNone(event.play_due())
                self.assertEqual(event.next_line,deadline)
                before=copy.deepcopy(store.state)
                saved=store.path.read_bytes()
                for _ in range(2):
                    with patch('native_purchase_store.legacy.atomic_replace',side_effect=OSError('custom wave save failed')) as write:
                        with self.assertRaisesRegex(OSError,'custom wave save failed'):
                            event.advance(*arguments)
                    write.assert_called_once()
                    self.assertEqual(store.state,before)
                    self.assertEqual(store.path.read_bytes(),saved)
                    self.assertEqual(event.next_line,deadline)
                    self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,before)
                event.advance(*arguments)
                self.assertEqual(event.step,expected)
                self.assertEqual(event.next_line,0)
                self.assertEqual(store.state.wallets,before.wallets)
                self.assertEqual(store.state.actor_experience,before.actor_experience)
                self.assertEqual(store.state.items,before.items)
                self.assertEqual(store.state.powers,before.powers)
                self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,store.state)
                self.assertEqual(event.begin_lines(((7,0,0),),{}),[])
                self.assertEqual(event.next_line,deadline+7)

    def test_wave_direct_commit_endings_retry_without_losing_finished_dialogue(self):
        from native_purchase_store import PurchaseStore
        from story_dialogue import SceneDialogue, WaveDialogue
        import story_places as places
        from story_places import QIN_YOUTH, TIANLEI_INQUIRY, YOUYE_INTRIGUE, YOUYE_MAZE, WANXIANG_MURDER, YANYUN_CAMP
        from story_qin_youth import QinYouth, VERIFY, TRUST, DONE as QIN_DONE
        from story_tianlei_inquiry import TianleiInquiry, EXPOSED, DECIDE
        from story_youye_intrigue import YouyeIntrigue, INVITATION, DONE as INTRIGUE_DONE
        from story_youye_maze import YouyeMaze, SAFE, DONE as MAZE_DONE
        from story_wanxiang_murder import WanxiangMurder, CLUES, QUESTION
        from story_wanxiang_main import TASKS

        cases=((QinYouth,QIN_YOUTH,VERIFY,QIN_DONE,True),
               (QinYouth,QIN_YOUTH,TRUST,QIN_DONE,True),
               (TianleiInquiry,TIANLEI_INQUIRY,EXPOSED,DECIDE,False),
               (YouyeIntrigue,YOUYE_INTRIGUE,INVITATION,INTRIGUE_DONE,False),
               (YouyeMaze,YOUYE_MAZE,SAFE,MAZE_DONE,True),
               (WanxiangMurder,WANXIANG_MURDER,0,1,False),
               (WanxiangMurder,WANXIANG_MURDER,CLUES,QUESTION,False))
        for cls,spec,bits,expected,combat in cases:
            with self.subTest(scene=cls.__name__,bits=bits):
                if cls is WanxiangMurder:
                    base,store,clock,world=self.scene(SceneDialogue,YANYUN_CAMP,0,120004)
                    state=copy.deepcopy(store.state)
                    state.story_opening=main_progress(6,3476,2)
                    state.story_opening['wanxiang']=dict(quest=spec.quest,since=1760000000,bits=bits)
                    store._commit(state)
                    event=object.__new__(cls)
                    WaveDialogue.__init__(event,base.d,spec,(),stage=TASKS[spec.quest])
                    rid=(5 << 48)|1
                    event.observing=1 if bits==0 else None
                    event.clues={rid:(dict(mark=1),None,None)}
                    event.visible={rid}
                else:
                    slots=[str(p['instance_id']) for p in main.SHARED_STAGES[str(spec.quest)]['scene_npcs']['npcs']]
                    career=next(c for c,path in main.SCHOOL_PATHS.items() if spec.quest in path)
                    base,store,clock,world=self.scene(SceneDialogue,spec,bits,places.BY_QUEST[spec.quest][0],career=career,slots=slots)
                    base.d.c.role=dict(career=6)
                    event=cls(base.d,spec)
                poll=(lambda:event.poll(lambda:[])) if combat else event.poll
                self.assertEqual(event.begin_lines(((5,0,0),),{}),[])
                clock.now=deadline=event.next_line
                before=copy.deepcopy(store.state)
                saved=store.path.read_bytes()
                for _ in range(2):
                    with patch('native_purchase_store.legacy.atomic_replace',side_effect=OSError('direct wave save failed')) as write:
                        with self.assertRaisesRegex(OSError,'direct wave save failed'):
                            poll()
                    write.assert_called_once()
                    self.assertEqual(store.state,before)
                    self.assertEqual(store.path.read_bytes(),saved)
                    self.assertEqual(event.next_line,deadline)
                    self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,before)
                with patch.object(store,'_commit',wraps=store._commit) as commit:
                    poll()
                commit.assert_called_once()
                self.assertEqual((event.step,event.next_line),(expected,0))
                self.assertEqual(store.state.wallets,before.wallets)
                self.assertEqual(store.state.actor_experience,before.actor_experience)
                self.assertEqual(store.state.items,before.items)
                self.assertEqual(store.state.powers,before.powers)
                self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,store.state)

    def test_wave_prompt_endings_restore_collection_and_follow_without_advancing(self):
        from story_dialogue import SceneDialogue
        import story_places as places
        from story_places import HANGZHOU_REUNION, HANGZHOU_PUZZLE
        from story_hangzhou_reunion import HangzhouReunion, RETRY
        from story_hangzhou_puzzle import HangzhouPuzzle, FOLLOW

        for cls,spec,bits in ((HangzhouReunion,HANGZHOU_REUNION,RETRY),
                              (HangzhouPuzzle,HANGZHOU_PUZZLE,FOLLOW)):
            with self.subTest(scene=cls.__name__):
                slots=[str(p['instance_id']) for p in main.SHARED_STAGES[str(spec.quest)]['scene_npcs']['npcs']]
                career=next(c for c,path in main.SCHOOL_PATHS.items() if spec.quest in path)
                base,store,clock,world=self.scene(SceneDialogue,spec,bits,places.BY_QUEST[spec.quest][0],career=career,slots=slots)
                event=cls(base.d,spec)
                if cls is HangzhouPuzzle:
                    event.follow_started=True
                self.assertEqual(event.begin_lines(((5,0,0),),{}),[])
                clock.now=event.next_line
                before=copy.deepcopy(store.state)
                with patch.object(store,'_commit',wraps=store._commit) as commit:
                    event.poll()
                commit.assert_not_called()
                self.assertEqual(store.state,before)
                self.assertEqual(event.next_line,0)
                if cls is HangzhouReunion:
                    with patch.object(event,'collect',return_value=[b'ready-to-collect']) as collect:
                        self.assertEqual(event.poll(),[b'ready-to-collect'])
                    collect.assert_called_once()
                else:
                    self.assertEqual(event.poll(),[])
                    self.assertEqual(event.step,FOLLOW)

    def test_xuhai_temple_finished_speeches_and_departure_retry_atomic_save(self):
        from native_purchase_store import PurchaseStore
        from story_places import TIANLONG_TEMPLE
        from story_xuhai_temple import TianlongTemple, GREETING, ELDER_WARNING, TOWER, DEPART, SPEECHES

        slots=[str(p['instance_id']) for p in main.SHARED_STAGES[str(TIANLONG_TEMPLE.quest)]['scene_npcs']['npcs']]
        for bits in (GREETING,ELDER_WARNING,TOWER,DEPART):
            with self.subTest(bits=bits):
                event,store,clock,world=self.scene(TianlongTemple,TIANLONG_TEMPLE,bits,11300,slots=slots)
                delivered=event.act_out(bits)
                while event.lines:
                    clock.now=event.next_line
                    delivered+=event.act_out(bits)
                started=event.started
                deadline=event.next_line
                track=event.tracks.get(bits)
                finish=max(times[-1] for times in track.times.values()) if track else 0
                clock.now=max(deadline,started+finish)+.001
                cues=[event.cue(code,world.points[str(slot)]['actor'] if slot else 0)
                      for _,code,slot in SPEECHES.get(bits,())]
                self.assertTrue(set(cues)<=set(delivered))
                before=copy.deepcopy(store.state)
                saved=store.path.read_bytes()
                for _ in range(2):
                    with patch('native_purchase_store.legacy.atomic_replace',side_effect=OSError('xuhai temple save failed')) as write:
                        with self.assertRaisesRegex(OSError,'xuhai temple save failed'):
                            event.act_out(bits)
                    write.assert_called_once()
                    self.assertEqual(store.state,before)
                    self.assertEqual(store.path.read_bytes(),saved)
                    self.assertEqual((event.next_line,event.started),(deadline,started))
                    self.assertFalse(event.lines)
                    self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,before)
                with patch.object(store,'_commit',wraps=store._commit) as commit:
                    packets=event.act_out(bits)
                commit.assert_called_once()
                self.assertEqual((event.step,event.next_line,event.started),(bits+1,0,None))
                self.assertTrue(set(cues).isdisjoint(packets))
                self.assertIsNone(world.talking)
                for field in ('wallets','actor_experience','items','powers'):
                    self.assertEqual(getattr(store.state,field),getattr(before,field))
                self.assertEqual(store.state.story_opening['receipt'],before.story_opening['receipt'])
                self.assertEqual(store.state.travel['instance']['phase'],
                                 'complete' if bits+1==TIANLONG_TEMPLE.done else 'active')
                self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,store.state)

    def test_snowbound_full_dialogues_save_failure_retries_finished_cue(self):
        from native_purchase_store import PurchaseStore
        from story_places import SNOWBOUND_TEMPLE
        from story_snowbound_temple import SnowboundTemple

        for bits,center,lines,seconds in ((0,(105009,118641),SnowboundTemple.approach,17),
                                         (1,(63007,94081),SnowboundTemple.assembly,166)):
            with self.subTest(bits=bits):
                slots={str(slot) for _,_,slot in lines if slot}
                event,store,clock,world=self.scene(SnowboundTemple,SNOWBOUND_TEMPLE,bits,13827,
                                                    career=10,slots=slots)
                world._refresh_native_position=lambda:dict(
                    position=(*center,0,0),physical_position=(*center,0))
                event.start()
                clock.now=event.intro_until
                began=clock.now
                delivered=event.poll()
                while event.lines:
                    clock.now=event.next_line
                    delivered+=event.poll()
                clock.now=deadline=event.next_line
                self.assertEqual(deadline-began,seconds)
                self.assertEqual(delivered,[event.cue(cue,world.points[str(slot)]['actor'] if slot else 0)
                                            for _,cue,slot in lines])
                before=copy.deepcopy(store.state)
                saved=store.path.read_bytes()
                for _ in range(2):
                    with patch('native_purchase_store.legacy.atomic_replace',
                               side_effect=OSError('snowbound dialogue save failed')) as write:
                        with self.assertRaisesRegex(OSError,'snowbound dialogue save failed'):
                            event.poll()
                    write.assert_called_once()
                    self.assertEqual(store.state,before)
                    self.assertEqual(store.path.read_bytes(),saved)
                    self.assertEqual(event.next_line,deadline)
                    self.assertFalse(event.lines)
                    self.assertEqual(world.talking,world.points['696']['actor'])
                    self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,before)
                with patch.object(store,'_commit',wraps=store._commit) as commit:
                    packets=event.poll()
                commit.assert_called_once()
                self.assertEqual((event.step,event.next_line),(bits+1,0))
                self.assertTrue(set(delivered).isdisjoint(packets))
                self.assertIsNone(world.talking)
                self.assertEqual(store.state.wallets,before.wallets)
                self.assertEqual(store.state.actor_experience,before.actor_experience)
                self.assertEqual(store.state.items,before.items)
                self.assertEqual(store.state.powers,before.powers)
                self.assertEqual(store.state.story_opening['receipt'],before.story_opening['receipt'])
                self.assertEqual(store.state.travel['instance']['phase'],
                                 'complete' if bits+1==SNOWBOUND_TEMPLE.done else 'active')
                self.assertEqual(PurchaseStore(store.path,store.actor,store.policies).state,store.state)

    def test_jiuhua_finale_dialogue_save_failure_keeps_finished_cue_for_retry(self):
        from native_purchase_store import PurchaseStore
        from story_places import BLOOD_TOWER_INFILTRATION, JIAYIN_FAREWELL, PEACOCK_ESTATE, YANLAI_HUT, ZHEGU_RIDGE
        from story_jiuhua_finale import BloodTowerInfiltration, JiayinFarewell, RENDEZVOUS, INFILTRATION_MOVIE, MEET
        from story_peacock_estate import PeacockEstate, GREET, DOOR, MOVIE, REPORT
        from story_yanlai_hut import YanlaiHut, LISTEN, DEPART as HUT_DEPART
        from story_zhegu_ridge import ZheguRidge, DEPART as RIDGE_DEPART

        cases = ((BloodTowerInfiltration, BLOOD_TOWER_INFILTRATION, 10116, (RENDEZVOUS, INFILTRATION_MOVIE)),
                 (JiayinFarewell, JIAYIN_FAREWELL, 10114, (MEET,)),
                 (PeacockEstate, PEACOCK_ESTATE, 10110, (GREET, DOOR, MOVIE, REPORT)),
                 (YanlaiHut, YANLAI_HUT, 10109, (LISTEN, HUT_DEPART)),
                 (ZheguRidge, ZHEGU_RIDGE, 10112, (RIDGE_DEPART,)))
        for cls, spec, map_id, checkpoints in cases:
            slots = [str(p['instance_id']) for p in main.SHARED_STAGES[str(spec.quest)]['scene_npcs']['npcs']]
            for bits in checkpoints:
                with self.subTest(quest=spec.quest, bits=bits):
                    event, store, clock, world = self.scene(cls, spec, bits, map_id, career=4, slots=slots)
                    poll = (lambda: event.poll(lambda: [])) if cls in (YanlaiHut, ZheguRidge) else event.poll
                    self.assertEqual(event.dialogue([(5, [b'final-cue'])]), [b'final-cue'])
                    clock.now = deadline = event.next_line
                    before = copy.deepcopy(store.state)
                    saved = store.path.read_bytes()
                    for attempt in range(2):
                        with patch('native_purchase_store.legacy.atomic_replace',
                                   side_effect=OSError('jiuhua dialogue save failed')) as write:
                            with self.assertRaisesRegex(OSError, 'jiuhua dialogue save failed'):
                                poll()
                        write.assert_called_once()
                        self.assertEqual(store.state, before)
                        self.assertEqual(store.path.read_bytes(), saved)
                        self.assertEqual(event.next_line, deadline)
                        self.assertEqual(event.lines, [])
                        self.assertEqual(world.talking, world.points['696']['actor'])
                        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                    with patch.object(store, '_commit', wraps=store._commit) as commit:
                        packets = poll()
                    commit.assert_called_once()
                    self.assertEqual(event.step, bits + 1)
                    self.assertEqual(event.next_line, 0)
                    self.assertNotIn(b'final-cue', packets)
                    self.assertIsNone(world.talking)
                    self.assertEqual(store.state.travel['instance']['phase'],
                                     'complete' if bits + 1 == spec.done else 'active')
                    self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)

    def test_peacock_finished_follow_save_failure_keeps_route_time_for_immediate_retry(self):
        from native_purchase_store import PurchaseStore
        from story_places import PEACOCK_ESTATE
        from story_peacock_estate import PeacockEstate, FOLLOW, DOOR

        slots = [str(p['instance_id']) for p in main.SHARED_STAGES[str(PEACOCK_ESTATE.quest)]['scene_npcs']['npcs']]
        event, store, clock, world = self.scene(PeacockEstate, PEACOCK_ESTATE, FOLLOW, 10110, career=4, slots=slots)
        event.started = started = clock.now
        track = event.tracks[FOLLOW]
        clock.now += max(times[-1] for times in track.times.values()) + 1
        event.d._sample = lambda: ((*event.follow_point, 0), (0, 0, 0))
        track.poll(clock.now - started)
        points = copy.deepcopy(world.points)
        before = copy.deepcopy(store.state)
        saved = store.path.read_bytes()
        for attempt in range(2):
            with patch('native_purchase_store.legacy.atomic_replace',
                       side_effect=OSError('peacock route save failed')) as write:
                with self.assertRaisesRegex(OSError, 'peacock route save failed'):
                    event.poll()
            write.assert_called_once()
            self.assertEqual(store.state, before)
            self.assertEqual(store.path.read_bytes(), saved)
            self.assertEqual(event.started, started)
            self.assertEqual(world.points, points)
            self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
        with patch.object(store, '_commit', wraps=store._commit) as commit:
            packets = event.poll()
        commit.assert_called_once()
        self.assertEqual(event.step, DOOR)
        self.assertIsNone(event.started)
        self.assertIn(event.cue(11662), packets)
        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)

    def test_late_wave_dialogue_save_failure_keeps_finished_cue_and_movie_for_retry(self):
        from native_purchase_store import PurchaseStore
        from story_places import TIANWU_MYSTERY, TIANWU_FIREFLIES, LIXIAN, WATER_DRAGON
        from story_tianwu_mystery import TianwuMystery, ARRIVE, DEFEATED
        from story_tianwu_fireflies import TianwuFireflies, MEET, LOOK, RESCUE, REVEAL, AFTERMATH, FAREWELL
        from story_lixian import LixianStory, PREVIEW, MEET as LIXIAN_MEET, CORE, BROKEN, SONG, PROPHECY, ELIXIR
        from story_dongyue_water_dragon import DongyueWaterDragon, DOCK, CAPE, MOVIES

        cases = ((TianwuMystery, TIANWU_MYSTERY, 160104, (ARRIVE, DEFEATED)),
                 (TianwuFireflies, TIANWU_FIREFLIES, 160107, (MEET, LOOK, RESCUE, REVEAL, AFTERMATH, FAREWELL)),
                 (LixianStory, LIXIAN, 13958, (PREVIEW, LIXIAN_MEET, CORE, BROKEN, SONG, PROPHECY, ELIXIR)),
                 (DongyueWaterDragon, WATER_DRAGON, 13976, (DOCK, CAPE)))
        for cls, spec, map_id, checkpoints in cases:
            for bits in checkpoints:
                with self.subTest(quest=spec.quest, bits=bits):
                    slots = [str(p['instance_id']) for p in main.SHARED_STAGES[str(spec.quest)]['scene_npcs']['npcs']]
                    event, store, clock, world = self.scene(cls, spec, bits, map_id, career=6, slots=slots)
                    if cls is LixianStory and bits == ELIXIR:
                        state = copy.deepcopy(store.state)
                        state.travel['instance']['location'].update({k:event.stage['areas']['300008'][k] for k in ('x','y','layer')})
                        store._commit(state)
                        event.d.context = store.state.travel['instance']
                    poll = (lambda: event.poll(lambda: [])) if cls in (TianwuMystery, TianwuFireflies) else event.poll
                    cue = event.cue(123)
                    self.assertEqual(event.begin_lines(((5,123,0),), {}), [cue])
                    clock.now = deadline = event.next_line
                    movie = MOVIES[0][2] if cls is DongyueWaterDragon and bits == CAPE else None
                    if cls is DongyueWaterDragon:
                        event.movie = movie
                    before = copy.deepcopy(store.state)
                    saved = store.path.read_bytes()
                    for attempt in range(2):
                        with patch('native_purchase_store.legacy.atomic_replace',
                                   side_effect=OSError('late wave save failed')) as write:
                            with self.assertRaisesRegex(OSError, 'late wave save failed'):
                                poll()
                        write.assert_called_once()
                        self.assertEqual(store.state, before)
                        self.assertEqual(store.path.read_bytes(), saved)
                        self.assertEqual(event.next_line, deadline)
                        self.assertEqual(event.lines, [])
                        self.assertEqual(world.talking, world.points['696']['actor'])
                        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                        if cls is DongyueWaterDragon:
                            self.assertEqual(event.movie, movie)
                    with patch.object(store, '_commit', wraps=store._commit) as commit:
                        packets = poll()
                    commit.assert_called_once()
                    self.assertEqual(event.step, bits + 1)
                    self.assertEqual(event.next_line, 0)
                    self.assertNotIn(cue, packets)
                    self.assertEqual(event.lines, [])
                    self.assertIsNone(world.talking)
                    if cls is DongyueWaterDragon:
                        self.assertIsNone(event.movie)
                    self.assertEqual(store.state.travel['instance']['phase'],
                                     'complete' if bits + 1 == spec.done else 'active')
                    self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)

    def test_diqiao_dialogue_save_failure_keeps_finished_cue_and_capture_for_retry(self):
        from native_purchase_store import PurchaseStore
        from story_diqiao import DiqiaoCamp
        from story_places import DIQIAO_CAMP

        slots = [str(p['instance_id']) for p in main.SCHOOLS[2]['scene_npcs']['10300']['npcs']]
        for bits in (19,20,57,58,60,62,65):
            with self.subTest(bits=bits):
                event, store, clock, world = self.scene(DiqiaoCamp, DIQIAO_CAMP, bits, 10300,
                                                        career=2, slots=slots)
                self.assertEqual(event.dialogue([(5,[b'final-cue'])]), [b'final-cue'])
                clock.now = deadline = event.next_line
                before = copy.deepcopy(store.state)
                saved = store.path.read_bytes()
                with patch('native_purchase_store.legacy.atomic_replace',
                           side_effect=OSError('diqiao save failed')) as write:
                    with self.assertRaisesRegex(OSError, 'diqiao save failed'):
                        event.poll(lambda: [])
                write.assert_called_once()
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), saved)
                self.assertEqual(event.next_line, deadline)
                self.assertFalse(event.reported_capture)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                with patch.object(store, '_commit', wraps=store._commit) as commit:
                    packets = event.poll(lambda: [])
                commit.assert_called_once()
                self.assertEqual(event.step, DIQIAO_CAMP.done if bits == 62 else bits + 1)
                self.assertEqual(event.next_line, 0)
                self.assertNotIn(b'final-cue', packets)
                self.assertEqual(event.reported_capture, bits == 65)
                self.assertIsNone(world.talking)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)

    def test_diqiao_finished_routes_save_failure_keep_walks_for_retry(self):
        from native_purchase_store import PurchaseStore
        from story_diqiao import DiqiaoCamp
        from story_dialogue import ScenePath
        from story_places import DIQIAO_CAMP

        slots = [str(p['instance_id']) for p in main.SCHOOLS[2]['scene_npcs']['10300']['npcs']]
        for bits, walkers in ((0,('330',)), (1,('330',)), (35,('131',)),
                              (36,('705','706')), (55,('707',)), (61,('709',)), (63,('710',))):
            with self.subTest(bits=bits):
                event, store, clock, world = self.scene(DiqiaoCamp, DIQIAO_CAMP, bits, 10300,
                                                        career=2, slots=slots)
                event.d.effect = SimpleNamespace(powers=dict(store.state.powers))
                event.d.c.active = [SimpleNamespace(learn_packet=b'learned')]
                for slot in walkers:
                    walk = event.walks[slot] = ScenePath(event, slot)
                    route = event.routes[slot]
                    if bits == 0:
                        route = route[:2]
                    elif bits == 1:
                        route = route[1:]
                    walk.leg = len(route)
                    walk.ready_at = clock.now
                    self.assertEqual(walk.poll(route, advance=False), [])
                    self.assertTrue(walk.finished)
                walks = dict(event.walks)
                before = copy.deepcopy(store.state)
                saved = store.path.read_bytes()
                with patch('native_purchase_store.legacy.atomic_replace',
                           side_effect=OSError('diqiao route save failed')) as write:
                    with self.assertRaisesRegex(OSError, 'diqiao route save failed'):
                        event.poll(lambda: [])
                write.assert_called_once()
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), saved)
                self.assertEqual(event.walks, walks)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                with patch.object(store, '_commit', wraps=store._commit) as commit:
                    packets = event.poll(lambda: [])
                commit.assert_called_once()
                self.assertEqual(event.step, bits + 1)
                self.assertEqual(event.walks, {})
                self.assertEqual(packets.count(b'learned'), int(bits == 1))
                if bits != 1:
                    self.assertIsNone(world.talking)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)

    def test_xuhai_dialogue_save_failure_keeps_finished_deadline_for_retry(self):
        from native_purchase_store import PurchaseStore
        from story_places import BAILU_ESCORT, CANGYUE_RACE
        from story_xuhai_bailu import BailuEscort, MEET, FAREWELL
        from story_xuhai_cangyue import CangyueRace, READY, WIN, LOSS

        cases = ((BailuEscort, BAILU_ESCORT, 11310, MEET),
                 (BailuEscort, BAILU_ESCORT, 11310, FAREWELL),
                 (CangyueRace, CANGYUE_RACE, 11311, READY),
                 (CangyueRace, CANGYUE_RACE, 11311, WIN),
                 (CangyueRace, CANGYUE_RACE, 11311, LOSS))
        for cls, spec, map_id, bits in cases:
            with self.subTest(quest=spec.quest, bits=bits):
                event, store, clock, world = self.scene(cls, spec, bits, map_id)
                poll = (lambda: event.poll(lambda: [])) if cls is BailuEscort else event.poll
                self.assertEqual(event.dialogue([(5, [b'final-cue'])]), [b'final-cue'])
                clock.now = deadline = event.next_line
                before = copy.deepcopy(store.state)
                saved = store.path.read_bytes()
                with patch('native_purchase_store.legacy.atomic_replace',
                           side_effect=OSError('late mainline save failed')) as write:
                    with self.assertRaisesRegex(OSError, 'late mainline save failed'):
                        poll()
                write.assert_called_once()
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), saved)
                self.assertEqual(event.next_line, deadline)
                self.assertEqual(event.lines, [])
                self.assertEqual(world.talking, world.points['696']['actor'])
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                with patch.object(store, '_commit', wraps=store._commit) as commit:
                    packets = poll()
                commit.assert_called_once()
                expected = bits + 1 if cls is BailuEscort or bits == READY else spec.done
                self.assertEqual(event.step, expected)
                self.assertEqual(event.next_line, 0)
                self.assertNotIn(b'final-cue', packets)
                self.assertEqual(event.lines, [])
                if expected == spec.done:
                    self.assertEqual(store.state.travel['instance']['phase'], 'complete')
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)

    def test_bailu_escort_save_failure_keeps_elapsed_walk_for_immediate_retry(self):
        from native_purchase_store import PurchaseStore
        from story_places import BAILU_ESCORT
        from story_xuhai_bailu import BailuEscort, CROSS, APPROACH, RESCUE, TRACKS

        for bits in (CROSS, APPROACH, RESCUE):
            with self.subTest(bits=bits):
                event, store, clock, _ = self.scene(BailuEscort, BAILU_ESCORT, bits, 11310)
                slot, route = TRACKS[bits]
                track = event.tracks[bits]
                event.started = started = clock.now
                clock.now += track.times[str(slot)][-1] + 1
                sample = (tuple(event.stage['routes'][str(route)][-1][:4]), (0, 0, 0))
                before = copy.deepcopy(store.state)
                saved = store.path.read_bytes()
                with patch('native_purchase_store.legacy.atomic_replace',
                           side_effect=OSError('escort save failed')) as write:
                    with self.assertRaisesRegex(OSError, 'escort save failed'):
                        event.walk(bits, sample)
                write.assert_called_once()
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), saved)
                self.assertEqual(event.started, started)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                with patch.object(store, '_commit', wraps=store._commit) as commit:
                    event.walk(bits, sample)
                commit.assert_called_once()
                self.assertEqual(event.step, bits + 1)
                self.assertIsNone(event.started)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)

    def test_cangyue_result_save_failure_keeps_race_cues_and_route_for_retry(self):
        from native_purchase_store import PurchaseStore
        from story_places import CANGYUE_RACE
        from story_xuhai_cangyue import CangyueRace, RACING, WIN, LOSS

        for player_won in (None, True, False):
            with self.subTest(player_won=player_won):
                event, store, clock, world = self.scene(CangyueRace, CANGYUE_RACE, RACING, 11311)
                event.started = clock.now
                event.player_won = player_won
                event.track.legs['696'] = (0, True)
                clock.now += event.finish_time + 1
                cues = list(event.pending_cues)
                legs = dict(event.track.legs)
                points = copy.deepcopy(vars(world))
                before = copy.deepcopy(store.state)
                saved = store.path.read_bytes()
                with patch.object(event, 'finish_sample', return_value=True):
                    with patch('native_purchase_store.legacy.atomic_replace',
                               side_effect=OSError('race result save failed')) as write:
                        with self.assertRaisesRegex(OSError, 'race result save failed'):
                            event.poll()
                    write.assert_called_once()
                    self.assertEqual(store.state, before)
                    self.assertEqual(store.path.read_bytes(), saved)
                    self.assertEqual(event.pending_cues, cues)
                    self.assertEqual(event.track.legs, legs)
                    self.assertEqual(vars(world), points)
                    self.assertIs(event.player_won, player_won)
                    self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                    with patch.object(store, '_commit', wraps=store._commit) as commit:
                        packets = event.poll()
                    commit.assert_called_once()
                    self.assertEqual(event.step, WIN if player_won else LOSS)
                    self.assertEqual(store.state.travel['instance']['phase'], 'active')
                    self.assertEqual(event.pending_cues, [])
                    for _, cue in cues:
                        self.assertEqual(packets.count(event.cue(cue, world.points['696']['actor'])), 1)
                    saved = store.path.read_bytes()
                    with patch.object(store, '_commit', wraps=store._commit) as commit:
                        following = event.poll()
                    commit.assert_not_called()
                    self.assertEqual(store.path.read_bytes(), saved)
                    for _, cue in cues:
                        self.assertNotIn(event.cue(cue, world.points['696']['actor']), following)
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)

    def test_youye_cemetery_full_rescue_movie_retries_atomic_save_before_cleanup(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from native_purchase_store import PurchaseStore
        from story_dungeon import StoryDungeon
        from story_places import YOUYE_CEMETERY, SHARED_SCENES
        from story_youye_cemetery import YouyeCemetery, RESCUE, REGROUP, PROPS, MOVIE

        spec = YOUYE_CEMETERY
        self.assertIs(SHARED_SCENES[13894], spec)
        self.assertEqual((spec.quest, spec.plane, spec.event, spec.done), (26041, 517294, 18594, 149))
        for model in range(3):
            with self.subTest(model=model):
                with TemporaryDirectory() as temporary:
                    temporary_path = Path(temporary)
                    store = PurchaseStore(temporary_path / 'cemetery.json', 1001, {},
                                          wall_clock=lambda: 1760000100, mono_clock=lambda: 10)
                    state = copy.deepcopy(store.state)
                    state.story_opening = main_progress(12, spec.quest, RESCUE)
                    origin = dict(map_id=spec.world, x=0, y=0, z=0, layer=0, direction=0.0)
                    location = dict(origin, map_id=13894)
                    state.travel['location'] = location
                    state.travel['instance'] = dict(id=42, plane_id=spec.plane, map_id=13894,
                        origin=origin, location=location, created=1760000000, phase='active',
                        session='cemetery-rescue-test', hp={}, dead=[], casts=[])
                    store._commit(state)
                    clock = SimpleNamespace(now=10.0)
                    stage = main.SHARED_STAGES[str(spec.quest)]
                    points = {}
                    for row in stage['scene_npcs']['npcs']:
                        point = copy.deepcopy(row)
                        slot = str(point['instance_id'])
                        point.update(actor=(2 << 48) | int(slot),
                                     x=point['position']['x'], y=point['position']['y'])
                        points[slot] = point
                    world = SimpleNamespace(scene=42, points=points,
                        visible={point['actor'] for point in points.values()},
                        talking=points['2']['actor'],
                        heights={slot: round(point['position']['z'] / 2) for slot, point in points.items()},
                        height_details={slot: dict(z_factor=2, physical_z=point['position']['z'],
                            wire_z=round(point['position']['z'] / 2)) for slot, point in points.items()})
                    instances = SimpleNamespace(designer_instance=None, designer_logic=None)
                    mall = SimpleNamespace(actor=store.actor, store=store)
                    role = dict(actor_id=store.actor, career=12, level=99, model=f'{model:08x}')
                    controller = SimpleNamespace(npcs=world, role=role, profile=dict(id=12, level=99),
                        active=[SimpleNamespace(entry_skills=None), SimpleNamespace(), mall],
                        instances=instances, scene_ready=True, scene_cleanup=[])
                    dungeon = StoryDungeon(controller, None, lambda *args, **kwargs: None,
                                           clock=lambda: clock.now, supported_maps={13894})
                    self.assertTrue(dungeon.scene_loaded(13894))
                    event = dungeon.school_event
                    self.assertIsInstance(event, YouyeCemetery)
                    self.assertTrue(dungeon.active())
                    self.assertEqual(event.step, 146)
                    self.assertEqual(event.movie, MOVIE[model])
                    self.assertFalse(event.movie_active)
                    self.assertEqual(len(points), 25)
                    self.assertTrue(all(points[slot]['story_steps'] == (RESCUE,) for slot in PROPS))
                    before = copy.deepcopy(store.state)
                    saved = store.path.read_bytes()

                    prop = points[PROPS[0]]['actor']
                    world.visible.remove(prop)
                    self.assertEqual(event.poll(lambda: []), [])
                    self.assertFalse(event.movie_active)
                    self.assertEqual(event.next_line, 0)
                    world.visible.add(prop)

                    batches = [event.poll(lambda: [])]
                    self.assertTrue(event.movie_active)
                    sequence = tuple(event.sequence)
                    codes = (MOVIE[model][0], 693276, MOVIE[model][1], 693298, 693302,
                             693305, MOVIE[model][2], 693323, 691991)
                    self.assertEqual(tuple(code for _, code, _ in sequence), codes)
                    self.assertEqual(stage['movie_seconds'], 145)
                    self.assertEqual(sum(delay for delay, _, _ in sequence), 147)
                    while event.lines:
                        clock.now = event.next_line
                        batches.append(event.poll(lambda: []))
                        self.assertEqual(event.step, RESCUE)
                        self.assertTrue(event.movie_active)
                    self.assertEqual(len(batches), 9)
                    self.assertEqual([packet for batch in batches for packet in batch],
                                     [event.cue(code) for code in codes])
                    deadline = event.next_line
                    self.assertEqual(deadline, 157)
                    self.assertEqual(event.line_index, 9)
                    self.assertEqual(store.state, before)
                    self.assertEqual(store.path.read_bytes(), saved)
                    cleanup = [event.cue(event.movie[-1]), event.cue(693323), event.cue(691991)]
                    common = [event.cue(691724), event.cue(693049), event.cue(691989), dungeon._camp(())]
                    self.assertEqual(dungeon.before_leave(), cleanup + common)
                    clock.now = deadline - 0.001
                    self.assertEqual(event.poll(lambda: []), [])
                    self.assertEqual(store.path.read_bytes(), saved)
                    clock.now = deadline
                    with patch('native_purchase_store.legacy.atomic_replace',
                               side_effect=OSError('cemetery movie save failed')) as write:
                        for attempt in (1, 2):
                            with self.subTest(attempt=attempt):
                                with self.assertRaisesRegex(OSError, 'cemetery movie save failed'):
                                    event.poll(lambda: [])
                                self.assertEqual(write.call_count, attempt)
                                self.assertEqual(store.state, before)
                                self.assertEqual(store.path.read_bytes(), saved)
                                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies,
                                    wall_clock=lambda: 1760000100).state, before)
                                self.assertEqual(event.step, RESCUE)
                                self.assertTrue(event.movie_active)
                                self.assertEqual(event.next_line, deadline)
                                self.assertEqual(event.lines, [])
                                self.assertEqual(event.line_index, 9)
                                self.assertEqual(world.talking, points['2']['actor'])
                                self.assertEqual(clock.now, deadline)
                                self.assertEqual(list(temporary_path.iterdir()), [store.path])
                                self.assertEqual(dungeon.before_leave(), cleanup + common)
                    with patch.object(store, '_commit', wraps=store._commit) as commit:
                        packets = event.poll(lambda: [])
                    commit.assert_called_once()
                    self.assertEqual(clock.now, deadline)
                    self.assertEqual(event.step, REGROUP)
                    self.assertFalse(event.movie_active)
                    self.assertEqual(event.next_line, 0)
                    self.assertEqual(event.lines, [])
                    self.assertIsNone(world.talking)
                    expected = copy.deepcopy(before)
                    expected.story_opening['bits'] = REGROUP
                    self.assertEqual(store.state, expected)
                    self.assertEqual(PurchaseStore(store.path, store.actor, store.policies,
                        wall_clock=lambda: 1760000100).state, expected)
                    self.assertEqual(store.state.travel['instance']['phase'], 'active')
                    for code in codes:
                        self.assertNotIn(event.cue(code), packets)
                    self.assertEqual(dungeon.before_leave(), common)
                    saved = store.path.read_bytes()
                    with patch.object(store, '_commit', wraps=store._commit) as commit:
                        self.assertEqual(event.poll(lambda: []), [])
                    commit.assert_not_called()
                    self.assertEqual(store.state, expected)
                    self.assertEqual(store.path.read_bytes(), saved)
                    self.assertEqual(list(temporary_path.iterdir()), [store.path])
                self.assertFalse(temporary_path.exists())


class BranchSnapshotTests(unittest.TestCase):
    def test_quest_status_knows_all_branch_stages_without_accepting_them_at_opening(self):
        from xinfa_tengxin_intro import QUEST as INTRO_QUEST

        known = (frozenset(main.GROUPS) | frozenset(branch.TASKS)
                 | frozenset(main.story_meditation_branch.TASKS)
                 | frozenset(main.story_modern_entry.TASKS) | {INTRO_QUEST})
        for quest_id in (31, 2700):
            with self.subTest(opening=quest_id):
                progress = dict(quest=quest_id, since=1760000000, bits=0, receipt='')
                main.validate(progress)
                status = main.quest_status(progress, 1, 1760000200)
                self.assertEqual(status['known'], known)
                self.assertNotIn(INTRO_QUEST, status['accepted'] | status['committed'])
                self.assertFalse(status['accepted'] & branch.TASKS.keys())
                self.assertFalse(status['committed'] & branch.TASKS.keys())
        for career in (6, 10, 12):
            for quest_id in branch.PATH:
                with self.subTest(career=career, branch=quest_id):
                    progress = main_progress(career, 3476, 2)
                    progress['wanxiang'] = dict(quest=quest_id, since=1760000100, bits=0)
                    main.validate(progress)
                    before = copy.deepcopy(progress)
                    status = main.quest_status(progress, 200, 1760000200)
                    self.assertTrue(set(branch.PATH) <= status['known'])
                    self.assertIn(quest_id, status['accepted'])
                    self.assertNotIn(quest_id, status['committed'])
                    self.assertTrue(status['accepted'].isdisjoint(status['committed']))
                    self.assertTrue(status['accepted'] | status['committed'] <= status['known'])
                    self.assertEqual(progress, before)

    def test_backfill_waits_for_delivered_prerequisite_and_preserves_existing_branch(self):
        service = branch.WanxiangMain(SimpleNamespace(clock=lambda: 1760000100))
        for bits in (0, 1):
            with self.subTest(prerequisite_bits=bits):
                progress = main_progress(6, 2646, bits)
                main.validate(progress)
                before = copy.deepcopy(progress)
                self.assertFalse(service.prepare(SimpleNamespace(story_opening=progress)))
                self.assertEqual(progress, before)
        progress = main_progress(12, 3301)
        self.assertTrue(service.prepare(SimpleNamespace(story_opening=progress)))
        progress['wanxiang'].update(quest=17179, bits=2)
        before = copy.deepcopy(progress)
        self.assertFalse(service.prepare(SimpleNamespace(story_opening=progress)))
        self.assertEqual(progress, before)
        main.validate(progress)

    def test_terminal_snapshots_keep_career_openings_and_require_branch_prerequisite(self):
        for career, path in main.SCHOOL_PATHS.items():
            terminal = path[-1]
            with self.subTest(career=career, terminal=terminal):
                progress = main_progress(career, terminal, main.TERMINAL_STAGES[terminal])
                main.validate(progress)
                accepted, done = main.rows(progress, 200, 1760000200)
                self.assertEqual(accepted, [])
                self.assertIn(terminal, done)
                self.assertIn(main.SCHOOLS[career]['quest'], done)
                for other, school in main.SCHOOLS.items():
                    if other != career:
                        self.assertNotIn(school['quest'], done)
                service = branch.WanxiangMain(SimpleNamespace(clock=lambda: 1760000100))
                prepared = service.prepare(SimpleNamespace(story_opening=progress))
                self.assertEqual(prepared, 2646 in path[:path.index(terminal)])
                if not prepared:
                    self.assertNotIn('wanxiang', progress)
                    progress['wanxiang'] = dict(quest=17179, since=1760000100, bits=2)
                    with self.assertRaisesRegex(ValueError, '万象主线缺少侠客岛章末前置'):
                        main.validate(progress)
                    continue
                progress['wanxiang'].update(quest=17179, bits=2)
                main.validate(progress)
                accepted, done = main.rows(progress, 200, 1760000200)
                held = {row.quest_id: row for row in accepted}
                self.assertEqual(set(held), {3491, 17179})
                self.assertEqual(held[3491].counters, (1, 0, 0, 0, 0, 0, 0, 0))
                self.assertEqual(held[17179].counters, (0, 1, 0, 0, 0, 0, 0, 0))
                self.assertEqual(held[17179].accept_time, 1760000100)
                self.assertTrue({terminal, 63012, 3490, 17178} <= done)
                self.assertTrue(set(held).isdisjoint(done))
                q.build_snapshot(1, 1760000200, accepted=accepted, committed=done)

    def test_3476_delivery_and_visit_completion_use_separate_bits(self):
        for career in (6, 10, 12):
            for terminal_bits in (0, 1, 2):
                for visit_bits in (5, 6):
                    with self.subTest(career=career, terminal=terminal_bits, visit=visit_bits):
                        progress = main_progress(career, 3476, terminal_bits)
                        progress['wanxiang'] = dict(quest=17188, since=1760000100, bits=visit_bits)
                        main.validate(progress)
                        accepted, done = main.rows(progress, 200, 1760000200)
                        held = {row.quest_id: row for row in accepted}
                        self.assertEqual(3476 in done, terminal_bits == 2)
                        self.assertEqual(3476 in held, terminal_bits != 2)
                        if terminal_bits != 2:
                            self.assertEqual(held[3476].counters[0], terminal_bits)
                        self.assertEqual(held[3493].counters, (0,) * 8)
                        self.assertEqual(held[17188].counters[0], int(visit_bits == 6))
                        self.assertNotIn(17188, done)
                        self.assertNotIn(3493, done)
                        self.assertTrue({63012, 3490, 3491, 3492} <= done)
                        self.assertTrue(set(held).isdisjoint(done))


class BranchBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.h = opening_fixture.OpeningTests()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)

    def start_at_terminal(self, *, career=6, delivered=False, branch_quest=63012, branch_bits=0):
        h = self.h
        self.world, self.dungeon, self.terrain, _ = h.late_story_fixture(3476, career, 1152)
        h.late_story_load(10097)
        state = copy.deepcopy(h.store.state)
        state.story_opening['bits'] = 2 if delivered else 0
        state.story_opening['wanxiang'].update(quest=branch_quest, bits=branch_bits)
        h.store._commit(state)
        return h.session.calendar.force_quick.story

    def reload(self):
        h = self.h
        h.session = h.fixture.fresh()
        h.fixture.login(h.session)
        packets = h.fixture.select(h.session, h.role)
        h.store = h.session.active[2].store
        self.world, self.dungeon = h.session.npcs, h.session.dungeon
        self.world.terrain = self.dungeon.terrain = self.terrain
        return [*packets, *h.late_story_load(h.session.travel.location['map_id'])]

    def assert_snapshot(self, packets):
        h = self.h
        snapshot = [packet for packet in packets if op(packet) == q.SNAPSHOT][-1]
        cpu = original_protocol.QuestProtocol().decode(snapshot, 0x3ace3a0)
        base = original_protocol.OUTPUT + 12
        accepted = {}
        for index in range(cpu.read(base, 4)):
            start = base + 4 + index * 0x128
            accepted[cpu.read(start, 4)] = tuple(cpu.read(start + 18 + 4*i, 4) for i in range(8))
        quick = h.session.calendar.force_quick
        expected, done = main.rows(h.store.state.story_opening, h.session.role['level'], quick.clock())
        story_ids = set(main.GROUPS) | set(branch.TASKS)
        self.assertEqual(set(accepted) & story_ids, {row.quest_id for row in expected})
        for row in expected:
            self.assertEqual(accepted[row.quest_id], row.counters)
        committed = {qid for qid in story_ids
                     if cpu.read(base + 0x73a4 + qid//8, 1) & (1 << (qid % 8))}
        self.assertEqual(committed, done)

    def test_main_delivery_keeps_partial_branch_and_career_after_relogin(self):
        h = self.h
        self.world, self.dungeon, self.terrain, _ = h.late_story_fixture(3301, 10, 1152)
        h.late_story_load(10097)
        story = h.session.calendar.force_quick.story
        state = copy.deepcopy(h.store.state)
        state.story_opening['wanxiang'].update(quest=17179, since=1760000100, bits=2)
        h.store._commit(state)
        branch_before = copy.deepcopy(state.story_opening['wanxiang'])
        with patch.object(story.quick, 'clock', return_value=state.story_opening['since'] + 2):
            story.poll()
            packets = h.submit(3301)
        following = main.SCHOOL_PATHS[10][main.SCHOOL_PATHS[10].index(3301) + 1]
        self.assertEqual(h.store.state.story_opening['quest'], following)
        self.assertEqual(h.store.state.story_opening['wanxiang'], branch_before)
        self.assert_snapshot(packets)
        self.assert_snapshot(self.reload())
        self.assertEqual(h.store.state.story_opening['wanxiang'], branch_before)
        status = main.quest_status(h.store.state.story_opening, h.session.role['level'], story.quick.clock())
        self.assertIn(main.SCHOOLS[10]['first'], status['committed'])
        for career in (6, 12):
            self.assertNotIn(main.SCHOOLS[career]['first'], status['committed'])

    def test_legacy_delivered_main_backfills_branch_and_can_continue_after_relogin(self):
        from gm_online_level import OnlineLevel

        h = self.h
        self.start_at_terminal(career=12, delivered=True)
        state = copy.deepcopy(h.store.state)
        del state.story_opening['wanxiang']
        h.store._commit(state)
        primary = copy.deepcopy(state.story_opening)
        self.assert_snapshot(self.reload())
        progress = h.store.state.story_opening
        self.assertEqual({k: v for k, v in progress.items() if k != 'wanxiang'}, primary)
        self.assertEqual((progress['wanxiang']['quest'], progress['wanxiang']['bits']), (63012, 0))
        h.submit(3476, -1)
        OnlineLevel(h.session)(h.session.active[2], h.session.role,
                               dict(action='set_level', level=155), 'd'*32)
        h.session.calendar.force_quick.story.poll()
        self.assert_snapshot(h.submit(63012))
        self.assertEqual(h.store.state.story_opening['wanxiang']['quest'], 17175)
        self.assertEqual({k: v for k, v in h.store.state.story_opening.items() if k != 'wanxiang'}, primary)
        saved = copy.deepcopy(h.store.state.story_opening)
        self.assert_snapshot(self.reload())
        self.assertEqual(h.store.state.story_opening, saved)
        h.submit(3476, -1)
        h.submit(63012, -1)

    def test_terminal_delivery_relogin_and_branch_level_reward_do_not_reopen_main(self):
        from gm_online_level import OnlineLevel

        h = self.h
        story = self.start_at_terminal()
        OnlineLevel(h.session)(h.session.active[2], h.session.role,
                               dict(action='set_level', level=200), 'e'*32)
        story.poll()
        self.assertEqual(h.store.state.story_opening['bits'], 1)
        packets = h.submit(3476)
        self.assertEqual(h.store.state.story_opening['bits'], 2)
        self.assert_snapshot(packets)
        saved = copy.deepcopy(h.store.state)
        self.assert_snapshot(self.reload())
        self.assertEqual(h.store.state.story_opening, saved.story_opening)
        h.submit(3476, -1)
        h.submit(3475, -1)
        packets = h.submit(63012)
        self.assertEqual(h.store.state.story_opening['wanxiang']['quest'], 17175)
        self.assertEqual(h.store.state.story_opening['bits'], 2)
        self.assertEqual(h.store.state.story_opening['receipt'], saved.story_opening['receipt'])
        self.assertEqual(h.store.state.wallets, saved.wallets)
        self.assertEqual(h.store.state.items, saved.items)
        self.assertEqual(h.store.state.actor_experience, saved.actor_experience)
        self.assert_snapshot(packets)
        h.submit(63012, -1)
        self.assert_snapshot(self.reload())
        h.submit(3476, -1)
        h.submit(63012, -1)

    def test_parallel_parent_rewards_survive_relogin_and_commit_failure_once(self):
        h = self.h
        self.start_at_terminal(delivered=True)
        for qid, following in ((3490, 17178), (3491, 17183), (3492, 17188), (3493, 17190)):
            with self.subTest(quest=qid):
                state = copy.deepcopy(h.store.state)
                state.story_opening['wanxiang'].update(quest=qid, bits=0)
                h.store._commit(state)
                before = copy.deepcopy(h.store.state)
                saved = h.store.path.read_bytes()
                with patch.object(h.store, '_commit', side_effect=OSError('boundary save failure')) as commit:
                    h.submit(qid, -1)
                    commit.assert_called_once()
                self.assertEqual(h.store.state, before)
                self.assertEqual(h.store.path.read_bytes(), saved)
                packets = h.submit(qid)
                reward = branch.TASKS[qid]['reward']
                after = copy.deepcopy(h.store.state)
                self.assertEqual(after.wallets['bound_silver'], before.wallets.get('bound_silver', 0) + reward['silver'])
                self.assertEqual(after.wallets['xiuwei'], before.wallets.get('xiuwei', 0) + reward['xiuwei'])
                for item in reward.get('goods', ()):
                    old = sum(i.template_id == item['id'] for i in before.items)
                    new = sum(i.template_id == item['id'] for i in after.items)
                    self.assertEqual(new, old + item['count'])
                self.assertEqual(after.story_opening['wanxiang']['quest'], following)
                self.assertEqual({k: v for k, v in after.story_opening.items() if k != 'wanxiang'},
                                 {k: v for k, v in before.story_opening.items() if k != 'wanxiang'})
                self.assertEqual(after.actor_experience, before.actor_experience)
                self.assert_snapshot(packets)
                h.submit(qid, -1)
                self.assert_snapshot(self.reload())
                h.submit(qid, -1)
                self.assertEqual(h.store.state.story_opening, after.story_opening)
                self.assertEqual(h.store.state.wallets, after.wallets)
                self.assertEqual(h.store.state.items, after.items)

    def test_foreign_school_future_branch_and_invalid_submit_preserve_both_progresses(self):
        h = self.h
        self.start_at_terminal(delivered=True, branch_quest=3493)
        before = copy.deepcopy(h.store.state)
        saved = h.store.path.read_bytes()
        for qid in (main.SCHOOLS[1]['first'], main.SCHOOLS[10]['first'], 3475, 3476,
                    63012, 17175, 3490, 3491, 3492, 17188, 17189, 17190, 3494):
            with self.subTest(quest=qid):
                h.submit(qid, -1)
                self.assertEqual(h.store.state, before)
                self.assertEqual(h.store.path.read_bytes(), saved)
        for mid, body in ((q.ACCEPT_REQ, struct.pack('>IB', 3493, 0)),
                          (q.CANCEL_REQ, struct.pack('>I', 3493)),
                          (q.COMMIT_REQ, struct.pack('>IBI', 3493, 0, 1)),
                          (q.COMMIT_REQ, struct.pack('>IBII', 3493, 3, 1, 0))):
            with self.subTest(mid=mid, body=body.hex()):
                packets = h.send(mid, body)
                rsp = {q.ACCEPT_REQ: q.ACCEPT_RSP, q.CANCEL_REQ: q.CANCEL_RSP,
                       q.COMMIT_REQ: q.COMMIT_RSP}[mid]
                self.assertIn(q.build_result(rsp, 3493, -1), packets)
                self.assertEqual(h.store.state, before)
                self.assertEqual(h.store.path.read_bytes(), saved)
        actor = h.role['actor_id']
        body = struct.pack('>IBI', 3493, 0, 0)
        wire = partner_request(q.COMMIT_REQ, actor + 1, body)
        packets = h.session.calendar.force_quick.story.handle(q.COMMIT_REQ, wire)
        self.assertIn(q.build_result(q.COMMIT_RSP, 3493, -1), packets)
        self.assertEqual(h.store.state, before)
        self.assertEqual(h.store.path.read_bytes(), saved)

    def test_wrong_layer_cannot_finish_area_or_talk_while_main_is_delivered(self):
        h = self.h
        story = self.start_at_terminal(delivered=True, branch_quest=17178)
        target = branch.TASKS[17178]['targets'][0]
        region = target['region']
        before = copy.deepcopy(h.store.state)
        saved = h.store.path.read_bytes()
        with h.area_sample(region['x'], region['y'], region['z'], target['layer'] + 1):
            self.assertEqual(story.wanxiang.poll(), [])
        h.submit(17178, -1)
        h.submit(17179, -1)
        self.assertEqual(h.store.state, before)
        self.assertEqual(h.store.path.read_bytes(), saved)
        with h.area_sample(region['x'], region['y'], region['z'], target['layer']):
            self.assertIn(q.build_events([(1, (17178, 0, 1, None))]), story.wanxiang.poll())
        h.submit(17178)
        target = branch.TASKS[17179]['targets'][0]
        self.terrain.pos = target['x'], target['y'], target['z'], target['layer']
        h.late_story_poll(self.world, self.dungeon)
        actor = self.world.points[str(target['instance'])]['actor']
        h.send(0xcdc, struct.pack('>Q', actor))
        before = copy.deepcopy(h.store.state)
        saved = h.store.path.read_bytes()
        body = struct.pack('>IQi', 17179, actor, target['index'])
        self.terrain.pos = target['x'], target['y'], target['z'], target['layer'] + 1
        self.world._refresh_native_position()
        self.assertNotIn(q.EVENT_NOTIFY, map(op, h.send(q.NPC_TALK_REQ, body)))
        h.submit(17179, -1)
        h.submit(3491, -1)
        self.assertEqual(h.store.state, before)
        self.assertEqual(h.store.path.read_bytes(), saved)
        self.terrain.pos = target['x'], target['y'], target['z'], target['layer']
        h.late_story_poll(self.world, self.dungeon)
        h.send(0xcdc, struct.pack('>Q', actor))
        self.assertIn(q.build_events([(1, (17179, 0, 1, None))]), h.send(q.NPC_TALK_REQ, body))
        self.assertEqual(h.store.state.story_opening['wanxiang']['bits'], 1)
        self.assertEqual(h.store.state.story_opening['bits'], 2)


class GatheringRollbackBoundaryTests(unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from native_mall_catalog import MallCatalog
        from native_purchase_store import Offer, PurchaseStore

        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        policies = MallCatalog().policies
        self.store = PurchaseStore(self.root / 'gathering-rollback.json', 1001,
            {tid: policies[tid] for tid in (10512002, 10512003, 10512010)},
            wall_clock=lambda: 1000, mono_clock=lambda: 100)
        state = copy.deepcopy(self.store.state)
        state.story_opening = main_progress(4, 20428)
        state.story_opening.update(since=990, picked={})
        offer = Offer('story.gather.20427', 10512002, 1, 'points', 0, 1)
        self.store._offer(offer)
        self.store._deliver(state, offer, 1)
        self.store._commit(state)
        location = dict(map_id=10012)
        world = SimpleNamespace(map_id=10012, scene=10012,
                                _refresh_native_position=lambda: None)
        self.quick = SimpleNamespace(mall=SimpleNamespace(store=self.store, actor=1001),
            role=dict(actor_id=1001, career=4, level=70), clock=lambda: 1000,
            c=SimpleNamespace(scene_ready=True, npcs=world,
                              travel=SimpleNamespace(location=location)))
        def snapshot(state):
            held, done = main.rows(state.story_opening, 70, 1000)
            return q.build_snapshot(1001, 1000, accepted=held, committed=done)
        self.quick.snapshot = snapshot
        self.story = main.StoryOpening(self.quick)

    def test_report_rollback_does_not_poll_previous_gathering(self):
        from native_purchase_store import PurchaseStore
        from story_gathering import StoryGathering

        with patch.object(self.store, '_commit', wraps=self.store._commit) as commit:
            packets = self.story._poll_main()
        self.assertIsInstance(self.story.gathering, StoryGathering)
        self.assertEqual(self.story.gathering.quest, 20428)
        with self.subTest(boundary='one rollback commit'):
            self.assertEqual(commit.call_count, 1)
        with self.subTest(boundary='remaining item count'):
            self.assertEqual((self.store.state.story_opening['quest'],
                              self.store.state.story_opening['bits']), (20427, 1))
        with self.subTest(boundary='no previous quest event'):
            self.assertFalse(any(op(packet) == q.EVENT_NOTIFY for packet in packets))
        self.assertEqual(PurchaseStore(self.store.path, self.store.actor,
            self.store.policies, wall_clock=lambda: 1000,
            mono_clock=lambda: 100).state, self.store.state)

    def test_report_rollback_discards_previous_picked_and_retries_atomic_failure(self):
        from native_purchase_store import Offer, PurchaseStore
        from story_gathering import StoryGathering

        state = copy.deepcopy(self.store.state)
        offer = Offer('story.20428', 10512010, 1, 'points', 0, 1)
        self.store._offer(offer)
        self.store._deliver(state, offer, 1)
        self.store._commit(state)
        gathering = self.story.gathering = StoryGathering(
            self.quick, 20428, main.SHARED_STAGES['20428'])
        before = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        files = {p.name for p in self.root.iterdir()}
        with patch('native_purchase_store.legacy.atomic_replace',
                   side_effect=OSError('gathering rollback save failed')) as write:
            with self.assertRaisesRegex(OSError, 'gathering rollback save failed'):
                self.story.school_poll(self.store.state.story_opening)
            write.assert_called_once()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertIs(self.story.gathering, gathering)
        self.assertIsNone(gathering.collecting)
        self.assertEqual(gathering.visible, set())
        self.assertEqual({p.name for p in self.root.iterdir()}, files)
        self.assertEqual(PurchaseStore(self.store.path, self.store.actor,
            self.store.policies, wall_clock=lambda: 1000,
            mono_clock=lambda: 100).state, before)
        self.assertEqual(self.story.school_poll(self.store.state.story_opening),
                         [self.quick.snapshot(self.store.state)])
        self.assertEqual((self.store.state.story_opening['quest'],
                          self.store.state.story_opening['bits']), (20427, 1))
        self.assertEqual(self.store.state.items, before.items)

        state = copy.deepcopy(self.store.state)
        state.story_opening.update(quest=20429, bits=1, since=990,
                                   picked={'40034': 1010000})
        self.store._commit(state)
        self.story.gathering = StoryGathering(
            self.quick, 20429, main.SHARED_STAGES['20429'])
        before = copy.deepcopy(self.store.state)
        packets = self.story.school_poll(self.store.state.story_opening)
        self.assertEqual((self.store.state.story_opening['quest'],
                          self.store.state.story_opening['bits']), (20427, 1))
        self.assertNotIn('40034', self.store.state.story_opening.get('picked', {}))
        self.assertEqual(self.store.state.story_opening['since'], 1000)
        self.assertEqual(self.store.state.items, before.items)
        self.assertEqual(self.store.state.wallets, before.wallets)
        self.assertEqual(packets, [self.quick.snapshot(self.store.state)])
        self.assertEqual(PurchaseStore(self.store.path, self.store.actor,
            self.store.policies, wall_clock=lambda: 1000,
            mono_clock=lambda: 100).state, self.store.state)


if __name__ == '__main__':
    unittest.main()
