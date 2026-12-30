"""原目录、原解码器及临时角色存档的成就回归。"""
from copy import deepcopy
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import achievement_protocol as wire
from achievement_catalog import SHENGYUAN_ID, catalog
from achievement_events import (record, record_best_event_time, record_friend_team_event,
                                record_player_duel_result, record_tongxin_event)
from achievement_progress import Conditions, completed, levels, totals
from achievement_state import ensure, initial as initial_achievements, validate as validate_achievements
from native_purchase_store import State, PurchaseError, PurchaseStore


class AchievementRulesTests(unittest.TestCase):
    def state(self):
        return State([], {0:(100,100),1:(100,100)}, {}, {}, {})

    def test_original_catalog_and_and_or_dependencies(self):
        data=catalog()
        original=data['definitions'].keys()-{str(SHENGYUAN_ID)}
        self.assertEqual((len(original),len(data['requirements']),len(data['levels'])),(7784,15311,144))
        state=self.state()
        conditions=Conditions(state,dict(career=5,level=150),gongli=0)
        shengyuan=data['definitions'][str(SHENGYUAN_ID)]
        self.assertEqual((shengyuan['dwAchvId'],shengyuan['strAchvName']),(273062,'生缘'))
        self.assertFalse(conditions.eligible(shengyuan,0))
        self.assertTrue(conditions.eligible(data['definitions']['101'],0))
        self.assertFalse(conditions.eligible(data['definitions']['21220'],0))
        self.assertFalse(conditions.eligible(data['definitions']['1046'],0))
        conditions.completed[1027]=1
        self.assertTrue(conditions.eligible(data['definitions']['1046'],0))
        state.fashion_owned[5102]=2_000_000_000
        self.assertFalse(conditions.eligible(data['definitions']['26375'],1))
        state.fashion_owned[5102]=0
        self.assertTrue(conditions.eligible(data['definitions']['26375'],1))
        guarded=next(row for row in data['requirements'].values() if row['achvReqCondition'])
        self.assertIsNone(conditions.value(guarded))

    def test_shengyuan_notice_state_accepts_legacy_and_requires_completion(self):
        progress=initial_achievements()
        validate_achievements(progress)
        legacy={key:value for key,value in progress.items() if key!='shengyuan_notified'}
        validate_achievements(legacy)
        progress['completed'][str(SHENGYUAN_ID)]=1
        progress['shengyuan_notified']=True
        validate_achievements(progress)
        progress['completed'].clear()
        with self.assertRaisesRegex(ValueError,'生缘成就通知记录错误'):
            validate_achievements(progress)
        progress['shengyuan_notified']='true'
        with self.assertRaisesRegex(ValueError,'生缘成就通知记录错误'):
            validate_achievements(progress)

    def test_current_time_conditions_match_native_ranges(self):
        requirements=catalog()['requirements']
        role=dict(career=5,level=150)
        cases=((342,6.0,0),(342,6.5,1),(342,7.0,0),(343,17.5,1),
               (344,19.0,1),(344,23.0,1),(344,6.0,1),(344,12.0,0))
        for rid,hour,expected in cases:
            with self.subTest(requirement=rid,game_hour=hour):
                self.assertEqual(Conditions(self.state(),role,game_hour=hour).value(requirements[str(rid)]),expected)
        self.assertIsNone(Conditions(self.state(),role).value(requirements['342']))

    def test_original_client_completion_limit_and_reward_mail_capacity(self):
        all_ids=list(catalog()['definitions'])
        ids=all_ids[:wire.MAX_COMPLETIONS]
        extra_id=all_ids[wire.MAX_COMPLETIONS]
        progress=initial_achievements()
        progress['completed']={aid:1 for aid in ids}
        validate_achievements(progress)
        packet=wire.build_initial({int(aid):1 for aid in ids})
        self.assertEqual(struct.unpack_from('>I',packet,20)[0],wire.MAX_COMPLETIONS)
        self.assertEqual(len(packet),12+12+wire.MAX_COMPLETIONS*8+4+4)
        from jingmai.select_codec import select
        from mall.emulate_empty_actor import CPU
        decoder=select(int.from_bytes(packet[4:8],'big'),start=0x3bf80e0)[1]
        with self.assertRaises(ValueError):
            wire.build_initial({int(aid):1 for aid in (*ids,extra_id)})
        from skill_protocol import response
        too_many=struct.pack('>III',0,0,wire.MAX_COMPLETIONS+1)
        too_many+=bytes((wire.MAX_COMPLETIONS+1)*8)+struct.pack('>iI',0,0)
        rejected=CPU(response(0x1D6B,too_many)[12:]).run(decoder)
        self.assertEqual(rejected,(0xfffffff9,12))
        oversized=initial_achievements()
        oversized['completed']={aid:1 for aid in (*ids,extra_id)}
        with self.assertRaises(ValueError):
            validate_achievements(oversized)
        progress=initial_achievements()
        mail_ids=all_ids[:wire.MAX_COMPLETIONS+1]
        progress['mail']={aid:dict(sent=1,read_at=0,claimed=False,taken=0,items=[[1,1,0]])
                          for aid in mail_ids}
        validate_achievements(progress)
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as root:
            store=PurchaseStore(Path(root)/'save.json',73,{})
            proposed=deepcopy(store.state)
            proposed.achievements=initial_achievements()
            proposed.achievements['completed']={aid:1 for aid in ids}
            proposed.achievements['mail']={aid:dict(sent=1,read_at=0,claimed=False,taken=0,items=[[1,1,0]])
                                           for aid in mail_ids}
            store._commit(proposed)
            cold=PurchaseStore(store.path,73,{})
            self.assertEqual(len(cold.state.achievements['completed']),wire.MAX_COMPLETIONS)
            self.assertEqual(len(cold.state.achievements['mail']),wire.MAX_COMPLETIONS+1)
            saved=cold.path.read_bytes()
            over_limit=deepcopy(cold.state)
            over_limit.achievements['completed'][extra_id]=1
            with self.assertRaises(PurchaseError):
                cold._commit(over_limit)
            self.assertEqual(cold.path.read_bytes(),saved)

    def test_recorded_events_match_all_parameters(self):
        state=self.state()
        record(state,5,(88080,1),10)
        self.assertFalse(state.achievements)
        record(state,5,(88080,),1)
        self.assertTrue(Conditions(state,dict(career=5,level=150)).eligible(catalog()['definitions']['26'],1))

    def test_single_jianwen_uses_completed_story_events_and_recovers_old_progress(self):
        from achievement_events import record_changes
        from story_places import BY_QUEST
        from story_opening import story_path

        role=dict(career=4,level=150)
        requirements=catalog()['requirements']
        store=SimpleNamespace(wall_clock=lambda:1900000000)
        for quest,rid,expected in ((5416,387,1),(5660,387,2),(7235,388,1),
                                   (9015,389,1),(14410,390,1)):
            with self.subTest(quest=quest):
                state=self.state()
                state.story_opening=dict(quest=quest,route=4,since=1000,bits=BY_QUEST[quest][1].done-1)
                before=Conditions(state,role).value(requirements[str(rid)]) or 0
                self.assertEqual(before,expected-1)
                proposed=deepcopy(state)
                proposed.story_opening['bits']+=1
                self.assertEqual(Conditions(proposed,role).value(requirements[str(rid)]),expected)
                record_changes(state,proposed,store)
                self.assertEqual(proposed.achievements['counters'][str(rid)],expected)
                record_changes(proposed,proposed,store)
                self.assertEqual(proposed.achievements['counters'][str(rid)],expected)
                path=story_path(quest,4)
                proposed.story_opening.update(quest=path[path.index(quest)+1],bits=0)
                record_changes(state,proposed,store)
                self.assertEqual(proposed.achievements['counters'][str(rid)],expected)
                proposed.achievements={}
                self.assertEqual(Conditions(proposed,role).value(requirements[str(rid)]),expected)
                self.assertFalse(Conditions(proposed,role).eligible(catalog()['definitions'][str(rid+635)],0))

        state=self.state()
        state.story_opening=dict(quest=9014,route=4,bits=0,late_pool=True)
        self.assertEqual(Conditions(state,role).value(requirements['389']),0)
        state.story_opening.pop('late_pool')
        self.assertEqual(Conditions(state,role).value(requirements['389']),1)
        state=self.state()
        from dungeon_journal import empty
        state.travel['dungeons']=empty()
        state.travel['dungeons']['records']['10899']=dict(clears=6,kills={},last_clear=1)
        self.assertEqual(Conditions(state,role).value(requirements['387']),0)

    def test_侠义值收入提交后累计并满足对应成就门槛(self):
        with TemporaryDirectory() as root:
            store=PurchaseStore(Path(root)/'role.json',73,{})
            store._commit(deepcopy(store.state))
            proposed=deepcopy(store.state)
            proposed.wallets['native_money_8']=199
            store._commit(proposed)
            self.assertEqual(store.state.achievements['counters']['10041'],199)
            role=dict(career=5,level=150)
            self.assertFalse(Conditions(store.state,role).eligible(catalog()['definitions']['19030'],1000))

            proposed=deepcopy(store.state)
            proposed.wallets['native_money_8']=200
            store._commit(proposed)
            conditions=Conditions(store.state,role)
            self.assertEqual(conditions.value(catalog()['requirements']['10041']),200)
            self.assertTrue(conditions.eligible(catalog()['definitions']['19030'],1000))
            self.assertFalse(conditions.eligible(catalog()['definitions']['19031'],1000))
            cold=PurchaseStore(store.path,73,{})
            self.assertTrue(Conditions(cold.state,role).eligible(catalog()['definitions']['19030'],1000))

    def test_player_duel_results_count_and_reset_consecutive_streaks(self):
        state=self.state()
        for _ in range(3):record_player_duel_result(state,True)
        counters=state.achievements['counters']
        self.assertEqual((counters['8'],counters['5'],counters['6']),(3,3,0))
        conditions=Conditions(state,dict(career=5,level=150))
        self.assertTrue(conditions.term(5,3))
        record_player_duel_result(state,False)
        counters=state.achievements['counters']
        self.assertEqual((counters['8'],counters['253'],counters['5'],counters['6']),(3,1,0,1))
        record_player_duel_result(state,False)
        record_player_duel_result(state,False)
        conditions=Conditions(state,dict(career=5,level=150))
        self.assertTrue(conditions.term(6,3))
        record_player_duel_result(state,True)
        counters=state.achievements['counters']
        self.assertEqual((counters['8'],counters['253'],counters['5'],counters['6']),(4,3,1,0))

    def test_duel_elapsed_time_keeps_best_result_and_exact_limit(self):
        state=self.state()
        record_player_duel_result(state,True)
        self.assertNotIn('254',state.achievements['counters'])
        for won,elapsed,expected,ready in ((False,30.001,31,False),(True,30,30,True),
                                          (False,60,30,True),(True,.2,1,True),(False,0,1,True)):
            previous=deepcopy(state.achievements)
            previous_object=state.achievements
            record_player_duel_result(state,won,elapsed)
            self.assertEqual(previous_object,previous)
            self.assertEqual(state.achievements['counters']['254'],expected)
            self.assertEqual(Conditions(state,dict(career=5,level=150)).term(254,30),ready)
        self.assertNotIn('7',state.achievements['counters'])

    def test_owned_house_event_commits_with_house_and_survives_reload(self):
        import housing_construction as construction
        import housing_land_auction as auction
        from housing_deed_placement import HOUSE_SIZE
        from housing_land_directory import parcels
        from role_appearance_store import store_path
        from native_purchase_store import PurchaseStore, _replace_purchase_bytes, purchase_save_guard, transaction_lock

        actor=73
        with TemporaryDirectory() as root:
            store=PurchaseStore(store_path(Path(root),actor),actor,{})
            store._commit(deepcopy(store.state))
            lot_terms=auction.terms()[0]
            land=next(parcel for parcel in lot_terms if parcels()[parcel][2] == 1)
            foreign=next(parcel for parcel in lot_terms if parcel != land and parcels()[parcel][2] == 1)
            minimum,delay,duration=lot_terms[land]
            foreign_minimum,foreign_delay,foreign_duration=lot_terms[foreign]
            epoch=1
            begin=epoch+delay
            foreign_begin=epoch+foreign_delay
            template=next(tid for tid,row in construction.rows().items()
                          if HOUSE_SIZE[row['house_kind']] == parcels()[land][2])
            estate=dict(epoch=epoch,
                        lots={str(land):[actor,minimum,begin,begin+duration,True],
                              str(foreign):[actor+1,foreign_minimum,foreign_begin,
                                            foreign_begin+foreign_duration,True]},
                        refunds={},houses={str(foreign):[(0x6c<<56)+2,template,3]})
            _replace_purchase_bytes(Path(root)/auction.WORLD_FILE,auction.encode_world(estate))
            auction.world_state(store)
            self.assertNotIn('1643',store.state.achievements['counters'])

            project=dict(rid=(0x6c<<56)+1,house=template,level=construction.PHASES,
                         started=0,speedup=0,land=land)
            proposed=deepcopy(store.state)
            mall=SimpleNamespace(store=store)
            with patch('housing_construction._actor_house_list',return_value=bytes(4)), \
                    patch('housing_legacy_scene.placement_packets',return_value=[]):
                with transaction_lock(store),purchase_save_guard:
                    construction._finish_on_land(mall,proposed,estate,project,6,None,None)

            reloaded=PurchaseStore(store.path,actor,{})
            requirement=catalog()['requirements']['1643']
            self.assertEqual(Conditions(reloaded.state,dict(career=5,level=150)).value(requirement),1)

            old_save=deepcopy(reloaded.state)
            old_save.achievements['counters'].pop('1643')
            reloaded._commit(old_save)
            self.assertNotIn('1643',reloaded.state.achievements['counters'])
            auction.world_state(reloaded)
            self.assertEqual(reloaded.state.achievements['counters']['1643'],1)
            cold=PurchaseStore(reloaded.path,actor,{})
            self.assertEqual(Conditions(cold.state,dict(career=5,level=150)).value(requirement),1)
            saved=cold.path.read_bytes()
            auction.world_state(cold)
            self.assertEqual(cold.path.read_bytes(),saved)

    def test_owned_placed_furniture_restores_fengshui_achievement_lower_bound(self):
        import housing_land_auction as auction
        import housing_land_directory as directory
        import housing_legacy_furnishings as furnishings
        from housing_placement_protocol import EntityCreate, pack_create_entity
        from housing_sumeru_placement import resources, room_surface
        from housing_wallpaper import house_styles
        from role_appearance_store import store_path
        from native_purchase_store import PurchaseStore, _replace_purchase_bytes

        actor = 73
        with TemporaryDirectory() as root:
            store = PurchaseStore(store_path(Path(root), actor), actor, {})
            store._commit(deepcopy(store.state))
            owned, foreign = [parcel for parcel, fields in directory.parcels().items()
                              if fields == (10001, 0, 3)][:2]
            epoch = 1
            lots = {}
            for parcel, owner in ((owned, actor), (foreign, actor + 1)):
                minimum, delay, duration = auction.terms()[0][parcel]
                begin = epoch + delay
                lots[str(parcel)] = [owner, minimum, begin, begin + duration, True]

            house_template = 1009
            appearance = house_styles()[str(house_template)]['appearance_id']
            installed = {}
            used_slots = set()
            candidates = [tid for tid, (value, allowed) in furnishings.catalog().items()
                          if value > 3 and any(model == appearance for model, _ in allowed)]
            for parcel, tids in ((owned, candidates[:2]), (foreign, candidates[2:3])):
                slots = {}
                for offset, tid in enumerate(tids, 1):
                    slot = next(int(slot) for model, slot in furnishings.catalog()[tid][1]
                                if model == appearance and (parcel, int(slot)) not in used_slots)
                    used_slots.add((parcel, slot))
                    slots[str(slot)] = [tid, parcel + offset, 1]
                installed[str(parcel)] = slots

            houses = {str(owned): [0x6c000000101001, house_template, 3],
                      str(foreign): [0x6c000000101002, house_template, 3]}
            estate = dict(epoch=epoch, lots=lots, refunds={}, houses=houses, furnishings=installed)
            _replace_purchase_bytes(Path(root) / auction.WORLD_FILE, auction.encode_world(estate))

            draft = deepcopy(store.state)
            draft.achievements = initial_achievements()
            draft.achievements['counters'] = {'1644': 1, '1772': 0}
            store._commit(draft)

            auction.world_state(store)
            counters = store.state.achievements['counters']
            self.assertEqual(counters['1644'], 2)
            self.assertEqual(counters['1772'], 0)
            conditions = Conditions(store.state, dict(career=5, level=150))
            self.assertEqual(conditions.value(catalog()['requirements']['1644']), 2)
            self.assertTrue(conditions.term(1644, 1))

            room, placeables = resources()
            template = next(tid for tid, row in placeables.items()
                            if int(row['original_attributes']['iPutFengshuiValue']) > 5)
            entity = EntityCreate(0x7200000000030001, template, room_surface(actor).rid,
                                  tuple(room['placement_center']), (0.0, 0.0, 0.0, 1.0),
                                  0, 10, 0, 0, 0, bytes(4))
            draft = deepcopy(store.state)
            draft.furniture[template] = 1
            draft.sumeru_furniture = dict(entities=[pack_create_entity(entity).hex()], receipts={})
            store._commit(draft)
            auction.world_state(store)
            cold = PurchaseStore(store.path, actor, {})
            conditions = Conditions(cold.state, dict(career=5, level=150))
            self.assertEqual(conditions.value(catalog()['requirements']['1644']), 3)
            self.assertEqual(conditions.value(catalog()['requirements']['1772']), 1)

            draft = deepcopy(store.state)
            draft.achievements['counters']['1772'] = 4
            store._commit(draft)
            auction.world_state(store)
            self.assertEqual(store.state.achievements['counters']['1772'], 4)

            saved = store.path.read_bytes()
            estate_saved = (Path(root) / auction.WORLD_FILE).read_bytes()
            auction.world_state(store)
            self.assertEqual(store.path.read_bytes(), saved)
            self.assertEqual((Path(root) / auction.WORLD_FILE).read_bytes(), estate_saved)

    def test_sumeru_placed_furniture_projects_and_persists_fengshui_lower_bound(self):
        from housing_placement_protocol import EntityCreate, pack_create_entity
        from housing_sumeru_placement import _decode_layout, record_placed_achievement_lower_bound, resources

        room, placeables = resources()
        template = next(tid for tid, row in placeables.items()
                        if int(row['original_attributes']['iPutFengshuiValue']) > 5)
        center = tuple(room['placement_center'])
        entities = [EntityCreate(0x7200000000000001 + index, template, 0, center,
                                 (0.0, 0.0, 0.0, 1.0), 0, 10, 0, 0, 0, bytes(4))
                    for index in range(2)]
        state = self.state()
        state.sumeru_furniture = dict(entities=[pack_create_entity(row).hex() for row in entities], receipts={})

        conditions = Conditions(state, dict(career=5, level=150))
        self.assertEqual(conditions.value(catalog()['requirements']['1644']), 2)
        self.assertEqual(conditions.value(catalog()['requirements']['1772']), 2)
        layout = _decode_layout(state.sumeru_furniture)
        record_placed_achievement_lower_bound(state, layout.values())
        record_placed_achievement_lower_bound(state, layout.values())
        self.assertEqual(state.achievements['counters']['1644'], 2)
        self.assertEqual(state.achievements['counters']['1772'], 2)

        state.sumeru_furniture = dict(entities=[], receipts={})
        conditions = Conditions(state, dict(career=5, level=150))
        self.assertEqual(conditions.value(catalog()['requirements']['1644']), 2)
        self.assertEqual(conditions.value(catalog()['requirements']['1772']), 2)

    def test_sumeru_bonsai_projects_category_and_persists_legacy_progress(self):
        from housing_placement_protocol import EntityCreate, pack_create_entity
        from housing_sumeru_placement import (_decode_layout, record_placed_achievement_lower_bound,
                                              resources, room_surface)

        actor = 73
        room, placeables = resources()
        template = next(tid for tid, row in placeables.items()
                        if row['original_attributes']['enumSecondType'] == 'E_LandScape_Bonsai')
        entity = EntityCreate(0x7200000000000001, template, room_surface(actor).rid,
                              tuple(room['placement_center']), (0.0, 0.0, 0.0, 1.0),
                              0, 10, 0, 0, 0, bytes(4))
        state = self.state()
        state.sumeru_furniture = dict(entities=[pack_create_entity(entity).hex()], receipts={})
        requirement = catalog()['requirements']['1686']
        self.assertEqual(Conditions(state, dict(career=5, level=150)).value(requirement), 1)

        layout = tuple(_decode_layout(state.sumeru_furniture).values())
        record_placed_achievement_lower_bound(state, layout)
        record_placed_achievement_lower_bound(state, layout)
        self.assertEqual(state.achievements['counters']['1686'], 1)

        state.sumeru_furniture = dict(entities=[], receipts={})
        self.assertEqual(Conditions(state, dict(career=5, level=150)).value(requirement), 1)

    def test_sumeru_bonsai_create_commits_achievement_once(self):
        import housing_sumeru_placement as placement
        from housing_placement_protocol import EntityCreate, SUMERU_CREATE, pack_create_entity
        from housing_sumeru_placement import resources, room_surface
        from role_appearance_store import store_path

        actor = 73
        with TemporaryDirectory() as root:
            store = PurchaseStore(store_path(Path(root), actor), actor, {})
            room, placeables = resources()
            template = next(tid for tid, row in placeables.items()
                            if row['original_attributes']['enumSecondType'] == 'E_LandScape_Bonsai')
            draft = deepcopy(store.state)
            draft.furniture[template] = 1
            store._commit(draft)
            entity = EntityCreate(0x7200000000000101, template, room_surface(actor).rid,
                                  tuple(room['placement_center']), (0.0, 0.0, 0.0, 1.0),
                                  0, 10, 0, 0, 0, bytes(4))
            body = struct.pack('>i', 1) + pack_create_entity(entity) + struct.pack('>i', 0)
            inner = struct.pack('>IIQQI', 28 + len(body), SUMERU_CREATE, 1, actor, SUMERU_CREATE) + body

            class Housing:
                def __init__(self):
                    self.mall = SimpleNamespace(actor=actor, store=store)
                    self.store = store
                    self.nonce = 'sumeru-bonsai-achievement'
                    self.interaction = SimpleNamespace(protected_entity=0)

                def _owned_room_is_loaded(self):
                    return True

            housing = Housing()
            saved = store.path.read_bytes()
            with patch.object(store, '_commit', side_effect=OSError('temporary save failure')):
                with self.assertRaisesRegex(OSError, 'temporary save failure'):
                    placement.edit_room(housing, SUMERU_CREATE, inner)
            self.assertEqual(store.path.read_bytes(), saved)
            self.assertNotIn('1686', store.state.achievements.get('counters', {}))

            reply = placement.edit_room(housing, SUMERU_CREATE, inner)
            self.assertEqual(store.state.achievements['counters']['1686'], 1)
            self.assertEqual(Conditions(store.state, dict(career=5, level=150)).value(
                catalog()['requirements']['1686']), 1)
            self.assertEqual(placement.edit_room(housing, SUMERU_CREATE, inner), [reply[0]])
            self.assertEqual(store.state.achievements['counters']['1686'], 1)
            cold = PurchaseStore(store.path, actor, {})
            self.assertEqual(cold.state.achievements['counters']['1686'], 1)
            self.assertEqual(Conditions(cold.state, dict(career=5, level=150)).value(
                catalog()['requirements']['1686']), 1)

    def test_private_villa_wall_hanging_commits_1683_once(self):
        import json

        import housing_villa_catalog as villa_catalog
        import housing_villa_placement as placement
        import housing_villa_scene as scene
        from housing_placement_protocol import EntityCreate, VILLA_CREATE, VILLA_RECYCLE, pack_create_entity
        from housing_villa_auction import SAVE_FAILED

        actor, now = 73, 1795840000
        role = dict(career=5, level=150)
        requirement = catalog()['requirements']['1683']
        self.assertEqual(requirement['eAchvReqType'], 226)
        self.assertEqual(tuple(requirement[f'iAchvReqParam{i}'] for i in range(1, 7)), (12, 0, 0, 0, 0, 0))
        self.assertEqual(villa_catalog.furniture()[3742]['enumSecondType'], 'E_Decoration_Hanging')
        land, (_, _, land_template) = next(iter(villa_catalog.local_lands().items()))
        metadata = villa_catalog.lands()[land_template]
        x = int(metadata['iPosX']) + int(metadata['iLengthX']) // 2
        y = int(metadata['iPosY']) + int(metadata['iLengthY']) // 2
        position = (x, y, 23000)
        origin = dict(map_id=10010, x=165600, y=66883, z=300, layer=0, direction=0.)
        target = dict(origin, map_id=villa_catalog.MAP, x=x, y=y, z=position[2])

        def entity(rid, template, parent):
            return EntityCreate(rid, template, parent, position, (0., 0., 0., 1.),
                                0, 10, 0, 0, 0, bytes(4))

        def request(rows, version, *, sender=actor, materials=None):
            if materials is None:
                materials = (villa_catalog.furniture_material(row.template) for row in rows)
            body = struct.pack('>ii', 7, len(rows)) + b''.join(map(pack_create_entity, rows))
            body += b''.join(struct.pack('>BHBH', 2, tid, 0, 1) for tid in materials)
            body += struct.pack('>iBBBQi', 0, 0, 0, 1, land, version)
            return struct.pack('>IIQQI', 28 + len(body), VILLA_CREATE, 1, sender, VILLA_CREATE) + body

        with (TemporaryDirectory() as root,
              patch.object(scene, 'area_access', return_value={land: actor}),
              patch.object(scene, 'reserved_entity_ids', return_value=())):
            path = Path(root) / 'role.json'
            store = PurchaseStore(path, actor, {}, wall_clock=lambda: now)
            draft = deepcopy(store.state)
            draft.furniture = {villa_catalog.furniture_material(tid): 1 for tid in (801, 3742, 3701)}
            draft.travel.update(location=origin, instance=dict(id=land, plane_id=villa_catalog.PLANE,
                map_id=villa_catalog.MAP, origin=origin, location=target, created=now, phase='active',
                session='private-villa-wall-hanging', hp={}, dead=[], casts=[]))
            store._commit(draft)
            house = SimpleNamespace(store=store, nonce='private-villa-wall-hanging')

            wall = entity(0x7500000000000001, 801, land)
            decoration = entity(0x7500000000000002, 3742, wall.rid)
            reply = placement.edit_land(house, VILLA_CREATE, request((wall, decoration), 0))[0]
            self.assertEqual(struct.unpack_from('>ii', reply, 12), (7, 0))
            self.assertFalse(placement.has_placed_wall_hanging(store.state.villa_furniture))
            self.assertNotIn('1683', store.state.achievements.get('counters', {}))
            wall_rid = next(row.rid for row in placement.entities(store.state.villa_furniture).values()
                            if row.template == 801)
            scroll = entity(0x7500000000000003, 3701, wall_rid)
            frame = request((scroll,), 1)

            saved, before = path.read_bytes(), deepcopy(store.state)
            wrong_actor = request((scroll,), 1, sender=actor + 1)
            self.assertEqual(placement.edit_land(house, VILLA_CREATE, wrong_actor), [])
            wrong_material = request((scroll,), 1, materials=(801,))
            reply = placement.edit_land(house, VILLA_CREATE, wrong_material)[0]
            self.assertEqual(struct.unpack_from('>ii', reply, 12), (7, placement.WAREHOUSE_SHORTAGE))
            with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('temporary save failure')):
                reply = placement.edit_land(house, VILLA_CREATE, frame)[0]
            self.assertEqual(struct.unpack_from('>ii', reply, 12), (7, SAVE_FAILED))
            self.assertEqual(path.read_bytes(), saved)
            self.assertEqual(store.state, before)

            reply = placement.edit_land(house, VILLA_CREATE, frame)[0]
            self.assertEqual(struct.unpack_from('>ii', reply, 12), (7, 0))
            saved = path.read_bytes()
            cold = PurchaseStore(path, actor, {}, wall_clock=lambda: now)
            layout = cold.state.villa_furniture
            self.assertTrue(placement.has_placed_wall_hanging(layout))
            placed = next(row for row in placement.entities(layout).values() if row.template == scroll.template)
            self.assertEqual(placed.parent, wall_rid)
            self.assertEqual(cold.state.furniture[villa_catalog.furniture_material(scroll.template)], 0)
            self.assertEqual(cold.state.achievements['counters']['1683'], 1)
            self.assertEqual(Conditions(cold.state, role).value(requirement), 1)
            house.store = cold
            with patch.object(cold, '_commit', wraps=cold._commit) as commit:
                self.assertEqual(placement.edit_land(house, VILLA_CREATE, frame), [reply])
            commit.assert_not_called()
            self.assertEqual(path.read_bytes(), saved)

            legacy_doc = json.loads(saved)
            del legacy_doc['achievements']['counters']['1683']
            legacy_path = Path(root) / 'legacy-role.json'
            legacy_bytes = json.dumps(legacy_doc, ensure_ascii=False).encode('utf-8')
            legacy_path.write_bytes(legacy_bytes)
            legacy = PurchaseStore(legacy_path, actor, {}, wall_clock=lambda: now)
            self.assertNotIn('1683', legacy.state.achievements['counters'])
            self.assertEqual(Conditions(legacy.state, role).value(requirement), 1)
            self.assertEqual(legacy_path.read_bytes(), legacy_bytes)

            body = struct.pack('>iiQiBQi', 7, 1, placed.rid, 0, 1, land, layout['version'])
            recycle = struct.pack('>IIQQI', 28 + len(body), VILLA_RECYCLE, 1, actor, VILLA_RECYCLE) + body
            house.store = legacy
            reply = placement.edit_land(house, VILLA_RECYCLE, recycle)[0]
            self.assertEqual(struct.unpack_from('>ii', reply, 12), (7, 0))
            recycled = PurchaseStore(legacy_path, actor, {}, wall_clock=lambda: now)
            self.assertFalse(placement.has_placed_wall_hanging(recycled.state.villa_furniture))
            self.assertEqual(recycled.state.achievements['counters']['1683'], 1)
            self.assertEqual(Conditions(recycled.state, role).value(requirement), 1)

    def test_sumeru_recycle_migrates_fengshui_and_bonsai_progress_in_the_same_commit(self):
        import housing_sumeru_placement as placement
        from housing_placement_protocol import EntityCreate, SUMERU_RECYCLE, pack_create_entity
        from housing_sumeru_placement import resources, room_surface
        from role_appearance_store import store_path
        from native_purchase_store import PurchaseStore

        actor = 73
        with TemporaryDirectory() as root:
            store = PurchaseStore(store_path(Path(root), actor), actor, {})
            store._commit(deepcopy(store.state))
            room, placeables = resources()
            template = next(tid for tid, row in placeables.items()
                            if row['original_attributes']['enumSecondType'] == 'E_LandScape_Bonsai')
            rid = 0x7200000000030001
            entity = EntityCreate(rid, template, room_surface(actor).rid,
                                  tuple(room['placement_center']), (0.0, 0.0, 0.0, 1.0),
                                  0, 10, 0, 0, 0, bytes(4))
            draft = deepcopy(store.state)
            draft.furniture[template] = 1
            draft.sumeru_furniture = dict(entities=[pack_create_entity(entity).hex()], receipts={})
            draft.achievements = initial_achievements()
            store._commit(draft)

            class Housing:
                def __init__(self):
                    self.mall = SimpleNamespace(actor=actor, store=store)
                    self.store = store
                    self.nonce = 'sumeru-achievement-migration'
                    self.interaction = SimpleNamespace(protected_entity=0)

                def _owned_room_is_loaded(self):
                    return True

            housing = Housing()
            body = struct.pack('>iQi', 1, rid, 0)
            inner = struct.pack('>IIQQI', 28 + len(body), SUMERU_RECYCLE, 1, actor, SUMERU_RECYCLE) + body
            save_before = store.path.read_bytes()
            with patch.object(store, '_commit', side_effect=OSError('temporary save failure')):
                with self.assertRaisesRegex(OSError, 'temporary save failure'):
                    placement.edit_room(housing, SUMERU_RECYCLE, inner)
            self.assertEqual(store.path.read_bytes(), save_before)
            self.assertEqual(len(store.state.sumeru_furniture['entities']), 1)
            self.assertFalse(store.state.achievements['counters'])

            reply = placement.edit_room(housing, SUMERU_RECYCLE, inner)
            self.assertEqual(struct.unpack_from('>i', reply[0], 12), (0,))
            counters = store.state.achievements['counters']
            self.assertEqual((counters['1644'], counters['1772'], counters['1686']), (1, 1, 1))
            self.assertEqual(store.state.sumeru_furniture['entities'], [])
            self.assertEqual(placement.edit_room(housing, SUMERU_RECYCLE, inner), [reply[0]])
            cold = PurchaseStore(store.path, actor, {})
            self.assertEqual((cold.state.achievements['counters']['1644'],
                              cold.state.achievements['counters']['1772'],
                              cold.state.achievements['counters']['1686']), (1, 1, 1))

    def test_tongxin_event_requirements_need_the_original_team_and_distance_gate(self):
        state=self.state()
        record(state,116,(1,))
        self.assertNotIn('6613',state.achievements.get('counters',{}))
        record_tongxin_event(state,116,(1,),1000)
        self.assertNotIn('6613',state.achievements.get('counters',{}))
        record_tongxin_event(state,116,(1,),999)
        self.assertNotIn('6613',state.achievements['counters'])
        self.assertNotIn('6612',state.achievements['counters'])
        record_tongxin_event(state,124,(),100000000)
        self.assertNotIn('6697',state.achievements.get('counters',{}))
        record_tongxin_event(state,124,(),99999999)
        self.assertNotIn('6697',state.achievements['counters'])
        record_tongxin_event(state,414,(),99999999)
        self.assertNotIn('6615',state.achievements['counters'])
        record_tongxin_event(state,9,(11001,),100000000)
        self.assertNotIn('6574',state.achievements['counters'])
        record_tongxin_event(state,9,(11001,),99999999)
        self.assertNotIn('6574',state.achievements['counters'])
        record_friend_team_event(state,9,(11001,),False)
        self.assertNotIn('21843',state.achievements['counters'])
        record_friend_team_event(state,9,(11001,),True)
        self.assertNotIn('21843',state.achievements['counters'])
        record_tongxin_event(state,9,(13252,),100000000)
        self.assertNotIn('6709',state.achievements['counters'])
        record_tongxin_event(state,9,(13252,),99999999)
        self.assertEqual(state.achievements['counters']['6709'],1)
        conditions=Conditions(state,dict(career=5,level=150))
        self.assertEqual(conditions.value(catalog()['requirements']['6709']),1)
        self.assertTrue(conditions.term(6709,1))
        self.assertTrue(conditions.eligible(catalog()['definitions']['7790'],0))
        self.assertEqual(conditions.values()[6709],1)
        self.assertIn(6709,conditions.ready(0))
        self.assertNotIn(6635,conditions.ready(0))

    def test_child_skill_events_use_original_group_quality_and_thresholds(self):
        from achievement_events import record_child_skill
        state = self.state()
        for skill in (20101,30101,40101,40601,10101):
            record_child_skill(state,skill)
        counters = state.achievements['counters']
        self.assertEqual([counters[str(rid)] for rid in (2711,2712,2713,2714)], [1,1,2,1])
        for skill, previous in ((20120,20119),(30130,30129),(40140,40139),(10130,10129)):
            record_child_skill(state,skill,previous)
        counters = state.achievements['counters']
        self.assertEqual([counters[str(rid)] for rid in (2715,2716,2717,2718)], [1,1,1,1])
        saved = deepcopy(state.achievements)
        for skill, previous in ((30131,30130),(40141,40140),(10131,10130)):
            record_child_skill(state,skill,previous)
        self.assertEqual(state.achievements,saved)

    def test_existing_child_library_restores_history_without_counting_learning_twice(self):
        from achievement_events import record_changes, record_child_skill
        from types import SimpleNamespace
        state = self.state()
        state.children['skills']['entries'] = [[skill,0,0] for skill in (20120,30130,40140,40601,10130)]
        state.children['skills']['entries'].append([1001,23,1])
        ensure(state)
        conditions = Conditions(state,dict(career=5,level=150))
        self.assertEqual([conditions.value(catalog()['requirements'][str(rid)])
                          for rid in range(2711,2719)], [1,1,2,1,1,1,1,1])
        proposed = deepcopy(state)
        proposed.children['skills']['entries'].append([30201,0,0])
        record_child_skill(proposed,30201)
        store = SimpleNamespace(wall_clock=lambda:1000)
        record_changes(state,proposed,store)
        self.assertEqual([proposed.achievements['counters'][str(rid)]
                          for rid in range(2711,2719)], [1,2,2,1,1,1,1,1])
        saved = deepcopy(proposed.achievements)
        record_changes(state,proposed,store)
        self.assertEqual(proposed.achievements,saved)
        next_save = deepcopy(proposed)
        record_changes(proposed,next_save,store)
        self.assertEqual(next_save.achievements,saved)

    def test_completed_child_tours_restore_history_without_counting_incomplete_routes(self):
        from achievement_events import record_changes
        state = self.state()
        state.children['tour_progress'] = {
            '1': dict(tree=6006, active=1, completed=[6003], route=[1, 2, 3, 4]),
            '2': dict(tree=6003, active=0, completed=[6003], route=[1, 2, 3, 4, 5]),
        }
        conditions = Conditions(state, dict(career=5, level=150))
        self.assertEqual(conditions.value(catalog()['requirements']['2727']), 2)
        self.assertEqual(conditions.value(catalog()['requirements']['2710']), 0)
        proposed = deepcopy(state)
        proposed.children['tour_progress']['1']['completed'].append(6006)
        record(proposed, 282, (6006,))
        store = SimpleNamespace(wall_clock=lambda: 1000)
        record_changes(state, proposed, store)
        self.assertEqual([proposed.achievements['counters'][key] for key in ('2727', '2710')], [2, 1])
        saved = deepcopy(proposed.achievements)
        record_changes(state, proposed, store)
        self.assertEqual(proposed.achievements, saved)
        removed = deepcopy(state)
        removed.children.pop('tour_progress')
        record_changes(state, removed, store)
        self.assertEqual(removed.achievements['counters']['2727'], 2)
        self.assertNotIn('2710', removed.achievements['counters'])

    def test_pet_age_conditions_use_saved_clock_and_keep_observed_stages(self):
        from achievement_events import record_changes
        from identity_hunting_pet_catalog import row, catalog as pet_catalog
        from native_identity_pets import adoption_record, initial_state
        state = self.state()
        pets = initial_state()
        pet = adoption_record(row(30101001), 3, 'achievement-age', 1700000000)
        key = str(pet['rid'])
        pets['owned'][key] = pet
        state.identity['activities']['pets'] = pets
        resource = row(pet['type_id'])['original']
        lifetime = int(resource['iLifeTime'])
        child = lifetime * int(resource['iChildPercent']) // 100
        adult = lifetime * int(resource['iAdultPercent']) // 100
        requirements = (782, 835, 784, 785)
        role = dict(career=5, level=150)
        for pid, definition in pet_catalog().items():
            original = definition['original']; lifespan = int(original['iLifeTime'])
            first = lifespan * int(original['iChildPercent']) // 100
            second = lifespan * int(original['iAdultPercent']) // 100
            for age, stage in ((0,0), (first-2,0), (first,1), (second-2,1),
                               (second,2), (lifespan-1,2), (lifespan,3)):
                with self.subTest(pet=pid, age=age):
                    pet.update(type_id=pid, birth_time=1700000000-age, frozen_time=1700000000, life_state=3)
                    conditions = Conditions(state, role)
                    self.assertEqual([conditions.value(catalog()['requirements'][str(rid)])
                                      for rid in requirements], [int(i == stage) for i in range(4)])
        pet['type_id'] = 30101001
        # An active clock proves age only up to the saved owner tick.
        pet.update(birth_time=1700000000-child+1, frozen_time=0, status_mask=32)
        pets['following'] = dict(rid=pet['rid'], last_update=1700000000)
        proposed = deepcopy(state)
        record_changes(state, proposed, SimpleNamespace(wall_clock=lambda: 1900000000))
        self.assertEqual({key: proposed.achievements['counters'].get(key, 0)
                          for key in map(str, requirements)}, {'782':1, '835':0, '784':0, '785':0})
        # An old record without either time anchor is resolved by pet initial(), not wall time here.
        pets['following'] = {}
        self.assertEqual(Conditions(state, role).value(catalog()['requirements']['835']), 0)
        pet.update(birth_time=1700000000-adult, frozen_time=1700000000, status_mask=0)
        for changed in ('extend', 'remove'):
            with self.subTest(changed=changed):
                proposed = deepcopy(state)
                if changed == 'extend':
                    proposed.identity['activities']['pets']['owned'][key]['birth_time'] = 1700000000
                else:
                    proposed.identity['activities']['pets']['owned'].clear()
                record_changes(state, proposed, SimpleNamespace(wall_clock=lambda: 1900000000))
                self.assertEqual(proposed.achievements['counters']['784'], 1)
                self.assertNotIn('785', proposed.achievements['counters'])
                saved = deepcopy(proposed.achievements)
                record_changes(proposed, proposed, SimpleNamespace(wall_clock=lambda: 1900000000))
                self.assertEqual(proposed.achievements, saved)

    def test_alliance_membership_uses_current_alliance_and_original_id(self):
        state = self.state()
        role = dict(career=5,level=150)
        def value(rid):
            return Conditions(state,role).value(catalog()['requirements'][str(rid)])
        self.assertEqual(value(717),0)
        state.social['alliance_id'] = 5
        self.assertEqual(value(717),1)
        self.assertEqual(value(791),1)
        self.assertEqual(value(792),0)
        self.assertEqual(value(718),0)
        state.social['alliance_id'] = 6
        self.assertEqual(value(791),0)
        self.assertEqual(value(792),1)
        state.social['alliance_id'] = 0
        self.assertEqual(value(717),0)

    def test_family_level_requires_current_resolved_membership(self):
        state = self.state()
        role = dict(career=5,level=150)
        self.assertFalse(Conditions(state,role).eligible(catalog()['definitions']['501'],0))
        self.assertFalse(Conditions(state,role,family_level=0).eligible(catalog()['definitions']['501'],0))
        self.assertTrue(Conditions(state,role,family_level=1).eligible(catalog()['definitions']['501'],0))
        self.assertFalse(Conditions(state,role,family_level=1).eligible(catalog()['definitions']['506'],0))
        self.assertTrue(Conditions(state,role,family_level=2).eligible(catalog()['definitions']['506'],0))

    def test_friend_affinity_renown_and_pet_skills_use_current_saved_values(self):
        state = self.state()
        role = dict(career=5,level=150)
        def eligible(aid):
            return Conditions(state,role).eligible(catalog()['definitions'][str(aid)],0)
        state.social['personal_friends'] = {'1':4998,'2':4999,'3':5000}
        self.assertTrue(eligible(528))
        self.assertFalse(eligible(529))
        self.assertEqual(Conditions(state,role).value(catalog()['requirements']['12']),2)
        state.renown.update(dwFame_cur_value=999,dwFame_level=1)
        self.assertFalse(eligible(21212))
        self.assertTrue(eligible(206))
        self.assertFalse(eligible(207))
        state.renown['dwFame_cur_value'] = 1000
        self.assertTrue(eligible(21212))
        state.renown.update(dwFame_cur_value=0xffffffff,dwFame_level=0xffffffff)
        self.assertFalse(eligible(21212))
        self.assertFalse(eligible(206))
        self.assertNotIn(215,Conditions(state,role).values())
        pets = {str(i):dict(common_skills=[{}],special_skills=[]) for i in range(4)}
        state.identity['activities']['pets'] = {'owned':pets}
        self.assertFalse(eligible(346))
        pets['0']['common_skills'].append({})
        self.assertTrue(eligible(346))
        self.assertFalse(eligible(347))
        pets['0']['special_skills'].append({})
        self.assertTrue(eligible(347))
        self.assertFalse(eligible(348))
        pets.clear()
        self.assertFalse(eligible(346))

    def test_sailing_line_uses_original_achievement_points(self):
        state = self.state()
        state.sailing_achievements[14001] = 1795266416
        self.assertEqual(catalog()['definitions']['14001']['iAchvScore'], 0)
        self.assertEqual(levels(state)[3][2], 10)
        self.assertEqual(totals(state)[0], 10)

    def test_totals_sum_original_achievement_score_for_completed_rows(self):
        state = self.state()
        state.achievements = initial_achievements()
        state.achievements['completed'] = {'7296': 1, '7200': 1}
        self.assertEqual(totals(state), (500, 300))
        self.assertEqual(totals(state, {2395: 1}), (700, 500))

    def test_fitting_lottery_conditions_project_pool_counts(self):
        state = self.state()
        role = dict(career=5,level=150)
        requirement_ids = (6920,6967,18087,18150,18153,18154,18155)
        for rid in requirement_ids:
            requirement = catalog()['requirements'][str(rid)]
            pool_id = str(requirement['iAchvReqParam1'])
            self.assertEqual(Conditions(state,role).value(requirement),0)
            state.fitting_lottery['pools'][pool_id] = dict(count=9799)
            self.assertEqual(Conditions(state,role).value(requirement),9799)
            state.fitting_lottery['pools'][pool_id]['count'] = 9800
            self.assertEqual(Conditions(state,role).value(requirement),9800)

    def test_sailing_investment_counts_ports_and_atlas_points_after_completion(self):
        import native_sailing_quests as sailing
        state = self.state()
        role = dict(career=5,level=150)
        def value(rid):
            return Conditions(state,role).value(catalog()['requirements'][str(rid)])
        self.assertEqual(value(10086),0)
        self.assertEqual(value(10087),0)
        state.sailing_investment = {'a'*64:4999}
        self.assertEqual(value(10086),4999)
        self.assertEqual(value(10087),0)
        state.sailing_investment['b'*64] = 1
        self.assertEqual(value(10087),1)
        state.sailing_investment['c'*64] = 25000
        self.assertEqual(value(10086),30000)
        self.assertEqual(value(10088),1)
        self.assertEqual(value(10089),0)
        self.assertFalse(Conditions(state,role).eligible(catalog()['definitions']['19184'],0))
        self.assertEqual(value(10085),0)
        state.sailing_quests = dict(quest=sailing.ATLAS,since=1000,bits=1)
        self.assertEqual(value(10085),0)
        state.sailing_quests = dict(quest=sailing.TEA,since=1000,bits=0)
        self.assertEqual(value(10085),80)
        state.sailing_discoveries = {'43770':dict(quest=43770,since=1000,bits=1)}
        self.assertEqual(value(10085),80)
        state.sailing_discoveries['43770']['bits'] = 2
        self.assertEqual(value(10085),150)
        state.sailing_quests = dict(quest=sailing.RANK,since=1000,bits=0)
        self.assertEqual(value(10085),310)

    def test_sailing_investment_threshold_is_per_port(self):
        state = self.state()
        role = dict(career=5, level=150)
        data = catalog()
        for aid in range(19184, 19189):
            definition = data['definitions'][str(aid)]
            req = data['requirements'][str(definition['dwAchvReqId1'])]
            threshold = req['iAchvReqParam1']
            required = definition['iAchvReqParam1']
            with self.subTest(achievement=aid):
                state.sailing_investment = {
                    f'{island:064x}': dict(island_id=island, amount=threshold - 1)
                    for island in range(3, 3 + required - 1)
                }
                state.sailing_investment['a'*64] = threshold - 1  # 旧江洋港回执
                state.sailing_investment['b'*64] = dict(island_id=2, amount=1)
                progress = Conditions(state, role)
                self.assertEqual(progress.value(req), 1)
                self.assertFalse(progress.eligible(definition, 0))
                for island in range(3, 3 + required - 1):
                    state.sailing_investment[f'{island + 100:064x}'] = dict(
                        island_id=island, amount=1)
                progress = Conditions(state, role)
                self.assertEqual(progress.value(req), required)
                self.assertTrue(progress.eligible(definition, 0))
                self.assertEqual(progress.value(data['requirements']['10086']), threshold * required)

    def test_sailing_trade_goal_requires_jiangyang_investment(self):
        import native_sailing_investment as investment
        import native_sailing_quests as sailing

        progress = dict(quest=sailing.INVESTMENT, since=1000, bits=1)
        receipts = {'a'*64: 2999}
        self.assertEqual(investment.totals_by_island(receipts), {2: 2999})
        with self.assertRaisesRegex(ValueError, '缺少对应投资记录'):
            sailing.validate(progress, {}, {}, receipts)
        receipts['b'*64] = dict(island_id=2, amount=1)
        sailing.validate(progress, {}, {}, receipts)
        self.assertEqual(investment.totals_by_island(receipts), {2: 3000})
        with self.assertRaisesRegex(ValueError, '港口编号无效'):
            investment.validate({'c'*64: dict(island_id=3, amount=3000)})

    def test_sailing_reputation_uses_three_original_relation_levels(self):
        from force_reputation import credit
        state = self.state()
        role = dict(career=5,level=150)
        row = catalog()['definitions']['19040']
        self.assertFalse(Conditions(state,role).eligible(row,0))
        for force in (1,2,3):
            credit(state,force,7499)
        self.assertFalse(Conditions(state,role).eligible(row,0))
        credit(state,1,1)
        credit(state,2,1)
        self.assertFalse(Conditions(state,role).eligible(row,0))
        credit(state,3,1)
        self.assertTrue(Conditions(state,role).eligible(row,0))
        self.assertFalse(Conditions(state,role).eligible(catalog()['definitions']['19046'],0))

    def test_sailing_collect_categories_require_unlocked_original_bits(self):
        import native_sailing_quests as sailing
        from achievement_catalog import sea_collect_types
        self.assertEqual(len(sea_collect_types()),145)
        state = self.state()
        role = dict(career=5,level=150)
        def values():
            conditions = Conditions(state,role)
            return [conditions.value(catalog()['requirements'][str(rid)])
                    for rid in (10095,10096,10097,10098,10099)]
        state.sailing_quests = dict(quest=sailing.ATLAS,since=1000,bits=1)
        state.sailing_discoveries = {str(qid):dict(quest=qid,since=1000,bits=1)
                                    for qid in (43770,43771,43772,43773)}
        self.assertEqual(values(),[0,0,0,0,0])
        state.sailing_quests = dict(quest=sailing.TEA,since=1000,bits=0)
        self.assertEqual(values(),[0,0,1,0,0])
        for row in state.sailing_discoveries.values():
            row['bits'] = 2
        self.assertEqual(values(),[1,0,2,2,0])
        state.sailing_quests = dict(quest=sailing.RANK,since=1000,bits=0)
        self.assertEqual(values(),[1,0,2,2,0])

    def test_equipment_colors_match_exactly_across_both_worn_pages(self):
        from native_items import EquipmentItem
        state = self.state()
        state.items = [EquipmentItem(6003084, 100, 0, 1800)]
        role = dict(career=5, level=150)
        def eligible(aid):
            return Conditions(state, role).eligible(catalog()['definitions'][str(aid)], 0)
        self.assertFalse(eligible(716))
        state.equipped = [EquipmentItem(6003084, 100, 3, 1800, container=1)]
        self.assertTrue(eligible(716))
        self.assertFalse(eligible(711))
        self.assertFalse(eligible(712))
        self.assertFalse(eligible(746))
        # 非当前PVP页的蓝装也计入；灵石容器不属于穿装成就。
        state.equipped.append(EquipmentItem(6004040, 101, 4, 1500, container=8))
        self.assertTrue(eligible(712))
        state.cultivation['equipment'] = {'active_container':8}
        self.assertTrue(eligible(716))
        state.equipped = [EquipmentItem(4020501, 102, 0, 0, container=52)]
        self.assertFalse(eligible(711))

    def test_equipment_full_set_requires_each_original_position(self):
        from native_items import EquipmentItem
        from native_equipment_catalog import catalog as equipment_catalog
        state = self.state()
        original = equipment_catalog()
        slots = (0,1,3,4,5,6,7,8,9,10,11,12)
        for slot in slots:
            tid = next(int(key) for key, row in original._items.items()
                       if slot in row['allowed_slots'] and 1 in row['allowed_containers']
                       and original.quality(int(key)) == 1)
            state.equipped.append(EquipmentItem(tid,100+slot,slot,1000,container=1))
        row = catalog()['definitions']['726']
        role = dict(career=5, level=150)
        self.assertTrue(Conditions(state,role).eligible(row,0))
        state.equipped.pop()
        self.assertFalse(Conditions(state,role).eligible(row,0))

    def test_zhenpai_requires_each_real_activated_or_awakened_slot(self):
        from native_zhenpai import base
        state = self.state()
        role = dict(career=5,level=150)
        def eligible(aid):
            return Conditions(state,role).eligible(catalog()['definitions'][str(aid)],0)
        self.assertFalse(eligible(6897))
        self.assertFalse(eligible(6891))
        slots = state.cultivation['zhenpai'].setdefault('slots',{})
        for pos in (3,4,6,8):
            slots[str(pos)] = dict(group=base(5,pos,1)['group'],level=1,cuixing=False)
        self.assertTrue(eligible(6897))
        self.assertFalse(eligible(6891))
        slots['3']['cuixing'] = True
        self.assertTrue(eligible(6891))
        self.assertFalse(eligible(6890))
        for pos in range(3,9):
            slots[str(pos)] = dict(group=base(5,pos,1)['group'],level=1,cuixing=True)
        self.assertTrue(eligible(6890))
        slots['5']['cuixing'] = False
        self.assertFalse(eligible(6890))

    def test_child_attributes_use_one_child_current_values_and_first_five_stats(self):
        state = self.state()
        role = dict(career=5,level=150)
        def eligible(aid):
            return Conditions(state,role).eligible(catalog()['definitions'][str(aid)],0)
        self.assertFalse(eligible(7332))
        self.assertFalse(eligible(7337))
        first = dict(prime=[1199,1200,1200,1200,1200,99999,99999,99999],
                     powers=[[499,1000] for _ in range(5)] + [[99999,99999] for _ in range(6)])
        second = deepcopy(first)
        state.children['children'] = [first,second]
        self.assertFalse(eligible(7332))
        self.assertFalse(eligible(7337))
        self.assertFalse(eligible(7343))
        first['powers'][0][0] = 504
        self.assertTrue(eligible(7343))
        self.assertFalse(eligible(7332))
        first['powers'][0][0] = 1000
        first['prime'][0] = 1200
        self.assertTrue(eligible(7332))
        self.assertTrue(eligible(7337))
        self.assertFalse(eligible(7338))
        first['powers'][0][0] = 999
        self.assertFalse(eligible(7332))

    def test_weather_attributes_use_original_fight_cache_indices(self):
        state = self.state()
        role = dict(career=5,level=150)
        requirements = [req for req in catalog()['requirements'].values() if req['eAchvReqType'] == 291]
        values = [0]*169
        self.assertIsNone(Conditions(state,role).value(requirements[0]))
        for req in requirements:
            index = req['iAchvReqParam1']
            values[index] = 1234
            conditions = Conditions(state,role,attributes=values)
            self.assertEqual(conditions.value(req),1234)
            self.assertTrue(conditions.term(req['dwAchvReqId'],1234))
            self.assertFalse(conditions.term(req['dwAchvReqId'],1235))
            values[index] = 0

    def test_child_fashion_requires_permanent_collection(self):
        state = self.state()
        role = dict(career=5,level=150)
        row = catalog()['definitions']['25472']
        self.assertFalse(Conditions(state,role).eligible(row,0))
        state.fashion_owned[3801] = 2_000_000_000
        self.assertFalse(Conditions(state,role).eligible(row,0))
        state.fashion_owned[3801] = 0
        self.assertTrue(Conditions(state,role).eligible(row,0))

    def test_child_fashion_requirement_recovers_permanent_owned_items(self):
        from child_fashion import definitions
        state = self.state()
        role = dict(career=5,level=150)
        child_fashions = sorted(definitions())
        state.fashion_owned.update({child_fashions[0]: 0,
                                    child_fashions[1]: 2_000_000_000,
                                    5102: 0})
        requirement = catalog()['requirements']['2652']
        conditions = Conditions(state,role)
        self.assertEqual(conditions.value(requirement),1)
        self.assertTrue(conditions.eligible(catalog()['definitions']['7306'],0))

        state.achievements['counters'] = {'2652': 3}
        self.assertEqual(Conditions(state,role).value(requirement),3)

    def test_new_permanent_child_fashion_collection_commits_once(self):
        from child_fashion import definitions
        self.assertNotIn(5102, definitions())
        with TemporaryDirectory() as directory:
            store = PurchaseStore(Path(directory) / 'child-fashion.json', 73, {})
            draft = deepcopy(store.state)
            draft.fashion_owned.update({5102: 0, 3801: 2_000_000_000})
            store._commit(draft)
            self.assertNotIn('2652', store.state.achievements.get('counters', {}))
            draft = deepcopy(store.state)
            draft.fashion_owned[3801] = 0
            saved = store.path.read_bytes()
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('save failed')):
                with self.assertRaisesRegex(OSError, 'save failed'):
                    store._commit(draft)
            self.assertEqual(store.path.read_bytes(), saved)
            self.assertNotIn('2652', draft.achievements.get('counters', {}))
            store._commit(draft)
            self.assertEqual(store.state.achievements['counters']['2652'], 1)
            saved = store.path.read_bytes()
            store._commit(draft)
            self.assertEqual(store.path.read_bytes(), saved)
            cold = PurchaseStore(store.path, 73, {})
            self.assertEqual(cold.state.achievements['counters']['2652'], 1)

    def test_atlas_collections_and_tianbofu_modes_use_real_saved_progress(self):
        from identity_performance_atlas_runtime import initial_state
        from tianbofu_state import ensure as ensure_tianbofu
        state = self.state()
        state.identity['activities']['atlas'] = initial_state()
        state.identity['activities']['atlas']['collections']['153'] = 1000
        conditions = Conditions(state, dict(career=5, level=150))
        self.assertTrue(conditions.eligible(catalog()['definitions']['358'], 1000))
        self.assertTrue(conditions.eligible(catalog()['definitions']['367'], 1000))
        self.assertFalse(conditions.eligible(catalog()['definitions']['372'], 1000))
        by_id = catalog()['requirements']['11207']
        self.assertEqual(conditions.value(by_id), 1)
        state.identity['activities']['atlas']['collections'].clear()
        self.assertEqual(conditions.value(by_id), 0)
        self.assertFalse(conditions.eligible(catalog()['definitions']['358'], 1000))
        tower = ensure_tianbofu(state.travel)
        tower['modes'][0]['cleared'] = 3
        self.assertTrue(conditions.eligible(catalog()['definitions']['7744'], 1000))
        self.assertFalse(conditions.eligible(catalog()['definitions']['7743'], 1000))
        tower['modes'][1]['cleared'] = 2
        self.assertTrue(conditions.eligible(catalog()['definitions']['7743'], 1000))
        self.assertFalse(conditions.eligible(catalog()['definitions']['7745'], 1000))

    def test_item_use_counts_consumption_and_not_receipt_twice(self):
        from dataclasses import replace
        from types import SimpleNamespace
        from achievement_events import observe_request, record_changes
        from native_items import NormalItem
        from test_mall_voucher_exchange import request
        before = self.state()
        ensure(before)
        before.items = [NormalItem(88080, 123, 5, 8, flags=1)]
        store = SimpleNamespace(actor=73, state=before)
        body = struct.pack('>BBHBIHHHi', 3, 2, 8, 0, 0, 1, 0, 0, 77)
        raw = request(73, 0x3e80, 1, body)
        draft = deepcopy(before)
        with observe_request(store, 0x3e80, raw):
            record_changes(before, draft, store)
        self.assertNotIn('1277', draft.achievements['counters'])

        draft.items = [replace(before.items[0], count=3)]
        draft.receipts['gift.fixture'] = dict(product_id='use.88080.1.0', quantity=2)
        with observe_request(store, 0x3e80, raw):
            record_changes(before, draft, store)
        self.assertEqual(draft.achievements['counters']['1277'], 2)
        saved = deepcopy(draft)
        store.state = saved
        with observe_request(store, 0x3e80, raw):
            record_changes(saved, draft, store)
        self.assertEqual(draft.achievements['counters']['1277'], 2)
        wrong = request(74, 0x3e80, 1, body)
        draft = deepcopy(before); draft.items = []
        with observe_request(store, 0x3e80, wrong):
            record_changes(before, draft, store)
        self.assertNotIn('1277', draft.achievements['counters'])

    def test_treasure_same_branch_streak_uses_committed_outcomes(self):
        state = self.state()
        state.identity['activities']['treasure'] = dict(completed={
            'later': dict(outcomes=[
                dict(ordinal=2, selected_branch=dict(type='TREASURE_REWARD_TYPE_DROP', id=18)),
                dict(ordinal=3, selected_branch=dict(type='TREASURE_REWARD_TYPE_DROP', id=18)),
            ]),
            'earlier': dict(outcomes=[
                dict(ordinal=0, selected_branch=dict(type='TREASURE_REWARD_TYPE_NPC', id=9001)),
                dict(ordinal=1, selected_branch=dict(type='TREASURE_REWARD_TYPE_DROP', id=18)),
            ]),
        })
        role = dict(career=5, level=150)
        requirement = catalog()['requirements']['270']
        conditions = Conditions(state, role)
        self.assertEqual(conditions.value(requirement), 3)
        self.assertTrue(conditions.eligible(catalog()['definitions']['303'], 1))
        self.assertFalse(conditions.eligible(catalog()['definitions']['2219'], 1))

        state.identity['activities']['treasure']['completed']['break'] = dict(outcomes=[
            dict(ordinal=4, selected_branch=dict(type='TREASURE_REWARD_TYPE_NPC', id=9002)),
        ])
        self.assertEqual(Conditions(state, role).value(requirement), 1)

        state.identity['activities']['treasure']['completed']['gap'] = dict(outcomes=[
            dict(ordinal=7, selected_branch=dict(type='TREASURE_REWARD_TYPE_DROP', id=18)),
        ])
        self.assertEqual(Conditions(state, role).value(requirement), 1)

        state.identity['activities']['treasure']['completed'] = {}
        state.identity['history']['old-dig'] = dict(operation='treasure_single', command=dict(count=10))
        self.assertEqual(Conditions(state, role).value(requirement), 0)
        ensure(state)['counters']['270'] = 7
        self.assertEqual(Conditions(state, role).value(requirement), 7)

    def test_cooking_critical_achievements_recover_from_success_receipts(self):
        from identity_cooking_protocol import COOK_RSP, cook_response
        from native_achievements import initial_packets
        from native_items import response

        state = self.state()
        records = (
            ('cook', 10, 0, True),
            ('cook', 10, 0, False),
            ('cook', 13, 0, True),
            ('cook', 10, -1, True),
            ('other', 10, 0, True),
        )
        for index, (operation, recipe, ret, critical) in enumerate(records, 1):
            packet = response(COOK_RSP, cook_response(ret, recipe, 1, critical=critical))
            response_packets = [packet.hex(), packet.hex()] if index == 1 else [packet.hex()]
            state.identity['history'][f'id_{index:064x}'] = dict(
                operation=operation, command={'recipe_id': recipe}, response=response_packets)

        requirements = catalog()['requirements']
        conditions = Conditions(state, dict(career=5, level=150))
        self.assertEqual(conditions.value(requirements['3693']), 2)
        self.assertEqual(conditions.value(requirements['3695']), 1)
        self.assertEqual(conditions.value(requirements['3708']), 0)
        initial = initial_packets(state, dict(career=5, level=150), now=1)
        initial_state = next(packet for packet in initial if int.from_bytes(packet[4:8], 'big') == 0x1D6B)
        self.assertIn(struct.pack('>IiI', 3693, 0, 2), initial_state)
        self.assertIn(struct.pack('>IiI', 3695, 0, 1), initial_state)

        ensure(state)['counters']['3695'] = 3
        self.assertEqual(Conditions(state, dict(career=5, level=150)).value(requirements['3695']), 3)

    def test_sugar_interval_counts_only_committed_item_consumption(self):
        from dataclasses import replace
        from achievement_events import observe_request, record_changes
        from native_items import NormalItem
        from test_mall_voucher_exchange import request

        before = self.state()
        ensure(before)
        before.items = [NormalItem(2460039, 456, 3, 8, flags=1)]
        store = SimpleNamespace(actor=73, state=before)
        body = struct.pack('>BBHBIHHHi', 3, 2, 8, 0, 0, 1, 0, 0, 77)
        raw = request(73, 0x3e80, 2, body)

        unchanged = deepcopy(before)
        with observe_request(store, 0x3e80, raw):
            record_changes(before, unchanged, store)
        self.assertNotIn('17014', unchanged.achievements['counters'])

        consumed = deepcopy(before)
        consumed.items = [replace(before.items[0], count=2)]
        with observe_request(store, 0x3e80, raw):
            record_changes(before, consumed, store)
        self.assertEqual(consumed.achievements['counters']['17014'], 1)

        saved = deepcopy(consumed)
        store.state = saved
        with observe_request(store, 0x3e80, raw):
            record_changes(saved, consumed, store)
        self.assertEqual(consumed.achievements['counters']['17014'], 1)

        for template_id, counted in ((2460038, False), (2460043, True), (2460044, False)):
            with self.subTest(template_id=template_id):
                outside_before = deepcopy(before)
                outside_before.items = [replace(before.items[0], template_id=template_id)]
                outside = deepcopy(outside_before)
                outside.items = [replace(outside_before.items[0], count=2)]
                store.state = outside_before
                with observe_request(store, 0x3e80, raw):
                    record_changes(outside_before, outside, store)
                self.assertEqual('17014' in outside.achievements['counters'], counted)

    def test_original_decoders_accept_values_and_reject_truncation(self):
        from jingmai.select_codec import select
        from mall.emulate_empty_actor import CPU
        ranks=((2,1,800),)*4
        packets=[wire.build_initial({101:1795266416},levels=ranks,total_points=25,
                                   requirements=((1,150),(256,2**34))),
                 wire.build_requirement_value(256,2**35),
                 wire.build_achievement_complete(101,1795266416,total_points=25,total_score=0,levels=ranks),
                 wire.build_batch_complete([(101,0,1795266416)],levels=ranks,total_points=25),
                 wire.build_compare(123,{101:1795266416},25),wire.build_level_reward(0,ranks),
                 wire.build_worldwide([]), wire.build_worldwide([(64, 1795266416, 123, '测试角色')])]
        for packet in packets:
            mid=int.from_bytes(packet[4:8],'big')
            decoder=select(mid,start=0x3bf80e0)[1]
            with self.subTest(mid=hex(mid)):
                body=packet[12:]
                self.assertEqual(CPU(body).run(decoder),(0,len(body)))
                self.assertNotEqual(CPU(body[:-1]).run(decoder)[0],0)

    def test_dungeon_clear_counts_once_at_final_death(self):
        from dungeon_journal import death
        state = self.state()
        self.assertTrue(death(state, 73, 10906, 1, [], now=1000))
        self.assertNotIn('146', state.achievements.get('counters', {}))
        self.assertTrue(death(state, 73, 10906, 2, [], now=1001))
        self.assertTrue(death(state, 73, 10906, 3, [], final=True, started_at=1000, now=1900))
        self.assertEqual(state.achievements['counters']['146'], 1)
        self.assertEqual(state.achievements['counters']['260'], 15)
        self.assertFalse(death(state, 73, 10906, 3, [], final=True, started_at=1000, now=1901))
        self.assertEqual(state.achievements['counters']['146'], 1)
        self.assertTrue(death(state, 74, 10906, 3, [], final=True, started_at=1000, now=2800))
        self.assertEqual(state.achievements['counters']['146'], 2)
        self.assertEqual(state.achievements['counters']['260'], 15)
        self.assertTrue(death(state, 75, 10906, 3, [], final=True, started_at=2000, now=2840))
        self.assertEqual(state.achievements['counters']['260'], 14)

    def test_new_dungeon_clear_keeps_higher_saved_total_and_recovers_legacy_floor(self):
        from achievement_events import record_changes
        from dungeon_journal import death

        for saved, expected in ((0, 3), (7, 8)):
            with self.subTest(saved=saved):
                previous = self.state()
                for run in (73, 74):
                    self.assertTrue(death(previous, run, 10906, 3, [], final=True,
                                          started_at=1000, now=1500))
                previous.achievements['counters']['146'] = saved
                proposed = deepcopy(previous)
                self.assertTrue(death(proposed, 75, 10906, 3, [], final=True,
                                      started_at=2000, now=2500))
                record_changes(previous, proposed, SimpleNamespace(wall_clock=lambda: 2500))
                self.assertEqual(proposed.achievements['counters']['146'], expected)
                self.assertEqual(previous.achievements['counters']['146'], saved)

    def test_timed_dungeon_event_links_match_original_maps(self):
        from native_instance_events import logic_id
        expected = {10906:11001, 10899:13001, 10898:13002, 11305:14090}
        self.assertEqual({map_id:logic_id(map_id) for map_id in expected}, expected)
        state = self.state()
        for event, requirement in ((11001,260),(13001,258),(13002,259),(14090,257)):
            record_best_event_time(state,event,60)
            self.assertEqual(state.achievements['counters'][str(requirement)],1)
        self.assertEqual(set(state.achievements['counters']),{'257','258','259','260'})
        record_best_event_time(state,14090,0)
        self.assertEqual(state.achievements['counters']['257'],1)
        conditions = Conditions(state,dict(career=5,level=150))
        self.assertTrue(conditions.eligible(catalog()['definitions']['604'],0))
        self.assertTrue(conditions.eligible(catalog()['definitions']['608'],0))

    def test_timed_dungeon_best_result_survives_reload_and_improves(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from dungeon_journal import death
        from native_all_dungeon_content import content
        with TemporaryDirectory() as root:
            store=PurchaseStore(Path(root)/'role.json',73,{})
            boss_id=content(11305)['bosses'][-1]['boss_id']
            proposed=deepcopy(store.state)
            self.assertTrue(death(proposed,91,11305,boss_id,[],final=True,started_at=1000,now=1900))
            store._commit(proposed)
            cold=PurchaseStore(store.path,73,{})
            self.assertEqual(cold.state.achievements['counters']['257'],15)
            proposed=deepcopy(cold.state)
            self.assertTrue(death(proposed,92,11305,boss_id,[],final=True,started_at=2000,now=2840))
            cold._commit(proposed)
            reloaded=PurchaseStore(store.path,73,{})
            self.assertEqual(reloaded.state.achievements['counters']['257'],14)

    def test_owned_identity_and_partner_progress_use_exact_original_targets(self):
        from partner_state import new_partner
        state = self.state()
        conditions = Conditions(state, dict(career=5, level=150))
        self.assertFalse(conditions.eligible(catalog()['definitions']['301'], 1))
        state.identity['core']['identities'] = [dict(identity_id=9, identity_state=2)]
        self.assertTrue(conditions.eligible(catalog()['definitions']['301'], 1))
        self.assertTrue(conditions.eligible(catalog()['definitions']['318'], 1))
        self.assertFalse(conditions.eligible(catalog()['definitions']['316'], 1))
        partner = new_partner(); state.partners['owned']['1'] = partner
        partner['friendly'] = 1100
        self.assertTrue(conditions.eligible(catalog()['definitions']['271011'], 1))
        self.assertFalse(conditions.eligible(catalog()['definitions']['271012'], 1))
        partner['advanced'] = 1
        self.assertFalse(conditions.eligible(catalog()['definitions']['271011'], 1))
        partner.update(adv_level=5, adv_progress=8)
        self.assertFalse(conditions.eligible(catalog()['definitions']['270611'], 1))
        partner['adv_progress'] = 9
        self.assertTrue(conditions.eligible(catalog()['definitions']['270611'], 1))

    def test_partner_favor_conditions_use_original_quality_for_all_variants(self):
        import native_partner_catalog as partners
        from achievement_catalog import event_requirements, referenced_requirement_ids
        from partner_state import new_partner

        data = catalog()
        rows = [r for r in event_requirements()[364] if r['dwAchvReqId'] in referenced_requirement_ids()]
        self.assertEqual(len(rows), 17)
        for req in rows:
            pid, quality = req['iAchvReqParam1'], req['iAchvReqParam2']
            with self.subTest(partner=pid, quality=quality):
                state = self.state()
                owned = new_partner()
                owned['advanced'] = int(quality == 1 and partners.partners()[pid]['quality'] == 'QC_ZI')
                state.partners['owned'][str(pid)] = owned
                effective = (partners.advanced_partners() if owned['advanced'] else partners.partners())[pid]
                self.assertEqual(effective['quality'], ('QC_ZI', 'QC_JIN')[quality])
                for achievement in data['definitions'].values():
                    for rid, target in achievement['terms']:
                        if rid != req['dwAchvReqId']:
                            continue
                        owned['friendly'] = target - 1
                        self.assertFalse(Conditions(state, dict(career=5, level=150)).eligible(achievement, 0))
                        owned['friendly'] = target
                        conditions = Conditions(state, dict(career=5, level=150))
                        self.assertEqual(conditions.value(req), target)
                        self.assertTrue(conditions.eligible(achievement, 0))
                if partners.partners()[pid]['quality'] == 'QC_ZI' and pid in partners.advanced_partners():
                    owned['advanced'] = 1 - owned['advanced']
                    self.assertEqual(Conditions(state, dict(career=5, level=150)).value(req), 0)

    def test_historical_counts_preserve_all_referenced_requirements_and_existing_progress(self):
        from achievement_catalog import event_requirements, referenced_requirement_ids
        from achievement_events import restore_historical_counts
        from achievement_state import ensure
        for kind in (4, 5, 338):
            with self.subTest(kind=kind):
                rows = event_requirements()[kind]
                counts = {row['iAchvReqParam1']: 3 for row in reversed(rows)}
                counts[-1] = 50
                expected = {str(row['dwAchvReqId']): 3 for row in rows
                            if row['dwAchvReqId'] in referenced_requirement_ids()}
                first = next(iter(expected))
                state = self.state()
                ensure(state)['counters'][first] = expected[first] = 7
                restore_historical_counts(state, kind, counts)
                self.assertEqual(list(state.achievements['counters'].items()), list(expected.items()))
                existing = state.achievements
                restore_historical_counts(state, kind, counts)
                self.assertIs(state.achievements, existing)

    def test_shop_counts_restore_committed_receipts_and_exclude_replay(self):
        from types import SimpleNamespace
        from achievement_events import record_changes
        state = self.state()
        state.receipts = {'npc:old':dict(lines=[dict(product_id='npc.shelf.9200364', quantity=2)])}
        store = SimpleNamespace(state=state)
        proposed = deepcopy(state)
        proposed.receipts['npc:new'] = dict(lines=[dict(product_id='npc.shelf.9200364', quantity=3)])
        record_changes(state, proposed, store)
        self.assertEqual(proposed.achievements['counters']['5657'], 5)
        self.assertEqual(state.achievements, {})
        state = proposed; proposed = deepcopy(state)
        record_changes(state, proposed, store)
        self.assertEqual(proposed.achievements['counters']['5657'], 5)

    def test_automatic_lottery_completion_time_survives_reload_and_failed_save(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import native_inventory_store
        with TemporaryDirectory() as root:
            store = PurchaseStore(Path(root)/'save.json', 73, {}, wall_clock=lambda:1000)
            proposed = deepcopy(store.state)
            proposed.fitting_lottery['pools']['16'] = dict(count=9800,guarantee=[0]*5,groups={},special=0,extra=0)
            with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('fixture write failed')):
                with self.assertRaises(OSError):
                    store._commit(proposed)
            self.assertEqual(store.state.achievements, {})
            store._commit(proposed)
            store.wall_clock = lambda:2000
            store._commit(deepcopy(store.state))
            cold = PurchaseStore(store.path, 73, {})
            self.assertEqual(cold.state.achievements['completed']['37573'], 1000)

    def test_failed_save_retry_does_not_double_count_achievement_events(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import native_inventory_store
        with TemporaryDirectory() as root:
            store = PurchaseStore(Path(root)/'role.json', 73, {})
            proposed = deepcopy(store.state)
            proposed.wallets['silver'] = 100
            with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('fixture write failed')):
                with self.assertRaises(OSError):
                    store._commit(proposed)
            self.assertEqual(proposed.achievements, {})
            store._commit(proposed)
            reloaded = PurchaseStore(store.path, 73, {})
            self.assertEqual(reloaded.state.achievements['counters']['3'], 100)

    def test_failed_family_save_retry_does_not_double_count_achievement_events(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from native_purchase_store import commit_family_saves
        from role_appearance_store import store_path
        with TemporaryDirectory() as root:
            store = PurchaseStore(store_path(Path(root), 73), 73, {})
            store._commit(deepcopy(store.state))
            proposed = deepcopy(store.state)
            proposed.wallets['silver'] = 100
            with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('fixture journal failed')):
                with self.assertRaises(OSError):
                    commit_family_saves(Path(root), [(store, proposed)])
            self.assertEqual(proposed.achievements, {})
            commit_family_saves(Path(root), [(store, proposed)])
            reloaded = PurchaseStore(store.path, 73, {})
            self.assertEqual(reloaded.state.achievements['counters']['3'], 100)


class AchievementContextTests(unittest.TestCase):
    def test_current_time_sync_updates_when_clock_window_changes(self):
        from native_achievements import Achievements
        import native_achievements
        with TemporaryDirectory() as root:
            store = PurchaseStore(Path(root)/'role.json',73,{},wall_clock=lambda:1000)
            c = SimpleNamespace(active=[None,None,SimpleNamespace(store=store)],scene_ready=True,
                                travel=SimpleNamespace(location=dict(map_id=10011)),npcs=SimpleNamespace(scene='jiangnan'),
                                role=dict(career=5,level=150),profile={'_ratings':dict(gongli=0,zhanli=0),'fight':[0]*169},
                                social=SimpleNamespace(achievement_family_context=lambda:(0,(False,False))),
                                fitting_lottery=SimpleNamespace(shop=SimpleNamespace(completed_achievements=lambda:{})),
                                cultivation=SimpleNamespace(_condition_state_sent=True))
            service = Achievements(c,lambda *a,**k:None)
            sample = dict(scene='jiangnan',actor=73,map_id=10011,region_id=9,
                          sampled_at_ms=1_000_000,reached_areas=[],game_hour=6.5)
            service.observe_context(sample)
            with patch.object(native_achievements.time,'monotonic',side_effect=(10,12)):
                packets = service.sync(force=True)
                self.assertIn(wire.build_requirement_value(342,1),packets)
                service.observe_context(dict(sample,game_hour=7.5))
                packets = service.sync()
            self.assertIn(wire.build_requirement_value(342,0),packets)

    def test_current_place_conditions_use_map_and_region_and_survive_reload(self):
        from native_achievements import Achievements
        with TemporaryDirectory() as root:
            store = PurchaseStore(Path(root)/'role.json',73,{},wall_clock=lambda:1000)
            c = SimpleNamespace(active=[None,None,SimpleNamespace(store=store)],scene_ready=True,
                                travel=SimpleNamespace(location=dict(map_id=10011)),npcs=SimpleNamespace(scene='jiangnan'))
            service = Achievements(c,lambda *a,**k:None)
            sample = dict(scene='jiangnan',actor='73',map_id=10011,region_id=8,
                          sampled_at_ms=1_000_000,reached_areas=[],game_hour=6.5)
            service.observe_context(sample)
            counters = store.state.achievements.get('counters',{})
            self.assertNotIn('347',counters)
            self.assertNotIn('348',counters)
            service.observe_context(dict(sample,region_id=9))
            counters = store.state.achievements['counters']
            self.assertEqual(counters['347'],1)
            self.assertNotIn('348',counters)
            self.assertFalse(Conditions(store.state,dict(career=5,level=150)).term(348,10))
            self.assertFalse(Conditions(store.state,dict(career=5,level=150)).term(6716,3))
            self.assertTrue(Conditions(store.state,dict(career=5,level=150)).term(347,9))
            saved = store.path.read_bytes()
            service.observe_context(dict(sample,region_id=9))
            self.assertEqual(store.path.read_bytes(),saved)
            service.observe_context(dict(sample,region_id=10))
            self.assertEqual(store.state.achievements['counters']['348'],1)
            cold = PurchaseStore(store.path,73,{})
            self.assertTrue(Conditions(cold.state,dict(career=5,level=150)).term(347,9))
            self.assertTrue(Conditions(cold.state,dict(career=5,level=150)).term(348,10))

    def test_scenic_region_conditions_require_identity_and_hour_and_record_once(self):
        from native_achievements import Achievements
        from identity_core import initial_core
        with TemporaryDirectory() as root:
            store = PurchaseStore(Path(root)/'role.json',73,{},wall_clock=lambda:1000)
            c = SimpleNamespace(active=[None,None,SimpleNamespace(store=store)],scene_ready=True,
                                travel=SimpleNamespace(location=dict(map_id=10007)),
                                npcs=SimpleNamespace(scene='wudang'),role=dict(career=5,level=150),
                                profile={'_ratings':dict(gongli=0,zhanli=0),'fight':[0]*169},
                                social=SimpleNamespace(achievement_family_context=lambda:(0,(False,False))),
                                fitting_lottery=SimpleNamespace(shop=SimpleNamespace(completed_achievements=lambda:{})),
                                cultivation=SimpleNamespace(_condition_state_sent=True))
            draft = deepcopy(store.state)
            draft.identity['core'] = initial_core(150,0,1000)
            draft.identity['core']['identities'] = [dict(identity_index=1,identity_id=3,identity_state=2,
                                                         level=0,consume_exp=0,talents=[])]
            store._commit(draft)
            service = Achievements(c,lambda *a,**k:None)
            morning = dict(scene='wudang',actor=73,map_id=10007,region_id=0,reached_areas=[80217],
                           sampled_at_ms=1_000_000,game_hour=8.0)
            service.observe_context(morning)
            self.assertNotIn('13158',store.state.achievements.get('counters',{}))

            draft = deepcopy(store.state)
            draft.identity['core']['identities'][0]['identity_id'] = 2
            store._commit(draft)
            service.observe_context(morning)
            self.assertEqual(store.state.achievements['counters']['13158'],1)
            saved = store.path.read_bytes()
            service.observe_context(morning)
            self.assertEqual(store.path.read_bytes(),saved)

            sunset = dict(morning,reached_areas=[80218],game_hour=16.99)
            service.observe_context(sunset)
            self.assertNotIn('13159',store.state.achievements['counters'])
            service.observe_context(dict(sunset,game_hour=18.0))
            self.assertEqual(store.state.achievements['counters']['13159'],1)
            for area in (80220,80219):
                service.observe_context(dict(morning,reached_areas=[area]))
            requirement_ids = (13156,13157,13158,13159)
            self.assertEqual({rid:store.state.achievements['counters'][str(rid)] for rid in requirement_ids},
                             {rid:1 for rid in requirement_ids})
            packets = service.sync(force=True)
            self.assertTrue(all(wire.build_requirement_value(rid,1) in packets for rid in requirement_ids))
            refresh_packets = [packet for packet in packets if packet[4:8] == b'\x00\x00\x1dy']
            self.assertEqual(len(refresh_packets),1)
            count = struct.unpack_from('>i',refresh_packets[0],12)[0]
            refreshed = set(struct.unpack_from(f'>{count}I',refresh_packets[0],16))
            self.assertTrue(set(requirement_ids) <= refreshed)
            cold = PurchaseStore(store.path,73,{})
            self.assertTrue(all(cold.state.achievements['counters'][str(rid)] == 1 for rid in requirement_ids))

    def test_special_native_area_membership_is_atomic_durable_and_not_identity_progress(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from native_achievements import Achievements
        import native_inventory_store
        with TemporaryDirectory() as root:
            store = PurchaseStore(Path(root)/'role.json',73,{},wall_clock=lambda:1000)
            c = SimpleNamespace(active=[None,None,SimpleNamespace(store=store)],scene_ready=True,
                                travel=SimpleNamespace(location=dict(map_id=10011)),npcs=SimpleNamespace(scene='jiangnan'))
            service = Achievements(c,lambda *a,**k:None)
            sample = dict(scene='jiangnan',actor='73',map_id=10011,region_id=0,
                          sampled_at_ms=1_000_000,reached_areas=[80173,80218],game_hour=6.5)
            for change in (dict(scene='old'),dict(actor='74'),dict(map_id=10010),
                           dict(sampled_at_ms=998999),dict(reached_areas=None),dict(reached_areas=[])):
                service.observe_context(dict(sample,**change))
                self.assertEqual(store.state.achievements,{})
            with patch.object(native_inventory_store,'atomic_replace',side_effect=OSError('disk failed')):
                with self.assertRaises(OSError):service.observe_context(sample)
            self.assertEqual(store.state.achievements,{})
            service.observe_context(sample)
            self.assertEqual(store.state.achievements['counters'],{'7159':1,'7160':1})
            saved = store.path.read_bytes()
            service.observe_context(sample)
            self.assertEqual(store.path.read_bytes(),saved)
            service.observe_context(dict(sample,reached_areas=[80100]))
            self.assertEqual(store.path.read_bytes(),saved)
            cold = PurchaseStore(store.path,73,{})
            self.assertEqual(cold.state.achievements['counters'],{'7159':1,'7160':1})

    def test_member_family_level_refreshes_when_only_leader_save_changes(self):
        from types import SimpleNamespace
        from native_achievements import Achievements
        from static.social.test_social_state import SocialStateTests
        case = SocialStateTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        leader, member = case.services
        for service in case.services:
            service.join_alliance(service.actor,5)
        c = SimpleNamespace(active=[None,None,member.mall],social=member,role=case.roles[1],scene_ready=True,
                            cultivation=SimpleNamespace(_condition_state_sent=True),
                            fitting_lottery=SimpleNamespace(shop=SimpleNamespace(completed_achievements=lambda:{})),
                            profile={'_ratings':dict(gongli=0,zhanli=0),'fight':[0]*169})
        achievements = Achievements(c,lambda *a,**k:None)
        self.assertEqual(member.achievement_family_context(),(0,(False,False)))
        family = leader.create_family(leader.actor,case.request,request_key='a'*64)['family']
        member.join_family(member.actor,family['id'],'成就回归')
        leader.join_list(leader.actor,applicant_ids=[member.actor],agree=True,request_key='c'*64)
        member.receive_reviews()
        self.assertEqual(member.achievement_family_context(),(1,(False,False)))
        achievements.sync(force=True)
        self.assertEqual(achievements.values[365],1)
        previous = member.mall.store.state
        draft = deepcopy(leader.mall.store.state)
        draft.social['owned_family']['level'] = 2
        leader.mall.store._commit(draft)
        achievements.next_sync = 0
        packets = achievements.sync()
        self.assertIs(member.mall.store.state,previous)
        self.assertEqual(achievements.values[365],2)
        self.assertIn(wire.build_requirement_value(365,2),packets)
        member.leave_family(member.actor,request_key='d'*64)
        self.assertEqual(member.achievement_family_context(),(0,(False,False)))
        packets = achievements.sync(force=True)
        self.assertEqual(achievements.values.get(365,0),0)
        self.assertIn(wire.build_requirement_value(365,0),packets)

    def test_native_region_sample_scope_freshness_atomic_save_and_reload(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from native_achievements import Achievements
        import native_inventory_store
        with TemporaryDirectory() as root:
            store = PurchaseStore(Path(root)/'role.json', 73, {}, wall_clock=lambda:1000)
            c = SimpleNamespace(active=[None,None,SimpleNamespace(store=store)],scene_ready=True,
                                travel=SimpleNamespace(location=dict(map_id=10009)),npcs=SimpleNamespace(scene='taibai'))
            service = Achievements(c, lambda *a, **k:None)
            sample = dict(scene='taibai',actor='73',map_id=10009,region_id=1,sampled_at_ms=1_000_000)
            sample['game_hour'] = 6.5
            for changes in (dict(scene='old'),dict(actor='74'),dict(map_id=10004),
                            dict(sampled_at_ms=998999),dict(region_id=0)):
                service.observe_context(dict(sample, **changes))
                self.assertEqual(store.state.achievements, {})
            c.scene_ready=False;service.observe_context(sample);c.scene_ready=True
            self.assertEqual(store.state.achievements, {})
            store.state.travel['pending']={'fixture':'loading'}
            service.observe_context(sample)
            self.assertEqual(store.state.achievements, {})
            store.state.travel['pending']=None
            before=deepcopy(store.state)
            with patch.object(native_inventory_store,'atomic_replace',side_effect=OSError('disk failed')):
                with self.assertRaises(OSError):service.observe_context(sample)
            self.assertEqual(store.state,before)
            service.observe_context(sample)
            self.assertEqual(store.state.achievements['counters']['22'],1)
            saved=store.path.read_bytes()
            service.observe_context(sample)
            self.assertEqual(store.path.read_bytes(),saved)
            for region in range(2,9):service.observe_context(dict(sample,region_id=region))
            self.assertFalse(Conditions(store.state,dict(career=5,level=150)).eligible(catalog()['definitions']['404'],1000))
            for region in (20,21,22):service.observe_context(dict(sample,region_id=region))
            cold=PurchaseStore(store.path,73,{})
            self.assertTrue(Conditions(cold.state,dict(career=5,level=150)).eligible(catalog()['definitions']['404'],1000))


class AchievementIntegrationTests(unittest.TestCase):
    def setUp(self):
        from test_mall_wardrobe_achievements import WardrobeAchievementTests
        self.h=WardrobeAchievementTests()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)
        self.h.loaded(self.h.session)

    def result(self,packets):
        return struct.unpack_from('>i',packets[0],16)[0]

    def test_union_leader_achievement_uses_current_member_guild_territory(self):
        import family_health
        import family_manor
        from native_purchase_store import _replace_purchase_bytes
        from native_role_store import save_roles
        from native_social import NativeSocial
        from role_appearance_store import store_path

        h = self.h
        root = h.fixture.root
        stores = [h.store]
        roles = [h.role]
        for index, name in enumerate(('盟友角色', '同盟会角色'), 1):
            role = dict(h.role, actor_id=h.actor+index, name=name)
            roles.append(role)
            stores.append(PurchaseStore(store_path(root, role['actor_id']), role['actor_id'], h.store.policies))
        save_roles(root/'offline_roles.json', roles)
        now = int(h.store.wall_clock())
        guilds = (101, 102, 103)
        for index, (store, guild) in enumerate(zip(stores, guilds)):
            draft = deepcopy(store.state)
            family = dict(id=guild, leader=store.actor, name=f'测试帮派{index}', alliance=5, logo=1,
                          word='', created_at=now, level=1, exp=0, money=0, jade=0,
                          health=family_health.rules()['default'], member_max=150)
            draft.social.update(alliance_id=5, alliance_joined_at=now, family_id=guild, joined_at=now,
                                owned_family=family)
            if index == 0:
                draft.social['family_union']['owned']['00000000000000c9'] = dict(
                    name='验收联盟', word='', created_at=now, members=list(guilds[:2]))
            store._commit(draft)

        site = next(site for site, row in family_manor.sites().items() if row['camp'] == 5)

        def assign(guild):
            world = family_manor.blank_world(now, {site:guild})
            _replace_purchase_bytes(root/family_manor.DISTRIBUTION_FILE, family_manor.encode_world(world))

        assign(guilds[1])
        vice = NativeSocial(SimpleNamespace(store=stores[1]), roles[1], h.session.achievements.emit)
        self.assertEqual(vice.achievement_family_context(), (1, (True, False)))
        h.session = h.login()
        h.store = h.session.active[2].store
        service = h.session.achievements
        initial = h.loaded(h.session)
        initial_packet = next(packet for packet in initial if packet[4:8] == bytes.fromhex('00001d6b'))
        for rid in (1443, 1444):
            self.assertIn(wire.build_requirement_value(rid, 1)[12:], initial_packet)
        refresh = wire.build_requirement_refresh((1443, 1444))
        self.assertTrue(any(packet[4:8] == refresh[4:8] and refresh[16:] in packet[16:] for packet in initial))

        previous = h.store.state
        assign(guilds[2])
        self.assertEqual(h.session.social.achievement_family_context(), (1, (False, True)))
        self.assertIn(wire.build_requirement_value(1444, 0), service.sync())
        self.assertIs(h.store.state, previous)
        self.assertNotEqual(self.result(h.claim(580)), 0)

        assign(guilds[1])
        service.next_sync = 0
        packets = service.sync()
        self.assertIn(wire.build_requirement_value(1444, 1), packets)
        self.assertIn(refresh, packets)
        assign(guilds[2])
        self.assertNotEqual(self.result(h.claim(580)), 0)
        assign(guilds[1])
        self.assertEqual(self.result(h.claim(580)), 0)
        self.assertEqual(h.store.state.achievements['mail']['580']['items'], [[4017204, 1, 1]])
        saved = h.store.path.read_bytes()
        self.assertEqual(self.result(h.claim(580)), 0)
        self.assertEqual(h.store.path.read_bytes(), saved)
        assign(guilds[2])
        cold = h.login()
        self.assertIn('580', cold.active[2].store.state.achievements['completed'])

    def satisfy(self,draft,aid):
        for rid,target in catalog()['definitions'][str(aid)]['terms']:
            req=catalog()['requirements'][str(rid)]
            if req['eAchvReqType']==187:
                draft.fashion_owned[req['iAchvReqParam1']]=0
            else:
                record(draft,req['eAchvReqType'],tuple(req[f'iAchvReqParam{i}']for i in range(1,7)),target)

    def test_duel_streak_conditions_sync_values_and_ready_refresh(self):
        def refreshed(packets):
            result=set()
            for packet in packets:
                if int.from_bytes(packet[4:8],'big')==0x1d79:
                    count,=struct.unpack_from('>i',packet,12)
                    result.update(struct.unpack_from(f'>{count}I',packet,16))
            return result

        h=self.h
        service=h.session.achievements
        for won in(True,True,True):
            draft=deepcopy(h.store.state)
            record_player_duel_result(draft,won)
            h.store._commit(draft)
            packets=service.sync(force=True)
        self.assertIn(wire.build_requirement_value(5,3),packets)
        self.assertIn(5,refreshed(packets))
        self.assertNotIn(6,refreshed(packets))

        for index,won in enumerate((False,False,False)):
            draft=deepcopy(h.store.state)
            record_player_duel_result(draft,won)
            h.store._commit(draft)
            packets=service.sync(force=True)
            if index==0:
                self.assertIn(wire.build_requirement_value(5,0),packets)
        self.assertIn(wire.build_requirement_value(6,3),packets)
        self.assertIn(6,refreshed(packets))
        self.assertNotIn(5,refreshed(packets))

    def test_sync_does_not_refresh_legacy_fitting_lottery_achievement_as_ready(self):
        import achievement_events
        h=self.h
        self.enterContext(patch.object(h.store, 'wall_clock', return_value=int(h.store.wall_clock())))
        draft=deepcopy(h.store.state)
        for pool_id in ('16','22','26','28','32','34','36'):
            draft.fitting_lottery['pools'][pool_id]=dict(count=9800,guarantee=[0]*5,groups={},special=0,extra=0)
        with patch.object(achievement_events,'record_changes'):
            h.store._commit(draft)
        dynamic_completed=h.session.fitting_lottery.shop.completed_achievements()
        self.assertEqual(set(dynamic_completed),{37573,37816,37907,38030,38122,38253,38331})
        self.assertFalse(set(map(str,dynamic_completed))&h.store.state.achievements.get('completed',{}).keys())
        packets=h.session.achievements.sync(force=True)
        refreshed={rid for packet in packets if int.from_bytes(packet[4:8],'big')==0x1d79
                   for rid in struct.unpack_from(f'>{struct.unpack_from(">i",packet,12)[0]}I',packet,16)}
        completed_requirements={rid for aid in dynamic_completed
                                for rid,target in catalog()['definitions'][str(aid)]['terms']}
        self.assertFalse(completed_requirements&refreshed)
        expected=wire.build_compare(h.actor,completed(h.store.state,dynamic_completed),
                                    totals(h.store.state,dynamic_completed)[0])
        self.assertEqual(h.send(0x1d6f,struct.pack('>Q',h.actor)),[expected])
        cold=h.login()
        initial_packets=h.loaded(cold)
        initial=next(packet for packet in initial_packets if int.from_bytes(packet[4:8],'big')==0x1d6b)
        count=struct.unpack_from('>I',initial,20)[0]
        initial_completed={aid for aid,stamp in struct.iter_unpack('>II',initial[24:24+count*8])}
        self.assertTrue(set(dynamic_completed)<=initial_completed)
        cold_ready={rid for packet in initial_packets if int.from_bytes(packet[4:8],'big')==0x1d79
                    for rid in struct.unpack_from(f'>{struct.unpack_from(">i",packet,12)[0]}I',packet,16)}
        self.assertFalse(completed_requirements&cold_ready)
        from role_appearance_store import store_path
        other=dict(h.role,actor_id=h.actor+1,name='旧档神池角色')
        h.session.roles.roles.append(other)
        other_store=PurchaseStore(store_path(h.store.path.parent,other['actor_id']),
                                  other['actor_id'],h.store.policies)
        other_draft=deepcopy(other_store.state)
        other_draft.fitting_lottery['pools']=deepcopy(h.store.state.fitting_lottery['pools'])
        with patch.object(achievement_events,'record_changes'):
            other_store._commit(other_draft)
        other_completed=h.session.fitting_lottery.shop.completed_achievements(other_store.state)
        expected=wire.build_compare(other['actor_id'],completed(other_store.state,other_completed),
                                    totals(other_store.state,other_completed)[0])
        self.assertEqual(h.send(0x1d6f,struct.pack('>Q',other['actor_id'])),[expected])

    def test_侠义值收入同步货币余额条件进度及可领取刷新(self):
        h=self.h
        proposed=deepcopy(h.store.state)
        proposed.wallets['native_money_8']=200
        h.store._commit(proposed)

        money=h.session.active[2].money()
        self.assertEqual(struct.unpack_from('>Q',money,20+8*8)[0],200)
        packets=h.session.achievements.sync(force=True)
        self.assertIn(wire.build_requirement_value(10041,200),packets)
        refreshed=set()
        for packet in packets:
            if int.from_bytes(packet[4:8],'big')==0x1d79:
                count,=struct.unpack_from('>i',packet,12)
                refreshed.update(struct.unpack_from(f'>{count}I',packet,16))
        self.assertIn(10041,refreshed)

    def test_partner_dispatch_reward_advances_and_syncs_achievement(self):
        from actor_activity_state import day_start
        import native_partner_catalog as partner_catalog
        import partner_protocol as partner
        import partner_state
        from test_mall_voucher_exchange import request, result

        h=self.h
        now=day_start(h.store.wall_clock())+12*3600
        draft=deepcopy(h.store.state)
        partners=partner_state.initial()
        progression=partner_state.new_partner()
        progression['level']=60
        partners['owned']['1']=progression
        partners['skills']['1']=list(map(int,partner_catalog.partners()[1]['skills'].split(';')))
        draft.partners=partners
        draft.wallets['bound_points']=100000
        # 旧存档保存了成功领奖回执，尚未写入成就计数。
        for index in range(9):
            started_at=now-86400-(9-index)*3600
            partners['operations'][f'{2*index:064x}']=dict(action='dispatch',partner_id=1,
                result=dict(started_at=started_at,end_time=started_at+3600,module=1,count=1))
            partners['operations'][f'{2*index+1:064x}']=dict(action='dispatch_reward',partner_id=1,result={})
        partners['dispatches']['1001']=dict(partner_ids=[1],started_at=now-3600,ready_at=now,claimed=1)
        h.store._commit(draft)
        h.session=h.login()
        h.store=h.session.active[2].store
        initial = next(packet for packet in h.loaded(h.session)
                       if int.from_bytes(packet[4:8], 'big') == 0x1d6b)
        historical=h.store.path.read_bytes()
        self.assertIn(wire.build_requirement_value(27021,9)[12:], initial)
        self.assertNotIn(wire.build_requirement_value(27021,9),h.session.achievements.sync(force=True))
        self.assertEqual(h.store.path.read_bytes(),historical)
        self.assertNotEqual(self.result(h.claim(270211)),0)

        requirement=catalog()['requirements']['27021']
        with patch.object(h.store,'wall_clock',lambda:now):
            started=h.send(partner.DISPATCH_REQ,struct.pack('>iiB',1,1001,1))
            self.assertEqual(result(started,partner.DISPATCH_RSP),0)
            self.assertEqual(Conditions(h.store.state,h.role).value(requirement),9)
            self.assertEqual(result(h.send(partner.DISPATCH_REWARD_REQ,struct.pack('>ii',1,1001)),
                                   partner.DISPATCH_REWARD_RSP),-120008)
            now+=3600
            h.flow+=1
            raw=request(h.actor,partner.DISPATCH_REWARD_REQ,h.flow,struct.pack('>ii',1,1001))
            saved=h.store.path.read_bytes()
            with patch('native_inventory_store.atomic_replace',side_effect=OSError('dispatch reward write failed')):
                failed=h.session.handle_request(partner.DISPATCH_REWARD_REQ,raw)
            self.assertEqual(result(failed,partner.DISPATCH_REWARD_RSP),-120008)
            self.assertEqual(Conditions(h.store.state,h.role).value(requirement),9)
            self.assertEqual(h.store.path.read_bytes(),saved)

            claimed=h.session.handle_request(partner.DISPATCH_REWARD_REQ,raw)
            self.assertEqual(result(claimed,partner.DISPATCH_REWARD_RSP),0)
            self.assertEqual(Conditions(h.store.state,h.role).value(requirement),10)
            first_packets=h.session.achievements.sync(force=True)
            saved=h.store.path.read_bytes()
            replay=h.session.handle_request(partner.DISPATCH_REWARD_REQ,raw)
            self.assertEqual(result(replay,partner.DISPATCH_REWARD_RSP),0)
            self.assertEqual(h.store.path.read_bytes(),saved)

            started_again=h.send(partner.DISPATCH_REQ,struct.pack('>iiB',1,1001,1))
            self.assertEqual(result(started_again,partner.DISPATCH_RSP),0)
            self.assertEqual(Conditions(h.store.state,h.role).value(requirement),10)
            now+=3600
            h.flow+=1
            raw_again=request(h.actor,partner.DISPATCH_REWARD_REQ,h.flow,struct.pack('>ii',1,1001))
            claimed_again=h.session.handle_request(partner.DISPATCH_REWARD_REQ,raw_again)
            self.assertEqual(result(claimed_again,partner.DISPATCH_REWARD_RSP),0)
            self.assertEqual(Conditions(h.store.state,h.role).value(requirement),11)
            packets=h.session.achievements.sync(force=True)
            saved=h.store.path.read_bytes()
            replay_again=h.session.handle_request(partner.DISPATCH_REWARD_REQ,raw_again)
            self.assertEqual(result(replay_again,partner.DISPATCH_REWARD_RSP),0)
            self.assertEqual(h.store.path.read_bytes(),saved)

        self.assertIn(wire.build_requirement_value(27021,10),first_packets)
        refreshed={rid for packet in first_packets if int.from_bytes(packet[4:8],'big')==0x1d79
                   for rid in struct.unpack_from(f'>{struct.unpack_from(">i",packet,12)[0]}I',packet,16)}
        self.assertIn(27021,refreshed)
        self.assertIn(wire.build_requirement_value(27021,11),packets)
        self.assertEqual(self.result(h.claim(270211)),0)
        saved=h.store.path.read_bytes()
        self.assertEqual(result(h.send(partner.DISPATCH_REWARD_REQ,struct.pack('>ii',1,1001)),
                               partner.DISPATCH_REWARD_RSP),-120008)
        self.assertEqual(h.store.path.read_bytes(),saved)
        cold=h.login()
        h.loaded(cold)
        self.assertEqual(Conditions(cold.active[2].store.state,h.role).value(requirement),11)
        self.assertIn(270211,completed(cold.active[2].store.state))

    def test_original_exploration_entities_route_timer_claim_and_reload(self):
        from itertools import islice
        from test_achievement_entities import Terrain
        from identity_core import initial_core
        import entity_protocol as entity
        h,c = self.h,self.h.session
        service=c.achievements.entities
        now=100.
        service.clock=lambda:now
        point_by_template={p['template']:p for p in service.maps[c.travel.location['map_id']]}
        templates={service.rows[t]['requirement']:t for t in point_by_template}
        definition=next(row for row in catalog()['definitions'].values()
                        if row['terms'] and all(rid in templates for rid,target in row['terms']))
        aid=definition['dwAchvId']
        self.assertNotEqual(self.result(h.claim(aid)),0)
        draft=deepcopy(h.store.state)
        draft.identity['core']=initial_core(h.role['level'],0,1000)
        draft.identity['core']['identities']=[dict(identity_index=1,identity_id=2,identity_state=2,
                                                  level=0,consume_exp=0,talents=[])]
        h.store._commit(draft)
        for requirement,target in definition['terms']:
            point=point_by_template[templates[requirement]]
            sample=dict(position=(point['x'],point['y'],250,point['layer']),
                        physical_position=(point['x'],point['y'],500))
            with patch.object(c.npcs,'terrain',Terrain()),patch.object(c.npcs,'_refresh_native_position',return_value=sample):
                service.poll();service.poll()
                rid=next(rid for rid,p in service.visible.items() if p==point)
                started=h.send(entity.ACTIVATE_REQ,struct.pack('>iQQ',1,rid,h.actor))
                self.assertIn(entity.build_collect_phase(900801,h.actor,rid,2,6000),started)
                self.assertEqual(h.store.state.achievements.get('counters',{}).get(str(requirement),0),0)
                now+=6
                replies=c._iter_replies()
                packets=list(islice(replies,2));replies.close()
                self.assertIn(entity.build_activate_notify(rid,h.actor,0),packets)
                self.assertEqual(h.store.state.achievements['counters'][str(requirement)],1)
        self.assertEqual(self.result(h.claim(aid)),0)
        saved=h.store.path.read_bytes()
        self.assertEqual(self.result(h.claim(aid)),0)
        self.assertEqual(h.store.path.read_bytes(),saved)
        cold=h.login()
        packets=h.loaded(cold)
        self.assertIn(aid,completed(cold.active[2].store.state))
        self.assertIn(0x1d6b,[int.from_bytes(p[4:8],'big') for p in packets])

    def test_level_claim_totals_replay_reload_and_bad_request(self):
        h=self.h
        ids=list(range(101,111))
        packets=h.batch(*ids,101,99999)
        count,=struct.unpack_from('>i',packets[0],12)
        rows=list(struct.iter_unpack('>IiI',packets[0][16:16+12*count]))
        self.assertEqual([row[1]for row in rows],[0]*11+[-120008])
        points=sum(catalog()['definitions'][str(aid)]['dwAchvPoint']for aid in ids)
        score=sum(catalog()['definitions'][str(aid)]['iAchvScore']for aid in ids)
        self.assertEqual(totals(h.store.state),(points,score))
        self.assertEqual(struct.unpack_from('>II',packets[0],16+12*count),(points,score))
        before=h.store.path.read_bytes()
        self.assertEqual(self.result(h.claim(101)),0)
        self.assertEqual(h.store.path.read_bytes(),before)
        self.assertNotEqual(self.result(h.claim(21220)),0)
        self.assertEqual(h.send(0x1d6d,b'x'),[])
        self.assertEqual(h.send(0x1d6d,struct.pack('>I',102),actor=h.actor+1),[])
        cold=h.login()
        first=h.loaded(cold)
        initial=next(p for p in first if int.from_bytes(p[4:8],'big')==0x1d6b)
        self.assertEqual(struct.unpack_from('>3I',initial,12),(points,score,10))

    def test_family_level_claim_and_initialization_use_current_guild(self):
        from native_purchase_store import Offer
        h = self.h
        self.assertNotEqual(self.result(h.claim(501)),0)
        h.session.social.join_alliance(h.actor,5)
        draft = deepcopy(h.store.state)
        draft.wallets['bound_silver'] = 150000
        h.store._deliver(draft,Offer('fixture.family',2002063,1,'points',0,1),1)
        h.store._commit(draft)
        h.session.active[2]._restore()
        h.session.social.create_family(h.actor,dict(name='成就帮派',word='缘',logo=1,npc=0),request_key='a'*64)
        self.assertEqual(self.result(h.claim(501)),0)
        self.assertNotEqual(self.result(h.claim(506)),0)
        saved = h.store.path.read_bytes()
        self.assertEqual(self.result(h.claim(501)),0)
        self.assertEqual(h.store.path.read_bytes(),saved)
        cold = h.login()
        packets = h.loaded(cold)
        from static.mall.emulate_empty_actor import CPU
        initial = next(packet for packet in packets if int.from_bytes(packet[4:8],'big') == 0x1d6b)
        self.assertEqual(CPU(initial[12:]).run(0x3bf5b70),(0,len(initial)-12))
        self.assertEqual(cold.social.achievement_family_context()[0],1)
        self.assertIn(501,completed(cold.active[2].store.state))
        cold.social.leave_family(h.actor,request_key='b'*64)
        self.assertEqual(cold.social.achievement_family_context()[0],0)
        self.assertNotEqual(self.result(h.claim(505,session=cold)),0)
        self.assertEqual(self.result(h.claim(501,session=cold)),0)

    def test_dye_saved_whole_set_can_be_claimed_once_and_survives_login(self):
        from native_purchase_store import Offer
        from mall.test_fashion_dye import request
        from wardrobe_achievements import role_charm
        h = self.h
        proposed = deepcopy(h.store.state)
        parts = (1318,1319,1320,1321)
        proposed.fashion_owned.update({fid:0 for fid in parts})
        for tid in (2490091,2490092):
            h.store._deliver(proposed,Offer('fixture.dye',tid,1000,'points',0,1),1)
        h.store._commit(proposed)
        h.session.active[2]._restore()
        h.send(0x48a, request(ids=parts,bits=3,values=(0.566,0.687,666,666),save=1)[28:])
        self.assertTrue(Conditions(h.store.state,h.role).eligible(catalog()['definitions']['23686'],0))
        charm = role_charm(h.store.state)
        self.assertEqual(self.result(h.claim(23686)), 0)
        self.assertEqual(role_charm(h.store.state), charm+15)
        saved = h.store.path.read_bytes()
        self.assertEqual(self.result(h.claim(23686)), 0)
        self.assertEqual(h.store.path.read_bytes(), saved)
        cold = h.login()
        h.loaded(cold)
        self.assertIn(23686, completed(cold.active[2].store.state))
        self.assertEqual(role_charm(cold.active[2].store.state), charm+15)

    def test_equipment_color_can_be_claimed_after_wear_and_survives_unwear(self):
        from native_purchase_store import Offer
        h = self.h
        proposed = deepcopy(h.store.state)
        h.store._deliver(proposed,Offer('fixture.equipment',6003084,1,'points',0,1),1)
        h.store._commit(proposed)
        h.session.active[2]._restore()
        self.assertNotEqual(self.result(h.claim(716)),0)
        item = next(i for i in h.store.state.items if i.template_id == 6003084)
        replies = h.send(0x3e80,struct.pack('>BBHBHHi',1,2,item.position,1,3,0,0))
        self.assertEqual(struct.unpack_from('>i',next(p for p in replies if int.from_bytes(p[4:8],'big') == 0x3e81),13)[0],0)
        self.assertEqual(self.result(h.claim(716)),0)
        h.send(0x3e80,struct.pack('>BBHBHHi',1,1,3,2,item.position,0,0))
        self.assertFalse(Conditions(h.store.state,h.role).eligible(catalog()['definitions']['716'],0))
        saved = h.store.path.read_bytes()
        self.assertEqual(self.result(h.claim(716)),0)
        self.assertEqual(h.store.path.read_bytes(),saved)
        cold = h.login()
        h.loaded(cold)
        self.assertIn(716,completed(cold.active[2].store.state))

    def test_zhenpai_upgrade_awaken_claim_and_reload_do_not_duplicate_attributes(self):
        from native_purchase_store import Offer
        from native_growth_profile import compose_profile
        from career_profiles import load_profiles
        h = self.h
        proposed = deepcopy(h.store.state)
        proposed.wallets.update(silver=10**10,bound_silver=10**10)
        for tid in (180932,581001):
            h.store._deliver(proposed,Offer('fixture.zhenpai',tid,1000,'points',0,1),1)
        h.store._commit(proposed)
        h.session.active[2]._restore()
        self.assertNotEqual(self.result(h.claim(6891)),0)
        for pos in range(3,9):
            reply = h.send(0x45eb,struct.pack('>i',pos))
            self.assertEqual(struct.unpack_from('>i',next(p for p in reply if int.from_bytes(p[4:8],'big') == 0x45ec),12)[0],0)
        self.assertEqual(self.result(h.claim(6897)),0)
        self.assertTrue(any(i.template_id == 8108916 for i in h.store.state.items))
        self.assertNotEqual(self.result(h.claim(6890)),0)
        for pos in range(3,9):
            reply = h.send(0x45ed,struct.pack('>i',pos))
            self.assertEqual(struct.unpack_from('>i',next(p for p in reply if int.from_bytes(p[4:8],'big') == 0x45ee),12)[0],0)
        base = load_profiles(150)[5]
        before = compose_profile(base,h.store.state)
        h.batch(6890,*range(6891,6897))
        self.assertTrue(set(range(6890,6898)) <= completed(h.store.state).keys())
        after = compose_profile(base,h.store.state)
        self.assertEqual(after['fight'],before['fight'])
        self.assertEqual(after['primary_cache'],before['primary_cache'])
        for aid in range(17120320,17120821,100):
            self.assertEqual(sum(row['row_id'] == aid for row in after['_growth_sources']),1)
        saved = h.store.path.read_bytes()
        h.batch(*range(6890,6898))
        self.assertEqual(h.store.path.read_bytes(),saved)
        cold = h.login()
        h.loaded(cold)
        restored = cold.active[2].store.state
        self.assertTrue(set(range(6890,6898)) <= completed(restored).keys())
        self.assertEqual(compose_profile(base,restored)['fight'],after['fight'])

    def test_child_training_real_gifts_unlock_attribute_achievements_and_reload(self):
        import child_protocol as p
        from native_purchase_store import Offer
        from companions.test_child_protocol import child
        h = self.h
        proposed = deepcopy(h.store.state)
        owner = child()
        owner['growth'][0] = 2
        owner['prime'] = [1175,1200,1200,1200,1200,0,0,0]
        owner['powers'][:5] = [[975,1000],*[[375,1000] for _ in range(4)]]
        owner['limits'] = []
        owner['lesson'] = dict(start=0,cy=[],wy=[],cy_master=0,wy_master=0)
        proposed.children['children'] = [owner]
        for tid in (1090101,1090106):
            h.store._deliver(proposed,Offer('fixture.child.training',tid,1,'points',0,1),1)
        h.store._commit(proposed)
        h.session.active[2]._restore()
        for aid in (7332,7337,7343):
            self.assertNotEqual(self.result(h.claim(aid)),0)
        for tid in (1090101,1090106):
            item = next(i for i in h.store.state.items if i.template_id == tid)
            body = struct.pack('>iii',owner['index'],2,item.position)
            reply = h.send(p.RAISE_REQ,body)
            self.assertEqual(struct.unpack_from('>i',next(packet for packet in reply if int.from_bytes(packet[4:8],'big') == p.RAISE_RSP),12)[0],0)
        self.assertEqual(h.store.state.children['children'][0]['prime'][0],1200)
        self.assertEqual(h.store.state.children['children'][0]['powers'][0][0],1000)
        h.batch(7332,7337,7343)
        self.assertTrue({7332,7337,7343} <= completed(h.store.state).keys())
        saved = h.store.path.read_bytes()
        h.batch(7332,7337,7343)
        self.assertEqual(h.store.path.read_bytes(),saved)
        cold = h.login()
        h.loaded(cold)
        self.assertTrue({7332,7337,7343} <= completed(cold.active[2].store.state).keys())

    def test_child_lesson_events_commit_once_after_success_and_settlement(self):
        import child_protocol as p
        from native_purchase_store import Offer
        from companions.test_child_protocol import child
        from test_mall_voucher_exchange import request
        h = self.h
        now = int(h.store.wall_clock())
        h.store.wall_clock = lambda: now
        proposed = deepcopy(h.store.state)
        owner = child()
        owner['powers'][9] = [97,100]
        owner['tour'][1] = 0
        owner['lesson'] = dict(start=0,cy=[],wy=[],cy_master=0,wy_master=0)
        owner['flavor'][3] = now
        from native_child_catalog import common
        owner['flavor'][2] = int(common()['iWeeklyFavorTime'])
        proposed.children['children'] = [owner]
        from child_care import daily_boundary
        proposed.children['care_updated'] = {str(owner['rid']): daily_boundary(now)}
        h.store._commit(proposed)
        h.session.active[2]._restore()
        body = struct.pack('>7i',owner['index'],12,22,22,22,22,22)
        rejected = h.send(p.LESSON_REQ,body)
        self.assertEqual(struct.unpack_from('>i',next(packet for packet in rejected if int.from_bytes(packet[4:8],'big') == p.LESSON_RSP),12)[0],-120008)
        self.assertNotIn('2651',h.store.state.achievements['counters'])
        proposed = deepcopy(h.store.state)
        h.store._deliver(proposed,Offer('fixture.child.master',1090136,1,'points',0,1),1)
        h.store._commit(proposed)
        h.session.active[2]._restore()
        saved = h.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('fixture lesson failure')):
            failed = h.send(p.LESSON_REQ,body)
        self.assertEqual(struct.unpack_from('>i',next(packet for packet in failed if int.from_bytes(packet[4:8],'big') == p.LESSON_RSP),12)[0],-120008)
        self.assertEqual(h.store.path.read_bytes(),saved)
        accepted = h.send(p.LESSON_REQ,body)
        self.assertEqual(struct.unpack_from('>i',next(packet for packet in accepted if int.from_bytes(packet[4:8],'big') == p.LESSON_RSP),12)[0],0)
        counters = h.store.state.achievements['counters']
        self.assertEqual(counters['2651'],1)
        self.assertNotIn('2653',counters)
        self.assertNotIn('2654',counters)
        saved = h.store.path.read_bytes()
        h.session.handle_request(p.LESSON_REQ,request(h.actor,p.LESSON_REQ,h.flow,body))
        self.assertEqual(h.store.path.read_bytes(),saved)
        now += 151
        h.session.children.poll_lessons()
        self.assertEqual(h.store.state.achievements['counters']['2654'],1)
        self.assertNotEqual(self.result(h.claim(7307)),0)
        self.assertEqual(self.result(h.claim(7308)),0)
        now += 180
        h.session.children.poll_lessons()
        self.assertEqual(h.store.state.achievements['counters']['2653'],1)
        self.assertEqual(h.store.state.children['children'][0]['powers'][9][0],75)
        self.assertEqual(self.result(h.claim(7307)),0)
        saved = h.store.path.read_bytes()
        h.session.children.poll_lessons()
        self.assertEqual(h.store.path.read_bytes(),saved)
        cold = h.login()
        h.loaded(cold)
        self.assertTrue({7307,7308} <= completed(cold.active[2].store.state).keys())

    def test_weather_attribute_sync_and_claim_use_current_profile(self):
        h = self.h
        profile = dict(h.session.profile,fight=list(h.session.profile['fight']))
        with patch.object(h.session,'profile',profile):
            profile['fight'][132] = 499
            self.assertNotEqual(self.result(h.claim(2772)),0)
            profile['fight'][132] = 500
            packets = h.session.achievements.sync(force=True)
            self.assertIn(wire.build_requirement_value(3801,500),packets)
            self.assertEqual(self.result(h.claim(2772)),0)
            self.assertNotEqual(self.result(h.claim(2773)),0)
        saved = h.store.path.read_bytes()
        self.assertEqual(self.result(h.claim(2772)),0)
        self.assertEqual(h.store.path.read_bytes(),saved)
        cold = h.login()
        h.loaded(cold)
        self.assertIn(2772,completed(cold.active[2].store.state))

    def test_child_tour_postcard_and_graduation_achievements_follow_committed_progress(self):
        import child_adoption
        import child_adventures
        import child_protocol as child
        from test_mall_voucher_exchange import request

        h = self.h
        draft = deepcopy(h.store.state)
        pupil = child_adoption.new_child(dict(name='游历师妹', nickname='师兄', trend=3, powers=[6, 9]),
            slot=1, rid=123, now=int(h.store.wall_clock()), career=h.role['career'])
        pupil['tour'][0] = 2
        pupil['powers'][0][0] = 51
        draft.children['children'].append(pupil)
        h.store._commit(draft)
        h.session.active[2]._restore()
        h.session.achievements.sync(force=True)
        rule = next(r for r in child_adventures.groups() if r.get('m_iTreeId') == '1031')
        for run in range(2):
            with patch('child_adventures.groups', return_value=[rule]):
                h.send(child.TREE_GROUP_REQ, struct.pack('>2i', 1, 1))
            for node in range(1, 5):
                self.assertEqual(h.store.state.achievements['counters'].get('2649', 0), run)
                self.assertEqual(h.store.state.achievements['counters'].get('2655', 0), run)
                h.flow += 1
                raw = request(h.actor, child.TREE_SELECT_REQ, h.flow, struct.pack('>4i', 1, 1031, node, node + 1))
                if node == 4:
                    saved = h.store.path.read_bytes()
                    with patch('native_inventory_store.atomic_replace', side_effect=OSError('tour write failed')):
                        replies = h.session.handle_request(child.TREE_SELECT_REQ, raw)
                    reply = next(p for p in replies if int.from_bytes(p[4:8], 'big') == child.TREE_SELECT_RSP)
                    self.assertNotEqual(struct.unpack_from('>i', reply, 28)[0], 0)
                    self.assertEqual(h.store.path.read_bytes(), saved)
                    self.assertEqual(h.store.state.achievements['counters'].get('2649', 0), run)
                replies = h.session.handle_request(child.TREE_SELECT_REQ, raw)
                reply = next(p for p in replies if int.from_bytes(p[4:8], 'big') == child.TREE_SELECT_RSP)
                self.assertEqual(struct.unpack_from('>i', reply, 28)[0], 0)
            self.assertEqual(h.store.state.achievements['counters'].get('2649', 0), run + 1)
            self.assertEqual(h.store.state.achievements['counters'].get('2655', 0), 1)
            self.assertEqual([r['id'] for r in h.store.state.children['cards']['entries']], [103101])
            saved = h.store.path.read_bytes()
            h.session.handle_request(child.TREE_SELECT_REQ, raw)
            h.send(child.TREE_SELECT_REQ, struct.pack('>4i', 1, 1031, 4, 5))
            self.assertEqual(h.store.path.read_bytes(), saved)
        draft = deepcopy(h.store.state)
        draft.children['children'][0]['growth'][1] = 29
        h.store._commit(draft)
        now = int(h.store.wall_clock())
        h.store.wall_clock = lambda: now
        replies = h.send(child.LESSON_REQ, struct.pack('>7i', 1, *([22] * 6)))
        reply = next(p for p in replies if int.from_bytes(p[4:8], 'big') == child.LESSON_RSP)
        self.assertEqual(struct.unpack_from('>i', reply, 12)[0], 0)
        self.assertNotIn('2647', h.store.state.achievements['counters'])
        now += 1051
        self.assertTrue(h.session.children.poll_lessons())
        self.assertEqual(h.store.state.children['children'][0]['growth'], [2, 30, 0, 0])
        self.assertEqual(h.store.state.achievements['counters']['2647'], 1)
        self.assertEqual(h.store.state.achievements['counters']['2649'], 2)
        packets = h.session.achievements.sync(force=True)
        for rid, value in ((2647, 1), (2649, 2), (2655, 1)):
            self.assertIn(wire.build_requirement_value(rid, value), packets)
        refreshed = {rid for p in packets if int.from_bytes(p[4:8], 'big') == 0x1d79
                     for rid in struct.unpack_from(f'>{struct.unpack_from(">i", p, 12)[0]}I', p, 16)}
        self.assertTrue({2647, 2649, 2655} <= refreshed)
        for aid in (7301, 7303, 7309):
            self.assertEqual(self.result(h.claim(aid)), 0)
        cold = h.login()
        cold.active[2].store.wall_clock = lambda: now
        h.loaded(cold)
        state = cold.active[2].store.state
        self.assertTrue({7301, 7303, 7309} <= completed(state).keys())
        self.assertEqual([state.achievements['counters'][rid] for rid in ('2647', '2649', '2655')], [1, 2, 1])

    def _cold_login_with_old_child_postcard(self, sources, *, counter=None):
        import json
        from native_child_catalog import index

        h = self.h
        h.session.close()
        self.assertIn(103101, index('postcards'))
        document = json.loads(h.store.path.read_bytes())
        entries = [dict(id=103101, sources=sources)]
        document['children']['cards']['entries'] = entries
        document['achievements'] = initial_achievements()
        if counter is not None:
            document['achievements']['counters']['2655'] = counter
        h.store.path.write_text(json.dumps(document), encoding='utf8')
        persisted = PurchaseStore(h.store.path, h.actor, h.store.policies)
        self.assertEqual(persisted.state.children['cards']['entries'], entries)
        if counter is None:
            self.assertNotIn('2655', persisted.state.achievements['counters'])
        else:
            self.assertEqual(persisted.state.achievements['counters']['2655'], counter)
        self.assertNotIn(7309, completed(persisted.state))
        h.session = h.login()
        self.addCleanup(h.session.close)
        h.store = h.session.active[2].store
        self.assertIsNot(h.store, persisted)
        h.loaded(h.session)
        self.assertEqual(h.store.state.children['cards']['entries'], entries)
        return h

    def test_old_child_postcard_without_sources_restores_on_cold_login(self):
        h = self._cold_login_with_old_child_postcard([])
        requirement = catalog()['requirements']['2655']
        with self.subTest(check='condition_2655'):
            self.assertEqual(Conditions(h.store.state, h.role).value(requirement), 1)
        with self.subTest(check='claim_7309'):
            self.assertEqual(self.result(h.claim(7309)), 0)
            cold = PurchaseStore(h.store.path, h.actor, h.store.policies)
            self.assertIn(7309, completed(cold.state))
            self.assertEqual(Conditions(cold.state, h.role).value(requirement), 1)

    def test_old_child_postcard_multiple_sources_count_once_on_cold_login(self):
        now = int(self.h.store.wall_clock())
        h = self._cold_login_with_old_child_postcard([[1, now], [2, now]])
        requirement = catalog()['requirements']['2655']
        with self.subTest(check='condition_2655'):
            self.assertEqual(Conditions(h.store.state, h.role).value(requirement), 1)
        with self.subTest(check='claim_7309'):
            self.assertEqual(self.result(h.claim(7309)), 0)
            cold = PurchaseStore(h.store.path, h.actor, h.store.policies)
            self.assertIn(7309, completed(cold.state))
            self.assertEqual(Conditions(cold.state, h.role).value(requirement), 1)

    def test_old_child_postcard_higher_counter_survives_cold_login_and_claim(self):
        h = self._cold_login_with_old_child_postcard([], counter=7)
        requirement = catalog()['requirements']['2655']
        with self.subTest(check='condition_2655'):
            self.assertEqual(Conditions(h.store.state, h.role).value(requirement), 7)
        with self.subTest(check='claim_7309'):
            self.assertEqual(self.result(h.claim(7309)), 0)
            cold = PurchaseStore(h.store.path, h.actor, h.store.policies)
            self.assertIn(7309, completed(cold.state))
            self.assertEqual(cold.state.achievements['counters']['2655'], 7)
            self.assertEqual(Conditions(cold.state, h.role).value(requirement), 7)

    def test_child_named_tours_require_completion_and_commit_with_rewards(self):
        import child_adoption
        import child_adventures
        import child_protocol as child
        from test_mall_voucher_exchange import request

        h = self.h
        now = int(h.store.wall_clock())
        h.store.wall_clock = lambda: now
        draft = deepcopy(h.store.state)
        pupil = child_adoption.new_child(dict(name='修行师妹', nickname='师兄', trend=3, powers=[6, 9]),
            slot=1, rid=123, now=now, career=h.role['career'])
        draft.children['children'].append(pupil)
        h.store._commit(draft)
        h.session.active[2]._restore()
        h.session.achievements.sync(force=True)

        for day, tree, requirement, achievement, slot, gain in (
                (1, 6003, 2727, 7349, 1, 15), (2, 6006, 2710, 7320, 2, 20)):
            self.assertNotEqual(self.result(h.claim(achievement)), 0)
            replies = h.send(child.LESSON_REQ, struct.pack('>7i', 1, *([22] * 6)))
            reply = next(p for p in replies if int.from_bytes(p[4:8], 'big') == child.LESSON_RSP)
            self.assertEqual(struct.unpack_from('>i', reply, 12)[0], 0)
            now += 1051
            self.assertTrue(h.session.children.poll_lessons())
            self.assertEqual(h.store.state.children['children'][0]['growth'][1], day)
            rule = next(r for r in child_adventures.groups() if r['m_iTreeId'] == str(tree))
            with patch('child_adventures.groups', return_value=[rule]):
                h.send(child.TREE_GROUP_REQ, struct.pack('>2i', 1, int(rule['m_iGroupId'])))
            journey = h.store.state.children['tour_progress']['123']
            self.assertEqual((journey['tree'], journey['active'], journey['node']), (tree, 1, 1))
            before_attribute = h.store.state.children['children'][0]['prime'][slot]
            if day == 1:
                for node in range(1, 4):
                    h.send(child.TREE_SELECT_REQ, struct.pack('>4i', 1, tree, node, node + 1))
                    self.assertNotIn(str(requirement), h.store.state.achievements['counters'])
                mid = child.TREE_SELECT_REQ
                body = struct.pack('>4i', 1, tree, 4, 5)
            else:
                mid = child.TREE_AUTO_REQ
                body = struct.pack('>i', 1)
            self.assertNotEqual(self.result(h.claim(achievement)), 0)
            h.flow += 1
            raw = request(h.actor, mid, h.flow, body)
            saved = h.store.path.read_bytes()
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('named tour write failed')):
                h.session.handle_request(mid, raw)
            self.assertEqual(h.store.path.read_bytes(), saved)
            self.assertNotIn(str(requirement), h.store.state.achievements['counters'])
            self.assertEqual(h.store.state.children['children'][0]['prime'][slot], before_attribute)
            packets = h.session.handle_request(mid, raw)
            self.assertEqual(h.store.state.achievements['counters'].get(str(requirement), 0), 1)
            self.assertEqual(h.store.state.children['children'][0]['prime'][slot], before_attribute + gain)
            self.assertEqual(h.store.state.children['tour_progress']['123']['active'], 0)
            with patch('native_achievements.time.monotonic', return_value=h.session.achievements.next_sync):
                packets.extend(h.session.achievements.sync())
            self.assertIn(wire.build_requirement_value(requirement, 1),
                          [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x1d6c])
            refreshed = {rid for p in packets if int.from_bytes(p[4:8], 'big') == 0x1d79
                         for rid in struct.unpack_from(f'>{struct.unpack_from(">i", p, 12)[0]}I', p, 16)}
            self.assertIn(requirement, refreshed)
            saved = h.store.path.read_bytes()
            h.session.handle_request(mid, raw)
            h.send(child.TREE_SELECT_REQ, struct.pack('>4i', 1, tree, 4, 5))
            self.assertEqual(h.store.path.read_bytes(), saved)
            self.assertEqual(self.result(h.claim(achievement)), 0)
            saved = h.store.path.read_bytes()
            self.assertEqual(self.result(h.claim(achievement)), 0)
            self.assertEqual(h.store.path.read_bytes(), saved)

        cold = h.login()
        cold.active[2].store.wall_clock = lambda: now
        h.loaded(cold)
        state = cold.active[2].store.state
        self.assertTrue({7320, 7349} <= completed(state).keys())
        self.assertEqual([state.achievements['counters'][rid] for rid in ('2710', '2727')], [1, 1])

        # 模拟修复前已完成不可重复剧情、尚未记入成就的临时存档。
        import json
        cold.close()
        h.session.close()
        document = json.loads(h.store.path.read_bytes())
        for rid in ('2710', '2727'):
            document['achievements']['counters'].pop(rid)
        for aid in ('7320', '7349'):
            document['achievements']['completed'].pop(aid)
        h.store.path.write_text(json.dumps(document), encoding='utf-8')
        h.session = h.login()
        h.store = h.session.active[2].store
        h.loaded(h.session)
        self.assertEqual([h.store.state.achievements['counters'][rid] for rid in ('2710', '2727')], [1, 1])
        for aid in (7320, 7349):
            self.assertEqual(self.result(h.claim(aid)), 0)
        self.assertEqual([h.store.state.achievements['counters'][rid] for rid in ('2710', '2727')], [1, 1])

    def test_partner_forge_achievements_count_actual_quality_atomically(self):
        import partner_protocol as partner
        from native_purchase_store import Offer
        from test_mall_voucher_exchange import request

        h = self.h
        draft = deepcopy(h.store.state)
        for tid, count in ((3332036, 450), (3332037, 1)):
            h.store._deliver(draft, Offer('achievement.forge.fixture', tid, count, 'points', 0, 1), 1)
        h.store._commit(draft)
        h.session.active[2]._restore()
        h.session.achievements.sync(force=True)
        material_before = sum(item.count for item in h.store.state.items if item.template_id == 3332036)
        cases = ((0, 111, 20, [70, 0] * 19 + [0, 0], (19, 0)),
                 (0, 111, 20, [97, 0] * 19 + [0, 0], (19, 19)),
                 (0, 111, 1, [70, 0], (20, 19)),
                 (1, 20030, 1, [], (20, 20)))
        for tick, (kind, recipe, times, rolls, expected) in enumerate(cases, 901):
            raw = request(h.actor, partner.FORGE_REQ, tick, struct.pack('>BiiB', kind, recipe, times, 0))
            if tick == 901:
                saved = h.store.path.read_bytes()
                with patch('partner_gameplay.randbelow', side_effect=rolls), patch(
                        'native_inventory_store.atomic_replace', side_effect=OSError('forge write failed')):
                    replies = h.session.handle_request(partner.FORGE_REQ, raw)
                reply = next(p for p in replies if int.from_bytes(p[4:8], 'big') == partner.FORGE_RSP)
                self.assertNotEqual(struct.unpack_from('>i', reply, 12)[0], 0)
                self.assertEqual(h.store.path.read_bytes(), saved)
                self.assertNotIn('27001', h.store.state.achievements['counters'])
                self.assertNotIn('27002', h.store.state.achievements['counters'])
                self.assertEqual(Conditions(h.store.state, h.role).value(catalog()['requirements']['27301']), 0)
                self.assertNotIn('27301', h.store.state.achievements['counters'])
            with patch('partner_gameplay.randbelow', side_effect=rolls):
                replies = h.session.handle_request(partner.FORGE_REQ, raw)
            reply = next(p for p in replies if int.from_bytes(p[4:8], 'big') == partner.FORGE_RSP)
            self.assertEqual(struct.unpack_from('>i', reply, 12)[0], 0)
            self.assertEqual(tuple(h.store.state.achievements['counters'].get(rid, 0)
                                   for rid in ('27001', '27002')), expected)
            conditions = Conditions(h.store.state, h.role)
            self.assertEqual(conditions.value(catalog()['requirements']['27301']), 0)
            self.assertNotIn('27301', h.store.state.achievements['counters'])
            for aid, count in zip((270011, 270021), expected):
                self.assertEqual(conditions.eligible(catalog()['definitions'][str(aid)], 0), count >= 20)
            saved = h.store.path.read_bytes()
            with patch('partner_gameplay.randbelow', side_effect=AssertionError('replayed forge rerolled')):
                h.session.handle_request(partner.FORGE_REQ, raw)
            self.assertEqual(h.store.path.read_bytes(), saved)

        self.assertEqual(material_before - sum(item.count for item in h.store.state.items
                                               if item.template_id == 3332036), 450)
        equipment = h.store.state.partners['equipment']
        self.assertEqual(tuple(sum(item['quality'] == quality for item in equipment)
                               for quality in (1, 2, 3)), (2, 20, 20))
        packets = h.session.achievements.sync(force=True)
        for rid in (27001, 27002):
            self.assertIn(wire.build_requirement_value(rid, 20), packets)
        refreshed = {rid for p in packets if int.from_bytes(p[4:8], 'big') == 0x1d79
                     for rid in struct.unpack_from(f'>{struct.unpack_from(">i", p, 12)[0]}I', p, 16)}
        self.assertTrue({27001, 27002} <= refreshed)
        for aid in (270011, 270021):
            self.assertEqual(self.result(h.claim(aid)), 0)
        cold = h.login()
        h.loaded(cold)
        self.assertTrue({270011, 270021} <= completed(cold.active[2].store.state).keys())
        self.assertEqual(tuple(cold.active[2].store.state.achievements['counters'][rid]
                               for rid in ('27001', '27002')), (20, 20))
        self.assertEqual(Conditions(cold.active[2].store.state, h.role).value(catalog()['requirements']['27301']), 0)
        self.assertNotIn('27301', cold.active[2].store.state.achievements['counters'])

    def test_partner_equipment_extract_import_preserves_forge_achievement_atomically(self):
        import hashlib
        import partner_protocol as partner
        from native_purchase_store import Offer
        from test_mall_voucher_exchange import request

        h = self.h
        proposed = deepcopy(h.store.state)
        for tid, count in ((3332173, 1), (3332169, 40)):
            h.store._deliver(proposed, Offer('achievement.partner.forge.fixture', tid, count,
                                             'points', 0, 1), 1)
        h.store._commit(proposed)
        h.session.active[2]._restore()

        forge = request(h.actor, partner.FORGE_REQ, 920, struct.pack('>BiiB', 1, 20101, 1, 0))
        forged_packets = h.session.handle_request(partner.FORGE_REQ, forge)
        forged_reply = next(packet for packet in forged_packets
                            if int.from_bytes(packet[4:8], 'big') == partner.FORGE_RSP)
        self.assertEqual(struct.unpack_from('>i', forged_reply, 12)[0], 0)
        forged, = h.store.state.partners['equipment']
        self.assertEqual((forged['template_id'], forged['quality']), (20101, 3))
        self.assertEqual(tuple(h.store.state.achievements['counters'].get(rid, 0)
                               for rid in ('27001', '27002')), (0, 1))
        forge_receipt = h.store.state.partners['operations'][hashlib.sha256(forge).hexdigest()]
        self.assertEqual(forge_receipt, dict(action='forge', partner_id=0,
            result=dict(equipment_ids=[forged['id']], equipment_templates=[20101])))

        extract = request(h.actor, partner.EXTRACT_REQ, 921, struct.pack('>2i', 1, forged['id']))
        extracted = h.session.handle_request(partner.EXTRACT_REQ, extract)
        extract_reply = next(packet for packet in extracted
                             if int.from_bytes(packet[4:8], 'big') == partner.EXTRACT_RSP)
        self.assertEqual(struct.unpack_from('>i', extract_reply, 12)[0], 0)
        self.assertEqual(h.store.state.partners['equipment'], [])
        source = next(item for item in h.store.state.items if item.template_id == 3332159)
        self.assertEqual(source.count, 1)
        imported_request = request(h.actor, 0x3e80, 922,
            struct.pack('>BBHBIHHHi', 3, 2, source.position, 0, 0, 1, 0, 0, 123))
        before = deepcopy(h.store.state)
        saved = h.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('equipment import write failed')):
            failed = h.session.handle_request(0x3e80, imported_request)
        failed_reply = next(packet for packet in failed if int.from_bytes(packet[4:8], 'big') == 0x3e81)
        self.assertEqual(struct.unpack_from('>i', failed_reply, 13)[0], -120008)
        self.assertEqual(h.store.state, before)
        self.assertEqual(h.store.path.read_bytes(), saved)

        imported = h.session.handle_request(0x3e80, imported_request)
        reply = next(packet for packet in imported if int.from_bytes(packet[4:8], 'big') == 0x3e81)
        self.assertEqual(struct.unpack_from('>i', reply, 13)[0], 0)
        self.assertFalse(any(item.template_id == 3332159 for item in h.store.state.items))
        equipment, = h.store.state.partners['equipment']
        self.assertEqual((equipment['template_id'], equipment['quality']), (20101, 3))
        self.assertGreater(equipment['id'], forged['id'])
        receipt = h.store.state.partners['operations'][hashlib.sha256(imported_request).hexdigest()]
        self.assertEqual(receipt, dict(action='equipment_import', partner_id=0,
            result=dict(template_id=3332159, equipment_ids=[equipment['id']])))
        self.assertEqual(tuple(h.store.state.achievements['counters'].get(rid, 0)
                               for rid in ('27001', '27002')), (0, 1))
        requirements = catalog()['requirements']
        self.assertEqual(tuple(Conditions(h.store.state, h.role).value(requirements[rid])
                               for rid in ('27001', '27002')), (0, 1))

        saved = h.store.path.read_bytes()
        for mid, raw in ((partner.FORGE_REQ, forge), (partner.EXTRACT_REQ, extract),
                         (0x3e80, imported_request)):
            h.session.handle_request(mid, raw)
            self.assertEqual(h.store.path.read_bytes(), saved)

        cold = h.login()
        h.loaded(cold)
        state = cold.active[2].store.state
        self.assertEqual(state.partners, h.store.state.partners)
        self.assertEqual(tuple(state.achievements['counters'].get(rid, 0)
                               for rid in ('27001', '27002')), (0, 1))
        self.assertEqual(tuple(Conditions(state, h.role).value(requirements[rid])
                               for rid in ('27001', '27002')), (0, 1))
        saved = h.store.path.read_bytes()
        replay = cold.handle_request(0x3e80, imported_request)
        replay_reply = next(packet for packet in replay if int.from_bytes(packet[4:8], 'big') == 0x3e81)
        self.assertEqual(struct.unpack_from('>i', replay_reply, 13)[0], 0)
        self.assertEqual(h.store.path.read_bytes(), saved)

    def test_sailing_rank_quest_uses_claimed_investment_achievement_and_survives_reload(self):
        import native_sailing_atlas as atlas
        import native_sailing_investment as investment
        import native_sailing_quests as sailing
        import quest_protocol as quest
        from test_mall_voucher_exchange import request

        h = self.h
        draft = deepcopy(h.store.state)
        draft.sailing_quests = dict(quest=sailing.RANK, since=int(h.store.wall_clock()), bits=0)
        draft.sailing_achievements = atlas.ready_achievements(draft,
            sailing.completed_quests(draft.sailing_quests), int(h.store.wall_clock()))
        draft.wallets[investment.MONEY] = 10000
        draft.travel['location'] = dict(map_id=10056, x=138036, y=84203, z=0, layer=0, direction=0)
        h.store._commit(draft)
        h.session.close()
        h.session = h.login()
        h.store = h.session.active[2].store
        h.loaded(h.session)
        service = h.session.calendar.force_quick.sailing
        self.assertEqual(levels(h.store.state)[3], (2, 0, 130))
        self.assertEqual(h.store.state.sailing_quests['bits'], 0)
        # 已有成就的其它等级线积分不能满足航海等级。
        self.assertEqual(self.result(h.claim(101)), 0)
        self.assertEqual(service.poll(), [])
        invalid = deepcopy(h.store.state)
        invalid.sailing_quests['bits'] = 1
        with self.assertRaisesRegex(PurchaseError, '航海等级不足'):
            h.store._commit(invalid)
        early = h.send(quest.COMMIT_REQ, struct.pack('>IBI', sailing.RANK, 0, 0))
        self.assertIn(quest.build_result(quest.COMMIT_RSP, sailing.RANK, -1), early)

        h.flow += 1
        raw = request(h.actor, investment.INVEST, h.flow, struct.pack('>ii', 2, 10000))
        saved = h.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('investment write failed')):
            failed = h.session.handle_request(investment.INVEST, raw)
        self.assertIn(investment.build_result(2, 0, error=-120008), failed)
        self.assertEqual(h.store.path.read_bytes(), saved)
        self.assertNotEqual(self.result(h.claim(19159)), 0)
        replies = h.session.handle_request(investment.INVEST, raw)
        self.assertIn(investment.build_result(2, 10000), replies)
        self.assertEqual(h.store.state.wallets[investment.MONEY], 0)
        saved = h.store.path.read_bytes()
        h.session.handle_request(investment.INVEST, raw)
        self.assertEqual(h.store.path.read_bytes(), saved)
        self.assertEqual(service.poll(), [])  # 投资条件达成，领取前不增加成就积分。
        self.assertEqual(self.result(h.claim(19159)), 0)
        self.assertEqual(levels(h.store.state)[3], (3, 0, 210))
        self.assertEqual(atlas.rank(h.store.state.sailing_achievements), (2, 130))
        self.assertEqual(service._automatic_goal(h.store.state.sailing_quests, h.store.state), 0)
        saved = h.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('rank progress write failed')):
            self.assertEqual(service.poll(), [])
        self.assertEqual(h.store.path.read_bytes(), saved)
        self.assertEqual(h.store.state.sailing_quests['bits'], 0)
        self.assertIn(quest.build_events([(1, (sailing.RANK, 0, 1, None))]), service.poll())
        self.assertEqual(h.store.state.sailing_quests['bits'], 1)
        saved = h.store.path.read_bytes()
        self.assertEqual(service.poll(), [])
        self.assertEqual(h.store.path.read_bytes(), saved)
        # 目标已完成时冷读仍需接受统一成就中的航海积分。
        cold = h.login()
        h.loaded(cold)
        self.assertEqual(cold.active[2].store.state.sailing_quests['bits'], 1)
        h.flow += 1
        raw = request(h.actor, quest.COMMIT_REQ, h.flow, struct.pack('>IBI', sailing.RANK, 0, 0))
        store = cold.active[2].store
        before = deepcopy(store.state)
        saved = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('rank reward write failed')):
            failed = cold.handle_request(quest.COMMIT_REQ, raw)
        self.assertIn(quest.build_result(quest.COMMIT_RSP, sailing.RANK, -1), failed)
        self.assertEqual(store.path.read_bytes(), saved)
        accepted = cold.handle_request(quest.COMMIT_REQ, raw)
        self.assertIn(quest.build_result(quest.COMMIT_RSP, sailing.RANK, 0), accepted)
        self.assertEqual(store.state.sailing_quests['quest'], sailing.TRADE)
        self.assertEqual(store.state.wallets[investment.MONEY] - before.wallets[investment.MONEY], 1875)
        self.assertEqual(levels(store.state)[3], (3, 0, 220))
        self.assertTrue({19159, 14033} <= completed(store.state).keys())
        saved = store.path.read_bytes()
        replay = cold.handle_request(quest.COMMIT_REQ, raw)
        self.assertIn(quest.build_result(quest.COMMIT_RSP, sailing.RANK, -1), replay)
        self.assertEqual(store.path.read_bytes(), saved)
        reloaded = h.login()
        h.loaded(reloaded)
        self.assertEqual(reloaded.active[2].store.state.sailing_quests['quest'], sailing.TRADE)
        self.assertEqual(levels(reloaded.active[2].store.state)[3], (3, 0, 220))
        invalid = deepcopy(reloaded.active[2].store.state)
        del invalid.achievements['completed']['19159']
        with self.assertRaisesRegex(PurchaseError, '航海等级不足'):
            reloaded.active[2].store._commit(invalid)

    def test_native_gold_partner_favor_claims_follow_real_gifts_and_commit(self):
        import native_partner_catalog as partners
        import partner_protocol as partner
        from native_purchase_store import Offer
        from test_mall_voucher_exchange import request, result

        h = self.h
        draft = deepcopy(h.store.state)
        for pid in (6, 9, 10):
            base = partners.partners()[pid]
            h.store._deliver(draft, Offer('fixture.partner.unlock', int(base['frag_id']),
                             int(base['frag_count']), 'points', 0, 1), 1)
        h.store._deliver(draft, Offer('fixture.partner.gift', 2220254, 1000, 'points', 0, 1), 1)
        h.store._commit(draft)
        h.session.active[2]._restore()
        claimed = set()
        for pid, rid, first_aid, gain in ((6, 27106, 271061, 50), (9, 27109, 271091, 100),
                                         (10, 27110, 271101, 50)):
            with self.subTest(partner=pid):
                self.assertEqual(result(h.send(partner.UNLOCK_REQ, struct.pack('>i', pid)), partner.UNLOCK_RSP), 0)
                self.assertEqual(h.store.state.partners['owned'][str(pid)]['advanced'], 0)
                self.assertFalse(any(item.template_id == int(partners.partners()[pid]['frag_id'])
                                     for item in h.store.state.items))
                previous = 0
                for index, target in enumerate((2200, 7800, 20000)):
                    aid = first_aid + index
                    count = (target - previous) // gain - 1
                    replies = h.send(partner.GIFT_REQ, struct.pack('>4i', pid, 1, 2220254, count))
                    self.assertEqual(result(replies, partner.GIFT_RSP), 0)
                    self.assertEqual(h.store.state.partners['owned'][str(pid)]['friendly'], target - gain)
                    self.assertNotEqual(self.result(h.claim(aid)), 0)
                    h.session.achievements.sync(force=True)
                    h.flow += 1
                    raw = request(h.actor, partner.GIFT_REQ, h.flow, struct.pack('>4i', pid, 1, 2220254, 1))
                    saved = h.store.path.read_bytes()
                    if index == 0:
                        with patch('native_inventory_store.atomic_replace', side_effect=OSError('partner gift write failed')):
                            failed = h.session.handle_request(partner.GIFT_REQ, raw)
                        self.assertNotEqual(result(failed, partner.GIFT_RSP), 0)
                        self.assertEqual(h.store.path.read_bytes(), saved)
                        self.assertEqual(h.store.state.partners['owned'][str(pid)]['friendly'], target - gain)
                        self.assertNotEqual(self.result(h.claim(aid)), 0)
                    replies = h.session.handle_request(partner.GIFT_REQ, raw)
                    self.assertEqual(result(replies, partner.GIFT_RSP), 0)
                    self.assertEqual(h.store.state.partners['owned'][str(pid)]['friendly'], target)
                    saved = h.store.path.read_bytes()
                    self.assertEqual(result(h.session.handle_request(partner.GIFT_REQ, raw), partner.GIFT_RSP), 0)
                    self.assertEqual(h.store.path.read_bytes(), saved)
                    packets = h.session.achievements.sync(force=True)
                    self.assertIn(wire.build_requirement_value(rid, target), packets)
                    refreshed = {r for p in packets if int.from_bytes(p[4:8], 'big') == 0x1d79
                                 for r in struct.unpack_from(f'>{struct.unpack_from(">i", p, 12)[0]}I', p, 16)}
                    self.assertIn(rid, refreshed)
                    self.assertEqual(self.result(h.claim(aid)), 0)
                    claimed.add(aid)
                    saved = h.store.path.read_bytes()
                    self.assertEqual(self.result(h.claim(aid)), 0)
                    self.assertEqual(h.store.path.read_bytes(), saved)
                    previous = target
        self.assertFalse(any(item.template_id == 2220254 for item in h.store.state.items))
        cold = h.login()
        h.loaded(cold)
        state = cold.active[2].store.state
        self.assertTrue(claimed <= completed(state).keys())
        for pid, rid in ((6, 27106), (9, 27109), (10, 27110)):
            self.assertEqual(state.partners['owned'][str(pid)]['advanced'], 0)
            self.assertEqual(Conditions(state, h.role).value(catalog()['requirements'][str(rid)]), 20000)
        saved = h.store.path.read_bytes()
        for aid in sorted(claimed):
            self.assertEqual(self.result(h.claim(aid, session=cold)), 0)
        self.assertEqual(h.store.path.read_bytes(), saved)

    def test_gold_partner_count_includes_successfully_promoted_partners(self):
        import native_partner_catalog as partners
        import partner_protocol as partner
        from native_purchase_store import Offer
        from test_mall_voucher_exchange import request, result

        h = self.h
        gold_req = catalog()['requirements']['27042']
        purple_req = catalog()['requirements']['27041']
        gold_five = 270423
        draft = deepcopy(h.store.state)
        for pid in (1, 2, 6, 9, 10):
            base = partners.partners()[pid]
            h.store._deliver(draft, Offer('fixture.partner.unlock', int(base['frag_id']),
                             int(base['frag_count']), 'points', 0, 1), 1)
        for row in partners.tables()['promote']:
            if row['nPartnerId'] in ('1', '2'):
                h.store._deliver(draft, Offer('fixture.partner.promotion', int(row['nCostItemId']),
                                 int(row['nCostItemNum']), 'points', 0, 1), 1)
        h.store._commit(draft)
        h.session.active[2]._restore()
        for pid in (1, 2, 6, 9, 10):
            self.assertEqual(result(h.send(partner.UNLOCK_REQ, struct.pack('>i', pid)), partner.UNLOCK_RSP), 0)

        def counts(state):
            conditions = Conditions(state, h.role)
            return conditions.value(gold_req), conditions.value(purple_req)

        self.assertEqual(counts(h.store.state), (3, 2))
        for aid in (270421, 270422):
            self.assertEqual(self.result(h.claim(aid)), 0)
        self.assertNotEqual(self.result(h.claim(gold_five)), 0)
        # 由临时存档满足伙伴等级与好感前置；解锁和晋升仍走正式请求及材料事务。
        draft = deepcopy(h.store.state)
        for pid in ('1', '2'):
            draft.partners['owned'][pid].update(level=107, friendly=10000)
        h.store._commit(draft)
        h.session.active[2]._restore()
        h.session.achievements.sync(force=True)

        for pid, expected in ((1, 4), (2, 5)):
            h.flow += 1
            raw = request(h.actor, partner.ADVANCED_REQ, h.flow, struct.pack('>i', pid))
            saved = h.store.path.read_bytes()
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('partner promotion write failed')):
                failed = h.session.handle_request(partner.ADVANCED_REQ, raw)
            self.assertNotEqual(result(failed, partner.ADVANCED_RSP, offset=16), 0)
            self.assertEqual(h.store.path.read_bytes(), saved)
            self.assertEqual(counts(h.store.state), (expected - 1, 2))
            self.assertNotEqual(self.result(h.claim(gold_five)), 0)
            packets = h.session.handle_request(partner.ADVANCED_REQ, raw)
            self.assertEqual(result(packets, partner.ADVANCED_RSP, offset=16), 0)
            self.assertEqual(counts(h.store.state), (expected, 2))
            saved = h.store.path.read_bytes()
            replay = h.session.handle_request(partner.ADVANCED_REQ, raw)
            self.assertEqual(result(replay, partner.ADVANCED_RSP, offset=16), 0)
            self.assertEqual(h.store.path.read_bytes(), saved)
            sync = h.session.achievements.sync(force=True)
            self.assertIn(wire.build_requirement_value(27042, expected), sync)
            refreshed = {rid for p in sync if int.from_bytes(p[4:8], 'big') == 0x1d79
                         for rid in struct.unpack_from(f'>{struct.unpack_from(">i", p, 12)[0]}I', p, 16)}
            self.assertEqual(27042 in refreshed, expected == 5)
        self.assertEqual(self.result(h.claim(gold_five)), 0)
        saved = h.store.path.read_bytes()
        self.assertEqual(self.result(h.claim(gold_five)), 0)
        self.assertEqual(h.store.path.read_bytes(), saved)
        cold = h.login()
        h.loaded(cold)
        state = cold.active[2].store.state
        self.assertEqual(counts(state), (5, 2))
        self.assertIn(gold_five, completed(state))

    def test_partner_breakthrough_syncs_and_claims_original_stage_achievement(self):
        import native_partner_catalog as partners
        import partner_protocol as partner
        from partner_state import new_partner
        from native_purchase_store import Offer
        from test_mall_voucher_exchange import request, result

        h = self.h
        progression = new_partner()
        progression.update(level=107, adv_level=5, adv_progress=8)
        base = partners.partners()[1]
        cost = int(partners.advancement_rows()[
            (int(base['levelupcfg']), 5, 8)]['frag_cost'])
        draft = deepcopy(h.store.state)
        draft.partners['owned']['1'] = progression
        h.store._deliver(draft, Offer('fixture.partner.breakthrough', int(base['frag_id']),
                                      cost, 'points', 0, 1), 1)
        h.store._commit(draft)
        h.session.active[2]._restore()
        self.assertEqual(Conditions(h.store.state, h.role).value(catalog()['requirements']['27061']), 0)

        h.flow += 1
        raw = request(h.actor, partner.BREAK_REQ, h.flow, struct.pack('>iB', 1, 0))
        saved = h.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('partner breakthrough disk failure')):
            failed = h.session.handle_request(partner.BREAK_REQ, raw)
        self.assertEqual(result(failed, partner.BREAK_RSP), -120008)
        self.assertEqual(h.store.path.read_bytes(), saved)
        self.assertEqual(Conditions(h.store.state, h.role).value(catalog()['requirements']['27061']), 0)

        packets = h.session.handle_request(partner.BREAK_REQ, raw)
        self.assertEqual(result(packets, partner.BREAK_RSP), 0)
        sync = h.session.achievements.sync(force=True)
        self.assertIn(wire.build_requirement_value(27061, 1), sync)
        ready = {rid for packet in sync if int.from_bytes(packet[4:8], 'big') == 0x1d79
                 for rid in struct.unpack_from(
                     f'>{struct.unpack_from(">i", packet, 12)[0]}I', packet, 16)}
        self.assertIn(27061, ready)
        self.assertEqual(self.result(h.claim(270611)), 0)
        self.assertIn(270611, completed(h.store.state))

        saved = h.store.path.read_bytes()
        h.session.handle_request(partner.BREAK_REQ, raw)
        self.assertEqual(h.store.path.read_bytes(), saved)
        cold = h.login()
        initial = next(packet for packet in h.loaded(cold)
                       if int.from_bytes(packet[4:8], 'big') == 0x1d6b)
        self.assertIn(wire.build_requirement_value(27061, 1)[12:], initial)
        packets = cold.achievements.sync(force=True)
        self.assertNotIn(wire.build_requirement_value(27061, 1), packets)
        refreshed = {rid for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x1d79
                     for rid in struct.unpack_from(
                         f'>{struct.unpack_from(">i", packet, 12)[0]}I', packet, 16)}
        self.assertNotIn(27061, refreshed)
        self.assertIn(270611, completed(cold.active[2].store.state))

    def test_low_quality_lingshi_evolve_claims_follow_real_materials_and_commit(self):
        from native_items import EquipmentItem
        from native_purchase_store import Offer
        from test_mall_voucher_exchange import request
        h = self.h
        draft = deepcopy(h.store.state)
        draft.wallets['silver'] = 10_000_000
        h.store._deliver(draft, Offer('fixture.evolve.material', 3333001, 48, 'points', 0, 1), 1)
        h.store._commit(draft)
        h.session.active[2]._restore()
        # 控制原化灵池抽签，仍走材料扣除和生成16件绿灵势的真实请求。
        with patch('native_lingshi_catalog.draw', return_value=4020501):
            forged = h.send(0x206c, struct.pack('>BBBi', 1, 1, 0, 16))
        self.assertEqual(struct.unpack_from('>i', next(p for p in forged if int.from_bytes(p[4:8], 'big') == 0x206d), 12)[0], 0)
        green = [item for item in h.store.state.items if type(item) is EquipmentItem and item.template_id == 4020501]
        self.assertEqual(len(green), 16)
        self.assertNotEqual(self.result(h.claim(273021)), 0)
        self.assertNotEqual(self.result(h.claim(273031)), 0)
        for index in range(4):
            h.flow += 1
            raw = request(h.actor, 0x206e, h.flow, struct.pack('>6i', 1, 4, *(item.position for item in green[index*4:index*4+4])))
            saved = h.store.path.read_bytes()
            if index == 0:
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('low evolve save failed')):
                    failed = h.session.handle_request(0x206e, raw)
                self.assertLess(struct.unpack_from('>i', next(p for p in failed if int.from_bytes(p[4:8], 'big') == 0x206f), 12)[0], 0)
                self.assertEqual(h.store.path.read_bytes(), saved)
                self.assertNotIn('27302', h.store.state.achievements['counters'])
            packets = h.session.handle_request(0x206e, raw)
            self.assertEqual(struct.unpack_from('>i', next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x206f), 12)[0], 0)
            self.assertEqual(h.store.state.achievements['counters']['27302'], index+1)
            self.assertNotIn('27303', h.store.state.achievements['counters'])
            self.assertNotIn('27304', h.store.state.achievements['counters'])
            saved = h.store.path.read_bytes()
            h.session.handle_request(0x206e, raw)
            self.assertEqual(h.store.path.read_bytes(), saved)
        self.assertFalse(any(item.template_id == 4020501 for item in h.store.state.items))
        blue = [item for item in h.store.state.items if type(item) is EquipmentItem and item.template_id == 4020502]
        self.assertEqual(len(blue), 4)
        self.assertTrue(all(item.lingshi['identified'] == 1 and len(item.lingshi['entries']) == 3 for item in blue))
        h.flow += 1
        raw = request(h.actor, 0x206e, h.flow, struct.pack('>6i', 1, 4, *(item.position for item in blue)))
        saved = h.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('blue evolve save failed')):
            failed = h.session.handle_request(0x206e, raw)
        self.assertLess(struct.unpack_from('>i', next(p for p in failed if int.from_bytes(p[4:8], 'big') == 0x206f), 12)[0], 0)
        self.assertEqual(h.store.path.read_bytes(), saved)
        packets = h.session.handle_request(0x206e, raw)
        self.assertEqual(struct.unpack_from('>i', next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x206f), 12)[0], 0)
        self.assertEqual(h.store.state.achievements['counters']['27303'], 1)
        self.assertNotIn('27304', h.store.state.achievements['counters'])
        self.assertFalse(any(item.template_id == 4020502 for item in h.store.state.items))
        purple = [item for item in h.store.state.items if type(item) is EquipmentItem and item.template_id in (4020503, 4020504, 4020505)]
        self.assertEqual(len(purple), 1)
        self.assertEqual((purple[0].lingshi['identified'], purple[0].lingshi['entries']), (0, []))
        saved = h.store.path.read_bytes()
        h.session.handle_request(0x206e, raw)
        self.assertEqual(h.store.path.read_bytes(), saved)
        h.session.achievements.next_sync = 0
        packets = h.session.achievements.sync()
        self.assertIn(wire.build_requirement_value(27302, 4), packets)
        self.assertIn(wire.build_requirement_value(27303, 1), packets)
        ready = set()
        for packet in packets:
            if int.from_bytes(packet[4:8], 'big') == 0x1d79:
                count, = struct.unpack_from('>i', packet, 12)
                ready.update(struct.unpack_from(f'>{count}I', packet, 16))
        self.assertTrue({27302, 27303} <= ready)
        for aid in (273021, 273031):
            self.assertEqual(self.result(h.claim(aid)), 0)
            saved = h.store.path.read_bytes()
            self.assertEqual(self.result(h.claim(aid)), 0)
            self.assertEqual(h.store.path.read_bytes(), saved)
        cold = h.login()
        h.loaded(cold)
        state = cold.active[2].store.state
        self.assertTrue({273021, 273031} <= completed(state).keys())
        self.assertEqual((state.achievements['counters']['27302'], state.achievements['counters']['27303']), (4, 1))
        self.assertEqual(next(item for item in state.items if item.guid == purple[0].guid), purple[0])

    def test_child_skill_paid_upgrades_claim_original_thresholds_once(self):
        import child_protocol as p
        from child_skill_progression import rules
        from native_purchase_store import Offer
        from static.companions.test_child_protocol import child
        from test_mall_voucher_exchange import request
        h = self.h
        draft = deepcopy(h.store.state)
        draft.children['children'] = [child()]
        draft.children['skills']['entries'] = []
        draft.wallets['silver'] = 100_000_000
        skills = ((20119,7325),(30129,7326),(40139,7327),(10129,7328))
        for skill, aid in skills:
            _, group, exp, silver, materials, gate, collection = rules()[0][skill]
            draft.children['skills']['entries'].append([skill,exp-1,int(bool(gate))])
            for tid, count in materials:
                h.store._deliver(draft,Offer(f'fixture.child.rank.{skill}',tid,count,'points',0,1),1)
        h.store._commit(draft)
        h.session.active[2]._restore()
        for skill, aid in skills:
            self.assertNotEqual(self.result(h.claim(aid)),0)
            h.flow += 1
            raw = request(h.actor,p.SKILL_UPGRADE_REQ,h.flow,struct.pack('>ii',skill,1))
            saved = h.store.path.read_bytes()
            before = deepcopy(h.store.state)
            with patch('native_purchase_store.legacy.atomic_replace',side_effect=OSError('rank save failed')):
                failed = h.session.handle_request(p.SKILL_UPGRADE_REQ,raw)
            failed_packet = next(packet for packet in failed
                                 if int.from_bytes(packet[4:8],'big') == p.SKILL_UPGRADE_RSP)
            self.assertEqual(struct.unpack_from('>i',failed_packet,12)[0],-120008)
            self.assertEqual(h.store.state,before)
            self.assertEqual(h.store.path.read_bytes(),saved)
            with patch('native_children.randbelow',return_value=0):
                packets = h.session.handle_request(p.SKILL_UPGRADE_REQ,raw)
            packet = next(packet for packet in packets if int.from_bytes(packet[4:8],'big') == p.SKILL_UPGRADE_RSP)
            self.assertEqual(struct.unpack_from('>i',packet,12)[0],0)
            rid, = (rid for rid, target in catalog()['definitions'][str(aid)]['terms'])
            self.assertEqual(h.store.state.achievements['counters'][str(rid)],1)
            saved = h.store.path.read_bytes()
            h.session.handle_request(p.SKILL_UPGRADE_REQ,raw)
            self.assertEqual(h.store.path.read_bytes(),saved)
            self.assertEqual(self.result(h.claim(aid)),0)
            saved = h.store.path.read_bytes()
            self.assertEqual(self.result(h.claim(aid)),0)
            self.assertEqual(h.store.path.read_bytes(),saved)
        cold = h.login()
        h.loaded(cold)
        self.assertTrue({aid for skill, aid in skills} <= completed(cold.active[2].store.state).keys())

    def test_old_child_library_restores_on_login_and_claim_survives_reload(self):
        import json
        h = self.h
        document = json.loads(h.store.path.read_bytes())
        document['children']['skills']['entries'] = [[skill,0,0] for skill in (20120,30130,40140,40601,10130)]
        document.pop('achievements')
        h.session.close()
        h.store.path.write_text(json.dumps(document),encoding='utf8')
        h.session = h.login()
        h.store = h.session.active[2].store
        packets = h.loaded(h.session)
        self.assertTrue(any(int.from_bytes(packet[4:8],'big') == 0x1d6b for packet in packets))
        self.assertEqual([h.store.state.achievements['counters'][str(rid)]
                          for rid in range(2711,2719)], [1,1,2,1,1,1,1,1])
        self.assertEqual(self.result(h.claim(7327)),0)
        saved = h.store.path.read_bytes()
        self.assertEqual(self.result(h.claim(7327)),0)
        self.assertEqual(h.store.path.read_bytes(),saved)
        cold = h.login()
        h.loaded(cold)
        state = cold.active[2].store.state
        self.assertIn(7327,completed(state))
        self.assertEqual([state.achievements['counters'][str(rid)]
                          for rid in range(2711,2719)], [1,1,2,1,1,1,1,1])

    def test_child_fashion_collect_claim_and_reload(self):
        from native_purchase_store import Offer
        from wardrobe_achievements import role_charm
        h = self.h
        proposed = deepcopy(h.store.state)
        h.store._deliver(proposed,Offer('fixture.child.fashion',6200001,1,'points',0,1),1)
        h.store._commit(proposed)
        h.session.active[2]._restore()
        self.assertNotEqual(self.result(h.claim(25472)),0)
        self.assertNotEqual(self.result(h.claim(7306)),0)
        saved = h.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('child fashion write failed')) as write:
            reply, = h.collect(6200001)
            write.assert_called_once()
            self.assertEqual(int.from_bytes(reply[4:8], 'big'), 0x48b)
            self.assertEqual(struct.unpack_from('>i', reply, 12)[0], -120008)
        self.assertEqual(h.store.path.read_bytes(), saved)
        self.assertNotIn('2652', h.store.state.achievements['counters'])
        self.assertEqual(struct.unpack_from('>i',next(p for p in h.collect(6200001)
            if int.from_bytes(p[4:8],'big') == 0x48b),12)[0],0)
        self.assertEqual(h.store.state.fashion_owned[3801],0)
        self.assertEqual(h.store.state.achievements['counters'].get('2652', 0), 1)
        packets = h.session.achievements.sync(force=True)
        self.assertIn(wire.build_requirement_value(2652, 1), packets)
        refreshed = {rid for p in packets if int.from_bytes(p[4:8], 'big') == 0x1d79
                     for rid in struct.unpack_from(f'>{struct.unpack_from(">i", p, 12)[0]}I', p, 16)}
        self.assertIn(2652, refreshed)
        self.assertEqual(self.result(h.claim(7306)),0)
        charm = role_charm(h.store.state)
        self.assertEqual(self.result(h.claim(25472)),0)
        self.assertEqual(role_charm(h.store.state),charm+10)
        saved = h.store.path.read_bytes()
        self.assertEqual(self.result(h.claim(25472)),0)
        self.assertEqual(self.result(h.claim(7306)),0)
        self.assertEqual(h.store.path.read_bytes(),saved)
        cold = h.login()
        h.loaded(cold)
        self.assertIn(25472,completed(cold.active[2].store.state))
        self.assertIn(7306,completed(cold.active[2].store.state))
        self.assertEqual(cold.active[2].store.state.achievements['counters']['2652'], 1)
        self.assertEqual(role_charm(cold.active[2].store.state),charm+10)

    def test_fashion_collection_counts_permanent_items_and_survives_claim_reload(self):
        h = self.h
        draft = deepcopy(h.store.state)
        draft.fashion_owned.update({5102:0,736:0,796:0,6416:0,
                                    6417:int(h.store.wall_clock())+3600})
        h.store._commit(draft)
        h.session.active[2]._restore()
        conditions = Conditions(h.store.state,h.role)
        requirement = catalog()['requirements']['830']
        achievement = catalog()['definitions']['740']
        self.assertEqual(conditions.value(requirement),4)
        self.assertFalse(conditions.eligible(achievement,0))

        draft = deepcopy(h.store.state)
        draft.fashion_owned[916] = 0
        h.store._commit(draft)
        cold = h.login()
        h.loaded(cold)
        state = cold.active[2].store.state
        conditions = Conditions(state,h.role)
        self.assertEqual(conditions.value(requirement),5)
        self.assertTrue(conditions.eligible(achievement,0))
        self.assertEqual(self.result(h.claim(740,session=cold)),0)
        self.assertIn(740,completed(cold.active[2].store.state))

        reloaded = h.login()
        h.loaded(reloaded)
        self.assertIn(740,completed(reloaded.active[2].store.state))

    def test_worldwide_query_and_compare_read_saved_local_completions(self):
        from role_appearance_store import store_path
        from jingmai.select_codec import select
        from mall.emulate_empty_actor import CPU
        h = self.h
        self.assertEqual(h.send(0x1d72, b'\0'), [wire.build_worldwide([])])
        self.assertEqual(h.send(0x1d72, b''), [])
        self.assertEqual(h.send(0x1d72, b'\0', actor=h.actor+1), [])
        draft = deepcopy(h.store.state)
        ensure(draft)['completed']['8'] = 200
        h.store._commit(draft)
        other = dict(h.role, actor_id=h.actor+1, name='首通角色')
        h.session.roles.roles.append(other)
        second = PurchaseStore(store_path(h.store.path.parent, other['actor_id']), other['actor_id'], h.store.policies)
        draft = deepcopy(h.store.state); draft.achievements['completed']['8'] = 100
        second._commit(draft)
        saved = h.store.path.read_bytes(), second.path.read_bytes()
        packets = h.send(0x1d72, b'\0')
        self.assertEqual(packets, [wire.build_worldwide([(2, 100, other['actor_id'], other['name'])])])
        decoder = select(0x1d73, start=0x3bf80e0)[1]
        self.assertEqual(CPU(packets[0][12:]).run(decoder), (0, len(packets[0])-12))
        compare = h.send(0x1d6f, struct.pack('>Q', other['actor_id']))
        self.assertEqual(compare, [wire.build_compare(other['actor_id'], {8:100}, totals(second.state)[0])])
        self.assertEqual((h.store.path.read_bytes(), second.path.read_bytes()), saved)

    def test_rewards_money_experience_title_attributes_appearance_and_reload(self):
        h=self.h
        draft=deepcopy(h.store.state)
        for aid in (26,7722,21001,36963):
            self.satisfy(draft,aid)
        h.store._commit(draft)
        before_profile=h.session.profile
        before_wallets=dict(h.store.state.wallets)
        packet=h.batch(26,7722,21001,36963)[0]
        self.assertEqual([e for a,e,t in struct.iter_unpack('>IiI',packet[16:16+4*12])],[0]*4)
        self.assertEqual(h.store.state.wallets.get('bound_silver',0)-before_wallets.get('bound_silver',0),2500)
        self.assertEqual(h.store.state.wallets['bound_points']-before_wallets['bound_points'],150)
        self.assertEqual(h.store.state.actor_experience['current'],1000)
        self.assertIn('4',h.store.state.achievements['titles'])
        self.assertIn(2,h.store.state.appearance_unlocks)
        self.assertIsNot(h.session.profile,before_profile)
        from wardrobe_title import SELECT,SELECTED,owned,selected
        slots=[0]*8;slots[2]=4
        replies=h.send(SELECT,struct.pack('>8H',*slots))
        selection, = (packet for packet in replies if int.from_bytes(packet[4:8], 'big') == SELECTED)
        self.assertEqual(selection[12:], bytes(1) + struct.pack('>8H', *slots))
        saved_profile=h.session.profile
        cold=h.login();h.loaded(cold)
        state=cold.active[2].store.state
        self.assertIn(4,owned(state))
        self.assertEqual(selected(state),slots)
        self.assertEqual(cold.profile['primary'],saved_profile['primary'])
        self.assertEqual(cold.profile['fight'],saved_profile['fight'])

    def test_mail_delivery_failure_retry_and_replay(self):
        import achievement_mail
        import native_inventory_store
        import family_drunk_mail_protocol as mail
        h=self.h
        draft=deepcopy(h.store.state);self.satisfy(draft,1060);h.store._commit(draft)
        self.assertEqual(self.result(h.claim(1060)),0)
        row=next(achievement_mail.rows(h.store))
        data=struct.pack('>iQQi',1,0,row['id'],mail.CLAIM_ITEMS)
        before=h.store.path.read_bytes()
        with patch.object(native_inventory_store,'atomic_replace',side_effect=OSError('fixture write failed')):
            reply=h.send(mail.CLAIM_REQ,data)
        result=next(p for p in reply if int.from_bytes(p[4:8],'big')==mail.CLAIM_RSP)
        self.assertNotEqual(struct.unpack_from('>i',result,20)[0],0)
        self.assertEqual(h.store.path.read_bytes(),before)
        reply=h.send(mail.CLAIM_REQ,data)
        result=next(p for p in reply if int.from_bytes(p[4:8],'big')==mail.CLAIM_RSP)
        self.assertEqual(struct.unpack_from('>i',result,20)[0],0)
        self.assertTrue(h.store.state.achievements['mail']['1060']['claimed'])
        before=h.store.path.read_bytes()
        h.send(mail.CLAIM_REQ,data)
        self.assertEqual(h.store.path.read_bytes(),before)
        cold=PurchaseStore(h.store.path,h.actor,h.store.policies)
        self.assertTrue(cold.state.achievements['mail']['1060']['claimed'])

    def test_unconnected_event_reward_cannot_consume_the_achievement_or_partial_batch(self):
        h = self.h
        proposed = deepcopy(h.store.state)
        for aid in (26, 15001):
            self.satisfy(proposed, aid)
        h.store._commit(proposed)
        saved = h.store.path.read_bytes()
        packets = h.batch(26, 15001)
        self.assertEqual([error for aid,error,stamp in struct.iter_unpack('>IiI',packets[0][16:40])], [-120008]*2)
        self.assertEqual(h.store.path.read_bytes(), saved)
        self.assertNotIn(26, completed(h.store.state))
        self.assertNotIn(15001, completed(h.store.state))
        self.assertEqual(self.result(h.claim(26)), 0)

    def test_level_reward_is_atomic_and_durable(self):
        import native_inventory_store
        h=self.h
        draft=deepcopy(h.store.state)
        for aid in (*range(101,111),21220,21225):
            ensure(draft)['completed'][str(aid)]=int(h.store.wall_clock())
        h.store._commit(draft)
        rank,claimed,score=levels(h.store.state)[0]
        self.assertGreaterEqual(rank,2)
        data=struct.pack('>i',0)
        before=h.store.path.read_bytes()
        with patch.object(native_inventory_store,'atomic_replace',side_effect=OSError('fixture write failed')):
            packets=h.send(0x1d75,data)
        self.assertNotEqual(struct.unpack_from('>i',packets[0],12)[0],0)
        self.assertEqual(h.store.path.read_bytes(),before)
        packets=h.send(0x1d75,data)
        self.assertEqual(struct.unpack_from('>i',packets[0],12)[0],0)
        self.assertEqual(h.store.state.achievements['claimed_levels']['0'],rank)
        before=h.store.path.read_bytes()
        h.send(0x1d75,data)
        self.assertEqual(h.store.path.read_bytes(),before)
        cold=PurchaseStore(h.store.path,h.actor,h.store.policies)
        self.assertEqual(cold.state.achievements['claimed_levels']['0'],rank)

    def test_real_gift_use_counts_once_after_failure_and_replay(self):
        from native_purchase_store import Offer
        import native_inventory_store
        h = self.h
        draft = deepcopy(h.store.state)
        h.store._deliver(draft, Offer('achievement.fixture', 2490518, 1, 'points', 0, 1), 1)
        h.store._commit(draft); h.session.active[2]._restore()
        item = next(item for item in h.store.state.items if item.template_id == 2490518)
        body = struct.pack('>BBHBIHHHi', 3, 2, item.position, 0, 0, 1, 0, 0, 77)
        from test_mall_voucher_exchange import request
        raw = request(h.actor, 0x3e80, 901, body)
        saved = h.store.path.read_bytes()
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('fixture disk failure')):
            io_failed = h.session.handle_request(0x3e80, raw)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(h.store.path.read_bytes(), saved)
        packets = h.session.handle_request(0x3e80, raw)
        used = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3e81)
        self.assertEqual(struct.unpack_from('>i', used, 13)[0], 0)
        self.assertEqual(h.store.state.achievements['counters']['1810'], 1)
        saved = h.store.path.read_bytes()
        h.session.handle_request(0x3e80, raw)
        self.assertEqual(h.store.path.read_bytes(), saved)
        self.assertEqual(PurchaseStore(h.store.path, h.actor, h.store.policies).state.achievements['counters']['1810'], 1)

    def test_gold_guild_box_advances_original_achievement_and_can_be_claimed(self):
        import native_inventory_store
        from achievement_events import record
        from native_purchase_store import Offer
        from test_mall_voucher_exchange import request

        h = self.h
        draft = deepcopy(h.store.state)
        record(draft, 157, amount=120)
        record(draft, 5, (2500062,), amount=11)
        h.store._deliver(draft, Offer('achievement.gold_box.fixture', 2500062, 1, 'points', 0, 0), 1)
        h.store._commit(draft)
        h.session.active[2]._restore()
        self.assertNotIn(21132, completed(h.store.state))

        item = next(row for row in h.store.state.items if row.template_id == 2500062)
        body = struct.pack('>BBHBIHHHi', 3, 2, item.position, 0, 0, 1, 0, 0, 77)
        raw = request(h.actor, 0x3e80, 904, body)
        saved = h.store.path.read_bytes()
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('fixture disk failure')):
            io_failed = h.session.handle_request(0x3e80, raw)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(h.store.path.read_bytes(), saved)
        self.assertEqual(h.store.state.achievements['counters']['1667'], 11)

        packets = h.session.handle_request(0x3e80, raw)
        used = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x3e81)
        self.assertEqual(struct.unpack_from('>i', used, 13)[0], 0)
        self.assertEqual(h.store.state.achievements['counters']['1667'], 12)
        sync = h.session.achievements.sync(force=True)
        self.assertIn(wire.build_requirement_value(1667, 12), sync)
        ready = set()
        for packet in sync:
            if int.from_bytes(packet[4:8], 'big') == 0x1d79:
                count, = struct.unpack_from('>i', packet, 12)
                ready.update(struct.unpack_from(f'>{count}I', packet, 16))
        self.assertIn(1667, ready)
        self.assertEqual(self.result(h.claim(21132)), 0)
        self.assertIn(21132, completed(h.store.state))

        saved = h.store.path.read_bytes()
        h.session.handle_request(0x3e80, raw)
        self.assertEqual(h.store.path.read_bytes(), saved)
        cold = PurchaseStore(h.store.path, h.actor, h.store.policies).state
        self.assertEqual(cold.achievements['counters']['1667'], 12)
        self.assertIn(21132, completed(cold))

    def test_fashion_event_gift_unlocks_achievement_only_after_committed_use(self):
        import native_inventory_store
        from native_purchase_store import Offer
        from test_mall_voucher_exchange import request

        h = self.h
        draft = deepcopy(h.store.state)
        h.store._deliver(draft, Offer('achievement.fashion_event.fixture', 2470070, 1, 'points', 0, 1), 1)
        h.store._commit(draft)
        h.session.active[2]._restore()
        self.assertNotIn('26940', h.store.state.achievements.get('counters', {}))
        self.assertNotEqual(self.result(h.claim(26635)), 0)
        item = next(item for item in h.store.state.items if item.template_id == 2470070)
        reward_before = sum(item.count for item in h.store.state.items if item.template_id == 2490207)
        body = struct.pack('>BBHBIHHHi', 3, 2, item.position, 0, 0, 1, 0, 0, 77)
        raw = request(h.actor, 0x3e80, 902, body)
        saved = h.store.path.read_bytes()
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('fixture disk failure')):
            io_failed = h.session.handle_request(0x3e80, raw)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(h.store.path.read_bytes(), saved)
        self.assertNotIn('26940', h.store.state.achievements.get('counters', {}))

        packets = h.session.handle_request(0x3e80, raw)
        used = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3e81)
        self.assertEqual(struct.unpack_from('>i', used, 13)[0], 0)
        self.assertFalse(any(row.guid == item.guid for row in h.store.state.items))
        self.assertEqual(sum(row.count for row in h.store.state.items if row.template_id == 2490207), reward_before + 5)
        self.assertEqual(h.store.state.achievements.get('counters', {}).get('26940'), 1)
        saved = h.store.path.read_bytes()
        h.session.handle_request(0x3e80, raw)
        self.assertEqual(h.store.path.read_bytes(), saved)
        self.assertIn(wire.build_requirement_value(26940, 1), h.session.achievements.sync(force=True))
        self.assertEqual(self.result(h.claim(26635)), 0)
        cold = PurchaseStore(h.store.path, h.actor, h.store.policies).state
        self.assertEqual(cold.achievements['counters']['26940'], 1)
        self.assertIn(26635, completed(cold))

    def test_timed_head_print_uses_unlock_and_complete_type319_achievements(self):
        from native_head_print import EVENT_TIMED_PRINTS, validate as validate_head_print
        from native_purchase_store import Offer

        h = self.h
        targets = ((2491507, 6885, 37504, 5), (1801670, 26937, 26632, 1),
                   (1801669, 26938, 26633, 1), (1801668, 26939, 26634, 1))
        wall_time = 1_900_000_000
        mono_time = [1000]
        with patch.object(h.store, 'wall_clock', return_value=wall_time), \
             patch.object(h.session.gifts, 'clock', side_effect=lambda: mono_time[0]):
            for template_id, requirement_id, achievement_id, target in targets:
                style, seconds, _ = EVENT_TIMED_PRINTS[template_id]
                draft = deepcopy(h.store.state)
                h.store._deliver(draft, Offer(f'achievement.head-print.{template_id}',
                    template_id, 1, 'points', 0, 1), target)
                h.store._commit(draft)
                h.session.active[2]._restore()
                for _ in range(target):
                    item = next(item for item in h.store.state.items if item.template_id == template_id)
                    body = struct.pack('>BBHBIHHHi', 3, 2, item.position, 0, 0, 1, 0, 0, 77)
                    packets = h.send(0x3e80, body)
                    used = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x3e81)
                    self.assertEqual(struct.unpack_from('>i', used, 13)[0], 0)
                    self.assertEqual(h.store.state.achievements['counters'][str(requirement_id)],
                                     min(target, _ + 1))
                    mono_time[0] += 201
                self.assertEqual(h.store.state.head_print['timed'][str(style)], wall_time + seconds * target)
                validate_head_print(h.store.state.head_print)
                self.assertIn(wire.build_requirement_value(requirement_id, target),
                              h.session.achievements.sync(force=True))
                self.assertEqual(self.result(h.claim(achievement_id)), 0)

        cold = PurchaseStore(h.store.path, h.actor, h.store.policies).state
        validate_head_print(cold.head_print)
        self.assertEqual(set(cold.head_print['timed']), {str(EVENT_TIMED_PRINTS[tid][0]) for tid, *_ in targets})
        for _, requirement_id, achievement_id, target in targets:
            self.assertEqual(cold.achievements['counters'][str(requirement_id)], target)
            self.assertIn(achievement_id, completed(cold))

    def test_experience_upgrade_recovers_without_duplicate_reward(self):
        from gm_online_level import xp_thresholds
        from actor_experience_rewards import validate_journals
        h = self.h
        draft = deepcopy(h.store.state); self.satisfy(draft, 21001)
        draft.actor_experience = dict(level=150, current=xp_thresholds()[(5,150)]-500, extra=23, extra_ratio=7)
        h.store._commit(draft)
        with patch('actor_experience_rewards.save_roles', side_effect=OSError('fixture role write failure')):
            packets = h.claim(21001)
        self.assertEqual(self.result(packets), 0)
        self.assertEqual(h.store.state.actor_experience, dict(level=151,current=500,extra=23,extra_ratio=7))
        self.assertTrue(h.session.experience.pending)
        validate_journals(h.store.state, h.actor)
        cold = h.login(); h.loaded(cold)
        store = cold.active[2].store
        self.assertEqual(cold.role['level'], 151)
        self.assertFalse(cold.experience.pending)
        saved = store.path.read_bytes()
        self.assertEqual(self.result(h.claim(21001,session=cold)), 0)
        self.assertEqual(store.path.read_bytes(), saved)


if __name__=='__main__':
    unittest.main()
