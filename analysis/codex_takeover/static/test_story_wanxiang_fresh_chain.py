"""万象真实创角、自然战斗与公共前段；只使用临时角色和Store。"""
import copy
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import time
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import quest_protocol as q
from career_session import create_career_handlers
from native_purchase_store import PurchaseStore
from native_items import EquipmentItem
from native_basic_attacks import ROOTS
from native_dungeon_runtime import actor_id
from native_dungeon_units import position as unit_position
from npc_terrain import TerrainBridge
from static import test_career_session_integration as fixture
from static.test_story_opening import OpeningTests
from static.world_mobs.test_world_mob_runtime import Clock, request

HERE = Path(__file__).resolve().parent
AUDIT = HERE / 'story_wanxiang_fresh_chain_audit.json'


class WanxiangFreshSourceTests(unittest.TestCase):
    def test_saved_tangmen13_47505_native30xp_kill_and_cold_session(self):
        import math
        import shutil
        import tempfile
        from datetime import datetime, timedelta, timezone
        from daily_calendar_state import day_start
        import native_gameplay as gameplay
        import native_dungeon_portal as portal
        from native_basic_attacks import DIRECT_ONLY
        from static.test_story_school_taibai_zhenwu import FreshOpeningChainTests
        from static.world_mobs.native_world_mob_catalog import catalog

        base = Path('E:/qianyi/story_resume_20261205/mainline/goal_continue_20261205')
        source = base / 'runs/r005_terminal/profile'
        manifest_raw = (base / 'FINAL_PROFILE_MANIFEST.json').read_bytes()
        self.assertEqual(hashlib.sha256(manifest_raw).hexdigest(),
            'b4751e41d3cac56850b3d5bad6ee723ec27bee6d7076cf23dfe3832eedf25251')
        manifest = json.loads(manifest_raw)
        names = set(manifest['files'])
        self.assertEqual((manifest['file_count'], len(names)), (29, 29))
        original = {}
        for name in names:
            path = source / name
            raw = path.read_bytes()
            original[name] = (len(raw), hashlib.sha256(raw).hexdigest(), path.stat().st_mtime_ns)
            self.assertEqual(original[name][:2],
                (manifest['files'][name]['bytes'], manifest['files'][name]['sha256']), name)

        def source_unchanged():
            self.assertEqual({p.relative_to(source).as_posix()
                              for p in source.rglob('*') if p.is_file()}, names)
            for name, expected in original.items():
                path = source / name
                raw = path.read_bytes()
                self.assertEqual((len(raw), hashlib.sha256(raw).hexdigest(),
                                  path.stat().st_mtime_ns), expected, name)
        self.addCleanup(source_unchanged)

        actor = 281475032260658
        inventory = f'role_inventory_{actor}.mall.json'
        saved = json.loads((source / inventory).read_bytes())
        self.assertEqual(saved['actor_experience'],
                         dict(level=13, current=47505, extra=0, extra_ratio=0))
        self.assertEqual((saved['story_opening']['quest'], saved['story_opening']['bits']), (5646, 0))
        self.assertEqual(saved['travel']['location']['map_id'], 10009)
        self.assertEqual(saved['daily_calendar']['exp_pool'][0], 0)
        self.assertFalse(saved['world_experience']['pending'])
        now = time.time()
        current_day = day_start(now)
        saved_day = saved['daily_calendar']['day']
        if current_day <= saved_day:
            beijing = timezone(timedelta(hours=8))
            self.skipTest(
                f'真实北京时间={datetime.fromtimestamp(now, beijing).isoformat()}；'
                f'当前日周期={datetime.fromtimestamp(current_day, beijing).isoformat()}；'
                f'下一日周期={datetime.fromtimestamp(current_day + 86400, beijing).isoformat()}；'
                '尚未跨原存档日周期，未启动Session')
        resource = catalog().map(10009)
        point = next(p for p in resource['points'] if p['point_id'] == 339)
        definition = resource['definitions'][point['definition_key']]
        self.assertEqual((point['template_id'], definition['level'], definition['hp'],
                          int(definition['attributes']['nExperience'])), (20103042, 10, 47, 30))
        self.assertTrue(definition['native_verified'] and definition['spawn_allowed'])
        grounds = {(p['x'], p['y'], p['layer']): p['z'] for p in resource['points']}
        started = time.perf_counter()
        case = FreshOpeningChainTests()
        portal_init = portal.Portal.__init__

        def isolated_portal(obj, *args, **kwargs):
            kwargs['start_http'] = False
            return portal_init(obj, *args, **kwargs)

        def height_reply(message):
            if message['type'] != 'npc_height_query':
                return
            query, rows = message['payload'], []
            for row in query['points']:
                key = (row['x'], row['y'], row['layer'])
                if query['map_id'] == 10009 and key in grounds:
                    z = grounds[key]
                    rows.append(dict(row, ok=True, wire_z=math.trunc(z / 2), physical_z=z, z_factor=2))
                else:
                    rows.append(dict(row, ok=False))
            self.assertTrue(case.terrain.receive(dict(query, kind='npc_height_result', points=rows)))

        def open_session():
            case.terrain = TerrainBridge(case.clock)
            case.terrain.bind(height_reply)
            case.fresh_session()
            packets = case.fixture.select(case.session, case.role)
            case.role = case.session.role
            scenes = [fixture.decode_scene(p) for p in packets if fixture.op(p) == 0x3fd]
            self.assertEqual([s['map_id'] for s in scenes], [10009])
            case.session.fashion_summons.clock = case.clock
            case.load(10009)
            self.assertEqual((case.role['actor_id'], case.role['career'], case.role['level']), (actor, 4, 13))

        with tempfile.TemporaryDirectory(prefix='xp13_native30_') as temporary:
            root = Path(temporary)
            for name in names:
                destination = root / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / name, destination)
            with (patch.object(gameplay, 'HERE', root),
                  patch.object(portal, 'INFO_PATH', root / 'portal.json'),
                  patch.object(portal.Portal, '__init__', isolated_portal)):
                case.fixture = fixture.CareerSessionTests()
                case.fixture.root, case.fixture.events = root, []
                case.fixture.uid = fixture.decode_create_request(fixture.captured(0x2f8, 1))['uid']
                case.role = next(r for r in json.loads((root / 'offline_roles.json').read_bytes())['roles']
                                 if r['actor_id'] == actor)
                case.clock = Clock()
                case.clock.now = time.monotonic()
                try:
                    open_session()
                    self.assertTrue(case.store.path.resolve().is_relative_to(root.resolve()))
                    case.session.calendar.initial()
                    before = copy.deepcopy(case.store.state)
                    self.assertEqual(before.daily_calendar['day'], current_day)
                    self.assertGreater(before.daily_calendar['day'], saved_day)
                    self.assertEqual(before.daily_calendar['exp_pool'][0], 35000)
                    self.assertEqual(before.actor_experience, saved['actor_experience'])
                    self.assertEqual(before.powers[0], (1787, 1968))
                    self.assertEqual(before.powers[1], (607, 607))
                    world, skills = case.session.world_mobs, case.session.active[0]
                    spell = DIRECT_ONLY[case.role['career']]
                    self.assertIn(spell, skills.spells)
                    for _ in range(8):
                        case.clock.now = max(case.clock.now + .1, world.retry_at)
                        case.sample(point['x'] - 900, point['y'], point['z'], point['layer'])
                        case.session.poll_replies()
                        if '339' in world.entries and world.entries['339']['actor'] in world.visible:
                            break
                    entry = world.entries['339']
                    target = entry['actor']
                    self.assertIn(target, world.visible, (world.pending, world.heights.get('339')))
                    self.assertEqual(entry['hp'], (47, 47))
                    deaths_before = set(world.state['deaths'])
                    casts = []
                    for flow in range(1, 17):
                        case.clock.now += 3
                        mob = world.state['mobs'][target]
                        x, y, z, layer = mob['physical_position']
                        case.sample(x - 900, y, z, layer)
                        hp = mob['hp'][0]
                        raw = request(spell, flow, target, actor=actor)
                        packets = case.session.handle_request(0x172, raw)
                        for _ in range(24):
                            case.clock.now += .1
                            case.sample(x - 900, y, z, layer)
                            packets.extend(case.session.poll_replies())
                            if not world.state['mobs'][target]['alive']:
                                break
                        casts.append((flow, hp, world.state['mobs'][target]['hp'][0],
                                      [fixture.op(p) for p in packets]))
                        self.assertGreater(case.store.state.powers[0][0], 0, casts)
                        if not world.state['mobs'][target]['alive']:
                            break
                    self.assertFalse(world.state['mobs'][target]['alive'], casts)
                    self.assertEqual(world.state['mobs'][target]['hp'][0], 0)
                    self.assertEqual(len(set(world.state['deaths']) - deaths_before), 1)
                    case.session.world_experience.settle()
                    after = copy.deepcopy(case.store.state)
                    self.assertEqual(after.daily_calendar['day'], before.daily_calendar['day'],
                                     '测试跨每日刷新边界，请在同一真实周期重新执行')
                    pool = before.daily_calendar['exp_pool'][0]
                    amount = min(30, pool)
                    self.assertEqual(amount, 30)
                    self.assertEqual(after.actor_experience, dict(before.actor_experience, current=47535))
                    self.assertEqual(after.daily_calendar['exp_pool'][0], 34970)
                    self.assertFalse(after.world_experience['pending'])
                    added = set(after.world_experience['history']) - set(before.world_experience['history'])
                    self.assertEqual(len(added), 1)
                    token, = added
                    self.assertEqual(after.world_experience['history'][token], 30)
                    self.assertEqual(after.story_opening, before.story_opening)
                    self.assertEqual((after.story_opening['quest'], after.story_opening['bits']), (5646, 0))
                    self.assertEqual(after.wallets, before.wallets)
                    self.assertEqual(after.items, before.items)
                    self.assertEqual(after.equipped, before.equipped)
                    for _ in range(2):
                        case.session.handle_request(0x172, raw)
                        case.session.world_experience.settle()
                        self.assertEqual(case.store.state, after)
                    self.assertEqual(PurchaseStore(case.store.path, actor, case.store.policies).state, after)
                    case.session.calendar.initial()
                    self.assertEqual(case.store.state.daily_calendar['day'], before.daily_calendar['day'])
                    cold_expected = copy.deepcopy(case.store.state)
                    learned = copy.deepcopy(skills.entries)
                    groups = set(skills.groups)
                    profile = copy.deepcopy(case.session.profile)
                    case.session.close()
                    open_session()
                    self.assertEqual(case.store.state, cold_expected)
                    self.assertEqual(case.session.active[0].entries, learned)
                    self.assertEqual(case.session.active[0].groups, groups)
                    for field in ('skills', 'fight', 'powers'):
                        self.assertEqual(case.session.profile[field], profile[field], field)
                    live = case.session.active[1].bag.effect_handler.powers
                    for index in (0, 1):
                        self.assertEqual(live[index], cold_expected.powers[index])
                    self.assertEqual(PurchaseStore(case.store.path, actor, case.store.policies).state, cold_expected)
                    self.assertFalse(case.session.experience.pending)
                    self.assertFalse(case.session.world_experience.pending)
                    print('SAVED_TANGMEN13_NATIVE30=' + json.dumps(dict(
                        actor=actor, map=10009, quest=5646, bits=0, original_xp=30,
                        pool_before=pool, pool_after=pool - amount, credited=amount,
                        level=13, current=47505 + amount, casts=casts,
                        natural_deaths=1, player_deaths=0, cold_sessions=1,
                        seconds=time.perf_counter() - started)), flush=True)
                finally:
                    case.doCleanups()
        self.assertFalse(root.exists())


    def test_saved_tangmen13_official_level20_gate_and_cold_session(self):
        import math
        import shutil
        import tempfile
        from datetime import datetime, timedelta, timezone
        from daily_calendar_state import day_start
        import native_gameplay as gameplay
        import native_dungeon_portal as portal
        from native_basic_attacks import DIRECT_ONLY
        from static.test_story_school_taibai_zhenwu import FreshOpeningChainTests
        from static.world_mobs.native_world_mob_catalog import catalog

        base = Path('E:/qianyi/story_resume_20261205/mainline/goal_continue_20261205')
        source = base / 'runs/r005_terminal/profile'
        manifest_raw = (base / 'FINAL_PROFILE_MANIFEST.json').read_bytes()
        self.assertEqual(hashlib.sha256(manifest_raw).hexdigest(),
            'b4751e41d3cac56850b3d5bad6ee723ec27bee6d7076cf23dfe3832eedf25251')
        manifest = json.loads(manifest_raw)
        names = set(manifest['files'])
        self.assertEqual((manifest['file_count'], len(names)), (29, 29))
        original = {}
        for name in names:
            path = source / name
            raw = path.read_bytes()
            original[name] = (len(raw), hashlib.sha256(raw).hexdigest(), path.stat().st_mtime_ns)
            self.assertEqual(original[name][:2],
                (manifest['files'][name]['bytes'], manifest['files'][name]['sha256']), name)

        def source_unchanged():
            self.assertEqual({p.relative_to(source).as_posix()
                              for p in source.rglob('*') if p.is_file()}, names)
            for name, expected in original.items():
                path = source / name
                raw = path.read_bytes()
                self.assertEqual((len(raw), hashlib.sha256(raw).hexdigest(),
                                  path.stat().st_mtime_ns), expected, name)
        self.addCleanup(source_unchanged)

        actor = 281475032260658
        inventory = f'role_inventory_{actor}.mall.json'
        saved = json.loads((source / inventory).read_bytes())
        self.assertEqual(saved['actor_experience'],
                         dict(level=13, current=47505, extra=0, extra_ratio=0))
        self.assertEqual((saved['story_opening']['quest'], saved['story_opening']['bits']), (5646, 0))
        self.assertEqual(saved['travel']['location']['map_id'], 10009)
        self.assertEqual(saved['daily_calendar']['exp_pool'][0], 0)
        self.assertFalse(saved['world_experience']['pending'])
        resource = catalog().map(10009)
        point = next(p for p in resource['points'] if p['point_id'] == 339)
        definition = resource['definitions'][point['definition_key']]
        self.assertEqual((point['template_id'], definition['level'], definition['hp'],
                          int(definition['attributes']['nExperience'])), (20103042, 10, 47, 30))
        self.assertTrue(definition['native_verified'] and definition['spawn_allowed'])
        grounds = {(p['x'], p['y'], p['layer']): p['z'] for p in resource['points']}
        started = time.perf_counter()
        case = FreshOpeningChainTests()
        portal_init = portal.Portal.__init__

        def isolated_portal(obj, *args, **kwargs):
            kwargs['start_http'] = False
            return portal_init(obj, *args, **kwargs)

        def height_reply(message):
            if message['type'] != 'npc_height_query':
                return
            query, rows = message['payload'], []
            for row in query['points']:
                key = (row['x'], row['y'], row['layer'])
                if query['map_id'] == 10009 and key in grounds:
                    z = grounds[key]
                    rows.append(dict(row, ok=True, wire_z=math.trunc(z / 2), physical_z=z, z_factor=2))
                elif query['map_id'] == 10011:
                    rows.append(dict(row, ok=True, wire_z=500, physical_z=1000, z_factor=2))
                else:
                    rows.append(dict(row, ok=False))
            self.assertTrue(case.terrain.receive(dict(query, kind='npc_height_result', points=rows)))

        expected_level = 13
        expected_map = 10009

        def open_session():
            case.terrain = TerrainBridge(case.clock)
            case.terrain.bind(height_reply)
            case.fresh_session()
            packets = case.fixture.select(case.session, case.role)
            case.role = case.session.role
            scenes = [fixture.decode_scene(p) for p in packets if fixture.op(p) == 0x3fd]
            self.assertEqual([s['map_id'] for s in scenes], [expected_map])
            case.session.fashion_summons.clock = case.clock
            case.load(expected_map)
            self.assertEqual((case.role['actor_id'], case.role['career'], case.role['level']), (actor, 4, expected_level))

        with tempfile.TemporaryDirectory(prefix='tangmen_official20_') as temporary:
            root = Path(temporary)
            for name in names:
                destination = root / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / name, destination)
            with (patch.object(gameplay, 'HERE', root),
                  patch.object(portal, 'INFO_PATH', root / 'portal.json'),
                  patch.object(portal.Portal, '__init__', isolated_portal)):
                case.fixture = fixture.CareerSessionTests()
                case.fixture.root, case.fixture.events = root, []
                case.fixture.uid = fixture.decode_create_request(fixture.captured(0x2f8, 1))['uid']
                case.role = next(r for r in json.loads((root / 'offline_roles.json').read_bytes())['roles']
                                 if r['actor_id'] == actor)
                case.clock = Clock()
                case.clock.now = time.monotonic()
                try:
                    open_session()
                    self.assertTrue(case.store.path.resolve().is_relative_to(root.resolve()))
                    case.session.calendar.initial()
                    from gm_online_level import OnlineLevel
                    from actor_experience_state import view
                    before = copy.deepcopy(case.store.state)
                    request_id = 'd27e0013002000000000000000000001'
                    result, packets = OnlineLevel(case.session)(
                        case.session.active[2], case.session.role,
                        dict(action='set_level', level=20), request_id)
                    expected_level = 20
                    case.role = case.session.role
                    self.assertEqual((result['previous_level'], result['level']), (13, 20))
                    self.assertEqual(case.role['level'], 20)
                    self.assertEqual(view(case.store.state, case.role),
                                     dict(level=20, current=0, extra=0, extra_ratio=0))
                    self.assertEqual(case.store.state.story_opening, before.story_opening)
                    for name in ('wallets', 'items', 'equipped', 'next_guid'):
                        self.assertEqual(getattr(case.store.state, name), getattr(before, name), name)
                    live = case.session.active[1].bag.effect_handler.powers
                    for index in (0, 1):
                        self.assertEqual(live[index], case.store.state.powers[index])
                    role_path = root / 'offline_roles.json'
                    stored_role = next(r for r in json.loads(role_path.read_bytes())['roles']
                                       if r['actor_id'] == actor)
                    self.assertEqual(stored_role['level'], 20)
                    after_level = copy.deepcopy(case.store.state)
                    again, _ = OnlineLevel(case.session)(
                        case.session.active[2], case.session.role,
                        dict(action='set_level', level=20), request_id)
                    self.assertEqual(again['level'], 20)
                    self.assertEqual(case.store.state, after_level)
                    story = case.session.calendar.force_quick.story
                    packets = story.poll()
                    self.assertIn(q.EVENT_NOTIFY, map(fixture.op, packets))
                    self.assertEqual((case.store.state.story_opening['quest'],
                                      case.store.state.story_opening['bits']), (5646, 1))
                    case.submit(5646)
                    self.assertEqual((case.store.state.story_opening['quest'],
                                      case.store.state.story_opening['bits']), (5647, 0))
                    from static.travel.travel_protocol import MAP_TELEPORT_REQ, teleport_response
                    from story_opening import SCHOOL_TARGETS
                    from native_travel_catalog import route
                    target_route = route(30)
                    self.assertEqual((target_route['cost'], target_route['location']['map_id']), (50, 10011))
                    money = copy.deepcopy(case.store.state.wallets)
                    packets = case.send(MAP_TELEPORT_REQ, struct.pack('>Ii', 30, 0))
                    self.assertIn(teleport_response(30), packets)
                    self.assertIn(0x3fd, map(fixture.op, packets))
                    self.assertEqual(case.store.state.travel['pending']['teleport_id'], 30)
                    expected_map = 10011
                    case.load(expected_map)
                    self.assertIsNone(case.store.state.travel['pending'])
                    self.assertEqual(sum(money.get(k, 0) - case.store.state.wallets.get(k, 0)
                                         for k in ('bound_silver', 'silver')), 50)
                    target, = SCHOOL_TARGETS[5647]
                    case.sample(target['x'], target['y'], 1000, target['layer'])
                    story.poll()
                    self.assertEqual((case.store.state.story_opening['quest'],
                                      case.store.state.story_opening['bits']), (5647, 1))
                    case.submit(5647)
                    case.submit(5446)
                    self.assertEqual((case.store.state.story_opening['quest'],
                                      case.store.state.story_opening['bits']), (7202, 0))
                    case.session.calendar.initial()
                    cold_expected = copy.deepcopy(case.store.state)
                    case.submit(5646, -1)
                    self.assertEqual(case.store.state, cold_expected)
                    self.assertEqual(PurchaseStore(case.store.path, actor, case.store.policies).state,
                                     cold_expected)
                    case.session.close()
                    open_session()
                    self.assertEqual(case.store.state, cold_expected)
                    self.assertEqual(case.session.role['level'], 20)
                    live = case.session.active[1].bag.effect_handler.powers
                    for index in (0, 1):
                        self.assertEqual(live[index], cold_expected.powers[index])
                    self.assertEqual(PurchaseStore(case.store.path, actor, case.store.policies).state,
                                     cold_expected)
                    self.assertFalse(case.session.experience.pending)
                    # 同原档角色完成《连环破神》，不重建任务、角色或时钟。
                    from actor_experience_state import credit
                    from native_items import NormalItem
                    from original_bag_layout import allocation_slots
                    from story_opening import REWARDS, reward_tokens
                    case.submit(7201, -1)
                    case.talk(7202, 0, 861)
                    self.assertEqual(case.store.state.story_opening['bits'], 1)
                    case.submit(7202)
                    self.assertEqual((case.store.state.story_opening['quest'],
                                      case.store.state.story_opening['bits']), (7204, 0))
                    case.submit(7201, -1)
                    case.talk(7204, 1, 150)
                    self.assertEqual(case.store.state.story_opening['bits'], 1)
                    case.submit(7204)
                    self.assertEqual((case.store.state.story_opening['quest'],
                                      case.store.state.story_opening['bits']), (7201, 0))
                    self.assertEqual(REWARDS[7201], dict(
                        silver=260, experience=194, exp_max_level=31, xiuwei=256,
                        goods=[dict(career=None, kind='item', id=30101061, count=1, bound=True)]))
                    before_reward = copy.deepcopy(case.store.state)
                    role_before = copy.deepcopy(case.session.role)
                    profile_before = copy.deepcopy(case.session.profile)
                    live_before = copy.deepcopy(case.session.active[1].bag.effect_handler.powers)
                    disk_before, roles_before = case.store.path.read_bytes(), role_path.read_bytes()
                    for attempt in range(2):
                        with patch('native_purchase_store.legacy.atomic_replace',
                                   side_effect=OSError('saved-tangmen-link-reward')) as write:
                            case.submit(7201, -1)
                        write.assert_called_once()
                        self.assertEqual(Path(write.call_args.args[1]), case.store.path)
                        self.assertEqual(case.store.state, before_reward, attempt)
                        self.assertEqual(case.store.path.read_bytes(), disk_before)
                        self.assertEqual(role_path.read_bytes(), roles_before)
                        self.assertEqual(case.session.role, role_before)
                        self.assertEqual(case.session.profile, profile_before)
                        self.assertEqual(case.session.active[1].bag.effect_handler.powers, live_before)
                        self.assertFalse(list(case.store.path.parent.glob(case.store.path.name + '.*.tmp')))
                    expected, expected_role = copy.deepcopy(before_reward), copy.deepcopy(role_before)
                    credit(expected, expected_role, 194)
                    self.assertFalse(any(i.template_id == 30101061 for i in before_reward.items))
                    guid = before_reward.next_guid
                    used = PurchaseStore.inventory_guids(before_reward)
                    while guid in used:
                        guid += 1
                    position = next(i for i in allocation_slots(30101061, before_reward.bag_slots)
                                    if i not in {item.position for item in before_reward.items})
                    expected.items.append(NormalItem(30101061, guid, 1, position, flags=1))
                    expected.next_guid = guid + 1
                    expected.wallets['bound_silver'] = expected.wallets.get('bound_silver', 0) + 260
                    expected.wallets['xiuwei'] = expected.wallets.get('xiuwei', 0) + 256
                    case.submit(7201)
                    after = case.store.state
                    self.assertEqual((after.story_opening['quest'], after.story_opening['bits']), (7206, 0))
                    self.assertEqual(view(after, case.session.role),
                                     dict(level=20, current=3844, extra=0, extra_ratio=0))
                    paid = reward_tokens(after.story_opening)
                    tokens = reward_tokens(before_reward.story_opening)
                    self.assertEqual(paid[:-1], tokens)
                    self.assertEqual(len(paid), len(tokens) + 1)
                    self.assertNotIn(paid[-1], tokens)
                    expected.story_opening = copy.deepcopy(after.story_opening)
                    expected.achievements = copy.deepcopy(after.achievements)
                    self.assertEqual(after, expected)
                    self.assertEqual(case.session.role, role_before)
                    case.session.calendar.initial()
                    cold_expected = copy.deepcopy(case.store.state)
                    for quest in (7202, 7204, 7201, 7206):
                        case.submit(quest, -1)
                        self.assertEqual(case.store.state, cold_expected)
                    self.assertEqual(PurchaseStore(case.store.path, actor, case.store.policies).state,
                                     cold_expected)
                    case.session.close()
                    open_session()
                    self.assertEqual(case.store.state, cold_expected)
                    self.assertEqual((case.session.role['actor_id'], case.session.role['level']), (actor, 20))
                    self.assertEqual(case.store.path.parent, root)
                    live = case.session.active[1].bag.effect_handler.powers
                    for index in (0, 1):
                        self.assertEqual(live[index], cold_expected.powers[index])
                    for quest in (7202, 7204, 7201, 7206):
                        case.submit(quest, -1)
                        self.assertEqual(case.store.state, cold_expected)
                    self.assertEqual(PurchaseStore(case.store.path, actor, case.store.policies).state,
                                     cold_expected)
                    self.assertFalse(case.session.experience.pending)
                    # 同副本继续《寻踪觅迹》；玉佩原目标只触发进度，不进背包。
                    import entity_protocol as entity
                    story = case.session.calendar.force_quick.story
                    area, = SCHOOL_TARGETS[7206]
                    self.assertEqual((area['kind'], area['second']), ('QRT_ENTER_AREA', 80019))
                    case.sample(area['x'], area['y'], 1000, area['layer'])
                    story.poll()
                    self.assertEqual((case.store.state.story_opening['quest'],
                                      case.store.state.story_opening['bits']), (7206, 1))
                    case.submit(7206)
                    self.assertEqual((case.store.state.story_opening['quest'],
                                      case.store.state.story_opening['bits']), (7208, 0))
                    story.poll()
                    gathering = story.gathering
                    self.assertEqual((gathering.quest, gathering.duration_ms, gathering.items), (7208, 2000, {}))
                    obj, = gathering.points.values()
                    self.assertEqual((obj.instance, obj.template), (40001, 10105006))
                    case.sample(obj.x, obj.y, obj.z, obj.layer)
                    story.poll()
                    self.assertIn(obj.actor, gathering.visible)
                    before_collect = copy.deepcopy(case.store.state)
                    collect_request = struct.pack('>iQQ', 1, obj.actor, actor)
                    quick_clock = gathering.quick.clock
                    began = quick_clock()
                    replies = case.send(entity.ACTIVATE_REQ, collect_request)
                    self.assertIn(entity.build_collect_phase(gathering.skill, actor, obj.actor, 2, 2000), replies)
                    selected, deadline = gathering.collecting
                    self.assertEqual(selected, obj.actor)
                    self.assertGreaterEqual(deadline, began + 2)
                    self.assertLessEqual(deadline, quick_clock() + 2)
                    # 立刻验证原deadline之前未完成，再按真实Quick墙钟等到原期限。
                    early = story.poll()
                    if quick_clock() < deadline:
                        self.assertNotIn(entity.build_activate_notify(obj.actor, actor, 0), early)
                        self.assertEqual(case.store.state, before_collect)
                    wall_mono = time.monotonic()
                    now = quick_clock()
                    while now < deadline:
                        time.sleep(deadline - now)
                        now = quick_clock()
                    case.clock.now += time.monotonic() - wall_mono
                    case.sample(obj.x, obj.y, obj.z, obj.layer)
                    replies = [*early, *story.poll()]
                    self.assertIn(entity.build_activate_notify(obj.actor, actor, 0), replies)
                    self.assertEqual((case.store.state.story_opening['quest'],
                                      case.store.state.story_opening['bits']), (7208, 1))
                    self.assertIsNone(gathering.collecting)
                    self.assertIs(gathering.quick.clock, quick_clock)
                    self.assertGreaterEqual(quick_clock(), deadline)
                    expected_collect = copy.deepcopy(before_collect)
                    expected_collect.story_opening = copy.deepcopy(case.store.state.story_opening)
                    self.assertEqual(case.store.state, expected_collect)
                    case.submit(7208)
                    self.assertEqual((case.store.state.story_opening['quest'],
                                      case.store.state.story_opening['bits']), (7205, 0))
                    self.assertEqual(REWARDS[7205], dict(silver=530, experience=391,
                                                       exp_max_level=31, xiuwei=519, goods=[]))
                    before_reward = copy.deepcopy(case.store.state)
                    role_before = copy.deepcopy(case.session.role)
                    profile_before = copy.deepcopy(case.session.profile)
                    live_before = copy.deepcopy(case.session.active[1].bag.effect_handler.powers)
                    disk_before, roles_before = case.store.path.read_bytes(), role_path.read_bytes()
                    reward_at = case.clock()
                    for attempt in range(2):
                        with patch('native_purchase_store.legacy.atomic_replace',
                                   side_effect=OSError('saved-tangmen-search-reward')) as write:
                            case.submit(7205, -1)
                        write.assert_called_once()
                        self.assertEqual(Path(write.call_args.args[1]), case.store.path)
                        self.assertEqual(case.store.state, before_reward, attempt)
                        self.assertEqual(case.store.path.read_bytes(), disk_before)
                        self.assertEqual(role_path.read_bytes(), roles_before)
                        self.assertEqual(case.session.role, role_before)
                        self.assertEqual(case.session.profile, profile_before)
                        self.assertEqual(case.session.active[1].bag.effect_handler.powers, live_before)
                        self.assertEqual(case.clock(), reward_at)
                        self.assertFalse(list(case.store.path.parent.glob(case.store.path.name + '.*.tmp')))
                    expected, expected_role = copy.deepcopy(before_reward), copy.deepcopy(role_before)
                    credit(expected, expected_role, 391)
                    expected.wallets['bound_silver'] = expected.wallets.get('bound_silver', 0) + 530
                    expected.wallets['xiuwei'] = expected.wallets.get('xiuwei', 0) + 519
                    case.submit(7205)
                    after = case.store.state
                    self.assertEqual((after.story_opening['quest'], after.story_opening['bits']), (7210, 0))
                    self.assertEqual(view(after, case.session.role), dict(level=20, current=4235, extra=0, extra_ratio=0))
                    paid, tokens = reward_tokens(after.story_opening), reward_tokens(before_reward.story_opening)
                    self.assertEqual(paid[:-1], tokens)
                    self.assertEqual(len(paid), len(tokens) + 1)
                    self.assertNotIn(paid[-1], tokens)
                    expected.story_opening = copy.deepcopy(after.story_opening)
                    expected.achievements = copy.deepcopy(after.achievements)
                    self.assertEqual(after, expected)
                    self.assertEqual(case.session.role, role_before)
                    case.session.calendar.initial()
                    cold_expected = copy.deepcopy(case.store.state)
                    for quest in (7206, 7208, 7205, 7210):
                        case.submit(quest, -1)
                        self.assertEqual(case.store.state, cold_expected)
                    self.assertEqual(PurchaseStore(case.store.path, actor, case.store.policies).state, cold_expected)
                    case.session.close()
                    open_session()
                    self.assertEqual(case.store.state, cold_expected)
                    self.assertEqual((case.session.role['actor_id'], case.session.role['level']), (actor, 20))
                    self.assertEqual(case.store.path.parent, root)
                    live = case.session.active[1].bag.effect_handler.powers
                    for index in (0, 1):
                        self.assertEqual(live[index], cold_expected.powers[index])
                    for quest in (7206, 7208, 7205, 7210):
                        case.submit(quest, -1)
                        self.assertEqual(case.store.state, cold_expected)
                    self.assertEqual(PurchaseStore(case.store.path, actor, case.store.policies).state, cold_expected)
                    self.assertFalse(case.session.experience.pending)
                    self.continue_saved_tangmen_7210_parent(case)
                    self.continue_saved_tangmen_7225_parent(case)
                    self.continue_saved_tangmen_7231_parent(case)
                    print('SAVED_TANGMEN_OFFICIAL_LEVEL20=' + json.dumps(dict(
                        actor=actor, previous_level=13, level=case.session.role['level'],
                        expected_quest=7352, quest=case.store.state.story_opening['quest'],
                        bits=case.store.state.story_opening['bits'],
                        map=case.session.npcs.map_id, current=view(case.store.state, case.role)['current'],
                        expected_cold_sessions=13, original_profile_unchanged=True)), flush=True)
                finally:
                    case.doCleanups()
        self.assertFalse(root.exists())


    def continue_saved_tangmen_7210_parent(self, case):
        from static import test_story_opening as opening_module
        from static.world_mobs.test_world_mob_runtime import Terrain

        self.assertEqual((case.session.npcs.map_id, case.store.state.story_opening['quest'],
                          case.store.state.story_opening['bits']), (10011, 7210, 0))
        identity = tuple(case.session.role[k] for k in ('actor_id', 'career', 'level'))
        self.assertEqual(identity[1:], (4, 20))
        path = case.store.path
        case.session.sync_shenbing_profile(
            case.session.prepare_identity_profile(case.store.state)[0])
        dungeon, skills, clock = case.session.dungeon, case.session.active[0], case.clock
        terrain = Terrain()
        dungeon.terrain = terrain
        clock.now = max(clock.now, dungeon.clock(), skills.clock(),
                        skills.entry_skills.clock(), case.session.fashion_summons.clock())
        dungeon.clock = skills.clock = skills.entry_skills.clock = clock
        case.session.fashion_summons.clock = clock

        opening = OpeningTests()
        opening.fixture, opening.session = case.fixture, case.session
        opening.role, opening.store, opening.clock = case.session.role, case.store, clock
        case.fixture.session = case.session
        try:
            with (patch.object(opening_module, 'op', fixture.op, create=True),
                  patch.object(opening_module, 'partner_request', fixture.partner_request, create=True)):
                opening.continue_feixue_beach_to_7216(terrain, clock)
                self.assertEqual((opening.store.state.story_opening['quest'],
                                  opening.store.state.story_opening['bits']), (7216, 0))
                opening.continue_panlong_crossing_to_7225(clock)
                checkpoint = copy.deepcopy(opening.store.state)
                cold = PurchaseStore(path, identity[0], opening.store.policies,
                                     wall_clock=opening.store.wall_clock,
                                     mono_clock=opening.store.mono_clock)
                self.assertEqual(vars(cold.state), vars(checkpoint))
                now = clock.now
                opening.chapter_cold_reload(terrain, clock)
                self.assertEqual(vars(opening.store.state), vars(checkpoint))
                self.assertEqual(clock.now, now)
                saved = path.read_bytes()
                for quest in (7215, 7220, 7225):
                    opening.submit(quest, -1)
                    self.assertEqual(vars(opening.store.state), vars(checkpoint))
                    self.assertEqual(path.read_bytes(), saved)
        finally:
            case.session = opening.session
            case.role = opening.session.role
            case.fixture.session = case.session
            case.addCleanup(case.session.close)

        self.assertEqual((case.store.path, case.store.actor), (path, identity[0]))
        self.assertEqual(tuple(case.role[k] for k in ('actor_id', 'career', 'level')), identity)
        self.assertEqual((case.session.npcs.map_id, case.store.state.story_opening['quest'],
                          case.store.state.story_opening['bits']), (10011, 7225, 0))
        self.assertTrue(case.session.scene_ready)

    def continue_saved_tangmen_7225_parent(self, case):
        from static import test_story_opening as opening_module
        from npc_protocol import build_npc_talk_response

        self.assertEqual((case.session.npcs.map_id, case.store.state.story_opening['quest'],
                          case.store.state.story_opening['bits']), (10011, 7225, 0))
        identity = tuple(case.session.role[k] for k in ('actor_id', 'career', 'level'))
        self.assertEqual(identity[1:], (4, 20))
        path, clock = case.store.path, case.clock
        opening = OpeningTests()
        opening.fixture, opening.session = case.fixture, case.session
        opening.role, opening.store, opening.clock = case.session.role, case.store, clock
        case.fixture.session = case.session

        dungeon, skills = case.session.dungeon, case.session.active[0]
        dungeon.clock = skills.clock = skills.entry_skills.clock = clock
        case.session.fashion_summons.clock = clock
        def meet(instance, functions=()):
            world = opening.session.npcs
            world.clock = clock
            ground = world.terrain
            point = world.points[str(instance)]
            ground.pos = point['x'], point['y'], 1000, point['layer']
            clock.now = max(clock.now + 1, world.retry_at)
            packets = list(world.poll_replies())
            while world.pending:
                key, scene, rows = next(row for row in ground.calls if row[0] == world.pending)
                self.assertEqual(scene, world.scene)
                ground.results[key] = dict(scene=scene, points=[
                    dict(row, ok=True, wire_z=500, physical_z=1000, z_factor=2)
                    for row in rows])
                packets.extend(world.poll_replies())
                clock.now = max(clock.now, world.retry_at)
                packets.extend(world.poll_replies())
            self.assertIn(point['actor'], world.visible)
            packets.extend(opening.send(0xcdc, struct.pack('>Q', point['actor'])))
            self.assertIn(build_npc_talk_response(point['actor'], functions, npc_type=1), packets)
            return point['actor']

        try:
            with (patch.object(opening_module, 'op', fixture.op, create=True),
                  patch.object(opening_module, 'partner_request', fixture.partner_request, create=True),
                  patch.object(opening, 'meet', side_effect=meet)):
                opening.continue_fengqiao_to_7231(clock)
        finally:
            case.session = opening.session
            case.role = opening.session.role
            case.fixture.session = case.session
            case.addCleanup(case.session.close)

        self.assertEqual((case.store.path, case.store.actor), (path, identity[0]))
        self.assertEqual(tuple(case.role[k] for k in ('actor_id', 'career', 'level')), identity)
        self.assertEqual((case.session.npcs.map_id, case.store.state.story_opening['quest'],
                          case.store.state.story_opening['bits']), (10011, 7231, 0))
        self.assertTrue(case.session.scene_ready)

    def continue_saved_tangmen_7231_parent(self, case):
        from static import test_story_opening as opening_module
        from npc_protocol import build_npc_talk_response

        self.assertEqual((case.session.npcs.map_id, case.store.state.story_opening['quest'],
                          case.store.state.story_opening['bits']), (10011, 7231, 0))
        identity = tuple(case.session.role[k] for k in ('actor_id', 'career', 'level'))
        self.assertEqual(identity[1:], (4, 20))
        path, clock = case.store.path, case.clock
        opening = OpeningTests()
        opening.fixture, opening.session = case.fixture, case.session
        opening.role, opening.store, opening.clock = case.session.role, case.store, clock
        case.fixture.session = case.session

        dungeon, skills = case.session.dungeon, case.session.active[0]
        dungeon.clock = skills.clock = skills.entry_skills.clock = clock
        case.session.fashion_summons.clock = clock

        def meet(instance, functions=()):
            world = opening.session.npcs
            world.clock = clock
            ground = world.terrain
            point = world.points[str(instance)]
            ground.pos = point['x'], point['y'], 1000, point['layer']
            clock.now = max(clock.now + 1, world.retry_at)
            packets = list(world.poll_replies())
            while world.pending:
                key, scene, rows = next(row for row in ground.calls if row[0] == world.pending)
                self.assertEqual(scene, world.scene)
                ground.results[key] = dict(scene=scene, points=[
                    dict(row, ok=True, wire_z=500, physical_z=1000, z_factor=2)
                    for row in rows])
                packets.extend(world.poll_replies())
                clock.now = max(clock.now, world.retry_at)
                packets.extend(world.poll_replies())
            self.assertIn(point['actor'], world.visible)
            packets.extend(opening.send(0xcdc, struct.pack('>Q', point['actor'])))
            self.assertIn(build_npc_talk_response(point['actor'], functions, npc_type=1), packets)
            return point['actor']

        try:
            with (patch.object(opening_module, 'op', fixture.op, create=True),
                  patch.object(opening_module, 'partner_request', fixture.partner_request, create=True),
                  patch.object(opening, 'meet', side_effect=meet)):
                opening.continue_xieyun_parent_to_7236(clock)
                opening.continue_sword_valley_to_7241(clock)
                opening.continue_yunbi_ascent_to_7242(clock)
                opening.continue_yunbi_flight_to_7352(clock)
        finally:
            case.session = opening.session
            case.role = opening.session.role
            case.fixture.session = case.session
            case.addCleanup(case.session.close)

        self.assertEqual((case.store.path, case.store.actor), (path, identity[0]))
        self.assertEqual(tuple(case.role[k] for k in ('actor_id', 'career', 'level')), identity)
        self.assertEqual((case.session.npcs.map_id, case.store.state.story_opening['quest'],
                          case.store.state.story_opening['bits']), (10011, 7352, 0))
        self.assertTrue(case.session.scene_ready)

    def test_original_public_three_four_targets_and_rewards(self):
        table = json.loads(AUDIT.read_text('utf-8'))['source']['table']
        records = ((3, 80892, 96940, '775e02bad70fc6ce31600435765da5de8a0ddddace9662dddbbd2963aa56b216',
                    'QRT_NPC_TALK', '10101027', '50', '65'),
                   (4, 96947, 113666, 'c35c733d4c76a12971aa6d85336248bfe9d0881c06ae43a5bc91cb0e225fe836',
                    'QRT_COMPLETE_EVENT', '10210', '70', '90'))
        with Path(table).open('rb') as stream:
            for qid, start, end, digest, kind, target, experience, silver in records:
                with self.subTest(quest=qid):
                    stream.seek(start)
                    raw = stream.read(end - start)
                    self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
                    root = ET.fromstring(raw.replace(b' [XlsProp]="0"', b'').replace(b' [XlsProp]="1"', b''))
                    self.assertEqual(int(root.attrib['dwQuestID']), qid)
                    self.assertEqual((root.attrib['nExpReward'], root.attrib['nMoneyReward']), (experience, silver))
                    requests = [r.attrib for r in root.iter('request') if 'requestIndex' in r.attrib]
                    self.assertEqual([(r['requestIndex'], r['enumGoal'], r['dwGoalParam1']) for r in requests],
                                     [('0', kind, target)])

    def test_original_parent_requests_children_and_reward(self):
        source = json.loads(AUDIT.read_text('utf-8'))['source']
        with Path(source['table']).open('rb') as stream:
            for qid in ('1', '2'):
                record = source['quests'][qid]
                stream.seek(record['offset'])
                raw = stream.read(record['end_offset'] - record['offset'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), record['sha256'])
                root = ET.fromstring(raw.replace(b' [XlsProp]="0"', b'').replace(b' [XlsProp]="1"', b''))
                self.assertEqual(int(root.attrib['dwQuestID']), int(qid))
                requests = [r.attrib for r in root.iter('request') if 'requestIndex' in r.attrib]
                if qid == '1':
                    self.assertEqual((root.attrib['nExpReward'], root.attrib['nMoneyReward']), ('15', '20'))
                    self.assertEqual([(r['requestIndex'], r['enumGoal'], r['dwGoalParam1']) for r in requests],
                        [('0', 'QRT_NPC_TALK', '10101010'), ('1', 'QRT_NPC_TALK', '10101003'),
                         ('2', 'QRT_NPC_TALK', '10101025')])
                    children = {int(n.attrib['nID']): [int(v.attrib['v']) for v in n.iter('vecRequestIndex')
                                if 'v' in v.attrib] for n in root.iter('vecQiaoduan') if 'nID' in n.attrib}
                    self.assertEqual(children, {31: [0], 32: [1, 2]})
                    item, = [r for r in root.iter() if r.attrib.get('dwItemReward') == '6006001']
                    self.assertEqual((item.attrib['enumItemType'], item.attrib['nItemRewardCount'],
                                      item.attrib['nCareer'], item.attrib['bBinding']),
                                     ('QUEST_REWARD_ITEM_EQUIP', '1', 'ANY_MARTIALART', 'true'))
                    self.assertEqual(root.attrib['otherCondition'], 'return (GetActorCareer()~=11)')
                else:
                    self.assertEqual([(r['enumGoal'], r['dwGoalParam1']) for r in requests],
                                     [('QRT_COMPLETE_EVENT', '10200')])

    def test_original_npc_archive_rows_match_the_four_interactions(self):
        from compression import zstd
        source = json.loads(AUDIT.read_text('utf-8'))['source']['npc_catalog']
        carrier = source['original_source']
        with (HERE.parents[2] / carrier['archive']).open('rb') as stream:
            stream.seek(carrier['frame'] - 4)
            size, = struct.unpack('<I', stream.read(4))
            raw = zstd.ZstdDecompressor().decompress(stream.read(size))
        self.assertEqual(hashlib.sha256(raw).hexdigest(), carrier['sha256'])
        root = ET.fromstring(raw.replace(b' [XlsProp]="0"', b'').replace(b' [XlsProp]="1"', b''))
        for point in source['points']:
            slot = str(point['instance_id'])
            original, = [node for node in root if node.attrib.get('InstanceID') == slot]
            self.assertEqual(original.attrib, point['original_placement'])


class WanxiangFreshChainTests(unittest.TestCase):
    assert_stage_panel = OpeningTests.assert_stage_panel

    def setUp(self):
        from native_dungeon_runtime import MAPS, POLICY
        self.fixture = fixture.CareerSessionTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.fixture.session.close()
        (self.fixture.root / 'offline_dungeon_rules.json').write_text(json.dumps(
            dict(version=1, enabled=True, policy=POLICY, maps=sorted(MAPS))), encoding='utf-8')
        self.clock = Clock()
        self.clock.now = time.monotonic()
        self.trace = []
        self.bridge_counts = dict(player_samples=0, height_responses=0)
        self.equipment_input_sha256 = hashlib.sha256(
            (HERE / 'careers/equipment_profiles.json').read_bytes()).hexdigest()
        self.fresh_session()
        count = len(self.session.roles.roles)
        self.role = self.fixture.create(13)
        self.trace.append('create:0x2f8')
        self.assertEqual(len(self.session.roles.roles), count + 1)
        self.assertEqual((self.role['career'], self.role['level']), (13, 1))
        self.select_and_load(10001)
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (31, 0))
        self.assertFalse(self.store.state.story_opening['receipt'])

    @property
    def store(self):
        store = self.session.active[2].store
        self.assertTrue(store.path.resolve().is_relative_to(self.fixture.root.resolve()))
        return store

    def fresh_session(self):
        self.terrain = TerrainBridge(self.clock)
        self.terrain.bind(self.bridge_reply)
        self.session = self.fixture.session = create_career_handlers(
            fixture.CANDIDATE, lambda *a, **kw: self.fixture.events.append((a, kw)),
            terrain=self.terrain, partner_record_projection=fixture.partner_record_projection)[0]
        self.addCleanup(self.session.close)
        self.fixture.login(self.session)
        self.trace.append('fresh/login:0x2e4')

    def bridge_reply(self, message):
        if message['type'] == 'npc_height_query':
            query = message['payload']
            self.assertTrue(self.terrain.receive(dict(query, kind='npc_height_result',
                points=[dict(point, ok=True, wire_z=500, physical_z=1000, z_factor=2)
                        for point in query['points']])))
            self.bridge_counts['height_responses'] += 1

    def send(self, mid, body):
        return self.session.handle_request(mid, fixture.partner_request(mid, self.role['actor_id'], body))

    def select_role(self, expected_map):
        from build_scene_probe import decode_scene
        packets = self.fixture.select(self.session, self.role)
        self.trace.append('select:0x320')
        scene, = [decode_scene(p) for p in packets if fixture.op(p) == 0x3fd]
        self.assertEqual(scene['map_id'], expected_map)

    def select_and_load(self, expected_map):
        self.select_role(expected_map)
        self.load(expected_map)

    def load(self, mid):
        self.clock.now = max(self.clock.now, time.monotonic())
        self.session.npcs.clock = self.session.dungeon.clock = self.session.travel.clock = self.clock
        packets = self.send(0xd47, struct.pack('>III', mid, 0, 0))
        self.assertTrue(self.session.scene_ready)
        self.assertEqual(self.session.npcs.map_id, mid)
        self.assertIn(q.SNAPSHOT, map(fixture.op, packets))
        self.trace.append(f'D47:{mid}')
        return packets

    def sample(self, x, y, layer=0):
        payload = dict(self.terrain.context, kind='npc_player_sample',
            position=[int(x), int(y), 500, layer], physical_position=[x, y, 1000], z_factor=2)
        self.assertTrue(self.terrain.receive(payload))
        self.bridge_counts['player_samples'] += 1
        return payload

    def meet(self, slot):
        world = self.session.npcs
        point = world.points[str(slot)]
        self.clock.now = max(self.clock.now + 3, world.retry_at)
        self.sample(point['x'], point['y'], point['layer'])
        for _ in range(3):
            world.poll_replies()
        self.assertIn(point['actor'], world.visible)
        packets = self.send(0xcdc, struct.pack('>Q', point['actor']))
        self.assertIn(0xce5, map(fixture.op, packets))
        self.assertEqual(world.talking, point['actor'])
        return point['actor']

    def talk(self, qid, index, slot):
        actor = self.meet(slot)
        return self.send(q.NPC_TALK_REQ, struct.pack('>IQi', qid, actor, index))

    def submit(self, qid, expected=0):
        packets = self.send(q.COMMIT_REQ, struct.pack('>IBI', qid, 0, 0))
        result, = [p for p in packets if fixture.op(p) == q.COMMIT_RSP]
        self.assertEqual(struct.unpack_from('>Ii', result, 12), (qid, expected))
        return packets

    def persisted(self):
        return PurchaseStore(self.store.path, self.store.actor, self.store.policies).state

    def assert_persisted_state(self):
        from dataclasses import replace

        state = self.store.state
        items = sorted(state.items, key=lambda item: item.position)
        self.assertEqual(self.persisted(), replace(state, items=items))

    def cold_relogin(self):
        before = copy.deepcopy(self.store.state)
        self.assertEqual(self.persisted().story_opening, before.story_opening)
        old_session, old_bridge, old_context = self.session, self.terrain, dict(self.terrain.context)
        old_session.close()
        self.fresh_session()
        context = before.travel['instance']
        self.select_and_load(context['map_id'] if context else 10001)
        if context:
            self.assertEqual(self.session.travel.disconnected_instance, context)
            self.assertEqual(self.session.travel.restored_instance_id, context['id'])
            for field in ('id', 'map_id', 'plane_id', 'phase', 'hp', 'dead'):
                self.assertEqual(self.store.state.travel['instance'][field], context[field])
            self.assertTrue(self.session.dungeon.active())
            self.submit(2, -1)
            leaving = self.send(0x4e2f, struct.pack('>i', 0))
            self.assertIn(0x3fd, map(fixture.op, leaving))
            self.assertEqual(self.session.travel.location['map_id'], 10001)
            pending = copy.deepcopy(self.store.state.travel['pending'])
            self.assertEqual(pending['scope'], 'instance_exit')
            self.assertEqual(self.send(0xd47, struct.pack('>III', context['map_id'], 0, 0)), [])
            self.assertEqual(self.store.state.travel['pending'], pending)
            self.load(10001)
            self.assertIsNone(self.store.state.travel['pending'])
        self.assertIsNot(self.session, old_session)
        self.assertIsNot(self.terrain, old_bridge)
        self.assertFalse(self.terrain.receive(dict(old_context, kind='npc_player_sample',
            position=[0, 0, 500, 0], physical_position=[0, 0, 1000], z_factor=2)))
        self.assertIsNone(self.terrain.player_sample(self.session.npcs.scene, self.role['actor_id'], 10001))
        current = self.persisted()
        for field in ('story_opening', 'wallets', 'actor_experience', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(current, field), getattr(before, field), field)
        self.assertEqual((self.session.role['career'], self.session.role['level']), (13, 1))

    def clear_encounter(self, completion_bits):
        dungeon, skills = self.session.dungeon, self.session.active[0]
        targets = {actor_id(dungeon.instance, row['boss_id']) for row in dungeon.rows}
        killed, batches, casts = [], [], 0

        def record_deaths(packets):
            for packet in packets:
                if fixture.op(packet) == 0x533:
                    actor = int.from_bytes(packet[16:24], 'big')
                    self.assertIn(actor, targets)
                    self.assertNotIn(actor, killed)
                    self.assertEqual(dungeon.dungeon_units[actor]['hp'][0], 0)
                    killed.append(actor)
            self.assertCountEqual(dungeon.context['dead'], killed)
            self.assertEqual(self.store.state.story_opening['bits'],
                             completion_bits if len(killed) == len(targets) else completion_bits - 1)
            self.assertEqual(dungeon.context['phase'],
                             'complete' if len(killed) == len(targets) else 'active')

        def poll_dungeon():
            packets = dungeon.poll_replies()
            query = dungeon.jiuhua_wave.wave.ground_query
            if query is not None:
                batches.append(len(self.terrain.waiting[query[0]][1]['points']))
                packets += dungeon.poll_replies()
            record_deaths(packets)

        with patch.object(skills, 'clock', self.clock), patch.object(skills.entry_skills, 'clock', self.clock):
            for index, row in enumerate(dungeon.rows):
                actor = actor_id(dungeon.instance, row['boss_id'])
                if actor in killed:
                    self.assertEqual(dungeon.dungeon_units[actor]['hp'][0], 0)
                    continue
                point = row['position']
                self.clock.now += 4
                self.sample(point['x'] - 40, point['y'], point['layer'])
                poll_dungeon()
                if dungeon.boss is None and any(node['visible'] for node in dungeon.dungeon_units.values()):
                    self.clock.now = max(node['story_dead_until'] for node in dungeon.dungeon_units.values()
                                         if node['visible'])
                    self.sample(point['x'] - 40, point['y'], point['layer'])
                    poll_dungeon()
                self.assertEqual(dungeon.index, index)
                self.assertIsNotNone(dungeon.boss, (index, self.fixture.events[-5:]))
                boss = dungeon.dungeon_units[actor]
                self.assertEqual(boss['row'], row)
                self.assertEqual(boss['hp'][1], int(row['original_definition']['attributes']['nMAX_HP']))
                for hit in range(150):
                    casts += 1
                    physical, _ = unit_position(boss, self.clock())
                    self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                    record_deaths(self.session.handle_request(0x172, request(
                        ROOTS[13], 1000 + index * 150 + hit, actor, actor=self.role['actor_id'])))
                    for _ in range(14):
                        self.clock.now += .1
                        physical, _ = unit_position(boss, self.clock())
                        self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                        record_deaths(dungeon.accepted(skills.poll_replies()))
                    if boss['hp'][0] == 0:
                        break
                self.assertEqual(boss['hp'][0], 0,
                                 (index, skills.entry_skills.last_result, self.fixture.events[-5:]))
                self.assertIn(actor, killed)
        self.assertEqual(set(killed), targets)
        saved = self.persisted()
        self.assertEqual(saved.travel['instance']['dead'], dungeon.context['dead'])
        self.assertEqual(saved.travel['instance']['hp'], dungeon.context['hp'])
        for actor, node in dungeon.dungeon_units.items():
            self.assertEqual(saved.travel['instance']['hp'][str(actor)], list(node['hp']))
        return dict(defeated=len(killed), death_notifications=len(killed), casts=casts, batches=batches)

    def restore_task17_checkpoint(self):
        import actor_experience_state
        from native_dungeon_runtime import POLICY
        from native_purchase_store import Offer
        from story_opening import REWARDS
        from story_skill_rewards import grant

        # 从上轮已验17/bits0重建临时检查点；此方法不作为fresh前缀验收。
        self.session.close()
        (self.fixture.root / 'offline_world_mob_rules.json').write_text(json.dumps(
            dict(version=1, enabled=True, policy=POLICY, spawns='original-fixed-auto')), encoding='utf-8')
        self.fresh_session()
        self.select_and_load(10001)
        draft = copy.deepcopy(self.store.state)
        draft.story_opening.update(quest=17, bits=0, receipt=[])
        for qid in (1, 2, 3, 4):
            reward = REWARDS[qid]
            grant(draft, qid, 13, self.session.role['level'])
            for good in reward['goods']:
                if good['career'] not in (None, 13) or good['kind'] == 'skill':
                    continue
                offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                self.store._offer(offer)
                self.store._deliver(draft, offer, 1)
            draft.wallets['bound_silver'] = draft.wallets.get('bound_silver', 0) + reward['silver']
            actor_experience_state.credit(draft, self.session.role, reward['experience'])
            draft.story_opening['receipt'].append(f"{'a' * 32}.{qid:064x}")
        self.store._commit(draft)
        self.cold_relogin()
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (17, 0))
        self.assertEqual(self.store.state.actor_experience['current'], 170)
        self.session.world_mobs.clock = self.clock

    def test_checkpoint_17_public_chain_to_wanxiang_report(self):
        from gm_online_level import xp_thresholds
        from identity_fishing_waters import catalog
        from story_opening import REWARDS, SCHOOL_TARGETS

        self.restore_task17_checkpoint()
        checkpoint_actor = self.session.role['actor_id']
        completed, encounters = [], []

        def commit(qid, following):
            previous = copy.deepcopy(self.store.state)
            self.submit(qid)
            self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']),
                             (following, 0))
            reward = REWARDS.get(qid)
            self.assertEqual(self.store.state.wallets['bound_silver'],
                             previous.wallets['bound_silver'] + (reward['silver'] if reward else 0))
            thresholds = xp_thresholds()
            earned = lambda value: value['current'] + sum(thresholds[13, level] for level in range(1, value['level']))
            self.assertEqual(earned(self.store.state.actor_experience) - earned(previous.actor_experience),
                             reward['experience'] if reward else 0)
            completed.append(qid)
            saved = self.store.path.read_bytes()
            self.submit(qid, -1)
            self.assertEqual(self.store.path.read_bytes(), saved)
            self.assertEqual(self.persisted(), self.store.state)
            print('WANXIANG_CHECKPOINT_STAGE=' + json.dumps(dict(completed=qid, following=following,
                level=self.session.role['level'], bits=0), ensure_ascii=False), flush=True)

        def story_poll():
            return self.session.calendar.force_quick.story.poll()

        def return_home():
            dungeon = self.session.dungeon
            self.clock.now += 4
            dungeon.poll_replies()
            self.assertIsNotNone(dungeon.return_at)
            self.clock.now = max(self.clock.now, dungeon.return_at)
            self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
            self.load(10001)
            self.assertIsNone(self.store.state.travel['instance'])

        for x, y, layer in ((291800, 307900, 0), (287904, 309970, 1)):
            self.sample(x, y, layer)
            story_poll()
            self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.sample(287904, 309970)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, story_poll()))
        commit(17, 18)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(18, 1, 133)))
        commit(18, 19)
        self.submit(19, -1)
        mobs, skills = self.session.world_mobs, self.session.active[0]
        self.assertTrue(mobs.active())
        self.sample(294501, 308985)
        for _ in range(3):
            mobs.poll_replies()
        initial_batch = {actor for actor in mobs.visible
                         if mobs.state['mobs'][actor]['template_id'] in (20101023, 20101024)}
        self.assertGreaterEqual(sum(mobs.state['mobs'][actor]['template_id'] == 20101023
                                    for actor in initial_batch), 2)
        self.assertGreaterEqual(sum(mobs.state['mobs'][actor]['template_id'] == 20101024
                                    for actor in initial_batch), 8)
        deaths, counts, casts = set(), {20101023: 0, 20101024: 0}, 0

        def record_public_deaths():
            for actor, mob in mobs.state['mobs'].items():
                if mob['template_id'] not in counts or mob['alive']:
                    continue
                token = f"{mobs.scene}:{actor}:{mob['generation']}"
                if token in deaths:
                    continue
                self.assertEqual(mob['hp'][0], 0)
                self.assertIn(token, mobs.state['deaths'])
                deaths.add(token)
                counts[mob['template_id']] += 1
            self.assertEqual(self.store.state.story_opening['bits'],
                             min(2, counts[20101023]) * 9 + min(8, counts[20101024]))

        with patch.object(skills, 'clock', self.clock), patch.object(skills.entry_skills, 'clock', self.clock):
            for template, required in ((20101023, 2), (20101024, 8)):
                while counts[template] < required:
                    candidates = [mob for actor, mob in mobs.state['mobs'].items()
                                  if actor in initial_batch and mob['alive'] and mob['template_id'] == template]
                    self.assertTrue(candidates, (template, counts))
                    mob = min(candidates, key=lambda item: item['point_id'])
                    token = f"{mobs.scene}:{mob['actor']}:{mob['generation']}"
                    for _ in range(150):
                        casts += 1
                        x, y, z, layer = mob['physical_position']
                        self.sample(x - 40, y, layer)
                        self.session.handle_request(0x172, request(ROOTS[13], 30000 + casts,
                            mob['actor'], actor=checkpoint_actor))
                        record_public_deaths()
                        for _ in range(14):
                            self.clock.now += .1
                            x, y, z, layer = mob['physical_position']
                            self.sample(x - 40, y, layer)
                            mobs.accepted(skills.poll_replies())
                            record_public_deaths()
                            mobs.poll_replies()
                            record_public_deaths()
                        if token in deaths:
                            break
                    self.assertIn(token, deaths, (mob['point_id'], skills.entry_skills.last_result))
                    self.session.world_experience.settle()
        self.assertGreaterEqual(len(deaths), 10)
        commit(19, 20)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(20, 4, 134)))
        commit(20, 6)
        commit(6, 7)
        self.sample(303400, 298700)
        self.assertIn(0x3fd, map(fixture.op, story_poll()))
        self.load(10043)
        self.sample(303788, 298754, 1)
        self.session.dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.sample(303788, 298754)
        self.session.dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        encounters.append(self.clear_encounter(2))
        self.assertEqual(encounters[-1]['batches'], [8, 1])
        return_home()
        commit(7, 21)
        self.sample(303768, 292887)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, story_poll()))
        commit(21, 22)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(22, 0, 212)))
        commit(22, 8)
        commit(8, 9)
        self.sample(295200, 275700)
        self.assertIn(0x3fd, map(fixture.op, story_poll()))
        self.load(10044)
        encounters.append(self.clear_encounter(1))
        self.assertEqual(encounters[-1]['batches'], [26, 3, 7, 1])
        self.sample(292121, 266786)
        self.session.dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 2)
        self.assertIn(0x3fd, map(fixture.op, self.send(0x4e2f, struct.pack('>i', 0))))
        self.load(10001)
        commit(9, 10)
        self.meet(137)
        self.assertIn(0x3fd, map(fixture.op, story_poll()))
        self.load(10045)
        self.assertEqual(self.session.dungeon.rows, [])
        self.meet(211)
        self.session.dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        return_home()
        commit(10, 27000)
        self.assertIn(0x3fd, map(fixture.op, story_poll()))
        self.load(10097)
        target, = SCHOOL_TARGETS[27000]
        self.sample(target['x'], target['y'], target['layer'])
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, story_poll()))
        commit(27000, 29)
        commit(29, 17170)
        gate, = catalog().regions(10097, 80005)
        self.sample(gate['x'], gate['y'])
        self.assertIn(0x3fd, map(fixture.op, story_poll()))
        self.load(521720)
        self.assertEqual(self.session.dungeon.school_event.step, 0)
        self.assertEqual(self.session.role['actor_id'], checkpoint_actor)
        from story_reports import WANXIANG_LINES
        dungeon = self.session.dungeon
        for step, x, y, radius, slot in ((0, 151327, 271961, 500, 5),
                                         (1, 150526, 304740, 300, 6)):
            actor = self.meet(slot)
            event = dungeon.school_event
            self.submit(17170, -1)
            for px, layer in ((x, 1), (x + radius, 0)):
                self.sample(px, y, layer)
                dungeon.poll_replies()
                self.assertEqual(event.step, step)
                self.assertFalse(event.speaking)
            self.sample(x, y)
            packets = dungeon.poll_replies()
            self.assertTrue(event.speaking)
            expected = [event.cue(cue, actor) for _, cues in WANXIANG_LINES[step] for cue in cues]
            while event.lines:
                self.assertNotIn('21113', self.store.state.achievements['counters'])
                self.clock.now = event.next_line
                self.sample(x, y)
                packets += dungeon.poll_replies()
            self.assertEqual([packet for packet in packets if packet in set(expected)], expected)
            self.assertEqual(event.step, step)
            self.clock.now = event.next_line
            self.sample(x, y)
            finished = dungeon.poll_replies()
            self.assertEqual(event.step, step + 1)
            self.assertFalse(event.speaking)
            if step == 1:
                self.assertIn(0x3fd, map(fixture.op, finished))
        self.load(10097)
        self.assertEqual(self.store.state.story_opening['bits'], 2)
        self.assertNotIn('21113', self.store.state.achievements['counters'])
        before, saved = copy.deepcopy(self.store.state), self.store.path.read_bytes()
        with patch('native_purchase_store.legacy.atomic_replace',
                   side_effect=OSError('wanxiang report reward save failed')) as write:
            self.submit(17170, -1)
        write.assert_called_once()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.persisted(), before)
        commit(17170, 3485)
        self.assertEqual(self.store.state.achievements['counters']['21113'], 1)
        commit(3485, 17171)
        self.assertEqual(self.store.state.achievements['counters']['21113'], 1)
        self.assertEqual(self.session.role['actor_id'], checkpoint_actor)
        print('WANXIANG_CHECKPOINT_EVIDENCE=' + json.dumps(dict(start_quest=17, start_bits=0,
            fresh=False, completed=completed, public_deaths=len(deaths), public_casts=casts,
            encounters=encounters, quest=17171, bits=0, map_id=10097, level=self.session.role['level']),
            ensure_ascii=False), flush=True)

    def test_checkpoint_17171_flight_and_hangzhou_to_5416(self):
        import actor_experience_state
        import story_lingyun
        from gm_online_level import xp_thresholds
        from identity_fishing_waters import catalog
        from native_purchase_store import Offer
        from native_travel_catalog import tables, transfer_location
        from story_opening import PAID, REWARDS, SCHOOL_PATHS, SCHOOL_TARGETS
        from story_skill_rewards import grant

        # 重建已验17171/bits0及原奖励；不重放公共战斗，也不视为原Store或fresh。
        helper_environment = patch.dict(OpeningTests.fly_lesson.__globals__, op=fixture.op)
        helper_environment.start()
        self.addCleanup(helper_environment.stop)
        actor = self.session.role['actor_id']
        path = SCHOOL_PATHS[13]
        prefix = path[:path.index(17171)]
        state = copy.deepcopy(self.store.state)
        state.story_opening.update(quest=17171, bits=0, receipt=[
            f"{'c' * 32}.{qid:064x}" for qid in prefix if qid in PAID])
        experience = 0
        for qid in prefix:
            if qid not in REWARDS:
                continue
            reward = REWARDS[qid]
            grant(state, qid, 13, 1)
            experience += reward['experience']
            state.wallets['bound_silver'] = state.wallets.get('bound_silver', 0) + reward['silver']
            for good in reward['goods']:
                if good['career'] not in (None, 13) or good['kind'] == 'skill':
                    continue
                offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                self.store._offer(offer)
                self.store._deliver(state, offer, 1)
        definitions = json.loads((HERE / 'jiuhua_story_npcs.json').read_text('utf-8'))
        world_experience = sum(count * int(definitions[str(tid)]['nExperience'])
                               for tid, count in ((20101023, 2), (20101024, 8)))
        actor_experience_state.credit(state, self.session.role, experience + world_experience)
        state.achievements['counters']['21113'] = 1
        self.session.experience.commit(state, 'story', f"{'c' * 32}.{3485:064x}")
        self.assertEqual((self.session.role['level'], self.store.state.actor_experience['current']), (2, 1878))
        self.assertIn(0x3fd, map(fixture.op, self.session.travel.story_transfer(
            1150, transfer_location(tables()[1][1150]))))
        self.load(10097)
        completed, cold_relogins = [], 0

        def cold(mid):
            nonlocal cold_relogins
            before = copy.deepcopy(self.store.state)
            self.session.close()
            self.fresh_session()
            self.select_and_load(mid)
            self.assertEqual(self.session.role['actor_id'], actor)
            for field in ('story_opening', 'wallets', 'actor_experience', 'items', 'equipped', 'powers', 'skill_books'):
                self.assertEqual(getattr(self.store.state, field), getattr(before, field), field)
                self.assertEqual(getattr(self.persisted(), field), getattr(before, field), field)
            cold_relogins += 1

        def commit(qid, following):
            before = copy.deepcopy(self.store.state)
            response = self.submit(qid)
            self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']),
                             (following, 0))
            reward = REWARDS.get(qid)
            self.assertEqual(self.store.state.wallets['bound_silver'],
                             before.wallets['bound_silver'] + (reward['silver'] if reward else 0))
            thresholds = xp_thresholds()
            earned = lambda value: value['current'] + sum(thresholds[13, level] for level in range(1, value['level']))
            self.assertEqual(earned(self.store.state.actor_experience) - earned(before.actor_experience),
                             reward['experience'] if reward else 0)
            saved = self.store.path.read_bytes()
            self.submit(qid, -1)
            self.assertEqual(self.store.path.read_bytes(), saved)
            self.assertEqual(self.persisted(), self.store.state)
            completed.append(qid)
            print('WANXIANG_FLIGHT_CHECKPOINT_STAGE=' + json.dumps(dict(completed=qid,
                following=following, bits=0, level=self.session.role['level']), ensure_ascii=False), flush=True)
            return response

        cold(10097)
        self.submit(17171, -1)
        gate, = catalog().regions(10097, 80006)
        story = self.session.calendar.force_quick.story
        self.sample(gate['x'], gate['y'])
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        self.assert_stage_panel(self.load(521721), 1, (0, 0, 0, 0), join=True)
        dungeon, world = self.session.dungeon, self.session.npcs
        event = dungeon.school_event
        teacher = self.meet(5)
        for x, layer in ((194297, 1), (194597, 0)):
            self.sample(x, 192163, layer)
            dungeon.poll_replies()
            self.assertEqual(event.step, 0)
        self.sample(194596, 192163)
        self.assert_stage_panel(dungeon.poll_replies(), 2, (1, 0, 0, 0))
        self.assertEqual(event.step, 1)
        packets = dungeon.poll_replies()
        self.assertTrue(event.speaking)
        while event.lines:
            self.clock.now = event.next_line
            self.sample(194596, 192163)
            packets += dungeon.poll_replies()
        for cue in (784923, 784929, 784935, 784940, 789320, 789339, 784959, 784968, 784977):
            self.assertIn(event.cue(cue, teacher), packets)
        self.assertEqual(event.step, 1)
        self.clock.now = event.next_line
        self.sample(194596, 192163)
        taught = dungeon.poll_replies()
        self.assertIn(0x187, map(fixture.op, taught))
        self.assert_stage_panel(taught, 3, (1, 1, 0, 0))
        self.assertEqual(event.step, 2)
        self.submit(17171, -1)
        maximum = self.store.state.powers[1][1]
        flight_credits = []
        original_credit = story_lingyun.credit_flight

        def credit(proposed, status, stage, changes):
            before = proposed.powers[1]
            result = original_credit(proposed, status, stage, changes)
            flight_credits.append(dict(stage=stage, before=before, after=proposed.powers[1]))
            return result

        with patch.object(story_lingyun, 'credit_flight', side_effect=credit), \
                patch.object(self.session.fashion_summons, 'clock', self.clock):
            OpeningTests.fly_lesson(self, 13, 194297, 192163, 22312)
        self.assertEqual([row['stage'] for row in flight_credits], [1, 2, 3, 4])
        self.assertEqual([row['before'][0] for row in flight_credits],
                         [maximum - 60, maximum - 160, maximum - 360, max(0, maximum - 580)])
        self.assertEqual(event.step, 3)
        self.assertIn(0x3fd, map(fixture.op, self.send(0x4e2f, struct.pack('>i', 0))))
        self.load(10097)
        cold(10097)
        self.submit(17171, -1)
        self.sample(gate['x'], gate['y'])
        self.assertIn(0x3fd, map(fixture.op, self.session.calendar.force_quick.story.poll()))
        self.assert_stage_panel(self.load(521721), 4, (1, 1, 1, 0), join=True)
        dungeon = self.session.dungeon
        event = dungeon.school_event
        self.assertEqual(event.step, 3)
        self.meet(6)
        self.assertIn(event.cue(769459), dungeon.poll_replies())
        self.assertEqual(event.step, 4)
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.load(10097)
        commit(17171, 3486)
        expected_items = Counter(item.template_id for item in self.store.state.items)
        for good in REWARDS[3486]['goods']:
            if good['kind'] == 'equip':
                expected_items[good['id']] += good['count']
        hangzhou_accept = q.build_result(q.ACCEPT_RSP, 5414, 0)
        self.assertNotIn(hangzhou_accept, commit(3486, 5414))
        self.assertEqual(Counter(item.template_id for item in self.store.state.items), expected_items)
        for good in REWARDS[3486]['goods']:
            if good['kind'] == 'equip':
                self.assertTrue(any(item.template_id == good['id'] and item.flags == 1
                                    for item in self.store.state.items), good)
        self.submit(5414, -1)
        self.assertIn(0x3fd, map(fixture.op, self.session.calendar.force_quick.story.poll()))
        self.assertEqual(self.store.state.travel['pending']['teleport_id'], 1031)
        self.assertIn(hangzhou_accept, self.load(10010))
        self.assertNotIn(hangzhou_accept, self.load(10010))
        stages = (5414, 5415, 5472, 5661, 5662, 5402, 5607, 5608, 5609, 5403, 10129, 10130, 10128)
        for qid, following in zip(stages, (*stages[1:], 5416)):
            if qid == 5661:
                guide = self.meet(14343)
                function = struct.pack('>QiI', guide, 1010415500, 0)
                self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, function)))
                self.assertEqual(self.store.state.travel['pending']['teleport_id'], 200)
                self.assertNotIn(0x3fd, map(fixture.op, self.send(0x151a, function)))
                self.load(10010)
                self.submit(qid, -1)
            for target in SCHOOL_TARGETS[qid]:
                self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(qid, target['index'], target['instance'])))
            commit(qid, following)
        cold(10010)
        self.submit(5416, -1)
        self.assertEqual(self.session.role['actor_id'], actor)
        self.assertEqual(self.store.state.achievements['counters']['21113'], 1)
        print('WANXIANG_FLIGHT_CHECKPOINT_EVIDENCE=' + json.dumps(dict(checkpoint=True, fresh=False,
            start_quest=17171, start_bits=0, initial_experience=experience + world_experience,
            completed=completed, cold_relogins=cold_relogins, flight_credits=flight_credits,
            quest=5416, bits=0, map_id=10010, level=self.session.role['level'],
            experience=self.store.state.actor_experience['current']), ensure_ascii=False), flush=True)

    def test_checkpoint_5416_sword_battle_and_parent_delivery_to_5663(self):
        import actor_experience_state
        from gm_online_level import xp_thresholds
        from intro_protocol import build_generic_event
        from native_purchase_store import Offer
        from native_travel_catalog import tables, transfer_location
        from npc_protocol import build_npc_function_response, build_npc_talk_response
        from story_opening import HANGZHOU, PAID, REWARDS, SCHOOL_PATHS
        from story_skill_rewards import grant

        # 从已验5416/0按原奖励重建同角色检查点，不重跑前缀，不称fresh或原Store。
        actor = self.session.role['actor_id']
        path = SCHOOL_PATHS[13]
        prefix = path[:path.index(5416)]
        state = copy.deepcopy(self.store.state)
        state.story_opening.update(quest=5416, bits=0, route=13, receipt=[
            f"{'c' * 32}.{qid:064x}" for qid in prefix if qid in PAID])
        definitions = json.loads((HERE / 'jiuhua_story_npcs.json').read_text('utf-8'))
        experience = sum(count * int(definitions[str(tid)]['nExperience'])
                         for tid, count in ((20101023, 2), (20101024, 8)))
        thresholds = xp_thresholds()
        level, remaining = 1, experience
        for qid in prefix:
            if qid not in REWARDS:
                continue
            reward = REWARDS[qid]
            grant(state, qid, 13, level)
            experience += reward['experience']
            remaining += reward['experience']
            while remaining >= thresholds[13, level]:
                remaining -= thresholds[13, level]
                level += 1
            for wallet, amount in (('bound_silver', reward['silver']), ('xiuwei', reward.get('xiuwei', 0))):
                if amount:
                    state.wallets[wallet] = state.wallets.get(wallet, 0) + amount
            for good in reward['goods']:
                if good['career'] not in (None, 13) or good['kind'] == 'skill':
                    continue
                offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                self.store._offer(offer)
                self.store._deliver(state, offer, 1)
        self.assertEqual((experience, level, remaining), (4178, 3, 178))
        actor_experience_state.credit(state, self.session.role, experience)
        state.achievements['counters']['21113'] = 1
        self.session.experience.commit(state, 'story', f"{'c' * 32}.{10128:064x}")
        self.assertIn(0x3fd, map(fixture.op, self.session.travel.story_transfer(
            1031, transfer_location(tables()[1][1031]))))
        self.load(10010)
        cold_relogins = 0

        def cold(mid):
            nonlocal cold_relogins
            before = copy.deepcopy(self.store.state)
            self.session.close()
            self.fresh_session()
            self.select_and_load(mid)
            self.assertEqual((self.session.role['actor_id'], self.session.role['level']), (actor, 3))
            for field in ('story_opening', 'wallets', 'actor_experience', 'items', 'equipped', 'powers', 'skill_books'):
                self.assertEqual(getattr(self.store.state, field), getattr(before, field), field)
                self.assertEqual(getattr(self.persisted(), field), getattr(before, field), field)
            if before.travel['instance']:
                # 10755原私图不冷恢复实例；回杭州后按已保存bits从原NPC重新进入。
                self.assertEqual(self.session.travel.disconnected_instance, before.travel['instance'])
                self.assertEqual(self.session.travel.restored_instance_id, 0)
                self.assertIsNone(self.store.state.travel['instance'])
            cold_relogins += 1

        def function(npc, number):
            return self.send(0x151a, struct.pack('>QiI', npc, number, 0))

        def enter():
            guide = self.meet(9848)
            self.assertFalse(self.session.calendar.force_quick.story.poll())
            self.assertIn(0x3fd, map(fixture.op, function(guide, 1010450403)))
            self.assertIn(0x1391, map(fixture.op, self.load(10755)))

        cold(10010)
        checkpoint = copy.deepcopy(self.store.state)
        self.submit(5416, -1)
        enter()
        dungeon = self.session.dungeon
        event = dungeon.hangzhou_battle
        original = HANGZHOU['5416']['combat_points']
        self.assertEqual(len(dungeon.rows), 29)
        self.assertEqual([(r['boss_id'], r['template_id'], r['position']['x'], r['position']['y'],
                           r['position']['layer']) for r in dungeon.rows], [tuple(p) for p in original])
        self.assertEqual([r['template_id'] for r in dungeon.rows[:10]], [20104508] * 10)
        self.assertEqual([r['template_id'] for r in dungeon.rows[10:17]], [20104507] * 7)
        self.assertEqual(dungeon.rows[-1]['template_id'], 20104509)
        self.assertFalse(dungeon.poll_replies())
        seller = self.meet(9752)
        self.assertIn(build_npc_function_response(seller, 2010455001, error=-1),
                      function(seller, 2010455001))
        self.assertEqual(self.store.state.wallets, checkpoint.wallets)
        self.meet(9761)
        cues = dungeon.poll_replies()
        for number in (22270, 22198, 23057):
            self.assertIn(build_generic_event(0, 17007, number), cues)
        self.assertEqual(event.until, self.clock() + 36)
        waits = [36]
        self.clock.now = event.until - .001
        self.assertFalse(dungeon.poll_replies())
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.clock.now = event.until
        self.assertIn(build_generic_event(0, 17007, 22222), dungeon.poll_replies())
        killed, current_killed, player_deaths, casts = [], [], [], 0

        def record(packets):
            for packet in packets:
                if fixture.op(packet) != 0x533:
                    continue
                target = int.from_bytes(packet[16:24], 'big')
                if target == actor:
                    player_deaths.append(self.clock())
                    continue
                self.assertNotIn(target, killed)
                self.assertEqual(dungeon.context['hp'][str(target)][0], 0)
                killed.append(target)
                current_killed.append(target)
            self.assertCountEqual(dungeon.context['dead'], current_killed)
            self.assertEqual(self.store.state.story_opening['bits'], len(killed))
            self.assertEqual(dungeon.context['phase'], 'active')
            return packets

        for index, row in enumerate(list(dungeon.rows)):
            if index == 5:
                cold(10010)
                self.submit(5416, -1)
                enter()
                dungeon = self.session.dungeon
                event = dungeon.hangzhou_battle
                current_killed.clear()
                self.assertEqual(dungeon.index, 5)
                self.submit(5416, -1)
            point = row['position']
            self.clock.now += 4
            self.sample(point['x'] - 40, point['y'], point['layer'])
            packets = record(dungeon.poll_replies())
            if index in (10, 17):
                self.assertIn(build_generic_event(0, 17007, 23073 if index == 10 else 23079), packets)
                self.assertEqual(event.until, self.clock() + 12)
                waits.append(12)
                self.clock.now = event.until - .001
                self.sample(point['x'] - 40, point['y'], point['layer'])
                self.assertFalse(record(dungeon.poll_replies()))
                self.clock.now = event.until
            for _ in range(3):
                record(dungeon.poll_replies())
            target = actor_id(dungeon.instance, row['boss_id'])
            self.assertEqual(dungeon.index, index)
            self.assertIsNotNone(dungeon.boss, (index, self.fixture.events[-5:]))
            boss = dungeon.boss
            self.assertEqual(boss['actor'], target)
            self.assertEqual(boss['hp'][1], int(definitions[str(row['template_id'])]['nMAX_HP']))
            skills = self.session.active[0]
            with (patch.object(skills, 'clock', self.clock),
                  patch.object(skills.entry_skills, 'clock', self.clock),
                  patch.object(self.session.fashion_summons, 'clock', self.clock)):
                for hit in range(180):
                    physical, _ = unit_position(boss, self.clock())
                    self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                    record(dungeon.poll_replies())
                    if self.store.state.powers[0][0] <= 0:
                        dead = list(dungeon.context['dead'])
                        self.assertIsNotNone(dungeon.dead_at)
                        self.clock.now = dungeon.dead_at
                        self.assertIn(0x53d, map(fixture.op, record(dungeon.poll_replies())))
                        self.assertEqual(dungeon.context['dead'], dead)
                        boss = dungeon.boss
                        physical, _ = unit_position(boss, self.clock())
                        self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                    casts += 1
                    raw = request(ROOTS[13], 20000 + casts, target, actor=actor)
                    record(self.session.handle_request(0x172, raw))
                    self.assertTrue(skills.entry_skills.last_result['accepted'],
                                    (index, hit, skills.entry_skills.last_result))
                    for _ in range(14):
                        self.clock.now += .1
                        physical, _ = unit_position(boss, self.clock())
                        self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                        record(dungeon.accepted(skills.poll_replies()))
                        if boss['hp'][0] == 0:
                            break
                        record(dungeon.poll_replies())
                    if boss['hp'][0] == 0:
                        break
                    self.clock.now += 1
                self.assertEqual(boss['hp'][0], 0, (index, casts, boss['hp']))
                self.assertIn(target, killed)
                snapshot = copy.deepcopy(self.store.state)
                self.session.handle_request(0x172, raw)
                self.assertEqual(self.store.state.story_opening, snapshot.story_opening)
                self.assertEqual(self.store.state.travel['instance']['dead'], snapshot.travel['instance']['dead'])
            print('WANXIANG_SWORD_CHECKPOINT_COMBAT=' + json.dumps(dict(defeated=index + 1, casts=casts,
                player_deaths=len(player_deaths), hp=self.store.state.powers[0]), ensure_ascii=False), flush=True)
        self.assertEqual(len(killed), 29)
        self.assertEqual(self.store.state.wallets, checkpoint.wallets)
        self.assertEqual(self.store.state.actor_experience, checkpoint.actor_experience)
        self.assertEqual(self.store.state.items, checkpoint.items)
        self.assertEqual(self.store.state.equipped, checkpoint.equipped)
        self.assertIn(build_generic_event(0, 17007, 23085), record(dungeon.poll_replies()))
        self.assertEqual(event.until, self.clock() + 12)
        waits.append(12)
        self.clock.now = event.until - .001
        self.assertFalse(record(dungeon.poll_replies()))
        self.assertNotIn('387', self.store.state.achievements['counters'])
        self.clock.now = event.until
        self.assertIn(build_generic_event(0, 17007, 23228), dungeon.poll_replies())
        self.assertEqual(self.store.state.story_opening['bits'], 30)
        cold(10010)
        enter()
        dungeon = self.session.dungeon
        seller = self.meet(9752)
        self.assertIn(build_npc_talk_response(seller, [2010455000], npc_type=1),
                      self.send(0xcdc, struct.pack('>Q', seller)))
        # 原赠剑领取事务失败后，保持当前任务与资产，允许原地即时重试。
        before = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('sword checkpoint claim save failed')):
            self.assertIn(build_npc_function_response(seller, 2010455001, error=-1),
                          function(seller, 2010455001))
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertIn(build_npc_function_response(seller, 2010455001, error=0),
                      function(seller, 2010455001))
        self.assertEqual((self.store.state.story_opening['bits'], dungeon.context['phase']), (31, 'complete'))
        self.assertEqual(self.store.state.wallets['bound_silver'], before.wallets['bound_silver'] + 2600)
        self.assertEqual(self.store.state.wallets['xiuwei'], before.wallets.get('xiuwei', 0) + 1000)
        self.assertEqual(self.store.state.achievements['counters'].get('387'), 1)
        saved = self.store.path.read_bytes()
        function(seller, 2010455001)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.load(10010)
        before = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('sword checkpoint parent save failed')):
            self.submit(5416, -1)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.submit(5416)
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (5663, 0))
        self.assertEqual(self.store.state.wallets['bound_silver'], before.wallets['bound_silver'] + REWARDS[5416]['silver'])
        self.assertEqual(self.store.state.wallets['xiuwei'], before.wallets['xiuwei'] + REWARDS[5416]['xiuwei'])
        self.assertEqual(self.store.state.actor_experience['current'], 178 + REWARDS[5416]['experience'])
        self.assertEqual(self.store.state.items, checkpoint.items)
        self.assertEqual(self.store.state.equipped, checkpoint.equipped)
        saved = self.store.path.read_bytes()
        self.submit(5416, -1)
        self.assertEqual(self.store.path.read_bytes(), saved)
        cold(10010)
        self.assertEqual(self.session.npcs.map_id, 10010)
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertEqual(waits, [36, 12, 12, 12])
        print('WANXIANG_SWORD_CHECKPOINT_EVIDENCE=' + json.dumps(dict(checkpoint=True, fresh=False,
            start_quest=5416, start_bits=0, initial_experience=experience, defeated=len(killed), casts=casts,
            player_deaths=len(player_deaths), cold_relogins=cold_relogins, original_waits=waits,
            quest=5663, bits=0, map_id=10010, level=self.session.role['level'],
            experience=self.store.state.actor_experience['current'], wallets=self.store.state.wallets,
            hp=self.store.state.powers[0], mp=self.store.state.powers[1]), ensure_ascii=False), flush=True)

    def test_checkpoint_5663_forest_escort_and_parent5407_to_5601(self):
        import actor_experience_state
        from gm_online_level import xp_thresholds
        from identity_fishing_waters import catalog
        from intro_protocol import build_generic_event
        from native_dungeon_runtime import POLICY
        from native_purchase_store import Offer
        from native_travel_catalog import tables, transfer_location
        from story_opening import HANGZHOU, PAID, REWARDS, SCHOOL_PATHS, SCHOOL_TARGETS, active_story_groups, school_counts
        from story_skill_rewards import grant

        # 重建第四批5663/0、原奖励及实测HP75；不是fresh或原Store，不再重打买剑29敌。
        original = HANGZHOU['5660']
        grounds = {(x, y, layer): original['approaches'][str(slot)][0][2]
                   for slot, _, x, y, layer in original['combat_points']}
        gate, = catalog().regions(10010, 80061)
        last_sample = (0, 0, 0, 1000)

        def sample(x, y, layer=0, *, z=None):
            nonlocal last_sample
            if z is None:
                z = gate['z'] if self.session.npcs.map_id == 10753 else 1000
            last_sample = x, y, layer, z
            self.assertTrue(self.terrain.receive(dict(self.terrain.context, kind='npc_player_sample',
                position=[int(x), int(y), int(z / 2), layer], physical_position=[x, y, z], z_factor=2)))

        def height_reply(message):
            if message['type'] != 'npc_height_query':
                return
            query = message['payload']
            points = []
            for point in query['points']:
                z = grounds.get((point['x'], point['y'], point['layer']), gate['z']) if query['map_id'] == 10753 else 1000
                points.append(dict(point, ok=True, wire_z=int(z / 2), physical_z=z, z_factor=2))
            self.assertTrue(self.terrain.receive(dict(query, kind='npc_height_result', points=points)))

        self.sample, self.bridge_reply = sample, height_reply
        self.session.close()
        (self.fixture.root / 'offline_world_mob_rules.json').write_text(json.dumps(
            dict(version=1, enabled=True, policy=POLICY, spawns='original-fixed-auto')), encoding='utf-8')
        self.fresh_session()
        self.select_and_load(10001)
        actor = self.session.role['actor_id']
        path = SCHOOL_PATHS[13]
        prefix = path[:path.index(5663)]
        state = copy.deepcopy(self.store.state)
        state.story_opening.update(quest=5663, bits=0, route=13, receipt=[
            f"{'d' * 32}.{qid:064x}" for qid in prefix if qid in PAID])
        definitions = json.loads((HERE / 'jiuhua_story_npcs.json').read_text('utf-8'))
        experience = sum(count * int(definitions[str(tid)]['nExperience'])
                         for tid, count in ((20101023, 2), (20101024, 8)))
        thresholds = xp_thresholds()
        level, remaining = 1, experience
        for qid in prefix:
            if qid not in REWARDS:
                continue
            reward = REWARDS[qid]
            grant(state, qid, 13, level)
            experience += reward['experience']
            remaining += reward['experience']
            while remaining >= thresholds[13, level]:
                remaining -= thresholds[13, level]
                level += 1
            for wallet, amount in (('bound_silver', reward['silver']), ('xiuwei', reward.get('xiuwei', 0))):
                if amount:
                    state.wallets[wallet] = state.wallets.get(wallet, 0) + amount
            for good in reward['goods']:
                if good['career'] not in (None, 13) or good['kind'] == 'skill':
                    continue
                offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                self.store._offer(offer)
                self.store._deliver(state, offer, 1)
        state.wallets['bound_silver'] += 2600
        state.wallets['xiuwei'] += 1000
        state.achievements['counters'].update({'21113': 1, '387': 1})
        self.assertEqual((experience, level, remaining), (5528, 3, 1528))
        actor_experience_state.credit(state, self.session.role, experience)
        self.session.experience.commit(state, 'story', f"{'d' * 32}.{5416:064x}")
        state = copy.deepcopy(self.store.state)
        self.assertEqual((state.powers[0][1], state.powers[1][1]), (616, 540))
        state.powers[0] = (75, 616)
        self.store._commit(state)
        self.assertIn(0x3fd, map(fixture.op, self.session.travel.story_transfer(
            1031, transfer_location(tables()[1][1031]))))
        self.load(10010)
        completed, cold_relogins = [], 0

        def cold():
            nonlocal cold_relogins
            before = copy.deepcopy(self.store.state)
            self.session.close()
            self.fresh_session()
            self.select_and_load(10010)
            self.assertEqual(self.session.role['actor_id'], actor)
            self.assertEqual(self.session.role['level'], before.actor_experience['level'])
            saved = self.persisted()
            for field in ('story_opening', 'wallets', 'actor_experience', 'items', 'equipped', 'powers', 'skill_books'):
                self.assertEqual(getattr(self.store.state, field), getattr(before, field), field)
                self.assertEqual(getattr(saved, field), getattr(before, field), field)
            self.assertIsNone(self.store.state.travel['instance'])
            self.session.world_mobs.clock = self.clock
            cold_relogins += 1

        def earned(state):
            value = state.actor_experience
            return value['current'] + sum(thresholds[13, lv] for lv in range(1, value['level']))

        def commit(qid, following):
            before = copy.deepcopy(self.store.state)
            self.submit(qid)
            self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (following, 0))
            reward = REWARDS.get(qid)
            self.assertEqual(earned(self.store.state) - earned(before), reward['experience'] if reward else 0)
            for wallet, key in (('bound_silver', 'silver'), ('xiuwei', 'xiuwei')):
                self.assertEqual(self.store.state.wallets.get(wallet, 0) - before.wallets.get(wallet, 0),
                                 reward.get(key, 0) if reward else 0)
            saved = self.store.path.read_bytes()
            self.submit(qid, -1)
            self.assertEqual(self.store.path.read_bytes(), saved)
            completed.append(qid)

        cold()
        checkpoint = copy.deepcopy(self.store.state)
        self.assertEqual((checkpoint.wallets['bound_silver'], checkpoint.wallets['xiuwei']), (1006450, 1500))
        self.assertEqual((checkpoint.powers[0], checkpoint.powers[1]), ((75, 616), (540, 540)))
        self.submit(5663, -1)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(5663, 1, 9848)))
        commit(5663, 5664)
        area, = catalog().regions(10010, 80018)
        self.sample(area['x'], area['y'], 1)
        self.session.calendar.force_quick.story.poll()
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.submit(5664, -1)
        self.sample(area['x'], area['y'])
        self.session.calendar.force_quick.story.poll()
        commit(5664, 5461)
        commit(5461, 5613)
        self.submit(5613, -1)
        mobs, skills = self.session.world_mobs, self.session.active[0]
        public_deaths, counts, public_casts = {}, Counter(), 0
        public_before = copy.deepcopy(self.store.state)
        self.assertTrue(mobs.active())
        mobs.poll_replies()
        active = active_story_groups(self.store.state.story_opening, 10010)

        def public_record():
            for target, mob in mobs.state['mobs'].items():
                if mob['template_id'] not in (20104006, 20104007) or mob['alive']:
                    continue
                token = f"{mobs.scene}:{target}:{mob['generation']}"
                if token in public_deaths:
                    continue
                self.assertEqual(mob['hp'][0], 0)
                self.assertIn(token, mobs.state['deaths'])
                public_deaths[token] = mob['template_id']
                counts[mob['template_id']] += 1
            self.assertEqual(school_counts(5613, self.store.state.story_opening['bits']),
                             [min(9, counts[20104006]), min(9, counts[20104007])])

        with (patch.object(skills, 'clock', self.clock), patch.object(skills.entry_skills, 'clock', self.clock),
              patch.object(self.session.fashion_summons, 'clock', self.clock)):
            for local, objective in enumerate(SCHOOL_TARGETS[5613]):
                points = [p for p in mobs.points.values() if p['point_id'] in active and p['template_id'] == objective['target']]
                self.assertGreaterEqual(len(points), objective['second'])
                for point in points:
                    if school_counts(5613, self.store.state.story_opening['bits'])[local] == objective['second']:
                        break
                    self.clock.now += 3
                    self.sample(point['x'] - 40, point['y'], point['layer'])
                    for _ in range(3):
                        mobs.poll_replies()
                    entry = mobs.entries[str(point['point_id'])]
                    target = entry['actor']
                    if not entry['alive']:
                        continue
                    self.assertIn(target, mobs.visible)
                    self.assertEqual(entry['hp'][1], int(definitions[str(point['template_id'])]['nMAX_HP']))
                    for _ in range(80):
                        mob = mobs.state['mobs'][target]
                        x, y, z, layer = mob['physical_position']
                        self.sample(x - 40, y, layer, z=z)
                        public_casts += 1
                        raw = request(ROOTS[13], 40000 + public_casts, target, actor=actor)
                        self.session.handle_request(0x172, raw)
                        public_record()
                        for _ in range(14):
                            self.clock.now += .1
                            self.sample(x - 40, y, layer, z=z)
                            mobs.accepted(skills.poll_replies())
                            public_record()
                            mobs.poll_replies()
                            public_record()
                        if not mobs.state['mobs'][target]['alive']:
                            break
                        self.clock.now += 1
                    self.assertFalse(mobs.state['mobs'][target]['alive'], (point, skills.entry_skills.last_result))
                    self.session.world_experience.settle()
                self.assertEqual(school_counts(5613, self.store.state.story_opening['bits'])[local], objective['second'])
        world_experience = sum(int(definitions[str(tid)]['nExperience']) for tid in public_deaths.values())
        self.assertEqual(earned(self.store.state) - earned(public_before), world_experience)
        self.assertFalse(self.store.state.world_experience['pending'])
        commit(5613, 5618)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(5618, 2, 54)))
        commit(5618, 5660)
        cold()
        self.submit(5660, -1)
        self.sample(gate['x'], gate['y'], 1)
        self.assertNotIn(0x3fd, map(fixture.op, self.session.calendar.force_quick.story.poll()))
        self.sample(0, 0)
        self.assertNotIn(0x3fd, map(fixture.op, self.session.calendar.force_quick.story.poll()))
        self.sample(gate['x'], gate['y'])
        self.assertIn(0x3fd, map(fixture.op, self.session.calendar.force_quick.story.poll()))
        self.assertEqual(self.store.state.travel['instance']['plane_id'], 503354)
        self.load(10753)
        dungeon = self.session.dungeon
        event = dungeon.hangzhou_battle
        self.assertEqual([(r['boss_id'], r['template_id'], r['position']['x'], r['position']['y'],
                           r['position']['layer']) for r in dungeon.rows], [tuple(p) for p in original['combat_points']])
        self.assertEqual([r['template_id'] for r in dungeon.rows], [20104528] * 37 + [20104530])
        self.assertFalse(dungeon.poll_replies())
        self.meet(9802)
        self.meet(9839)
        battle_before = copy.deepcopy(self.store.state)
        killed, player_deaths, revives, private_casts, waits = [], 0, 0, 0, []

        def record(packets):
            nonlocal player_deaths, revives
            for packet in packets:
                if fixture.op(packet) == 0x53d:
                    revives += 1
                if fixture.op(packet) != 0x533:
                    continue
                target = int.from_bytes(packet[16:24], 'big')
                if target == actor:
                    player_deaths += 1
                    continue
                self.assertNotIn(target, killed)
                self.assertEqual(dungeon.context['hp'][str(target)][0], 0)
                killed.append(target)
            self.assertCountEqual(dungeon.context['dead'], killed)
            self.assertEqual(self.store.state.story_opening['bits'], len(killed))
            self.assertEqual(dungeon.context['phase'], 'active')
            return packets

        def listen(step, lines):
            for duration, cues in lines:
                packets = record(dungeon.poll_replies())
                for cue in cues:
                    self.assertIn(build_generic_event(0, 17004, cue), packets)
                self.assertEqual(event.until, self.clock() + duration)
                waits.append((step, duration))
                if duration:
                    self.clock.now = event.until - .001
                    x, y, layer, z = last_sample
                    self.sample(x, y, layer, z=z)
                    self.assertFalse(record(dungeon.poll_replies()))
                self.clock.now = event.until
                x, y, layer, z = last_sample
                self.sample(x, y, layer, z=z)
            packets = dungeon.poll_replies()
            if step == 38:
                self.assertIn(0x3fd, map(fixture.op, packets))
                return packets
            return record(packets)

        speeches = {0: ((9, (29525,)), (15, (28305, 28311, 28269)), (14, (29971, 6469))),
                    9: ((4, (3545,)), (6, (5760,))), 31: ((19, (29929, 30059)), (0, (29971,)))}
        skills = self.session.active[0]
        with (patch.object(skills, 'clock', self.clock), patch.object(skills.entry_skills, 'clock', self.clock),
              patch.object(self.session.fashion_summons, 'clock', self.clock)):
            for index, row in enumerate(dungeon.rows):
                point = row['position']
                route = event.routes[str(row['boss_id'])]
                self.clock.now += 4
                self.sample(point['x'] + (4500 if index == 0 else -40), point['y'], point['layer'], z=route[0][2])
                if index in speeches:
                    listen(index, speeches[index])
                for _ in range(3):
                    record(dungeon.poll_replies())
                target = actor_id(dungeon.instance, row['boss_id'])
                self.assertEqual(dungeon.index, index)
                self.assertIsNotNone(dungeon.boss, (index, self.fixture.events[-5:]))
                boss = dungeon.boss
                self.assertEqual(boss['actor'], target)
                self.assertEqual(boss['hp'][1], int(definitions[str(row['template_id'])]['nMAX_HP']))
                if index == 0:
                    for _ in route:
                        self.assertIsNotNone(boss['step'])
                        self.clock.now = boss['step']['end_at']
                        x, y, layer, z = last_sample
                        self.sample(x, y, layer, z=z)
                        record(dungeon.poll_replies())
                    self.assertEqual(boss['physical'][:3], tuple(route[-1][:3]))
                    self.assertEqual(self.store.state.story_opening['bits'], 0)
                for hit in range(240):
                    physical, _ = unit_position(boss, self.clock())
                    self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                    record(dungeon.poll_replies())
                    boss = dungeon.boss
                    if self.store.state.powers[0][0] <= 0:
                        dead = list(dungeon.context['dead'])
                        self.assertIsNotNone(dungeon.dead_at)
                        self.clock.now = dungeon.dead_at
                        self.assertIn(0x53d, map(fixture.op, record(dungeon.poll_replies())))
                        self.assertEqual(dungeon.context['dead'], dead)
                        self.assertEqual(self.store.state.powers[0][0], self.store.state.powers[0][1])
                        boss = dungeon.boss
                        physical, _ = unit_position(boss, self.clock())
                        self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                    private_casts += 1
                    raw = request(ROOTS[13], 50000 + private_casts, target, actor=actor)
                    record(self.session.handle_request(0x172, raw))
                    self.assertTrue(skills.entry_skills.last_result['accepted'], (index, hit, skills.entry_skills.last_result))
                    for _ in range(14):
                        self.clock.now += .1
                        physical, _ = unit_position(boss, self.clock())
                        self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                        record(dungeon.accepted(skills.poll_replies()))
                        if boss['hp'][0] == 0:
                            break
                        record(dungeon.poll_replies())
                    if boss['hp'][0] == 0:
                        break
                    self.clock.now += 1
                self.assertEqual(boss['hp'][0], 0, (index, private_casts, boss['hp']))
                self.assertIn(target, killed)
                saved_bits = self.store.state.story_opening['bits']
                self.session.handle_request(0x172, raw)
                self.assertEqual(self.store.state.story_opening['bits'], saved_bits)
                print('WANXIANG_ESCORT_COMBAT=' + json.dumps(dict(defeated=index + 1, public_casts=public_casts,
                    private_casts=private_casts, player_deaths=player_deaths, revives=revives), ensure_ascii=False), flush=True)
        self.assertEqual(len(killed), 38)
        self.assertEqual(player_deaths, revives)
        self.assertEqual(self.store.state.wallets, battle_before.wallets)
        self.assertEqual(self.store.state.actor_experience, battle_before.actor_experience)
        self.assertEqual(self.store.state.items, battle_before.items)
        self.clock.now += 60
        self.sample(gate['x'], gate['y'])
        record(dungeon.poll_replies())
        self.assertEqual(self.store.state.achievements['counters']['387'], 1)
        self.submit(5660, -1)
        self.meet(9802)
        listen(38, ((31, (29553,)), (3, (21926,))))
        self.load(10010)
        self.assertEqual(self.store.state.story_opening['bits'], 39)
        self.assertEqual(self.store.state.achievements['counters']['387'], 2)
        commit(5660, 5407)
        before = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('escort parent save failed')):
            self.submit(5407, -1)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        commit(5407, 5601)
        self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == 2002009),
                         sum(item.count for item in before.items if item.template_id == 2002009) + 5)
        self.assertEqual(self.store.state.equipped, checkpoint.equipped)
        cold()
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (5601, 0))
        self.assertEqual(waits, [(0, 9), (0, 15), (0, 14), (9, 4), (9, 6), (31, 19), (31, 0), (38, 31), (38, 3)])
        print('WANXIANG_ESCORT_CHECKPOINT_EVIDENCE=' + json.dumps(dict(checkpoint=True, fresh=False,
            start_quest=5663, start_bits=0, start_hp=checkpoint.powers[0], completed=completed,
            public_defeated=len(public_deaths), public_casts=public_casts, world_experience=world_experience,
            private_defeated=len(killed), private_casts=private_casts, player_deaths=player_deaths, revives=revives,
            original_waits=waits, first_original_route_legs=len(original['approaches'][str(original['combat_points'][0][0])]),
            cold_relogins=cold_relogins, quest=5601, bits=0, map_id=self.session.npcs.map_id,
            level=self.session.role['level'], experience=self.store.state.actor_experience['current'],
            bound_silver=self.store.state.wallets['bound_silver'], xiuwei=self.store.state.wallets['xiuwei'],
            hp=self.store.state.powers[0], mp=self.store.state.powers[1]), ensure_ascii=False), flush=True)

    def test_checkpoint_5601_land_temple_parent5409_to_5421(self):
        import actor_experience_state
        import math
        from gm_online_level import xp_thresholds
        from native_purchase_store import Offer
        from native_travel_catalog import tables, transfer_location
        from story_opening import HANGZHOU, PAID, REWARDS, SCHOOL_PATHS
        from story_skill_rewards import grant

        # 重建已验5601/0及HP61；不是fresh或原Store，不重打护镖38敌和旧前缀。
        original = HANGZHOU['5409']
        ground = original['escape_routes']['54'][0][2]
        grounds = {(x, y, layer): original['approaches'][str(slot)][0][2]
                   for slot, _, x, y, layer in original['combat_points'] if str(slot) in original['approaches']}
        last_sample = (0, 0, 0, 1000)

        def sample(x, y, layer=0, *, z=None):
            nonlocal last_sample
            if z is None:
                z = ground if self.session.npcs.map_id == 10700 else 1000
            last_sample = x, y, layer, z
            self.assertTrue(self.terrain.receive(dict(self.terrain.context, kind='npc_player_sample',
                position=[int(x), int(y), int(z / 2), layer], physical_position=[x, y, z], z_factor=2)))

        def height_reply(message):
            if message['type'] != 'npc_height_query':
                return
            query = message['payload']
            points = []
            for point in query['points']:
                z = grounds.get((point['x'], point['y'], point['layer']), ground) if query['map_id'] == 10700 else 1000
                points.append(dict(point, ok=True, wire_z=int(z / 2), physical_z=z, z_factor=2))
            self.assertTrue(self.terrain.receive(dict(query, kind='npc_height_result', points=points)))

        self.sample, self.bridge_reply = sample, height_reply
        self.session.close()
        self.fresh_session()
        self.select_and_load(10001)
        actor = self.session.role['actor_id']
        path = SCHOOL_PATHS[13]
        prefix = path[:path.index(5601)]
        state = copy.deepcopy(self.store.state)
        state.story_opening.update(quest=5601, bits=0, route=13, receipt=[
            f"{'e' * 32}.{qid:064x}" for qid in prefix if qid in PAID])
        definitions = json.loads((HERE / 'jiuhua_story_npcs.json').read_text('utf-8'))
        experience = sum(count * int(definitions[str(tid)]['nExperience'])
                         for tid, count in ((20101023, 2), (20101024, 8)))
        thresholds = xp_thresholds()
        level, remaining = 1, experience
        for qid in prefix:
            if qid == 5613:
                world_xp = sum(9 * int(definitions[str(tid)]['nExperience']) for tid in (20104006, 20104007))
                experience += world_xp
                remaining += world_xp
            if qid not in REWARDS:
                continue
            reward = REWARDS[qid]
            grant(state, qid, 13, level)
            experience += reward['experience']
            remaining += reward['experience']
            while remaining >= thresholds[13, level]:
                remaining -= thresholds[13, level]
                level += 1
            for wallet, amount in (('bound_silver', reward['silver']), ('xiuwei', reward.get('xiuwei', 0))):
                if amount:
                    state.wallets[wallet] = state.wallets.get(wallet, 0) + amount
            for good in reward['goods']:
                if good['career'] not in (None, 13) or good['kind'] == 'skill':
                    continue
                offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                self.store._offer(offer)
                self.store._deliver(state, offer, 1)
        state.wallets['bound_silver'] += 2600
        state.wallets['xiuwei'] += 1000
        state.achievements['counters'].update({'21113': 1, '387': 2})
        self.assertEqual((experience, level, remaining), (8276, 3, 4276))
        actor_experience_state.credit(state, self.session.role, experience)
        self.session.experience.commit(state, 'story', f"{'e' * 32}.{5407:064x}")
        state = copy.deepcopy(self.store.state)
        self.assertEqual((state.powers[0][1], state.powers[1][1]), (616, 540))
        state.powers[0] = (61, 616)
        self.store._commit(state)
        self.assertIn(0x3fd, map(fixture.op, self.session.travel.story_transfer(
            1031, transfer_location(tables()[1][1031]))))
        self.load(10010)
        completed, cold_relogins = [], 0

        def cold():
            nonlocal cold_relogins
            before = copy.deepcopy(self.store.state)
            profile = copy.deepcopy(self.session.profile)
            self.session.close()
            self.fresh_session()
            self.select_and_load(10010)
            self.assertEqual(self.session.role['actor_id'], actor)
            self.assertEqual(self.session.role['level'], before.actor_experience['level'])
            saved = self.persisted()
            for field in ('story_opening', 'wallets', 'actor_experience', 'items', 'equipped', 'powers', 'skill_books'):
                self.assertEqual(getattr(self.store.state, field), getattr(before, field), field)
                self.assertEqual(getattr(saved, field), getattr(before, field), field)
            self.assertIsNone(self.store.state.travel['instance'])
            for field in ('skills', 'fight', 'powers'):
                self.assertEqual(self.session.profile[field], profile[field], field)
            cold_relogins += 1

        def earned(state):
            value = state.actor_experience
            return value['current'] + sum(thresholds[13, lv] for lv in range(1, value['level']))

        def commit(qid, following):
            before = copy.deepcopy(self.store.state)
            self.submit(qid)
            self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (following, 0))
            reward = REWARDS.get(qid)
            self.assertEqual(earned(self.store.state) - earned(before), reward['experience'] if reward else 0)
            for wallet, key in (('bound_silver', 'silver'), ('xiuwei', 'xiuwei')):
                self.assertEqual(self.store.state.wallets.get(wallet, 0) - before.wallets.get(wallet, 0),
                                 reward.get(key, 0) if reward else 0)
            saved = self.store.path.read_bytes()
            self.submit(qid, -1)
            self.assertEqual(self.store.path.read_bytes(), saved)
            completed.append(qid)

        cold()
        checkpoint = copy.deepcopy(self.store.state)
        self.assertEqual((checkpoint.wallets['bound_silver'], checkpoint.wallets['xiuwei']), (1009820, 2000))
        self.assertEqual((checkpoint.powers[0], checkpoint.powers[1]), ((61, 616), (540, 540)))
        self.submit(5601, -1)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(5601, 0, 55)))
        commit(5601, 5408)
        commit(5408, 5409)
        self.submit(5409, -1)

        def enter():
            guide = self.meet(56)
            self.assertNotIn(0x3fd, map(fixture.op, self.session.calendar.force_quick.story.poll()))
            self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', guide, 1010401101, 0))))
            self.assertEqual(self.store.state.travel['instance']['plane_id'], 503301)
            self.load(10700)
            return self.session.dungeon.hangzhou_battle

        event = enter()
        dungeon = self.session.dungeon
        rows = list(dungeon.rows)
        self.assertEqual([(r['boss_id'], r['template_id'], r['position']['x'], r['position']['y'],
                           r['position']['layer']) for r in rows], [tuple(p) for p in original['combat_points']])
        self.assertEqual([dict(Counter(r['template_id'] for r in rows[a:b])) for a, b in ((0, 15), (15, 21), (21, 30), (30, 31))],
            [{20104002: 5, 20104003: 4, 20104053: 2, 20104055: 4}, {20104056: 4, 20104006: 2},
             {20104001: 5, 20104056: 2, 20104053: 2}, {20104005: 1}])
        battle_before = copy.deepcopy(self.store.state)
        killed, segment_killed, player_deaths, revives, casts, waits = [], [], 0, 0, 0, []

        def record(packets):
            nonlocal player_deaths, revives
            for packet in packets:
                if fixture.op(packet) == 0x53d:
                    revives += 1
                if fixture.op(packet) != 0x533:
                    continue
                target = int.from_bytes(packet[16:24], 'big')
                if target == actor:
                    player_deaths += 1
                    continue
                self.assertNotIn(target, killed)
                self.assertEqual(dungeon.context['hp'][str(target)][0], 0)
                killed.append(target)
                segment_killed.append(target)
            self.assertCountEqual(dungeon.context['dead'], segment_killed)
            self.assertEqual(dungeon.context['phase'], 'complete' if event.step == 36 else 'active')
            return packets

        def stand(slot, layer=0):
            world = self.session.npcs
            point = world.points[str(slot)]
            self.clock.now += 3
            self.sample(point['x'], point['y'], layer)
            for _ in range(3):
                world.poll_replies()
            if layer == point['layer']:
                self.assertIn(point['actor'], world.visible)

        def refresh():
            x, y, layer, z = last_sample
            self.sample(x, y, layer, z=z)

        def listen(step):
            packets = record(dungeon.poll_replies())
            all_packets = list(packets)
            walk_started = None
            for duration, cue in event.speeches[step]:
                speaker = self.session.npcs.points['9916']['actor'] if cue in (27859, 27996, 27871) else actor if cue == 26734 else 0
                self.assertIn(event.cue(cue, speaker), packets)
                self.assertEqual(event.next_line, self.clock() + duration)
                waits.append((step, duration, cue))
                deadline = event.next_line
                if duration:
                    self.clock.now = deadline - .001
                    refresh()
                    if step == 23 and walk_started is None:
                        walk_started = self.clock()
                    all_packets.extend(record(dungeon.poll_replies()))
                    self.assertEqual(event.step, step)
                    self.assertEqual(event.next_line, deadline)
                self.clock.now = deadline
                refresh()
                packets = record(dungeon.poll_replies())
                all_packets.extend(packets)
            if step == 23:
                self.assertEqual(event.step, 23)
                self.assertEqual(sum(fixture.op(p) == 7 for p in all_packets), 6)
                for walk in event.merchants:
                    start, end, speed = original['escape_routes'][walk.slot]
                    self.assertEqual(walk.speed, speed)
                    self.assertEqual(walk.route, (start, end))
                    self.assertAlmostEqual(walk.arrival - walk_started, math.dist(start, end) / speed)
                    self.assertGreater(walk.arrival, self.clock())
                arrival = max(w.arrival for w in event.merchants)
                self.clock.now = arrival - .001
                refresh()
                all_packets.extend(record(dungeon.poll_replies()))
                self.assertEqual(event.step, 23)
                self.clock.now = arrival
                refresh()
                all_packets.extend(record(dungeon.poll_replies()))
                self.assertTrue(all(w.arrived for w in event.merchants))
            self.assertEqual(event.step, step + 1)
            return all_packets

        stand(65, 1)
        record(dungeon.poll_replies())
        self.assertFalse(event.next_line)
        self.assertEqual(event.step, 0)
        stand(65)
        listen(0)
        skills = self.session.active[0]
        for index, row in enumerate(rows):
            if index == 15:
                stand(54, 1)
                record(dungeon.poll_replies())
                self.assertFalse(event.next_line)
                self.assertEqual(event.step, 16)
                stand(54)
                listen(16)
            if index == 21:
                self.assertEqual(event.step, 23)
                self.submit(5409, -1)
                cold()
                event = enter()
                dungeon, skills = self.session.dungeon, self.session.active[0]
                self.assertEqual((event.step, dungeon.index), (23, 21))
                segment_killed.clear()
                stand(54)
                world = self.session.npcs
                self.assertTrue(all(world.points[w.slot]['actor'] in world.visible for w in event.merchants))
                listen(23)
            if index == 30:
                listen(33)
            point = row['position']
            route = original['approaches'].get(str(row['boss_id']))
            self.clock.now += 4
            self.sample(point['x'] - 40, point['y'], point['layer'], z=route[0][2] if route else ground)
            for _ in range(3):
                record(dungeon.poll_replies())
            target = actor_id(dungeon.instance, row['boss_id'])
            self.assertEqual(dungeon.index, index)
            self.assertIsNotNone(dungeon.boss, (index, self.fixture.events[-5:]))
            boss = dungeon.boss
            self.assertEqual(boss['actor'], target)
            self.assertEqual(boss['hp'][1], int(definitions[str(row['template_id'])]['nMAX_HP']))
            with (patch.object(skills, 'clock', self.clock), patch.object(skills.entry_skills, 'clock', self.clock),
                  patch.object(self.session.fashion_summons, 'clock', self.clock)):
                for hit in range(240):
                    boss = dungeon.boss
                    physical, _ = unit_position(boss, self.clock())
                    self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                    record(dungeon.poll_replies())
                    boss = dungeon.boss
                    if self.store.state.powers[0][0] <= 0:
                        dead, step = list(dungeon.context['dead']), event.step
                        self.assertIsNotNone(dungeon.dead_at)
                        self.clock.now = dungeon.dead_at
                        self.assertIn(0x53d, map(fixture.op, record(dungeon.poll_replies())))
                        self.assertEqual(dungeon.context['dead'], dead)
                        self.assertEqual(event.step, step)
                        self.assertEqual(self.store.state.powers[0][0], self.store.state.powers[0][1])
                        boss = dungeon.boss
                        physical, _ = unit_position(boss, self.clock())
                        self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                    casts += 1
                    raw = request(ROOTS[13], 60000 + casts, target, actor=actor)
                    record(self.session.handle_request(0x172, raw))
                    self.assertTrue(skills.entry_skills.last_result['accepted'], (index, hit, skills.entry_skills.last_result))
                    for _ in range(14):
                        self.clock.now += .1
                        physical, _ = unit_position(boss, self.clock())
                        self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                        record(dungeon.accepted(skills.poll_replies()))
                        if boss['hp'][0] == 0:
                            break
                        record(dungeon.poll_replies())
                        if self.store.state.powers[0][0] <= 0:
                            break
                        boss = dungeon.boss
                    if boss['hp'][0] == 0:
                        break
                    self.clock.now += 1
            self.assertEqual(boss['hp'][0], 0, (index, casts, boss['hp']))
            self.assertIn(target, killed)
            self.assertEqual(event.step, event.combat_steps[index] + 1)
            saved_bits = event.step
            record(self.session.handle_request(0x172, raw))
            self.assertEqual(event.step, saved_bits)
            print('WANXIANG_LAND_TEMPLE_COMBAT=' + json.dumps(dict(defeated=index + 1, casts=casts,
                player_deaths=player_deaths, revives=revives), ensure_ascii=False), flush=True)
        self.assertEqual(len(killed), 31)
        self.assertEqual(player_deaths, revives)
        for field in ('wallets', 'actor_experience', 'items', 'equipped', 'skill_books'):
            self.assertEqual(getattr(self.store.state, field), getattr(battle_before, field), field)
        stand(9916)
        listen(35)
        self.assertEqual(event.step, 36)
        self.assertEqual(dungeon.context['phase'], 'complete')
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.load(10010)
        before = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('land temple parent save failed')):
            self.submit(5409, -1)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        commit(5409, 5421)
        self.assertEqual(sum(item.template_id == 6004003 for item in self.store.state.items),
                         sum(item.template_id == 6004003 for item in before.items) + 1)
        self.assertEqual(self.store.state.equipped, checkpoint.equipped)
        self.assertEqual((self.session.role['level'], self.store.state.actor_experience['current']), (4, 626))
        for index in (0, 1):
            current, maximum = self.store.state.powers[index]
            previous, previous_max = before.powers[index]
            self.assertEqual(maximum, self.session.profile['powers'][index])
            self.assertLessEqual(abs(current - previous * maximum / previous_max), .5)
        cold()
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (5421, 0))
        self.assertEqual(waits, [(0, 2, 186958), (0, 3, 15295), (0, 4, 27889), (0, 0, 13037),
            (16, 2, 23805), (16, 2, 27892), (16, 5, 23812), (16, 0, 13038),
            (23, 2, 27984), (23, 5, 26734), (23, 3, 24157), (23, 0, 13102),
            (33, 3, 24188), (33, 2, 24195), (33, 3, 27952), (33, 5, 24200), (33, 0, 13156),
            (35, 3, 25924), (35, 0, 20537), (35, 4, 27846), (35, 6, 27859), (35, 0, 27996),
            (35, 4, 27866), (35, 8, 27871), (35, 0, 20514), (35, 4, 27884)])
        print('WANXIANG_LAND_TEMPLE_CHECKPOINT_EVIDENCE=' + json.dumps(dict(checkpoint=True, fresh=False,
            start_quest=5601, start_bits=0, start_hp=checkpoint.powers[0], completed=completed,
            private_defeated=len(killed), casts=casts, player_deaths=player_deaths, revives=revives,
            original_waits=waits, merchant_routes=len(event.merchants), cold_relogins=cold_relogins,
            quest=5421, bits=0, map_id=self.session.npcs.map_id, level=self.session.role['level'],
            experience=self.store.state.actor_experience['current'], bound_silver=self.store.state.wallets['bound_silver'],
            xiuwei=self.store.state.wallets['xiuwei'], hp=self.store.state.powers[0], mp=self.store.state.powers[1]),
            ensure_ascii=False), flush=True)

    def test_checkpoint_5421_fenghe_bridge_parent5428_to_5605(self):
        import actor_experience_state
        from gm_online_level import xp_thresholds
        from native_purchase_store import Offer
        from native_travel_catalog import tables, transfer_location
        from story_opening import PAID, REWARDS, SCHOOL_PATHS
        from story_skill_rewards import grant

        # 重建已验5421/0及HP374；不是fresh或原Store，不重打土地庙31敌及旧前缀。
        self.session.close()
        self.fresh_session()
        self.select_and_load(10001)
        actor = self.session.role['actor_id']
        path = SCHOOL_PATHS[13]
        prefix = path[:path.index(5421)]
        state = copy.deepcopy(self.store.state)
        state.story_opening.update(quest=5421, bits=0, route=13, receipt=[
            f"{'f' * 32}.{qid:064x}" for qid in prefix if qid in PAID])
        definitions = json.loads((HERE / 'jiuhua_story_npcs.json').read_text('utf-8'))
        experience = sum(count * int(definitions[str(tid)]['nExperience'])
                         for tid, count in ((20101023, 2), (20101024, 8)))
        thresholds = xp_thresholds()
        level, remaining = 1, experience
        for qid in prefix:
            if qid == 5613:
                world_xp = sum(9 * int(definitions[str(tid)]['nExperience']) for tid in (20104006, 20104007))
                experience += world_xp
                remaining += world_xp
            if qid not in REWARDS:
                continue
            reward = REWARDS[qid]
            grant(state, qid, 13, level)
            experience += reward['experience']
            remaining += reward['experience']
            while remaining >= thresholds[13, level]:
                remaining -= thresholds[13, level]
                level += 1
            for wallet, amount in (('bound_silver', reward['silver']), ('xiuwei', reward.get('xiuwei', 0))):
                if amount:
                    state.wallets[wallet] = state.wallets.get(wallet, 0) + amount
            for good in reward['goods']:
                if good['career'] not in (None, 13) or good['kind'] == 'skill':
                    continue
                offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                self.store._offer(offer)
                self.store._deliver(state, offer, 1)
        state.wallets['bound_silver'] += 2600
        state.wallets['xiuwei'] += 1000
        state.achievements['counters'].update({'21113': 1, '387': 2})
        self.assertEqual((experience, level, remaining), (9626, 4, 626))
        actor_experience_state.credit(state, self.session.role, experience)
        self.session.experience.commit(state, 'story', f"{'f' * 32}.{5409:064x}")
        state = copy.deepcopy(self.store.state)
        self.assertEqual((state.powers[0][1], state.powers[1][1]), (763, 560))
        state.powers[0] = (374, 763)
        self.store._commit(state)
        self.assertIn(0x3fd, map(fixture.op, self.session.travel.story_transfer(
            1031, transfer_location(tables()[1][1031]))))
        self.load(10010)

        def cold():
            before = copy.deepcopy(self.store.state)
            profile = copy.deepcopy(self.session.profile)
            self.session.close()
            self.fresh_session()
            self.select_and_load(10010)
            self.assertEqual(self.session.role['actor_id'], actor)
            self.assertEqual(self.session.role['level'], before.actor_experience['level'])
            saved = self.persisted()
            for field in ('story_opening', 'wallets', 'actor_experience', 'items', 'equipped', 'powers', 'skill_books'):
                self.assertEqual(getattr(self.store.state, field), getattr(before, field), field)
                self.assertEqual(getattr(saved, field), getattr(before, field), field)
            self.assertIsNone(self.store.state.travel['instance'])
            for field in ('skills', 'fight', 'powers'):
                self.assertEqual(self.session.profile[field], profile[field], field)

        def earned(state):
            value = state.actor_experience
            return value['current'] + sum(thresholds[13, lv] for lv in range(1, value['level']))

        def commit(qid, following):
            before = copy.deepcopy(self.store.state)
            self.submit(qid)
            self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (following, 0))
            reward = REWARDS.get(qid)
            self.assertEqual(earned(self.store.state) - earned(before), reward['experience'] if reward else 0)
            for wallet, key in (('bound_silver', 'silver'), ('xiuwei', 'xiuwei')):
                self.assertEqual(self.store.state.wallets.get(wallet, 0) - before.wallets.get(wallet, 0),
                                 reward.get(key, 0) if reward else 0)
            saved = self.store.path.read_bytes()
            self.submit(qid, -1)
            self.assertEqual(self.store.path.read_bytes(), saved)

        state = self.store.state
        self.assertEqual((state.wallets['bound_silver'], state.wallets['xiuwei']), (1010500, 2000))
        self.assertEqual((state.powers[0], state.powers[1]), ((374, 763), (560, 560)))
        evidence = self._verify_fenghe_bridge(definitions, cold, commit)
        print('WANXIANG_FENGHE_CHECKPOINT_EVIDENCE=' + json.dumps(
            dict(checkpoint=True, fresh=False, **evidence), ensure_ascii=False), flush=True)

    def _verify_fenghe_bridge(self, definitions, cold, commit):
        import math
        from identity_fishing_waters import catalog
        from story_opening import HANGZHOU

        original = HANGZHOU['5428']
        gate, = catalog().regions(10010, 80062)
        ground = gate['z']
        grounds = {(x, y, layer): original['approaches'][str(slot)][0][2]
                   for slot, _, x, y, layer in original['combat_points'] if str(slot) in original['approaches']}
        for route in original['li_paths']:
            for point in route:
                grounds[point[0], point[1], point[3]] = point[2]
        li_source, = [point for point in original['scene_npcs']['npcs'] if point['instance_id'] == 9759]
        grounds[li_source['position']['x'], li_source['position']['y'], li_source['layer']] = original['li_paths'][0][0][2]
        last_sample = (0, 0, 0, 1000)

        def sample(x, y, layer=0, *, z=None):
            nonlocal last_sample
            if z is None:
                z = ground if self.session.npcs.map_id == 10702 else 1000
            last_sample = x, y, layer, z
            self.assertTrue(self.terrain.receive(dict(self.terrain.context, kind='npc_player_sample',
                position=[int(x), int(y), int(z / 2), layer], physical_position=[x, y, z], z_factor=2)))

        def height_reply(message):
            if message['type'] != 'npc_height_query':
                return
            query = message['payload']
            points = []
            for point in query['points']:
                z = grounds.get((point['x'], point['y'], point['layer']), ground) if query['map_id'] == 10702 else 1000
                points.append(dict(point, ok=True, wire_z=int(z / 2), physical_z=z, z_factor=2))
            self.assertTrue(self.terrain.receive(dict(query, kind='npc_height_result', points=points)))

        self.sample, self.bridge_reply = sample, height_reply
        sessions_before = self.trace.count('fresh/login:0x2e4')
        cold()
        actor = self.session.role['actor_id']
        start = copy.deepcopy(self.store.state)
        self.assertEqual((start.story_opening['quest'], start.story_opening['bits']), (5421, 0))
        self.assertNotIn(1102090, self.session.profile['skills'])
        self.submit(5421, -1)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(5421, 0, 9542)))
        commit(5421, 5428)
        self.assertIn(1102090, self.session.profile['skills'])
        self.assertEqual(self.store.state.powers, start.powers)
        cold()
        self.assertIn(1102090, self.session.profile['skills'])
        self.submit(5428, -1)

        def enter():
            story = self.session.calendar.force_quick.story
            self.sample(gate['x'], gate['y'], 1)
            self.assertNotIn(0x3fd, map(fixture.op, story.poll()))
            self.sample(0, 0)
            self.assertNotIn(0x3fd, map(fixture.op, story.poll()))
            self.sample(gate['x'], gate['y'])
            self.assertIn(0x3fd, map(fixture.op, story.poll()))
            self.assertEqual(self.store.state.travel['instance']['plane_id'], 503303)
            self.load(10702)
            return self.session.dungeon.hangzhou_battle

        event = enter()
        dungeon = self.session.dungeon
        rows = list(dungeon.rows)
        self.assertEqual([(r['boss_id'], r['template_id'], r['position']['x'], r['position']['y'],
                           r['position']['layer']) for r in rows], [tuple(p) for p in original['combat_points']])
        self.assertEqual(Counter(r['template_id'] for r in rows[:25]), {20104020: 12, 20104019: 13})
        self.assertEqual(Counter(r['template_id'] for r in rows[25:]), {20104018: 1, 20104019: 4})
        self.assertEqual(sum(r['position']['layer'] == 1 and r['template_id'] == 20104020 for r in rows), 6)
        battle_before = copy.deepcopy(self.store.state)
        killed, segment_killed, player_deaths, revives, casts, waits, paths = [], [], 0, 0, 0, [], []

        def record(packets):
            nonlocal player_deaths, revives
            for packet in packets:
                if fixture.op(packet) == 0x53d:
                    revives += 1
                if fixture.op(packet) != 0x533:
                    continue
                target = int.from_bytes(packet[16:24], 'big')
                if target == actor:
                    player_deaths += 1
                    continue
                self.assertNotIn(target, killed)
                self.assertEqual(dungeon.context['hp'][str(target)][0], 0)
                killed.append(target)
                segment_killed.append(target)
            self.assertCountEqual(dungeon.context['dead'], segment_killed)
            self.assertEqual(dungeon.context['phase'], 'complete' if event.step == 35 else 'active')
            return packets

        def stand(slot, layer=None):
            world = self.session.npcs
            point = world.points[str(slot)]
            layer = point['layer'] if layer is None else layer
            z = grounds.get((point['x'], point['y'], point['layer']), ground)
            self.sample(point['x'], point['y'], layer, z=z)
            for _ in range(3):
                world.poll_replies()
            self.assertIn(point['actor'], world.visible)
            self.assertIn(str(slot), world.height_details)

        def refresh():
            x, y, layer, z = last_sample
            self.sample(x, y, layer, z=z)

        def listen(step):
            packets = record(dungeon.poll_replies())
            for duration, cue in event.speeches[step]:
                speaker = self.session.npcs.points['9759']['actor'] if cue in event.li_lines else (
                    self.session.npcs.points['9752']['actor'] if cue == 3861 else actor if cue == 3727 else 0)
                self.assertIn(event.cue(cue, speaker), packets)
                self.assertEqual(event.next_line, self.clock() + duration)
                waits.append((step, duration, cue))
                deadline = event.next_line
                if duration:
                    self.clock.now = deadline - .001
                    refresh()
                    record(dungeon.poll_replies())
                    self.assertEqual(event.step, step)
                    self.assertEqual(event.next_line, deadline)
                self.clock.now = deadline
                refresh()
                packets = record(dungeon.poll_replies())
            self.assertEqual(event.step, step + 1)

        stand(9752)
        listen(0)
        skills = self.session.active[0]
        for index, row in enumerate(rows):
            if index == 25:
                listen(26)
            point = row['position']
            route = original['approaches'].get(str(row['boss_id']))
            self.clock.now += 4
            self.sample(point['x'] - 40, point['y'], point['layer'], z=route[0][2] if route else ground)
            for _ in range(3):
                record(dungeon.poll_replies())
            target = actor_id(dungeon.instance, row['boss_id'])
            self.assertEqual(dungeon.index, index)
            self.assertIsNotNone(dungeon.boss, (index, self.fixture.events[-5:]))
            boss = dungeon.boss
            self.assertEqual(boss['actor'], target)
            self.assertEqual(boss['hp'][1], int(definitions[str(row['template_id'])]['nMAX_HP']))
            with (patch.object(skills, 'clock', self.clock), patch.object(skills.entry_skills, 'clock', self.clock),
                  patch.object(self.session.fashion_summons, 'clock', self.clock)):
                for hit in range(240):
                    boss = dungeon.boss
                    physical, _ = unit_position(boss, self.clock())
                    self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                    record(dungeon.poll_replies())
                    boss = dungeon.boss
                    if self.store.state.powers[0][0] <= 0:
                        dead, step = list(dungeon.context['dead']), event.step
                        self.assertIsNotNone(dungeon.dead_at)
                        self.clock.now = dungeon.dead_at
                        self.assertIn(0x53d, map(fixture.op, record(dungeon.poll_replies())))
                        self.assertEqual(dungeon.context['dead'], dead)
                        self.assertEqual(event.step, step)
                        self.assertEqual(self.store.state.powers[0][0], self.store.state.powers[0][1])
                        boss = dungeon.boss
                        physical, _ = unit_position(boss, self.clock())
                        self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                    casts += 1
                    raw = request(ROOTS[13], 10000 + casts, target, actor=actor)
                    record(self.session.handle_request(0x172, raw))
                    self.assertTrue(skills.entry_skills.last_result['accepted'], (index, hit, skills.entry_skills.last_result))
                    for _ in range(14):
                        self.clock.now += .1
                        physical, _ = unit_position(boss, self.clock())
                        self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                        record(dungeon.accepted(skills.poll_replies()))
                        if boss['hp'][0] == 0:
                            break
                        record(dungeon.poll_replies())
                        if self.store.state.powers[0][0] <= 0:
                            break
                        boss = dungeon.boss
                    if boss['hp'][0] == 0:
                        break
                    self.clock.now += 1
            self.assertEqual(boss['hp'][0], 0, (index, casts, boss['hp']))
            self.assertIn(target, killed)
            self.assertEqual(event.step, event.combat_steps[index] + 1)
            saved_bits = event.step
            record(self.session.handle_request(0x172, raw))
            self.assertEqual(event.step, saved_bits)
            print('WANXIANG_FENGHE_COMBAT=' + json.dumps(dict(defeated=index + 1, casts=casts,
                player_deaths=player_deaths, revives=revives), ensure_ascii=False), flush=True)
        self.assertEqual(len(killed), 30)
        self.assertEqual(player_deaths, revives)
        self.assertEqual(event.step, 32)
        for field in ('wallets', 'actor_experience', 'items', 'equipped', 'skill_books'):
            self.assertEqual(getattr(self.store.state, field), getattr(battle_before, field), field)

        def travel(step):
            route = original['li_paths'][int(step == 34)]
            for leg, (old, new) in enumerate(zip(route, route[1:]), 1):
                self.assertEqual(event.path.leg, leg)
                stand(9759)
                started = self.clock()
                record(dungeon.poll_replies())
                self.assertEqual(event.path.ready_at, started + old[5])
                if old[5]:
                    self.clock.now = event.path.ready_at - .001
                    refresh()
                    record(dungeon.poll_replies())
                    self.assertEqual(event.path.leg, leg)
                    self.assertIsNone(event.path.jump_at)
                    self.assertIsNone(event.path.walk)
                    self.clock.now = event.path.ready_at
                    refresh()
                    record(dungeon.poll_replies())
                duration = math.dist(old[:3], new[:3]) / new[4]
                deadline = event.path.jump_at if new[6] else event.path.walk.arrival
                self.assertAlmostEqual(deadline - self.clock(), duration)
                paths.append((step, leg, old[5], new[4], new[6], duration))
                self.clock.now = deadline - .001
                refresh()
                record(dungeon.poll_replies())
                self.assertEqual(event.path.leg, leg)
                self.clock.now = deadline
                refresh()
                record(dungeon.poll_replies())
                self.assertEqual(event.path.leg, leg + 1)
                li = self.session.npcs.points['9759']
                self.assertEqual((li['x'], li['y'], li['layer']), (new[0], new[1], new[3]))
                self.assertEqual(self.session.npcs.height_details['9759']['physical_z'], new[2])
            stand(9759)
            record(dungeon.poll_replies())
            self.assertEqual(event.step, step + 1)
            self.assertTrue(event.path.finished)

        travel(32)
        self.submit(5428, -1)
        cold()
        event = enter()
        dungeon = self.session.dungeon
        segment_killed.clear()
        self.assertEqual((event.step, dungeon.index), (33, 30))
        li = self.session.npcs.points['9759']
        self.assertEqual((li['x'], li['y'], li['layer']), (200997, 188875, 0))
        stand(9759, 1)
        self.assertFalse(record(dungeon.poll_replies()))
        self.assertFalse(event.next_line)
        stand(9759)
        listen(33)
        travel(34)
        self.assertEqual(event.step, 35)
        self.assertEqual(dungeon.context['phase'], 'complete')
        self.assertIn(event.cue(4428), record(dungeon.poll_replies()))
        deadline = event.next_line
        self.assertEqual(deadline, self.clock() + 5)
        self.clock.now = deadline - .001
        refresh()
        self.assertFalse(record(dungeon.poll_replies()))
        self.clock.now = deadline
        refresh()
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.load(10010)
        self.assertEqual(self.session.travel.location['x'], 200997)
        before = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('fenghe parent save failed')):
            self.submit(5428, -1)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        commit(5428, 5605)
        self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == 2002013),
                         sum(item.count for item in before.items if item.template_id == 2002013) + 5)
        self.assertEqual(self.store.state.equipped, start.equipped)
        self.assertEqual(self.store.state.powers, before.powers)
        self.assertIn(1102090, self.session.profile['skills'])
        cold()
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (5605, 0))
        self.assertEqual(waits, [(0, 3, 3857), (0, 0, 3861), (0, 4, 3860), (0, 0, 757),
            (26, 5, 556), (26, 3, 3850), (26, 4, 568), (26, 0, 3727), (26, 2, 3724), (26, 0, 763),
            (33, 3, 4237), (33, 3, 4306), (33, 0, 4308), (33, 3, 4313), (33, 5, 4316),
            (33, 3, 4318), (33, 6, 4320), (33, 3, 4322), (33, 2, 4324), (33, 3, 4329),
            (33, 6, 4335), (33, 0, 1913), (33, 4, 4339), (33, 2, 4343)])
        return dict(start_quest=start.story_opening['quest'], start_bits=start.story_opening['bits'],
            start_hp=start.powers[0], completed=[5421, 5428],
            private_defeated=len(killed), casts=casts, repeated_inputs=len(killed), player_deaths=player_deaths,
            revives=revives, original_waits=waits, li_paths=paths, exit_wait=5,
            cold_relogins=self.trace.count('fresh/login:0x2e4') - sessions_before,
            quest=5605, bits=0, map_id=self.session.npcs.map_id, level=self.session.role['level'],
            experience=self.store.state.actor_experience['current'], bound_silver=self.store.state.wallets['bound_silver'],
            xiuwei=self.store.state.wallets['xiuwei'], hp=self.store.state.powers[0], mp=self.store.state.powers[1],
            temporary_root=str(self.fixture.root))

    def test_checkpoint_5605_three_hangzhou_parents_to_43436(self):
        import actor_experience_state
        from gm_online_level import xp_thresholds
        from native_purchase_store import Offer
        from native_travel_catalog import tables, transfer_location
        from story_opening import PAID, REWARDS, SCHOOL_PATHS
        from story_skill_rewards import grant

        # 重建已验5605/0及HP560；不是fresh或原Store，不重打枫荷桥和旧前缀。
        epoch = int(time.time()) - self.clock()

        def calendar_clock():
            return epoch + self.clock()

        self.session.close()
        self.fresh_session()
        self.select_and_load(10001)
        actor = self.session.role['actor_id']
        path = SCHOOL_PATHS[13]
        prefix = path[:path.index(5605)]
        state = copy.deepcopy(self.store.state)
        state.story_opening.update(quest=5605, bits=0, route=13, receipt=[
            f"{'9' * 32}.{qid:064x}" for qid in prefix if qid in PAID])
        definitions = json.loads((HERE / 'jiuhua_story_npcs.json').read_text('utf-8'))
        experience = sum(count * int(definitions[str(tid)]['nExperience'])
                         for tid, count in ((20101023, 2), (20101024, 8)))
        thresholds = xp_thresholds()
        level, remaining = 1, experience
        for qid in prefix:
            if qid == 5613:
                world_xp = sum(9 * int(definitions[str(tid)]['nExperience']) for tid in (20104006, 20104007))
                experience += world_xp
                remaining += world_xp
            if qid not in REWARDS:
                continue
            reward = REWARDS[qid]
            grant(state, qid, 13, level)
            experience += reward['experience']
            remaining += reward['experience']
            while remaining >= thresholds[13, level]:
                remaining -= thresholds[13, level]
                level += 1
            for wallet, amount in (('bound_silver', reward['silver']), ('xiuwei', reward.get('xiuwei', 0))):
                if amount:
                    state.wallets[wallet] = state.wallets.get(wallet, 0) + amount
            for good in reward['goods']:
                if good['career'] not in (None, 13) or good['kind'] == 'skill':
                    continue
                offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                self.store._offer(offer)
                self.store._deliver(state, offer, 1)
        state.wallets['bound_silver'] += 2600
        state.wallets['xiuwei'] += 1000
        state.achievements['counters'].update({'21113': 1, '387': 2})
        self.assertEqual((experience, level, remaining), (10876, 4, 1876))
        actor_experience_state.credit(state, self.session.role, experience)
        self.session.experience.commit(state, 'story', f"{'9' * 32}.{5428:064x}")
        state = copy.deepcopy(self.store.state)
        self.assertEqual((state.powers[0][1], state.powers[1][1]), (763, 560))
        state.powers[0] = (560, 763)
        self.store._commit(state)
        self.assertIn(0x3fd, map(fixture.op, self.session.travel.story_transfer(
            1031, transfer_location(tables()[1][1031]))))
        self.load(10010)
        self.session.calendar.force_quick.clock = calendar_clock

        def cold():
            before = copy.deepcopy(self.store.state)
            profile = copy.deepcopy(self.session.profile)
            self.session.close()
            self.fresh_session()
            self.select_role(10010)
            self.session.calendar.force.clock = self.session.calendar.force_quick.clock = calendar_clock
            self.load(10010)
            self.assertEqual(self.session.role['actor_id'], actor)
            self.assertEqual(self.session.role['level'], before.actor_experience['level'])
            saved = self.persisted()
            for field in ('story_opening', 'wallets', 'actor_experience', 'items', 'equipped', 'powers', 'skill_books'):
                self.assertEqual(getattr(self.store.state, field), getattr(before, field), field)
                self.assertEqual(getattr(saved, field), getattr(before, field), field)
            self.assertIsNone(self.store.state.travel['instance'])
            for field in ('skills', 'fight', 'powers'):
                self.assertEqual(self.session.profile[field], profile[field], field)

        def earned(state):
            value = state.actor_experience
            return value['current'] + sum(thresholds[13, lv] for lv in range(1, value['level']))

        def commit(qid, following):
            before = copy.deepcopy(self.store.state)
            self.submit(qid)
            self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (following, 0))
            reward = REWARDS.get(qid)
            self.assertEqual(earned(self.store.state) - earned(before), reward['experience'] if reward else 0)
            for wallet, key in (('bound_silver', 'silver'), ('xiuwei', 'xiuwei')):
                self.assertEqual(self.store.state.wallets.get(wallet, 0) - before.wallets.get(wallet, 0),
                                 reward.get(key, 0) if reward else 0)
            if reward:
                for good in reward['goods']:
                    if good['career'] not in (None, 13) or good['kind'] == 'skill':
                        continue
                    old = sum(1 if isinstance(item, EquipmentItem) else item.count
                              for item in before.items if item.template_id == good['id'])
                    new = sum(1 if isinstance(item, EquipmentItem) else item.count
                              for item in self.store.state.items if item.template_id == good['id'])
                    self.assertEqual(new - old, good['count'])
                    self.assertTrue(all(item.flags & 1 for item in self.store.state.items if item.template_id == good['id']))
            saved = self.store.path.read_bytes()
            self.submit(qid, -1)
            self.assertEqual(self.store.path.read_bytes(), saved)

        state = self.store.state
        self.assertEqual((state.wallets['bound_silver'], state.wallets['xiuwei']), (1011140, 2000))
        self.assertEqual((state.powers[0], state.powers[1]), ((560, 763), (560, 560)))
        evidence = self._verify_phoenix_parents(definitions, cold, commit)
        self.assertEqual((evidence['level'], evidence['experience']), (4, 4176))
        self.assertEqual((evidence['bound_silver'], evidence['xiuwei']), (1012310, 2000))
        print('WANXIANG_THREE_PARENTS_CHECKPOINT_EVIDENCE=' + json.dumps(
            dict(checkpoint=True, fresh=False, **evidence), ensure_ascii=False), flush=True)

    def _verify_phoenix_parents(self, definitions, cold, commit):
        import entity_protocol as wire
        from identity_fishing_waters import catalog
        from story_opening import HANGZHOU, SCHOOL_TARGETS

        original = HANGZHOU['5427']
        ground = original['approaches']['9849'][0][2]
        grounds = {(x, y, layer): original['approaches'][str(slot)][0][2]
                   for slot, _, x, y, layer in original['combat_points'] if str(slot) in original['approaches']}
        last_sample = (0, 0, 0, 1000)

        def sample(x, y, layer=0, *, z=None):
            nonlocal last_sample
            if z is None:
                z = ground if self.session.npcs.map_id == 10704 else 1000
            last_sample = x, y, layer, z
            self.assertTrue(self.terrain.receive(dict(self.terrain.context, kind='npc_player_sample',
                position=[int(x), int(y), int(z / 2), layer], physical_position=[x, y, z], z_factor=2)))

        def height_reply(message):
            if message['type'] != 'npc_height_query':
                return
            query = message['payload']
            points = []
            for point in query['points']:
                z = grounds.get((point['x'], point['y'], point['layer']), ground) if query['map_id'] == 10704 else 1000
                points.append(dict(point, ok=True, wire_z=int(z / 2), physical_z=z, z_factor=2))
            self.assertTrue(self.terrain.receive(dict(query, kind='npc_height_result', points=points)))

        self.sample, self.bridge_reply = sample, height_reply
        sessions_before = self.trace.count('fresh/login:0x2e4')
        parents = (5422, 5426, 5427)
        completed = []

        def finish(qid, following):
            before = copy.deepcopy(self.store.state)
            if qid in parents:
                saved = self.store.path.read_bytes()
                with patch('native_inventory_store.atomic_replace', side_effect=OSError(f'parent {qid} save failed')):
                    self.submit(qid, -1)
                self.assertEqual(self.store.state, before)
                self.assertEqual(self.store.path.read_bytes(), saved)
            commit(qid, following)
            self.assertEqual(self.store.state.powers, before.powers)
            self.assertEqual(self.store.state.equipped, before.equipped)
            completed.append(qid)

        cold()
        actor = self.session.role['actor_id']
        start = copy.deepcopy(self.store.state)
        self.assertEqual((start.story_opening['quest'], start.story_opening['bits']), (5605, 0))
        self.assertIn(1102090, self.session.profile['skills'])
        for qid, following in zip((5605, 5606, 5623, 5624, 5625), (5606, 5623, 5624, 5625, 5422)):
            self.submit(qid, -1)
            target, = SCHOOL_TARGETS[qid]
            if qid == 5606:
                region, = catalog().regions(10010, target['second'])
                story = self.session.calendar.force_quick.story
                self.sample(region['x'], region['y'], 1)
                story.poll()
                self.assertEqual(self.store.state.story_opening['bits'], 0)
                self.sample(0, 0)
                story.poll()
                self.assertEqual(self.store.state.story_opening['bits'], 0)
                self.sample(region['x'], region['y'])
                story.poll()
                self.assertEqual(self.store.state.story_opening['bits'], 1)
            else:
                self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(qid, target['index'], target['instance'])))
            finish(qid, following)
        finish(5422, 5626)
        cold()
        gather_durations, gather_cancels, gather_save_retries = [], 0, 0

        def held_weapons():
            return sum(item.count for item in self.store.state.items if item.template_id == 10504004)

        def gather(index, *, cancel=False, fail_save=False):
            nonlocal gather_cancels, gather_save_retries
            slot, x, y, z, _ = SCHOOL_TARGETS[5626][0]['points'][index]
            story = self.session.calendar.force_quick.story
            self.sample(x + 150, y, z=z)
            story.poll()
            gathering = story.gathering
            obj, = [obj for obj in gathering.points.values() if obj.instance == slot]
            self.assertEqual((gathering.duration_ms, gathering.refresh_seconds), (2000, 100))
            self.assertIn(obj.actor, gathering.visible)
            body = struct.pack('>iQQ', 1, obj.actor, actor)
            self.sample(x + 150, y, 1, z=z)
            self.assertIn(wire.build_activate_notify(obj.actor, actor, -1), self.send(wire.ACTIVATE_REQ, body))
            self.assertIsNone(gathering.collecting)
            self.sample(x + 150, y, z=z)
            before = copy.deepcopy(self.store.state)
            packets = self.send(wire.ACTIVATE_REQ, body)
            self.assertIn(wire.build_collect_phase(gathering.collect_skill(obj.actor), actor, obj.actor, 2, 2000), packets)
            self.assertFalse(self.send(wire.ACTIVATE_REQ, body))
            if cancel:
                self.clock.now += 1
                self.sample(x + 150, y, 1, z=z)
                self.assertIn(wire.build_collect_phase(gathering.collect_skill(obj.actor), actor, obj.actor, 0x200), story.poll())
                self.assertIsNone(gathering.collecting)
                self.assertEqual(self.store.state, before)
                gather_cancels += 1
                self.sample(x + 150, y, z=z)
                story.poll()
                self.assertIn(wire.build_collect_phase(gathering.collect_skill(obj.actor), actor, obj.actor, 2, 2000),
                              self.send(wire.ACTIVATE_REQ, body))
            deadline = gathering.collecting[1]
            self.assertEqual(deadline, gathering.quick.clock() + 2)
            gather_durations.append(2)
            started = self.clock()
            self.clock.now = started + 2 - .001
            self.sample(x + 150, y, z=z)
            story.poll()
            self.assertEqual(self.store.state.items, before.items)
            self.assertEqual(self.store.state.story_opening['bits'], before.story_opening['bits'])
            self.clock.now = started + 2
            self.sample(x + 150, y, z=z)
            if fail_save:
                saved = self.store.path.read_bytes()
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('weapon gather save failed')):
                    with self.assertRaisesRegex(OSError, 'weapon gather save failed'):
                        story.poll()
                self.assertEqual(self.store.state, before)
                self.assertEqual(self.store.path.read_bytes(), saved)
                self.assertEqual(gathering.collecting, (obj.actor, deadline))
                gather_save_retries += 1
            self.assertIn(wire.build_activate_notify(obj.actor, actor, 0), story.poll())
            self.assertIsNone(gathering.collecting)
            self.assertEqual(held_weapons(), index + 1)
            self.assertEqual(self.store.state.story_opening['bits'], index + 1)
            print('WANXIANG_THREE_PARENTS_GATHER=' + json.dumps(dict(collected=index + 1,
                seconds=2, cancels=gather_cancels, save_retries=gather_save_retries)), flush=True)

        self.submit(5626, -1)
        gather(0, cancel=True)
        cold()
        self.submit(5626, -1)
        gather(1)
        self.submit(5626, -1)
        gather(2, fail_save=True)
        finish(5626, 5627)
        self.assertEqual(held_weapons(), 3)
        for local, target in enumerate(SCHOOL_TARGETS[5627]):
            self.submit(5627, -1)
            self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(5627, target['index'], target['instance'])))
            bits = self.store.state.story_opening['bits']
            self.assertEqual(bits, (1 << (local + 1)) - 1)
            self.assertNotIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(5627, target['index'], target['instance'])))
            self.assertEqual(self.store.state.story_opening['bits'], bits)
            self.assertEqual(held_weapons(), 3)
        finish(5627, 5426)
        finish(5426, 5427)
        self.assertEqual(held_weapons(), 0)
        cold()
        self.submit(5427, -1)

        def enter():
            guide = self.meet(91)
            self.assertNotIn(0x3fd, map(fixture.op, self.session.calendar.force_quick.story.poll()))
            self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', guide, 1010402000, 0))))
            self.assertEqual(self.store.state.travel['instance']['plane_id'], 503305)
            self.load(10704)
            return self.session.dungeon.hangzhou_battle

        event = enter()
        dungeon = self.session.dungeon
        rows = list(dungeon.rows)
        self.assertEqual([(r['boss_id'], r['template_id'], r['position']['x'], r['position']['y'],
                           r['position']['layer']) for r in rows], [tuple(p) for p in original['combat_points']])
        self.assertEqual([Counter(r['template_id'] for r in rows[a:b]) for a, b in ((0, 4), (4, 14), (14, 22), (22, 36), (36, 37))],
            [{20104027: 3, 20104028: 1}, {20104027: 7, 20104028: 3}, {20104025: 4, 20104026: 3, 20104029: 1},
             {20104025: 8, 20104026: 6}, {20104064: 1}])
        battle_before = copy.deepcopy(self.store.state)
        killed, segment_killed, player_deaths, revives, casts, waits = [], [], 0, 0, 0, []

        def record(packets):
            nonlocal player_deaths, revives
            for packet in packets:
                if fixture.op(packet) == 0x53d:
                    revives += 1
                if fixture.op(packet) != 0x533:
                    continue
                target = int.from_bytes(packet[16:24], 'big')
                if target == actor:
                    player_deaths += 1
                    continue
                self.assertNotIn(target, killed)
                self.assertEqual(dungeon.context['hp'][str(target)][0], 0)
                killed.append(target)
                segment_killed.append(target)
            self.assertCountEqual(dungeon.context['dead'], segment_killed)
            self.assertEqual(dungeon.context['phase'], 'complete' if event.step == 44 else 'active')
            return packets

        def refresh():
            x, y, layer, z = last_sample
            self.sample(x, y, layer, z=z)

        def stand(area):
            x, y, layer, radius = original['areas'][str(area)]
            self.sample(x + radius + 1, y, layer)
            record(dungeon.poll_replies())
            self.assertFalse(event.next_line)
            self.sample(x, y, layer + 1)
            record(dungeon.poll_replies())
            self.assertFalse(event.next_line)
            self.sample(x, y, layer)
            for _ in range(3):
                self.session.npcs.poll_replies()

        def listen(step, *, fail_save=False):
            packets = record(dungeon.poll_replies())
            lines = event.speeches[step]
            for index, (duration, cue, slot) in enumerate(lines):
                speaker = self.session.npcs.points[str(slot)]['actor'] if slot else 0
                self.assertIn(event.cue(cue, speaker), packets)
                self.assertEqual(event.next_line, self.clock() + duration)
                waits.append((step, duration, cue))
                deadline = event.next_line
                if duration:
                    self.clock.now = deadline - .001
                    refresh()
                    record(dungeon.poll_replies())
                    self.assertEqual(event.step, step)
                    self.assertEqual(event.next_line, deadline)
                self.clock.now = deadline
                refresh()
                if fail_save and index == len(lines) - 1:
                    before = copy.deepcopy(self.store.state)
                    saved = self.store.path.read_bytes()
                    with patch('native_inventory_store.atomic_replace', side_effect=OSError('siege dialogue save failed')):
                        with self.assertRaisesRegex(OSError, 'siege dialogue save failed'):
                            dungeon.poll_replies()
                    self.assertEqual(self.store.state, before)
                    self.assertEqual(self.store.path.read_bytes(), saved)
                    self.assertEqual(event.next_line, deadline)
                packets = record(dungeon.poll_replies())
            self.assertEqual(event.step, step + 1)

        skills = self.session.active[0]
        for index, row in enumerate(rows):
            if index in (0, 4, 14, 22):
                listen(event.step)
            if index == 36:
                self.assertEqual((event.step, len(killed)), (40, 36))
                self.submit(5427, -1)
                cold()
                event = enter()
                dungeon, skills = self.session.dungeon, self.session.active[0]
                segment_killed.clear()
                self.assertEqual((event.step, dungeon.index), (40, 36))
                stand(300074)
                listen(40)
            point = row['position']
            route = original['approaches'].get(str(row['boss_id']))
            self.clock.now += 4
            self.sample(point['x'] - 40, point['y'], point['layer'], z=route[0][2] if route else ground)
            for _ in range(3):
                record(dungeon.poll_replies())
            target = actor_id(dungeon.instance, row['boss_id'])
            self.assertEqual(dungeon.index, index)
            self.assertIsNotNone(dungeon.boss, (index, self.fixture.events[-5:]))
            boss = dungeon.boss
            self.assertEqual(boss['actor'], target)
            self.assertEqual(boss['hp'][1], int(definitions[str(row['template_id'])]['nMAX_HP']))
            with (patch.object(skills, 'clock', self.clock), patch.object(skills.entry_skills, 'clock', self.clock),
                  patch.object(self.session.fashion_summons, 'clock', self.clock)):
                for hit in range(240):
                    boss = dungeon.boss
                    physical, _ = unit_position(boss, self.clock())
                    self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                    record(dungeon.poll_replies())
                    boss = dungeon.boss
                    if self.store.state.powers[0][0] <= 0:
                        dead, step = list(dungeon.context['dead']), event.step
                        self.assertIsNotNone(dungeon.dead_at)
                        self.clock.now = dungeon.dead_at
                        self.assertIn(0x53d, map(fixture.op, record(dungeon.poll_replies())))
                        self.assertEqual(dungeon.context['dead'], dead)
                        self.assertEqual(event.step, step)
                        self.assertEqual(self.store.state.powers[0][0], self.store.state.powers[0][1])
                        boss = dungeon.boss
                        physical, _ = unit_position(boss, self.clock())
                        self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                    casts += 1
                    raw = request(ROOTS[13], 20000 + casts, target, actor=actor)
                    record(self.session.handle_request(0x172, raw))
                    self.assertTrue(skills.entry_skills.last_result['accepted'], (index, hit, skills.entry_skills.last_result))
                    for _ in range(14):
                        self.clock.now += .1
                        physical, _ = unit_position(boss, self.clock())
                        self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                        record(dungeon.accepted(skills.poll_replies()))
                        if boss['hp'][0] == 0:
                            break
                        record(dungeon.poll_replies())
                        if self.store.state.powers[0][0] <= 0:
                            break
                        boss = dungeon.boss
                    if boss['hp'][0] == 0:
                        break
                    self.clock.now += 1
            self.assertEqual(boss['hp'][0], 0, (index, casts, boss['hp']))
            self.assertIn(target, killed)
            self.assertEqual(event.step, event.combat_steps[index] + 1)
            saved_bits = event.step
            record(self.session.handle_request(0x172, raw))
            self.assertEqual(event.step, saved_bits)
            print('WANXIANG_THREE_PARENTS_COMBAT=' + json.dumps(dict(defeated=index + 1, casts=casts,
                player_deaths=player_deaths, revives=revives), ensure_ascii=False), flush=True)
        self.assertEqual(len(killed), 37)
        self.assertEqual(player_deaths, revives)
        for field in ('wallets', 'actor_experience', 'items', 'equipped', 'skill_books'):
            self.assertEqual(getattr(self.store.state, field), getattr(battle_before, field), field)
        listen(42)
        stand(300075)
        listen(43, fail_save=True)
        self.assertEqual(event.step, 44)
        self.assertEqual(dungeon.context['phase'], 'complete')
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.load(10010)
        self.assertEqual((self.session.travel.location['x'], self.session.travel.location['y']), (204705, 206394))
        before = copy.deepcopy(self.store.state)
        finish(5427, 43436)
        self.assertEqual(self.store.state.powers, before.powers)
        cold()
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (43436, 0))
        self.assertEqual(tuple(qid for qid in completed if qid in parents), parents)
        self.assertEqual(gather_durations, [2, 2, 2])
        self.assertEqual((gather_cancels, gather_save_retries), (1, 1))
        self.assertEqual(waits, [(0, 4, 20226), (0, 0, 388), (5, 7, 20404), (16, 8, 404),
            (25, 6, 543), (40, 6, 46517), (42, 4, 33525), (42, 4, 33537),
            (43, 2, 45964), (43, 5, 45984), (43, 8, 45994), (43, 7, 46000),
            (43, 9, 46006), (43, 5, 71329), (43, 5, 46032)])
        return dict(start_quest=start.story_opening['quest'], start_bits=start.story_opening['bits'],
            start_hp=start.powers[0], completed=completed,
            parents=parents, gathered=3, gather_durations=gather_durations,
            gather_cancels=gather_cancels, gather_save_retries=gather_save_retries, dialogue_save_retries=1,
            parent_save_retries=3, private_defeated=len(killed), casts=casts, repeated_inputs=len(killed),
            player_deaths=player_deaths, revives=revives, original_waits=waits,
            cold_relogins=self.trace.count('fresh/login:0x2e4') - sessions_before,
            quest=43436, bits=0, map_id=self.session.npcs.map_id, level=self.session.role['level'],
            experience=self.store.state.actor_experience['current'], bound_silver=self.store.state.wallets['bound_silver'],
            xiuwei=self.store.state.wallets['xiuwei'], hp=self.store.state.powers[0], mp=self.store.state.powers[1],
            temporary_root=str(self.fixture.root))

    def test_checkpoint_43436_finishes_hangzhou362_363_to_5646_level_gate(self):
        import actor_experience_state
        from gm_online_level import xp_thresholds
        from native_dungeon_runtime import POLICY
        from native_purchase_store import Offer
        from native_travel_catalog import tables, transfer_location
        from story_opening import PAID, REWARDS, SCHOOL_PATHS
        from story_skill_rewards import grant

        # 独立验收从 43436 临时存档起步。
        epoch = int(time.time()) - self.clock()

        def calendar_clock():
            return epoch + self.clock()

        self.session.close()
        (self.fixture.root / 'offline_world_mob_rules.json').write_text(json.dumps(
            dict(version=1, enabled=True, policy=POLICY, spawns='original-fixed-auto')), encoding='utf-8')
        self.fresh_session()
        self.select_and_load(10001)
        actor = self.session.role['actor_id']
        path = SCHOOL_PATHS[13]
        prefix = path[:path.index(43436)]
        state = copy.deepcopy(self.store.state)
        state.story_opening.update(quest=43436, bits=0, route=13, receipt=[
            f"{'9' * 32}.{qid:064x}" for qid in prefix if qid in PAID])
        definitions = json.loads((HERE / 'jiuhua_story_npcs.json').read_text('utf-8'))
        experience = sum(count * int(definitions[str(tid)]['nExperience'])
                         for tid, count in ((20101023, 2), (20101024, 8)))
        thresholds = xp_thresholds()
        level, remaining = 1, experience
        for qid in prefix:
            if qid == 5613:
                world_xp = sum(9 * int(definitions[str(tid)]['nExperience']) for tid in (20104006, 20104007))
                experience += world_xp
                remaining += world_xp
            if qid not in REWARDS:
                continue
            reward = REWARDS[qid]
            grant(state, qid, 13, level)
            experience += reward['experience']
            remaining += reward['experience']
            while remaining >= thresholds[13, level]:
                remaining -= thresholds[13, level]
                level += 1
            for wallet, amount in (('bound_silver', reward['silver']), ('xiuwei', reward.get('xiuwei', 0))):
                if amount:
                    state.wallets[wallet] = state.wallets.get(wallet, 0) + amount
            for good in reward['goods']:
                if good['career'] not in (None, 13) or good['kind'] == 'skill':
                    continue
                offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                self.store._offer(offer)
                self.store._deliver(state, offer, 1)
        state.wallets['bound_silver'] += 2600
        state.wallets['xiuwei'] += 1000
        state.achievements['counters'].update({'21113': 1, '387': 2})
        self.assertEqual((experience, level, remaining), (13176, 4, 4176))
        actor_experience_state.credit(state, self.session.role, experience)
        self.session.experience.commit(state, 'story', f"{'9' * 32}.{5427:064x}")
        state = copy.deepcopy(self.store.state)
        self.assertEqual((state.powers[0][1], state.powers[1][1]), (763, 560))
        state.powers[0] = (324, 763)
        self.store._commit(state)
        self.assertIn(0x3fd, map(fixture.op, self.session.travel.story_transfer(
            1031, transfer_location(tables()[1][1031]))))
        self.session.calendar.force.clock = self.session.calendar.force_quick.clock = calendar_clock
        self.load(10010)

        def cold():
            before = copy.deepcopy(self.store.state)
            profile = copy.deepcopy(self.session.profile)
            self.session.close()
            self.fresh_session()
            self.select_role(10010)
            self.session.calendar.force.clock = self.session.calendar.force_quick.clock = calendar_clock
            self.load(10010)
            self.assertEqual(self.session.role['actor_id'], actor)
            self.assertEqual(self.session.role['level'], before.actor_experience['level'])
            saved = self.persisted()
            for field in ('story_opening', 'wallets', 'actor_experience', 'items', 'equipped', 'powers',
                          'skill_books', 'cultivation', 'achievements', 'world_experience', 'installed_bags',
                          'bag_expansion_history', 'bag_slots'):
                expected = getattr(before, field)
                current, restored = getattr(self.store.state, field), getattr(saved, field)
                if field in ('items', 'equipped', 'installed_bags'):
                    expected = {item.guid: item for item in expected}
                    current, restored = ({item.guid: item for item in rows} for rows in (current, restored))
                self.assertEqual(current, expected, field)
                self.assertEqual(restored, expected, field)
            self.assertIsNone(self.store.state.travel['instance'])
            for field in ('skills', 'fight', 'powers'):
                self.assertEqual(self.session.profile[field], profile[field], field)
            self.session.world_mobs.clock = self.clock

        start = self.store.state
        self.assertEqual((start.wallets['bound_silver'], start.wallets['xiuwei']), (1012310, 2000))
        self.assertEqual((start.powers[0], start.powers[1]), ((324, 763), (560, 560)))

        def complete(qid, _following):
            self.submit(qid)
            self.assert_persisted_state()

        self._verify_hangzhou_level_gate(definitions, cold, complete, fresh=False)

    def _verify_hangzhou_level_gate(self, definitions, cold_session, complete_quest, *, fresh):
        from gm_online_level import xp_thresholds
        from identity_fishing_waters import catalog
        from native_purchase_store import Offer
        from story_meridians import BOOKS
        from story_opening import HANGZHOU, PAID, REWARDS, SCHOOL_TARGETS, active_story_groups, school_counts

        thresholds = xp_thresholds()
        mode = 'CONTINUOUS' if fresh else 'CHECKPOINT'
        original = HANGZHOU['5443']
        guide_routes = HANGZHOU['43436']['yan_paths']
        grounds = {(x, y, layer): original['approaches'][str(slot)][0][2]
                   for slot, _, x, y, layer in original['combat_points'] if str(slot) in original['approaches']}
        for route in original['npc_paths'].values():
            grounds.update({(p[0], p[1], p[3]): p[2] for p in route})
        guide_heights = {(p[0], p[1], p[3]): p[2] for route in guide_routes for p in route}
        last_sample = (0, 0, 0, 1000)

        def height(x, y, layer, mid):
            if mid == 10757:
                return guide_heights.get((x, y, layer), 12110)
            if mid == 10701:
                return grounds.get((x, y, layer), 12526)
            if mid in (10705, 10703):
                later = HANGZHOU['5453' if mid == 10705 else '5457']
                for slot, _, px, py, player_layer in later['combat_points']:
                    if (x, y, layer) == (px, py, player_layer) and str(slot) in later['approaches']:
                        return later['approaches'][str(slot)][0][2]
                return 11038 if mid == 10705 else 22940
            return 1000

        def sample(x, y, layer=0, *, z=None):
            nonlocal last_sample
            if z is None:
                z = height(x, y, layer, self.session.npcs.map_id)
            last_sample = x, y, layer, z
            self.assertTrue(self.terrain.receive(dict(self.terrain.context, kind='npc_player_sample',
                position=[int(x), int(y), int(z / 2), layer], physical_position=[x, y, z], z_factor=2)))

        def height_reply(message):
            if message['type'] != 'npc_height_query':
                return
            query = message['payload']
            points = []
            for point in query['points']:
                z = height(point['x'], point['y'], point['layer'], query['map_id'])
                points.append(dict(point, ok=True, wire_z=int(z / 2), physical_z=z, z_factor=2))
            self.assertTrue(self.terrain.receive(dict(query, kind='npc_height_result', points=points)))

        self.sample, self.bridge_reply = sample, height_reply
        actor = self.session.role['actor_id']
        completed, cold_relogins, waits, paths, save_retries = [], 0, [], [], []
        print(f'WANXIANG_CHAPTER362_{mode}_TEMP=' + str(self.fixture.root), flush=True)

        def cold():
            nonlocal cold_relogins
            cold_session()
            cold_relogins += 1

        def earned(state):
            value = state.actor_experience
            return value['current'] + sum(thresholds[13, lv] for lv in range(1, value['level']))

        def held(state, tid):
            return sum(1 if isinstance(item, EquipmentItem) else item.count
                       for item in state.items if item.template_id == tid)

        def commit(qid, following):
            before = copy.deepcopy(self.store.state)
            if qid in PAID:
                saved = self.store.path.read_bytes()
                with patch('native_inventory_store.atomic_replace', side_effect=OSError(f'parent {qid} save failed')):
                    self.submit(qid, -1)
                self.assertEqual(self.store.state, before)
                self.assertEqual(self.store.path.read_bytes(), saved)
                save_retries.append(qid)
            complete_quest(qid, following)
            self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (following, 0))
            reward = REWARDS.get(qid)
            self.assertEqual(earned(self.store.state) - earned(before), reward['experience'] if reward else 0)
            for wallet, key in (('bound_silver', 'silver'), ('xiuwei', 'xiuwei')):
                self.assertEqual(self.store.state.wallets.get(wallet, 0) - before.wallets.get(wallet, 0),
                                 reward.get(key, 0) if reward else 0)
            self.assertEqual(self.store.state.equipped, before.equipped)
            if self.store.state.actor_experience['level'] == before.actor_experience['level']:
                self.assertEqual(self.store.state.powers, before.powers)
            if reward:
                for good in reward['goods']:
                    if good['career'] not in (None, 13) or good['kind'] == 'skill':
                        continue
                    self.assertEqual(held(self.store.state, good['id']) - held(before, good['id']), good['count'])
                    self.assertTrue(all(item.flags & 1 for item in self.store.state.items if item.template_id == good['id']))
            saved = self.store.path.read_bytes()
            self.submit(qid, -1)
            self.assertEqual(self.store.path.read_bytes(), saved)
            completed.append(qid)
            print('WANXIANG_CHAPTER362_COMMIT=' + json.dumps(dict(quest=qid, following=following,
                level=self.session.role['level'], experience=self.store.state.actor_experience['current'])), flush=True)

        def enter(area_id, mid, plane):
            story = self.session.calendar.force_quick.story
            region, = catalog().regions(10010, area_id)
            self.sample(0, 0)
            self.assertNotIn(0x3fd, map(fixture.op, story.poll()))
            self.sample(region['x'], region['y'], 1, z=region['z'])
            self.assertNotIn(0x3fd, map(fixture.op, story.poll()))
            self.sample(region['x'], region['y'], z=region['z'])
            self.assertIn(0x3fd, map(fixture.op, story.poll()))
            self.assertEqual(self.store.state.travel['instance']['plane_id'], plane)
            return self.load(mid)

        observer = lambda packets: packets

        def read():
            return observer(dungeon.poll_replies())

        def refresh():
            x, y, layer, z = last_sample
            self.sample(x, y, layer, z=z)

        def listen(lines, *, fail_save=False):
            step = event.step
            packets = read()
            if not event.next_line:
                packets += read()
            for index, (duration, cues) in enumerate(lines):
                for cue, slot in cues:
                    speaker = self.session.npcs.points[str(slot)]['actor'] if slot else 0
                    self.assertIn(event.cue(cue, speaker), packets, (event.spec.quest, step, cue))
                self.assertEqual(event.next_line, self.clock() + duration)
                waits.append((event.spec.quest, step, duration, [cue for cue, _ in cues]))
                deadline = event.next_line
                if duration:
                    self.clock.now = deadline - .001
                    refresh()
                    read()
                    self.assertEqual((event.step, event.next_line), (step, deadline))
                self.clock.now = deadline
                refresh()
                if fail_save and index == len(lines) - 1:
                    before = copy.deepcopy(self.store.state)
                    saved = self.store.path.read_bytes()
                    with patch('native_inventory_store.atomic_replace', side_effect=OSError('chapter dialogue save failed')):
                        with self.assertRaisesRegex(OSError, 'chapter dialogue save failed'):
                            read()
                    self.assertEqual(self.store.state, before)
                    self.assertEqual(self.store.path.read_bytes(), saved)
                    self.assertEqual(event.next_line, deadline)
                    save_retries.append((event.spec.quest, step))
                packets = read()
            self.assertEqual(event.step, step + 1)
            return packets

        def follow(slot, route):
            step = event.step
            packets = []
            for _ in range(180):
                world = self.session.npcs
                point = world.points[str(slot)]
                z = world.height_details[str(slot)]['physical_z'] if str(slot) in world.height_details else height(
                    point['x'], point['y'], point['layer'], world.map_id)
                self.sample(point['x'], point['y'], point['layer'], z=z)
                for _ in range(3):
                    world.poll_replies()
                packets += read()
                if event.step != step:
                    break
                movement = event.path if event.spec.quest == 43436 else event.walk if event.spec.quest == 5453 else event.movement
                deadlines = [t for t in (movement.ready_at, movement.jump_at,
                    movement.walk.arrival if movement.walk else None) if t is not None and t > self.clock()]
                self.clock.now = min(deadlines) if deadlines else self.clock() + .001
            self.assertEqual(event.step, step + 1, (event.spec.quest, step, movement.leg))
            point = self.session.npcs.points[str(slot)]
            dest = route[-1]
            self.assertEqual((point['x'], point['y'], point['layer']), (dest[0], dest[1], dest[3]))
            paths.append((event.spec.quest, step, route, sum(fixture.op(p) == 7 for p in packets)))
            return packets

        cold()
        checkpoint = copy.deepcopy(self.store.state)
        self.assertEqual((checkpoint.story_opening['quest'], checkpoint.story_opening['bits']), (43436, 0))
        self.assertIn(1102090, self.session.profile['skills'])
        self.submit(43436, -1)
        enter(80750, 10757, 503361)
        dungeon = self.session.dungeon
        event = dungeon.school_event
        self.meet(10499)
        listen(((2, ((653107, 0), (279, 0))), (2, ((172, 0),))))
        self.assertEqual(sum(fixture.op(p) == 7 for p in follow(10499, guide_routes[0])), 2)
        cold()
        self.submit(43436, -1)
        enter(80750, 10757, 503361)
        dungeon, event = self.session.dungeon, self.session.dungeon.school_event
        self.assertEqual(event.step, 2)
        self.assertEqual((self.session.npcs.points['10499']['x'], self.session.npcs.points['10499']['y']), (204340, 205109))
        self.meet(10499)
        listen(((10, ((489, 10499),)), (9, ((188, 10499),)),
                (4, ((561, 0), (558, 10499))), (5, ((566, 0),))), fail_save=True)
        self.assertEqual(self.store.state.cultivation['jingmai']['nodes'], [dict(channel=1, position=0, level=1)])
        self.assertEqual(sum(fixture.op(p) == 7 for p in follow(10499, guide_routes[1])), 5)
        before_books = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('meridian books save failed')):
            with self.assertRaisesRegex(OSError, 'meridian books save failed'):
                read()
        self.assertEqual(self.store.state, before_books)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(event.step, 4)
        save_retries.append((43436, 4))
        self.assertIn(event.cue(653162), read())
        self.assertNotIn('meridian_mail', self.store.state.story_opening)
        for tid in BOOKS:
            self.assertEqual(held(self.store.state, tid) - held(before_books, tid), 1)
            self.assertTrue(all(item.flags & 1 for item in self.store.state.items if item.template_id == tid))
        self.assertIn(0x3fd, map(fixture.op, read()))
        self.load(10010)
        commit(43436, 5641)
        cold()
        for qid, following in ((5641, 5642), (5642, 5441)):
            self.submit(qid, -1)
            target, = SCHOOL_TARGETS[qid]
            self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(qid, target['index'], target['instance'])))
            commit(qid, following)
        from native_items import build_result as item_result
        from native_purchase_store import PurchaseError
        before_bag = copy.deepcopy(self.store.state)
        self.assertEqual((before_bag.bag_slots, len(before_bag.items)), (32, 32))
        with self.assertRaisesRegex(PurchaseError, 'Bag is full'):
            self.store._deliver(copy.deepcopy(before_bag), Offer('story.5441', 6003003, 1, 'points', 0, 1), 1)
        saved = self.store.path.read_bytes()
        self.submit(5441, -1)
        self.assertEqual(self.store.state, before_bag)
        self.assertEqual(self.store.path.read_bytes(), saved)
        bag, = [item for item in before_bag.items if item.template_id == 10901027]
        fight_profile = copy.deepcopy(self.session.profile['fight'])
        install = struct.pack('>BBHBIHHHi', 3, 2, bag.position, 0, 0, 0, 0, 0, 43436)
        self.assertIn(item_result(3, 0, 10901027, 43436), self.send(0x3e80, install))
        self.assertEqual(self.store.state.bag_slots, 36)
        installed, = self.store.state.installed_bags
        self.assertEqual((installed.template_id, installed.guid, installed.container, installed.position),
                         (10901027, bag.guid, 3, 0))
        self.assertCountEqual([item.guid for item in self.store.state.items] + [installed.guid],
                              [item.guid for item in before_bag.items])
        self.assertEqual(self.store.state.powers, before_bag.powers)
        self.assertEqual(self.store.state.wallets, before_bag.wallets)
        self.assertEqual(self.session.profile['fight'], fight_profile)
        self.assertIn(item_result(3, 0, 10901027, 43436), self.send(0x3e80, install))
        self.assertEqual(len(self.store.state.installed_bags), 1)
        commit(5441, 5442)
        cold()
        self.submit(5442, -1)
        mobs, skills = self.session.world_mobs, self.session.active[0]
        public_deaths, counts, public_casts = {}, Counter(), 0
        public_before = copy.deepcopy(self.store.state)
        self.assertTrue(mobs.active())
        mobs.poll_replies()
        active = active_story_groups(self.store.state.story_opening, 10010)
        goals = {target['target']: target['second'] for target in SCHOOL_TARGETS[5442]}

        def public_record():
            for key, entry in mobs.entries.items():
                tid = mobs.points[key]['template_id']
                if tid not in goals or entry['alive']:
                    continue
                token = f"{mobs.scene}:{entry['actor']}:{entry['generation']}"
                if token in public_deaths:
                    continue
                self.assertEqual(entry['hp'][0], 0)
                self.assertIn(token, mobs.state['deaths'])
                public_deaths[token] = tid
                counts[tid] += 1
            self.assertEqual(school_counts(5442, self.store.state.story_opening['bits']),
                             [min(counts[t['target']], t['second']) for t in SCHOOL_TARGETS[5442]])

        with (patch.object(skills, 'clock', self.clock), patch.object(skills.entry_skills, 'clock', self.clock),
              patch.object(self.session.fashion_summons, 'clock', self.clock)):
            for local, objective in enumerate(SCHOOL_TARGETS[5442]):
                points = [p for p in mobs.points.values() if p['point_id'] in active and p['template_id'] == objective['target']]
                self.assertGreaterEqual(len(points), objective['second'])
                for point in points:
                    if school_counts(5442, self.store.state.story_opening['bits'])[local] == objective['second']:
                        break
                    self.clock.now += 3
                    self.sample(point['x'] - 40, point['y'], point['layer'])
                    for _ in range(3):
                        mobs.poll_replies()
                    entry = mobs.entries[str(point['point_id'])]
                    target = entry['actor']
                    if not entry['alive']:
                        continue
                    self.assertIn(target, mobs.visible)
                    self.assertEqual(entry['hp'][1], int(definitions[str(point['template_id'])]['nMAX_HP']))
                    for _ in range(100):
                        mob = mobs.state['mobs'][target]
                        x, y, z, layer = mob['physical_position']
                        self.sample(x - 40, y, layer, z=z)
                        public_casts += 1
                        raw = request(ROOTS[13], 10000 + public_casts, target, actor=actor)
                        self.session.handle_request(0x172, raw)
                        self.assertTrue(skills.entry_skills.last_result['accepted'], skills.entry_skills.last_result)
                        public_record()
                        for _ in range(14):
                            self.clock.now += .1
                            self.sample(x - 40, y, layer, z=z)
                            mobs.accepted(skills.poll_replies())
                            public_record()
                            if not entry['alive']:
                                break
                            mobs.poll_replies()
                            public_record()
                        self.assertGreater(self.store.state.powers[0][0], 0)
                        if not entry['alive'] or counts[objective['target']] >= objective['second']:
                            break
                        self.clock.now += 1
                    self.assertTrue(not entry['alive'] or counts[objective['target']] >= objective['second'],
                                    (point, skills.entry_skills.last_result))
                    self.session.world_experience.settle()
                print('WANXIANG_CHAPTER362_WORLD=' + json.dumps(dict(counts=dict(counts), casts=public_casts)), flush=True)
        self.assertEqual(set(counts), set(goals))
        for tid, required in goals.items():
            self.assertGreaterEqual(counts[tid], required)
        world_experience = sum(int(definitions[str(tid)]['nExperience']) for tid in public_deaths.values())
        self.assertEqual(earned(self.store.state) - earned(public_before), world_experience)
        self.assertFalse(self.store.state.world_experience['pending'])
        self.assertEqual(self.store.state.powers, public_before.powers)
        commit(5442, 5444)
        target, = SCHOOL_TARGETS[5444]
        self.submit(5444, -1)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(5444, target['index'], target['instance'])))
        commit(5444, 5443)
        cold()
        self.submit(5443, -1)

        def enter_panlong():
            packets = enter(80064, 10701, 503302)
            e = self.session.dungeon.hangzhou_battle
            self.assertIn(e.cue(40852), packets)
            return e

        event = enter_panlong()
        dungeon, skills = self.session.dungeon, self.session.active[0]
        rows = list(dungeon.rows)
        self.assertEqual([(r['boss_id'], r['template_id'], r['position']['x'], r['position']['y'],
                           r['position']['layer']) for r in rows], [tuple(p) for p in original['combat_points']])
        self.assertEqual([Counter(r['template_id'] for r in rows[a:b]) for a, b in ((0, 22), (22, 23), (23, 41), (41, 65), (65, 70))],
            [{20104051: 6, 20104049: 8, 20104050: 8}, {20104101: 1}, {20104049: 8, 20104050: 8, 20104051: 2},
             {20104030: 6, 20104031: 6, 20104032: 12}, {20104033: 4, 20104052: 1}])
        battle_before = copy.deepcopy(self.store.state)
        killed, segment_killed, player_deaths, revives, casts = [], [], 0, 0, 0

        def record(packets):
            nonlocal player_deaths, revives
            for packet in packets:
                if fixture.op(packet) == 0x53d:
                    revives += 1
                if fixture.op(packet) != 0x533:
                    continue
                target = int.from_bytes(packet[16:24], 'big')
                if target == actor:
                    player_deaths += 1
                    continue
                self.assertNotIn(target, killed)
                self.assertEqual(dungeon.context['hp'][str(target)][0], 0)
                killed.append(target)
                segment_killed.append(target)
            self.assertCountEqual(dungeon.context['dead'], segment_killed)
            self.assertEqual(dungeon.context['phase'], 'complete' if event.step == event.spec.done else 'active')
            return packets

        observer = record

        def speech(step, *, fail_save=False):
            self.assertEqual(event.step, step)
            return listen([(duration, ((cue, event.speakers.get(cue, 0)),))
                           for duration, cue in event.speeches[step]], fail_save=fail_save)

        def travel(step):
            self.assertEqual(event.step, step)
            slot, start, end = event.paths[step]
            return follow(slot, original['npc_paths'][slot][start:end])

        def fight(index, row):
            nonlocal casts
            point = row['position']
            route = original['approaches'].get(str(row['boss_id']))
            self.clock.now += 4
            self.sample(point['x'] - 40, point['y'], point['layer'], z=route[0][2] if route else height(point['x'], point['y'], point['layer'], self.session.npcs.map_id))
            for _ in range(3):
                record(dungeon.poll_replies())
            target = actor_id(dungeon.instance, row['boss_id'])
            self.assertEqual(dungeon.index, index)
            self.assertIsNotNone(dungeon.boss, (index, self.fixture.events[-5:]))
            boss = dungeon.boss
            self.assertEqual(boss['actor'], target)
            self.assertEqual(boss['hp'][1], int(definitions[str(row['template_id'])]['nMAX_HP']))
            with (patch.object(skills, 'clock', self.clock), patch.object(skills.entry_skills, 'clock', self.clock),
                  patch.object(self.session.fashion_summons, 'clock', self.clock)):
                for hit in range(240):
                    boss = dungeon.boss
                    physical, _ = unit_position(boss, self.clock())
                    self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                    record(dungeon.poll_replies())
                    boss = dungeon.boss
                    if self.store.state.powers[0][0] <= 0:
                        dead, step = list(dungeon.context['dead']), event.step
                        self.assertIsNotNone(dungeon.dead_at)
                        self.clock.now = dungeon.dead_at
                        self.assertIn(0x53d, map(fixture.op, record(dungeon.poll_replies())))
                        self.assertEqual(dungeon.context['dead'], dead)
                        self.assertEqual(event.step, step)
                        self.assertEqual(self.store.state.powers[0][0], self.store.state.powers[0][1])
                        boss = dungeon.boss
                        physical, _ = unit_position(boss, self.clock())
                        self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                    casts += 1
                    raw = request(ROOTS[13], 30000 + casts, target, actor=actor)
                    record(self.session.handle_request(0x172, raw))
                    self.assertTrue(skills.entry_skills.last_result['accepted'], (index, hit, skills.entry_skills.last_result))
                    for _ in range(14):
                        self.clock.now += .1
                        physical, _ = unit_position(boss, self.clock())
                        self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                        record(dungeon.accepted(skills.poll_replies()))
                        if boss['hp'][0] == 0:
                            break
                        record(dungeon.poll_replies())
                        if self.store.state.powers[0][0] <= 0:
                            break
                        boss = dungeon.boss
                    if boss['hp'][0] == 0:
                        break
                    self.clock.now += 1
            self.assertEqual(boss['hp'][0], 0, (index, casts, boss['hp']))
            self.assertIn(target, killed)
            self.assertEqual(event.step, event.combat_steps[index] + 1)
            saved_bits = event.step
            record(self.session.handle_request(0x172, raw))
            self.assertEqual(event.step, saved_bits)
            print('WANXIANG_CHAPTER362_PRIVATE=' + json.dumps(dict(defeated=index + 1, casts=casts,
                player_deaths=player_deaths, revives=revives), ensure_ascii=False), flush=True)

        speech(0)
        for index, row in enumerate(rows):
            if index == 22:
                point = self.session.npcs.points['9765']
                self.sample(point['x'], point['y'], point['layer'], z=14042)
                for _ in range(3):
                    self.session.npcs.poll_replies()
                speech(23)
                travel(24)
            if index == 23:
                speech(26)
            if index == 41:
                travel(45)
                read()
                self.assertFalse(event.next_line)
                cold()
                segment_killed.clear()
                self.submit(5443, -1)
                event = enter_panlong()
                dungeon, skills = self.session.dungeon, self.session.active[0]
                self.assertEqual((event.step, dungeon.index), (46, 41))
                self.meet(9986)
                speech(46, fail_save=True)
                travel(47)
            if index == 65:
                speech(72)
            fight(index, row)
        self.assertEqual(len(killed), 70)
        self.assertEqual(player_deaths, revives)
        for field in ('wallets', 'actor_experience', 'items', 'equipped', 'skill_books'):
            self.assertEqual(getattr(self.store.state, field), getattr(battle_before, field), field)
        travel(78)
        self.assertEqual((self.session.npcs.points['9985']['x'], self.session.npcs.points['9985']['y']), (249581, 168729))
        read()
        self.assertFalse(event.next_line)
        self.meet(9985)
        speech(79)
        travel(80)
        speech(81, fail_save=True)
        self.assertEqual(event.step, 82)
        self.assertEqual(dungeon.context['phase'], 'complete')
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.load(10010)
        commit(5443, 5450)
        cold()
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (5450, 0))
        self.assertEqual(completed, [43436, 5641, 5642, 5441, 5442, 5444, 5443])
        gained = world_experience + sum(REWARDS[qid]['experience'] for qid in completed if qid in REWARDS)
        expected_level, expected_xp = 1, earned(checkpoint) + gained
        while expected_xp >= thresholds[13, expected_level]:
            expected_xp -= thresholds[13, expected_level]
            expected_level += 1
        self.assertEqual((self.session.role['level'], self.store.state.actor_experience['current']),
                         (expected_level, expected_xp))
        for wallet, key in (('bound_silver', 'silver'), ('xiuwei', 'xiuwei')):
            self.assertEqual(self.store.state.wallets.get(wallet, 0) - checkpoint.wallets.get(wallet, 0),
                sum(REWARDS[qid].get(key, 0) for qid in completed if qid in REWARDS))
        self.assertEqual(self.store.state.equipped, checkpoint.equipped)
        self.assertEqual(earned(self.store.state) - earned(checkpoint), gained)
        self.assertEqual([step for quest, step, _, _ in paths if quest == 5443], [24, 45, 47, 78, 80])
        self.assertEqual(sum(duration for quest, _, duration, _ in waits if quest == 43436), 32)
        self.assertEqual(sum(duration for quest, _, duration, _ in waits if quest == 5443), 91)
        for tid in BOOKS:
            self.assertEqual(held(self.store.state, tid) - held(checkpoint, tid), 1)
        self.assertFalse(any(item.template_id in (6102004, 6302004, 6402004, 6502004, 6202004,
            6602004, 6702004, 6802004, 6902004) for item in self.store.state.items))
        print(f'WANXIANG_CHAPTER362_{mode}_EVIDENCE=' + json.dumps(dict(checkpoint=not fresh, fresh=fresh,
            start_quest=43436, start_bits=0, completed=completed, chapter_from=362, chapter_to=363,
            public_kills=dict(counts), public_casts=public_casts, world_experience=world_experience,
            private_kills=len(killed), private_casts=casts, repeated_inputs=len(killed), player_deaths=player_deaths,
            revives=revives, cold_relogins=cold_relogins, save_retries=save_retries, original_waits=waits,
            original_paths=paths, quest=5450, bits=0, map_id=self.session.npcs.map_id,
            level=self.session.role['level'], experience=self.store.state.actor_experience['current'],
            bound_silver=self.store.state.wallets['bound_silver'], xiuwei=self.store.state.wallets['xiuwei'],
            bag_slots=self.store.state.bag_slots, installed_bags=[(i.template_id, i.guid) for i in self.store.state.installed_bags],
            hp=self.store.state.powers[0], mp=self.store.state.powers[1], temporary_root=str(self.fixture.root)),
            ensure_ascii=False), flush=True)
        # 5450是同角色连续验证的中间交接；以下沿原363章继续，止于5646原20级门槛。
        handoff = copy.deepcopy(self.store.state)
        handoff_completed = list(completed)
        handoff_cold = cold_relogins
        handoff_casts, handoff_kills = casts, len(killed)
        handoff_deaths, handoff_revives = player_deaths, revives
        later_world_deaths, later_public_casts = {}, 0
        self.assertEqual((self.session.role['level'], handoff.actor_experience['current']), (expected_level, expected_xp))
        self.assertEqual(handoff.powers, self.persisted().powers)
        self.submit(5450, -1)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(5450, 0, 14286)))
        commit(5450, 5644)
        self.assertNotIn(14282, active_story_groups(self.store.state.story_opening, 10010))
        later_public_before = copy.deepcopy(self.store.state)
        for public_quest, following in ((5644, 5645), (5645, 5451)):
            self.submit(public_quest, -1)
            mobs, skills = self.session.world_mobs, self.session.active[0]
            mobs.clock = self.clock
            mobs.poll_replies()
            active = active_story_groups(self.store.state.story_opening, 10010)
            goals = {t['target']: t['second'] for t in SCHOOL_TARGETS[public_quest]}
            later_counts = Counter()

            def later_world_record():
                for key, entry in mobs.entries.items():
                    tid = mobs.points[key]['template_id']
                    if tid not in goals or entry['alive']:
                        continue
                    token = f"{mobs.scene}:{entry['actor']}:{entry['generation']}"
                    if token in later_world_deaths:
                        continue
                    self.assertEqual(entry['hp'][0], 0)
                    self.assertIn(token, mobs.state['deaths'])
                    later_world_deaths[token] = tid
                    later_counts[tid] += 1
                self.assertEqual(school_counts(public_quest, self.store.state.story_opening['bits']),
                    [min(later_counts[t['target']], t['second']) for t in SCHOOL_TARGETS[public_quest]])

            with (patch.object(skills, 'clock', self.clock), patch.object(skills.entry_skills, 'clock', self.clock),
                  patch.object(self.session.fashion_summons, 'clock', self.clock)):
                for local, objective in enumerate(SCHOOL_TARGETS[public_quest]):
                    points = [p for p in mobs.points.values() if p['point_id'] in active and p['template_id'] == objective['target']]
                    self.assertGreaterEqual(len(points), objective['second'])
                    if public_quest == 5645:
                        self.assertEqual([p['point_id'] for p in points], [14282])
                    for point in points:
                        if school_counts(public_quest, self.store.state.story_opening['bits'])[local] == objective['second']:
                            break
                        self.clock.now += 3
                        self.sample(point['x'] - 40, point['y'], point['layer'])
                        for _ in range(4):
                            mobs.poll_replies()
                            entry = mobs.entries[str(point['point_id'])]
                            if entry['actor'] in mobs.visible or not entry['alive']:
                                break
                            self.clock.now = max(self.clock() + .1, mobs.retry_at)
                            self.sample(point['x'] - 40, point['y'], point['layer'])
                        target = entry['actor']
                        if not entry['alive']:
                            continue
                        self.assertIn(target, mobs.visible, (public_quest, point['point_id'],
                            self.clock(), mobs.retry_at, mobs.pending,
                            mobs.heights.get(str(point['point_id'])), mobs._sample()))
                        self.assertEqual(entry['hp'][1], int(definitions[str(point['template_id'])]['nMAX_HP']))
                        for _ in range(300):
                            mob = mobs.state['mobs'][target]
                            x, y, z, layer = mob['physical_position']
                            self.sample(x - 40, y, layer, z=z)
                            later_public_casts += 1
                            raw = request(ROOTS[13], 15000 + later_public_casts, target, actor=actor)
                            self.session.handle_request(0x172, raw)
                            self.assertTrue(skills.entry_skills.last_result['accepted'], skills.entry_skills.last_result)
                            later_world_record()
                            for _ in range(14):
                                self.clock.now += .1
                                self.sample(x - 40, y, layer, z=z)
                                mobs.accepted(skills.poll_replies())
                                later_world_record()
                                if not entry['alive']:
                                    break
                                mobs.poll_replies()
                                later_world_record()
                            self.assertGreater(self.store.state.powers[0][0], 0)
                            if not entry['alive'] or later_counts[objective['target']] >= objective['second']:
                                break
                            self.clock.now += 1
                        self.assertTrue(not entry['alive'] or later_counts[objective['target']] >= objective['second'])
                        self.session.world_experience.settle()
            for tid, required in goals.items():
                self.assertGreaterEqual(later_counts[tid], required)
            print('WANXIANG_CHAPTER363_WORLD=' + json.dumps(dict(quest=public_quest,
                counts=dict(later_counts), casts=later_public_casts)), flush=True)
            commit(public_quest, following)
        later_world_experience = sum(int(definitions[str(tid)]['nExperience']) for tid in later_world_deaths.values())
        self.assertEqual(earned(self.store.state) - earned(later_public_before), later_world_experience)
        self.assertFalse(self.store.state.world_experience['pending'])
        commit(5451, 5656)
        for qid, index, slot, following in ((5656, 0, 14286, 5657), (5657, 2, 10566, 5658),
                                           (5658, 1, 10565, 5452)):
            self.submit(qid, -1)
            self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(qid, index, slot)))
            commit(qid, following)
        commit(5452, 5453)
        cold()
        self.submit(5453, -1)

        forge_lines = {
            0: ((4.8, ((9869, 0), (65, 0))), (5, ((1843, 0),)), (5, ((1844, 0),)),
                (4, ((75, 10004),)), (4, ((1849, 0), (79, 0))), (5, ((84, 10004),)),
                (8, ((89, 0),)), (6, ((95, 10004),)), (5, ((100, 0),)), (3, ((105, 10004),)),
                (5, ((110, 10005),)), (5, ((124, 0),)), (4, ((129, 10005), (9895, 10005))),
                (4, ((138, 0),)), (4, ((143, 10005),)), (3, ((1860, 0), (8195, 10005))),
                (.5, ((1863, 0),))),
            1: ((5, ((3130, 10005), (32, 0))),),
            2: ((2, ((2266, 0),)), (5, ((3355, 10039),)),
                (8, ((2294, 0), (2298, 0), (3154, 10008))), (7, ((7306, 0), (2316, 0))),
                (6, ((2320, 0), (9733, 10008)))),
            18: ((6, ((9743, 10039),)), (4, ((9747, 10038),))),
            49: ((1.8, ((9854, 0),)), (2, ((9810, 0), (9813, 10039))), (4, ((9819, 10036),)),
                 (2, ((9821, 0), (9826, 10036))), (5.6, ((9832, 10039),)), (5.6, ((9837, 10036),)),
                 (2, ((3285, 10039),)), (1.4, ((8122, 10038), (8126, 0))), (6, ((3291, 10036),)),
                 (5, ((3297, 0),)), (4.5, ((3303, 10036),)), (.5, ((3313, 0),))),
            51: ((1.8, ((3051, 0),)),),
            53: ((9, ((5619, 0), (5631, 10037))), (4, ((3067, 0),)), (7, ((3073, 10037),)),
                 (7, ((3079, 10037),)), (.5, ((3091, 0),))),
        }
        original = HANGZHOU['5453']
        segment_killed.clear()
        enter(80090, 10705, 503306)
        dungeon, event, skills = self.session.dungeon, self.session.dungeon.hangzhou_battle, self.session.active[0]
        forge_before = copy.deepcopy(self.store.state)
        forge_casts, forge_kills = casts, len(killed)
        self.sample(314146, 178579, 1)
        read()
        read()
        self.assertEqual((event.step, event.next_line), (0, 0))
        self.meet(10004)
        listen(forge_lines[0])
        self.meet(10004)
        read()
        read()
        self.assertEqual((event.step, event.next_line), (1, 0))
        self.meet(10005)
        listen(forge_lines[1])
        self.sample(307027, 173035)
        for _ in range(3):
            self.session.npcs.poll_replies()
        listen(forge_lines[2])
        rows = list(dungeon.rows)
        self.assertEqual([(r['boss_id'], r['template_id'], r['position']['x'], r['position']['y'], r['position']['layer'])
                          for r in rows], [tuple(p) for p in original['combat_points']])
        self.assertEqual(len(rows), 46)
        for index, row in enumerate(rows):
            if index in (15, 45):
                self.sample(307027, 173035)
                for _ in range(3):
                    self.session.npcs.poll_replies()
                listen(forge_lines[event.step], fail_save=index == 45)
            if index == 15:
                self.assertEqual((event.step, dungeon.index), (19, 14))
                cold()
                segment_killed.clear()
                self.submit(5453, -1)
                enter(80090, 10705, 503306)
                dungeon, event, skills = self.session.dungeon, self.session.dungeon.hangzhou_battle, self.session.active[0]
                self.assertEqual((event.step, dungeon.index), (19, 15))
            fight(index, row)
        self.assertEqual(len(killed) - forge_kills, 46)
        for field in ('wallets', 'actor_experience', 'items', 'equipped', 'skill_books'):
            self.assertEqual(getattr(self.store.state, field), getattr(forge_before, field), field)
        self.sample(307027, 173035)
        for _ in range(3):
            self.session.npcs.poll_replies()
        listen(forge_lines[51])
        follow(10037, original['yan_path'])
        self.assertEqual(event.step, 53)
        self.meet(10037)
        listen(forge_lines[53], fail_save=True)
        self.assertEqual((event.step, dungeon.context['phase']), (54, 'complete'))
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.load(10010)
        self.assertEqual((self.session.travel.location['x'], self.session.travel.location['y']), (307738, 173204))
        commit(5453, 5454)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(5454, 0, 14298)))
        commit(5454, 5649)
        t, = SCHOOL_TARGETS[5649]
        story = self.session.calendar.force_quick.story
        self.sample(t['x'], t['y'], 1)
        self.assertNotIn(q.EVENT_NOTIFY, map(fixture.op, story.poll()))
        self.sample(t['x'], t['y'], t['layer'])
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, story.poll()))
        commit(5649, 5455)
        commit(5455, 5651)
        before = copy.deepcopy(self.store.state)
        self.assertNotIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(5651, 1, 14297)))
        self.assertEqual(self.store.state.story_opening, before.story_opening)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(5651, 3, 14297)))
        commit(5651, 5456)
        commit(5456, 5457)
        cold()
        self.submit(5457, -1)

        def enter_vault():
            spy = self.meet(10571)
            self.assertNotIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', spy, 1010404302, 0))))
            self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', spy, 1010410200, 0))))
            self.assertEqual(self.store.state.travel['pending']['teleport_id'], 201)
            self.load(10010)
            mo = self.meet(9776)
            self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', mo, 1010404302, 0))))
            self.assertEqual(self.store.state.travel['instance']['plane_id'], 503304)
            self.load(10703)

        original = HANGZHOU['5457']
        segment_killed.clear()
        enter_vault()
        dungeon, event, skills = self.session.dungeon, self.session.dungeon.hangzhou_battle, self.session.active[0]
        vault_before = copy.deepcopy(self.store.state)
        vault_casts, vault_kills = casts, len(killed)

        def vault_speech(step, *, fail_save=False):
            self.assertEqual(event.step, step)
            self.sample(310852, 113003)
            for _ in range(3):
                self.session.npcs.poll_replies()
            return listen([(delay, ((cue, slot),)) for cue, slot, delay in event.dialogue_steps[step]], fail_save=fail_save)

        self.sample(310852, 113003, 1)
        read()
        read()
        self.assertEqual((event.step, event.next_line), (0, 0))
        vault_speech(0)
        rows = list(dungeon.rows)
        self.assertEqual([(r['boss_id'], r['template_id'], r['position']['x'], r['position']['y'], r['position']['layer'])
                          for r in rows], [tuple(p) for p in original['combat_points']])
        self.assertEqual(len(rows), 55)
        for index, row in enumerate(rows):
            if index in (7, 14, 16):
                vault_speech(event.step)
            if index == 31:
                self.assertEqual((event.step, dungeon.index), (35, 30))
                cold()
                segment_killed.clear()
                self.submit(5457, -1)
                enter_vault()
                dungeon, event, skills = self.session.dungeon, self.session.dungeon.hangzhou_battle, self.session.active[0]
                self.assertEqual((event.step, dungeon.index), (35, 31))
            fight(index, row)
        self.assertEqual(len(killed) - vault_kills, 55)
        for field in ('wallets', 'actor_experience', 'items', 'equipped', 'skill_books'):
            self.assertEqual(getattr(self.store.state, field), getattr(vault_before, field), field)
        self.submit(5457, -1)
        vault_speech(59, fail_save=True)
        self.assertIn((5457, 59, 73, [210555]), waits)
        self.assertEqual(event.step, 60)
        read()
        read()
        self.assertEqual(event.next_line, 0)
        self.meet(10013)
        listen([(delay, ((cue, slot),)) for cue, slot, delay in event.dialogue_steps[60]], fail_save=True)
        self.assertEqual((event.step, dungeon.context['phase']), (61, 'complete'))
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.load(10010)
        self.assertEqual((self.session.travel.location['x'], self.session.travel.location['y']), (310379, 114827))
        commit(5457, 5653)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(5653, 0, 11583)))
        commit(5653, 5654)
        guide = self.meet(11583)
        self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', guide, 1010410300, 0))))
        self.assertEqual(self.store.state.travel['pending']['teleport_id'], 16121)
        self.load(10010)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(5654, 1, 11706)))
        commit(5654, 5458)
        commit(5458, 5646)
        gate, = SCHOOL_TARGETS[5646]
        self.assertEqual((gate['kind'], gate['target']), ('QRT_LEVEL_UP', 20))
        self.assertLess(self.session.role['level'], gate['target'])
        before = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        for _ in range(2):
            self.assertNotIn(q.EVENT_NOTIFY, map(fixture.op, self.session.calendar.force_quick.story.poll()))
            self.submit(5646, -1)
            self.assertEqual(self.store.state.story_opening, before.story_opening)
            self.assertEqual(self.store.path.read_bytes(), saved)
        cold()
        self.submit(5646, -1)
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (5646, 0))
        self.assertEqual(player_deaths, revives)
        self.assertEqual(self.store.state.equipped, handoff.equipped)
        self.assertEqual(self.store.state.bag_slots, 36)
        continued = completed[len(handoff_completed):]
        self.assertEqual(continued, [5450, 5644, 5645, 5451, 5656, 5657, 5658, 5452, 5453,
                                     5454, 5649, 5455, 5651, 5456, 5457, 5653, 5654, 5458])
        continuation_xp = later_world_experience + sum(REWARDS[qid]['experience'] for qid in continued if qid in REWARDS)
        self.assertEqual(earned(self.store.state) - earned(handoff), continuation_xp)
        for wallet, key in (('bound_silver', 'silver'), ('xiuwei', 'xiuwei')):
            self.assertEqual(self.store.state.wallets.get(wallet, 0) - handoff.wallets.get(wallet, 0),
                sum(REWARDS[qid].get(key, 0) for qid in continued if qid in REWARDS))
        print(f'WANXIANG_CHAPTER363_{mode}_EVIDENCE=' + json.dumps(dict(checkpoint=not fresh, fresh=fresh,
            continuous_start=43436, intermediate_quest=5450, intermediate_bits=0, completed=continued,
            public_kills=dict(Counter(later_world_deaths.values())), public_casts=later_public_casts,
            world_experience=later_world_experience, private_kills=len(killed) - handoff_kills,
            private_casts=casts - handoff_casts, forge_casts=vault_casts - forge_casts, vault_casts=casts - vault_casts,
            player_deaths=player_deaths - handoff_deaths, revives=revives - handoff_revives,
            cold_relogins=cold_relogins - handoff_cold, total_cold_relogins=cold_relogins,
            save_retries=save_retries, original_waits=[row for row in waits if row[0] in (5453, 5457)],
            quest=5646, bits=0, map_id=self.session.npcs.map_id, required_level=20,
            level=self.session.role['level'], experience=self.store.state.actor_experience['current'],
            bound_silver=self.store.state.wallets['bound_silver'], xiuwei=self.store.state.wallets['xiuwei'],
            bag_slots=self.store.state.bag_slots, hp=self.store.state.powers[0], mp=self.store.state.powers[1],
            temporary_root=str(self.fixture.root)), ensure_ascii=False), flush=True)


    def test_fresh_partial_cold_relogin_and_first_reward_atomic_retry_once(self):
        baseline = copy.deepcopy(self.store.state)
        self.submit(31, -1)
        self.submit(32, -1)
        self.submit(1, -1)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(31, 0, 927)))
        self.submit(31)
        self.assertEqual(self.store.state.story_opening['quest'], 32)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(32, 1, 136)))
        partial = copy.deepcopy(self.store.state.story_opening)
        self.assertNotEqual(partial['bits'], 0)
        self.submit(32, -1)
        self.submit(1, -1)
        self.cold_relogin()
        self.assertEqual(self.store.state.story_opening, partial)
        self.submit(32, -1)
        point = self.session.npcs.points['143']
        unopened = self.send(q.NPC_TALK_REQ, struct.pack('>IQi', 32, point['actor'], 2))
        self.assertNotIn(q.EVENT_NOTIFY, map(fixture.op, unopened))
        self.assertEqual(self.store.state.story_opening, partial)
        repeated = self.talk(32, 1, 136)
        self.assertNotIn(q.EVENT_NOTIFY, map(fixture.op, repeated))
        self.assertEqual(self.store.state.story_opening, partial)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(32, 2, 143)))
        self.submit(32)
        self.assertEqual(self.store.state.story_opening['quest'], 1)
        before = copy.deepcopy(self.store.state)
        saved_bytes = self.store.path.read_bytes()
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('wanxiang first reward replace failed')) as replace:
            failed = self.submit(1, -1)
        replace.assert_called_once()
        self.assertEqual(Path(replace.call_args.args[1]), self.store.path)
        self.assertNotIn(q.build_result(q.COMMIT_RSP, 1, 0), failed)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved_bytes)
        self.assertEqual(self.persisted().story_opening, before.story_opening)
        self.assertFalse(list(self.store.path.parent.glob(self.store.path.name + '.*.tmp')))
        self.cold_relogin()
        self.assertEqual(self.store.state.story_opening, before.story_opening)
        self.submit(1)
        rewarded = copy.deepcopy(self.store.state)
        self.assertEqual(rewarded.story_opening['quest'], 2)
        self.assertEqual(len(rewarded.story_opening['receipt']), len(before.story_opening['receipt']) + 1)
        self.assertEqual(rewarded.wallets, dict(before.wallets, bound_silver=before.wallets.get('bound_silver', 0) + 20))
        self.assertEqual(rewarded.actor_experience['current'], 15)
        reward_items = [i for i in rewarded.items if i.template_id == 6006001]
        self.assertTrue(all(type(i) is EquipmentItem for i in reward_items))
        self.assertEqual(len(reward_items), sum(i.template_id == 6006001 for i in before.items) + 1)
        self.assertEqual(rewarded.equipped, baseline.equipped)
        self.assertEqual(rewarded.powers, baseline.powers)
        self.submit(1, -1)
        self.cold_relogin()
        self.submit(1, -1)
        for field in ('story_opening', 'wallets', 'actor_experience', 'items'):
            self.assertEqual(getattr(self.persisted(), field), getattr(rewarded, field), field)
        self.submit(2, -1)
        guide = self.meet(117)
        entry = self.send(0x151a, struct.pack('>QiI', guide, 1010100701, 0))
        self.assertIn(0x3fd, map(fixture.op, entry))
        self.load(10042)
        dungeon = self.session.dungeon
        self.assertTrue(dungeon.active())
        self.assertEqual(len(dungeon.rows), 39)
        self.assertEqual(Counter(r['template_id'] for r in dungeon.rows),
            {20101001: 8, 20101002: 14, 20101003: 14, 20101005: 2, 20101012: 1})
        for row in dungeon.rows:
            self.assertEqual(row['max_hp'], int(row['original_definition']['attributes']['nMAX_HP']))
        bamboo_rows = copy.deepcopy(dungeon.rows)
        first = dungeon.rows[0]['position']
        self.sample(first['x'] - 40, first['y'], first['layer'])
        for _ in range(3):
            dungeon.poll_replies()
        self.assertIsNotNone(dungeon.boss)
        self.assertEqual(dungeon.boss['hp'], (dungeon.boss['row']['max_hp'],) * 2)
        self.assertEqual(dungeon.context['dead'], [])
        self.submit(2, -1)
        self.assertEqual((self.persisted().story_opening['quest'], self.persisted().story_opening['bits']), (2, 0))
        encounter_powers = copy.deepcopy(self.store.state.powers)
        self.assertEqual(encounter_powers[0][1], baseline.powers[0][1])
        self.assertGreater(encounter_powers[0][0], 0)
        self.assertLessEqual(encounter_powers[0][0], baseline.powers[0][0])
        self.assertEqual({k: v for k, v in encounter_powers.items() if k != 0},
                         {k: v for k, v in baseline.powers.items() if k != 0})
        bamboo_instance = copy.deepcopy(dungeon.context)
        self.cold_relogin()
        self.assertEqual(self.session.travel.disconnected_instance, bamboo_instance)
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertEqual(self.session.npcs.map_id, 10001)
        self.submit(2, -1)
        self.submit(1, -1)
        for field in ('story_opening', 'wallets', 'actor_experience', 'items'):
            self.assertEqual(getattr(self.persisted(), field), getattr(rewarded, field), field)
        guide = self.meet(117)
        self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', guide, 1010100701, 0))))
        self.load(10042)
        self.assertEqual(self.session.dungeon.rows, bamboo_rows)
        self.assertEqual(self.session.dungeon.context['dead'], [])
        self.assertNotEqual(self.session.dungeon.context['id'], bamboo_instance['id'])
        self.submit(2, -1)
        self.assertEqual((self.persisted().story_opening['quest'], self.persisted().story_opening['bits']), (2, 0))
        self.assertEqual(self.store.state.powers, encounter_powers)
        progress = copy.deepcopy(self.store.state.story_opening)
        self.clock.now += 120
        self.session.dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening, progress)
        self.submit(2, -1)
        bamboo_combat = self.clear_encounter(1)
        self.assertEqual(bamboo_combat['defeated'], 39)
        self.assertEqual(bamboo_combat['batches'], [24, 1, 12, 1, 1])
        self.submit(2, -1)
        dungeon = self.session.dungeon
        self.clock.now += 4
        dungeon.poll_replies()
        self.assertIsNotNone(dungeon.return_at)
        self.clock.now = dungeon.return_at
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.assertEqual(self.store.state.travel['pending']['scope'], 'instance_exit')
        self.load(10001)
        self.assertIsNone(self.store.state.travel['instance'])
        before_bamboo_reward = copy.deepcopy(self.store.state)
        self.submit(2)
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (3, 0))
        self.assertEqual(self.store.state.wallets['bound_silver'], before_bamboo_reward.wallets['bound_silver'] + 45)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 2002009),
                         sum(i.count for i in before_bamboo_reward.items if i.template_id == 2002009) + 5)
        saved_bytes = self.store.path.read_bytes()
        self.submit(2, -1)
        self.assertEqual(self.store.path.read_bytes(), saved_bytes)
        self.cold_relogin()
        self.submit(3, -1)
        self.submit(4, -1)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(3, 0, 146)))
        before_third_reward = copy.deepcopy(self.store.state)
        self.submit(3)
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (4, 0))
        self.assertEqual(self.store.state.wallets['bound_silver'], before_third_reward.wallets['bound_silver'] + 65)
        weapons = [i for i in self.store.state.items if i.template_id == 7501002]
        self.assertEqual(len(weapons), sum(i.template_id == 7501002 for i in before_third_reward.items) + 1)
        self.assertIs(type(weapons[-1]), EquipmentItem)
        self.assertEqual(weapons[-1].flags, 0)
        saved_bytes = self.store.path.read_bytes()
        self.submit(3, -1)
        self.assertEqual(self.store.path.read_bytes(), saved_bytes)
        self.cold_relogin()
        self.submit(4, -1)
        self.sample(270300, 329300)
        self.assertIn(0x3fd, map(fixture.op, self.session.calendar.force_quick.story.poll()))
        self.load(10041)
        self.assertEqual((self.session.dungeon.context['map_id'], self.session.dungeon.context['plane_id']),
                         (10041, 10100))
        self.assertEqual(len(self.session.dungeon.rows), 26)
        self.assertEqual(Counter(r['template_id'] for r in self.session.dungeon.rows),
                         {20101006: 10, 20101007: 8, 20101022: 1, 20101004: 6, 20101016: 1})
        self.submit(4, -1)
        self.meet(238)
        self.session.dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        self.submit(4, -1)
        water_combat = self.clear_encounter(2)
        self.assertEqual(water_combat['defeated'], 26)
        self.assertEqual(water_combat['batches'], [10, 8, 1, 6, 1])
        self.submit(4, -1)
        self.meet(237)
        self.session.dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 3)
        for x, y, layer in ((287904, 309970, 1), (289905, 309970, 0), (287949, 318528, 0)):
            self.sample(x, y, layer)
            self.assertFalse(self.session.dungeon.water_poll())
            self.assertEqual(self.store.state.story_opening['bits'], 3)
        self.sample(289904, 311970)
        self.assertTrue(self.session.dungeon.water_poll())
        self.assertEqual(self.store.state.story_opening['bits'], 4)
        self.submit(4, -1)
        self.assertIn(0x3fd, map(fixture.op, self.session.dungeon.water_poll()))
        pending = copy.deepcopy(self.store.state.travel['pending'])
        self.assertEqual(pending['scope'], 'instance_exit')
        self.assertEqual(self.send(0xd47, struct.pack('>III', 10041, 0, 0)), [])
        self.assertEqual(self.store.state.travel['pending'], pending)
        self.load(10001)
        before_water_reward = copy.deepcopy(self.store.state)
        self.submit(4)
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (17, 0))
        self.assertEqual(self.store.state.wallets['bound_silver'], before_water_reward.wallets['bound_silver'] + 90)
        self.assertEqual(sum(i.template_id == 6005001 for i in self.store.state.items),
                         sum(i.template_id == 6005001 for i in before_water_reward.items) + 1)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 2002013),
                         sum(i.count for i in before_water_reward.items if i.template_id == 2002013) + 5)
        saved_bytes = self.store.path.read_bytes()
        self.submit(4, -1)
        self.assertEqual(self.store.path.read_bytes(), saved_bytes)
        self.cold_relogin()
        self.submit(17, -1)
        from story_opening import rows
        _, completed = rows(self.store.state.story_opening, self.session.role['level'], int(time.time()))
        self.assertTrue({31, 32, 1, 2, 3, 4} <= set(completed))
        self.assertNotIn(17, completed)
        print('WANXIANG_FRESH_CHAIN_EVIDENCE=' + json.dumps(dict(
            trace=self.trace, bridge=self.bridge_counts, career=self.session.role['career'],
            level=self.session.role['level'], completed=[31, 32, 1, 2, 3, 4], cold_relogins=7,
            partial_checkpoint=partial, reward=dict(bound_silver_delta=20, experience_current=15,
                item=6006001, item_delta=1, receipt_delta=1), storage_failure_rejected=True,
            reward_duplicates_rejected=True, next_quest=17, next_bits=0, first_original_enemy_alive_before_combat=True,
            bamboo_rows=39, bamboo_cold_resume_map=10042, bamboo_explicit_exit_map=10001,
            bamboo_reentry_rows_unchanged=True,
            bamboo_dead_before_combat=[], equipment_input_sha256=self.equipment_input_sha256,
            powers_before_bamboo=baseline.powers, powers_after_bamboo=encounter_powers,
            natural_damage_persisted_after_relogin=True,
            direct_cursor_level_hp_damage_writes=False, full_bamboo_combat_verified=True,
            bamboo_combat=bamboo_combat, water_combat=water_combat, public_three_four_verified=True,
            total_bound_silver_delta=20 + 45 + 65 + 90), ensure_ascii=False))

    def test_created_wanxiang_same_actor_continuous_offline_chain_to_hangzhou5613(self):
        """正式新角色连续验证既有离线实现；10200不作原服务端成功图结论。"""
        import shutil
        import story_lingyun
        from gm_online_level import xp_thresholds
        from identity_fishing_waters import catalog
        from intro_protocol import build_generic_event
        from npc_protocol import build_npc_function_response, build_npc_talk_response
        from skill_protocol import decode_learn_all
        from story_opening import HANGZHOU, JIUHUA, PAID, REWARDS, SCHOOL_PATHS, SCHOOL_TARGETS, active_story_groups, reward_tokens, rows, school_counts, story_path
        from story_reports import WANXIANG_LINES

        began = time.perf_counter()
        root, actor, original_path = self.fixture.root, self.role['actor_id'], self.store.path
        self.addCleanup(lambda: self.assertFalse(root.exists()))
        # cleanups按逆序运行：先关闭本方法创建的Session，再清TemporaryDirectory，再核对。
        self._cleanups.insert(0, self._cleanups.pop())
        baseline_actors = {role['actor_id'] for role in self.session.roles.roles[:-1]}
        actors = baseline_actors | {actor}
        self.assertEqual(self.trace.count('create:0x2f8'), 1)
        self.assertNotIn(actor, baseline_actors)
        self.assertEqual({role['actor_id'] for role in self.session.roles.roles}, actors)
        self.assertEqual((self.session.role['career'], self.session.role['level']), (13, 1))
        path = story_path(27000, 13)
        self.assertEqual(path, SCHOOL_PATHS[13])
        self.assertEqual(path[:24], (*JIUHUA, 27000, 29, 17170, 3485, 17171, 3486, 5414))
        initial = copy.deepcopy(self.store.state)
        epoch = int(time.time()) - self.clock()
        thresholds = xp_thresholds()
        completed, encounters, flight_credits, dialogue_seconds = [], [], [], []
        cold_logins, revives = 0, 0
        skill_inputs = Counter()
        tracked = set()
        bamboo_returns = []
        fields = ('story_opening', 'wallets', 'actor_experience', 'items', 'equipped', 'powers',
                  'world_experience', 'skill_books', 'cultivation', 'achievements', 'bag_slots',
                  'installed_bags', 'bag_expansion_history')
        helper_environment = patch.dict(OpeningTests.fly_lesson.__globals__, op=fixture.op)
        helper_environment.start()
        self.addCleanup(helper_environment.stop)

        def bind():
            session = self.session
            session.npcs.clock = session.dungeon.clock = session.travel.clock = self.clock
            skills = session.active[0]
            skills.clock = skills.entry_skills.clock = session.fashion_summons.clock = self.clock
            session.world_mobs.clock = self.clock
            session.calendar.force.clock = session.calendar.force_quick.clock = lambda: epoch + self.clock()
            if session not in tracked:
                original = session.handle_request

                def handle(mid, raw):
                    if mid == 0x172:
                        skill_inputs[int.from_bytes(raw[32:36], 'big')] += 1
                    return original(mid, raw)

                observer = patch.object(session, 'handle_request', side_effect=handle)
                observer.start()
                self.addCleanup(observer.stop)
                tracked.add(session)

        def load(mid):
            bind()
            packets = self.load(mid)
            bind()
            return packets

        def poll_story():
            return self.session.calendar.force_quick.story.poll()

        def reject(qid):
            state, saved = copy.deepcopy(self.store.state), self.store.path.read_bytes()
            self.submit(qid, -1)
            self.assertEqual(self.store.state, state)
            self.assertEqual(self.store.path.read_bytes(), saved)

        def earned(state):
            value = state.actor_experience
            if not value:
                return 0
            return value['current'] + sum(thresholds[13, level] for level in range(1, value['level']))

        def commit(qid, following):
            self.assertEqual(self.store.state.story_opening['quest'], qid)
            before = copy.deepcopy(self.store.state)
            inner = fixture.partner_request(q.COMMIT_REQ, actor, struct.pack('>IBI', qid, 0, 0))
            token = self.session.calendar.force_quick.nonce + '.' + hashlib.sha256(inner).hexdigest()
            packets = self.submit(qid)
            bind()
            self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']),
                             (following, 0))
            reward = REWARDS.get(qid)
            receipts = [*reward_tokens(before.story_opening), *([token] if qid in PAID else [])]
            self.assertEqual(reward_tokens(self.store.state.story_opening), receipts)
            self.assertEqual(earned(self.store.state) - earned(before), reward['experience'] if reward else 0)
            self.assertEqual(self.store.state.wallets['bound_silver'] - before.wallets['bound_silver'],
                             reward['silver'] if reward else 0)
            self.assertEqual(self.store.state.wallets.get('xiuwei', 0) - before.wallets.get('xiuwei', 0),
                             reward.get('xiuwei', 0) if reward else 0)
            if reward:
                for good in reward['goods']:
                    if good['career'] not in (None, 13):
                        continue
                    if good['kind'] == 'skill':
                        self.assertTrue(good['id'] in self.session.profile['skills'] or
                                        good['id'] in self.session.active[0].groups, good)
                    else:
                        count = lambda items: sum(1 if type(item) is EquipmentItem else item.count
                            for item in items if item.template_id == good['id'])
                        self.assertEqual(count(self.store.state.items) - count(before.items), good['count'])
                        self.assertTrue(all(item.flags == int(good['bound']) for item in self.store.state.items
                                            if item.template_id == good['id']))
            completed.append(qid)
            self.assertEqual(completed, list(path[:len(completed)]))
            reject(qid)
            self.assert_persisted_state()
            print('WANXIANG_CONTINUOUS_OFFLINE_COMMIT=' + json.dumps(dict(quest=qid, following=following,
                level=self.session.role['level'], powers=self.store.state.powers,
                elapsed=round(time.perf_counter() - began, 3)), ensure_ascii=False), flush=True)
            return packets

        def cold(mid):
            nonlocal cold_logins
            before, profile = copy.deepcopy(self.store.state), copy.deepcopy(self.session.profile)
            learned = decode_learn_all(self.session.active[0].learn_packet)
            level = self.session.role['level']
            disconnected = before.travel['instance']
            self.assert_persisted_state()
            self.session.close()
            self.fresh_session()
            self.select_role(mid)
            load(mid)
            self.assertIsNone(self.store.state.travel['instance'])
            if disconnected is not None:
                self.assertEqual(self.session.travel.disconnected_instance, disconnected)
                self.assertEqual(self.session.travel.restored_instance_id, 0)
            self.assertEqual((self.session.role['actor_id'], self.store.path), (actor, original_path))
            self.assertEqual({role['actor_id'] for role in self.session.roles.roles}, actors)
            self.assertEqual(self.session.role['level'], level)
            for field in fields:
                expected, current = getattr(before, field), getattr(self.store.state, field)
                if field in ('items', 'equipped', 'installed_bags'):
                    expected = {item.guid: item for item in expected}
                    current = {item.guid: item for item in current}
                self.assertEqual(current, expected, field)
            for field in ('skills', 'primary', 'fight', 'powers'):
                self.assertEqual(self.session.profile[field], profile[field], field)
            self.assertEqual(decode_learn_all(self.session.active[0].learn_packet), learned)
            live = self.session.active[1].bag.effect_handler.powers
            for index, pair in self.store.state.powers.items():
                self.assertEqual(live[index], pair)
            self.assert_persisted_state()
            cold_logins += 1

        def fight(count, prior, finished, expected_batches):
            nonlocal revives
            bind()
            dungeon, skills = self.session.dungeon, self.session.active[0]
            before = copy.deepcopy(self.store.state)
            targets = {actor_id(dungeon.instance, row['boss_id']) for row in dungeon.rows}
            killed, batches, player_deaths = [], [], []
            casts, recovered = 0, 0
            self.assertEqual(len(targets), count)
            self.assertEqual(before.story_opening['bits'], prior)

            def record(packets):
                for packet in packets:
                    if fixture.op(packet) == 0x533:
                        target = int.from_bytes(packet[16:24], 'big')
                        if target == actor:
                            player_deaths.append(self.clock())
                            continue
                        self.assertIn(target, targets)
                        self.assertNotIn(target, killed)
                        self.assertEqual(dungeon.dungeon_units[target]['hp'][0], 0)
                        self.assertEqual(dungeon.context['hp'][str(target)][0], 0)
                        killed.append(target)
                    if packet == build_generic_event(0, 10200, 187101):
                        self.assertEqual(dungeon.return_at - self.clock(), 6)
                        bamboo_returns.append((self.clock(), dungeon.return_at))
                self.assertEqual(set(dungeon.context['dead']), set(killed))
                self.assertEqual(self.store.state.story_opening['bits'], finished if len(killed) == count else prior)
                return packets

            def poll():
                packets = record(dungeon.poll_replies())
                query = dungeon.jiuhua_wave.wave.ground_query
                if query is not None:
                    batches.append(len(self.terrain.waiting[query[0]][1]['points']))
                    packets += record(dungeon.poll_replies())
                return packets

            self.clock.now += 120
            poll()
            self.assertEqual(self.store.state.story_opening, before.story_opening)
            reject(before.story_opening['quest'])
            for index, row in enumerate(dungeon.rows):
                target = actor_id(dungeon.instance, row['boss_id'])
                if target in killed:
                    continue
                point = row['position']
                self.clock.now += 4
                self.sample(point['x'] - 40, point['y'], point['layer'])
                poll()
                if dungeon.boss is None and any(unit['visible'] for unit in dungeon.dungeon_units.values()):
                    self.clock.now = max(unit['story_dead_until'] for unit in dungeon.dungeon_units.values()
                                         if unit['visible'])
                    self.sample(point['x'] - 40, point['y'], point['layer'])
                    poll()
                node = dungeon.dungeon_units[target]
                self.assertEqual(node['hp'][1], row['max_hp'])
                for hit in range(150):
                    physical, _ = unit_position(node, self.clock())
                    self.sample(physical[0] - 40, physical[1], physical[3])
                    poll()
                    if self.store.state.powers[0][0] == 0:
                        health, dead = copy.deepcopy(dungeon.context['hp']), list(dungeon.context['dead'])
                        progress = copy.deepcopy(self.store.state.story_opening)
                        self.assertGreater(dungeon.dead_at, self.clock())
                        self.clock.now = dungeon.dead_at
                        revived = poll()
                        self.assertIn(0x53d, map(fixture.op, revived))
                        self.assertEqual(self.store.state.powers[0][0], self.store.state.powers[0][1])
                        self.assertEqual(dungeon.context['hp'], health)
                        self.assertEqual(dungeon.context['dead'], dead)
                        self.assertEqual(self.store.state.story_opening, progress)
                        recovered += 1
                        physical, _ = unit_position(node, self.clock())
                        self.sample(physical[0] - 40, physical[1], physical[3])
                    casts += 1
                    record(self.session.handle_request(0x172, request(ROOTS[13],
                        1000 + casts, target, actor=actor)))
                    self.assertTrue(skills.entry_skills.last_result['accepted'],
                                    (index, hit, skills.entry_skills.last_result))
                    for _ in range(60):
                        self.clock.now += .1
                        physical, _ = unit_position(node, self.clock())
                        self.sample(physical[0] - 40, physical[1], physical[3])
                        record(dungeon.accepted(skills.poll_replies()))
                        poll()
                        if not skills.entry_skills.pending:
                            break
                    if node['hp'][0] == 0:
                        break
                    self.clock.now += 1
                self.assertEqual(node['hp'][0], 0, (index, casts, skills.entry_skills.last_result))
                self.assertIn(target, killed)
            self.assertEqual(set(killed), targets)
            self.assertEqual(batches, expected_batches)
            self.assertEqual(dungeon.context['phase'], 'complete')
            self.assertEqual(len(player_deaths), recovered)
            revives += recovered
            self.assertEqual(self.store.state.wallets, before.wallets)
            self.assertEqual(self.store.state.actor_experience, before.actor_experience)
            self.assertEqual(self.store.state.equipped, before.equipped)
            persisted = self.persisted().travel['instance']
            self.assertEqual(persisted['dead'], dungeon.context['dead'])
            self.assertEqual(persisted['hp'], dungeon.context['hp'])
            encounters.append(dict(map_id=dungeon.context['map_id'], defeated=count, casts=casts,
                player_deaths=len(player_deaths), revives=recovered, batches=batches))
            print('WANXIANG_CONTINUOUS_OFFLINE_COMBAT=' + json.dumps(encounters[-1]), flush=True)

        def return_home():
            dungeon = self.session.dungeon
            self.clock.now += 4
            packets = dungeon.poll_replies()
            if self.store.state.travel['pending'] is None:
                self.assertIsNotNone(dungeon.return_at)
                self.clock.now = max(self.clock.now, dungeon.return_at)
                packets += dungeon.poll_replies()
            self.assertIn(0x3fd, map(fixture.op, packets))
            self.assertEqual(self.store.state.travel['pending']['scope'], 'instance_exit')
            load(10001)
            self.assertIsNone(self.store.state.travel['instance'])

        shutil.copyfile(HERE.parent / 'offline_world_mob_rules.json', root / 'offline_world_mob_rules.json')
        cold(10001)
        reject(31)
        reject(32)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(31, 0, 927)))
        commit(31, 32)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(32, 1, 136)))
        reject(32)
        cold(10001)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(32, 2, 143)))
        commit(32, 1)
        commit(1, 2)
        cold(10001)
        guide = self.meet(117)
        self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', guide, 1010100701, 0))))
        load(10042)
        self.assertEqual((self.session.dungeon.context['map_id'], self.session.dungeon.context['plane_id']),
                         (10042, 10101))
        # 10200只计既有离线死亡事务/187101/六秒返回，不补原成功条件。
        fight(39, 0, 1, [24, 1, 12, 1, 1])
        self.assertEqual(len(bamboo_returns), 1)
        started, deadline = bamboo_returns[0]
        self.assertEqual(deadline - started, 6)
        self.assertLess(self.clock(), deadline)
        self.clock.now = deadline - .001
        self.assertNotIn(0x3fd, map(fixture.op, self.session.dungeon.poll_replies()))
        self.clock.now = deadline
        self.assertIn(0x3fd, map(fixture.op, self.session.dungeon.poll_replies()))
        load(10001)
        commit(2, 3)
        cold(10001)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(3, 0, 146)))
        commit(3, 4)
        self.sample(270300, 329300)
        self.assertIn(0x3fd, map(fixture.op, poll_story()))
        load(10041)
        self.meet(238)
        self.session.dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        fight(26, 1, 2, [10, 8, 1, 6, 1])
        self.meet(237)
        self.session.dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 3)
        self.sample(289904, 311970)
        self.assertTrue(self.session.dungeon.water_poll())
        self.assertEqual(self.store.state.story_opening['bits'], 4)
        self.assertIn(0x3fd, map(fixture.op, self.session.dungeon.water_poll()))
        load(10001)
        commit(4, 17)
        cold(10001)
        reject(17)
        for x, y, layer in ((291800, 307900, 0), (287904, 309970, 1)):
            self.sample(x, y, layer)
            poll_story()
            self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.sample(287904, 309970)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, poll_story()))
        commit(17, 18)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(18, 1, 133)))
        commit(18, 19)
        reject(19)
        bind()
        mobs, skills = self.session.world_mobs, self.session.active[0]
        self.assertTrue(mobs.active())
        deaths, counts, public_casts = set(), {20101023: 0, 20101024: 0}, 0
        public_hits = []

        def record_public_deaths():
            for target, mob in mobs.state['mobs'].items():
                if mob['template_id'] not in counts or mob['alive']:
                    continue
                token = f"{mobs.scene}:{target}:{mob['generation']}"
                if token in deaths:
                    continue
                self.assertEqual(mob['hp'][0], 0)
                self.assertIn(token, mobs.state['deaths'])
                deaths.add(token)
                counts[mob['template_id']] += 1
            self.assertEqual(self.store.state.story_opening['bits'],
                             min(2, counts[20101023]) * 9 + min(8, counts[20101024]))

        self.sample(294501, 308985)
        for _ in range(3):
            mobs.poll_replies()
        initial_batch = {target for target in mobs.visible
                         if mobs.state['mobs'][target]['template_id'] in counts}
        for template, required in ((20101023, 2), (20101024, 8)):
            self.assertGreaterEqual(sum(mobs.state['mobs'][target]['template_id'] == template
                                        for target in initial_batch), required)
        for template, required in ((20101023, 2), (20101024, 8)):
            while counts[template] < required:
                candidates = [mob for target, mob in mobs.state['mobs'].items()
                              if target in initial_batch and mob['alive'] and mob['template_id'] == template]
                self.assertTrue(candidates, (template, counts))
                mob = min(candidates, key=lambda item: item['point_id'])
                token = f"{mobs.scene}:{mob['actor']}:{mob['generation']}"
                for _ in range(150):
                    public_casts += 1
                    event_cursor = len(self.fixture.events)
                    x, y, z, layer = mob['physical_position']
                    self.sample(x - 40, y, layer)
                    self.session.handle_request(0x172, request(ROOTS[13], 30000 + public_casts,
                        mob['actor'], actor=actor))
                    self.assertTrue(skills.entry_skills.last_result['accepted'])
                    record_public_deaths()
                    for _ in range(14):
                        self.clock.now += .1
                        x, y, z, layer = mob['physical_position']
                        self.sample(x - 40, y, layer)
                        mobs.accepted(skills.poll_replies())
                        record_public_deaths()
                        mobs.poll_replies()
                        record_public_deaths()
                    public_hits.extend(dict(cast=public_casts, selected=mob['point_id'], **values)
                                       for names, values in self.fixture.events[event_cursor:]
                                       if names == ('world_mob_hit',) and values['killed'])
                    if token in deaths or counts[template] >= required:
                        break
                self.assertTrue(token in deaths or counts[template] >= required,
                                (mob['point_id'], skills.entry_skills.last_result))
                self.session.world_experience.settle()
        self.assertGreaterEqual(len(deaths), 10)
        self.assertEqual(self.session.world_experience.settle(), [])
        print('WANXIANG_CREATED_PUBLIC_COMBAT=' + json.dumps(dict(
            counts=counts, casts=public_casts, deaths=len(deaths),
            description_semantics=skills.entry_skills.profile.get('_description_semantics_enabled'),
            selection=skills.entry_skills.row(ROOTS[13])['selection'], killed_hits=public_hits),
            ensure_ascii=False), flush=True)
        # 原任务按2/8封顶；普攻范围命中及刷新怪的真实死亡均核回执和阅历。
        self.assertEqual(self.store.state.story_opening['bits'], 2 * 9 + 8)
        for template, required in ((20101023, 2), (20101024, 8)):
            self.assertGreaterEqual(counts[template], required)
        self.assertEqual(len(deaths), sum(counts.values()))
        self.assertCountEqual([f"{mobs.scene}:{hit['actor']}:{hit['generation']}"
                               for hit in public_hits], deaths)
        commit(19, 20)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(20, 4, 134)))
        commit(20, 6)
        commit(6, 7)
        self.sample(303400, 298700)
        self.assertIn(0x3fd, map(fixture.op, poll_story()))
        load(10043)
        self.sample(303788, 298754, 1)
        self.session.dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.sample(303788, 298754)
        self.session.dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        fight(9, 1, 2, [8, 1])
        return_home()
        commit(7, 21)
        cold(10001)
        self.sample(303768, 292887)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, poll_story()))
        commit(21, 22)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(22, 0, 212)))
        commit(22, 8)
        commit(8, 9)
        self.sample(295200, 275700)
        self.assertIn(0x3fd, map(fixture.op, poll_story()))
        load(10044)
        fight(37, 0, 1, [26, 3, 7, 1])
        self.sample(292121, 266786)
        self.session.dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 2)
        self.assertIn(0x3fd, map(fixture.op, self.send(0x4e2f, struct.pack('>i', 0))))
        load(10001)
        commit(9, 10)
        self.meet(137)
        self.assertIn(0x3fd, map(fixture.op, poll_story()))
        load(10045)
        self.assertEqual(self.session.dungeon.rows, [])
        self.meet(211)
        self.session.dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        return_home()
        commit(10, 27000)
        cold(10001)
        self.assertIn(0x3fd, map(fixture.op, poll_story()))
        load(10097)
        target, = SCHOOL_TARGETS[27000]
        self.sample(target['x'], target['y'], target['layer'])
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, poll_story()))
        commit(27000, 29)
        commit(29, 17170)
        gate, = catalog().regions(10097, 80005)
        self.sample(gate['x'], gate['y'])
        self.assertIn(0x3fd, map(fixture.op, poll_story()))
        load(521720)
        dungeon = self.session.dungeon
        for step, x, y, radius, slot in ((0, 151327, 271961, 500, 5), (1, 150526, 304740, 300, 6)):
            teacher = self.meet(slot)
            event = dungeon.school_event
            reject(17170)
            for px, layer in ((x, 1), (x + radius, 0)):
                self.sample(px, y, layer)
                dungeon.poll_replies()
                self.assertEqual(event.step, step)
                self.assertFalse(event.speaking)
            self.sample(x, y)
            started = self.clock()
            packets = dungeon.poll_replies()
            expected = [event.cue(cue, teacher) for _, cues in WANXIANG_LINES[step] for cue in cues]
            while event.lines:
                self.assertNotIn('21113', self.store.state.achievements['counters'])
                self.clock.now = event.next_line
                self.sample(x, y)
                packets += dungeon.poll_replies()
            self.assertEqual([packet for packet in packets if packet in set(expected)], expected)
            duration = sum(duration for duration, _ in WANXIANG_LINES[step])
            self.assertEqual(event.next_line - started, duration)
            self.clock.now = event.next_line - .001
            self.sample(x, y)
            dungeon.poll_replies()
            self.assertEqual(event.step, step)
            self.clock.now = event.next_line
            self.sample(x, y)
            finished = dungeon.poll_replies()
            self.assertEqual(event.step, step + 1)
            dialogue_seconds.append(duration)
            if step == 1:
                self.assertIn(0x3fd, map(fixture.op, finished))
        load(10097)
        self.assertNotIn('21113', self.store.state.achievements['counters'])
        commit(17170, 3485)
        self.assertEqual(self.store.state.achievements['counters']['21113'], 1)
        commit(3485, 17171)
        cold(10097)
        gate, = catalog().regions(10097, 80006)
        self.sample(gate['x'], gate['y'])
        self.assertIn(0x3fd, map(fixture.op, poll_story()))
        self.assert_stage_panel(load(521721), 1, (0, 0, 0, 0), join=True)
        dungeon = self.session.dungeon
        event = dungeon.school_event
        teacher = self.meet(5)
        for x, layer in ((194297, 1), (194597, 0)):
            self.sample(x, 192163, layer)
            dungeon.poll_replies()
            self.assertEqual(event.step, 0)
        self.sample(194596, 192163)
        self.assert_stage_panel(dungeon.poll_replies(), 2, (1, 0, 0, 0))
        started = self.clock()
        packets = dungeon.poll_replies()
        self.assertTrue(event.speaking)
        while event.lines:
            self.clock.now = event.next_line
            self.sample(194596, 192163)
            packets += dungeon.poll_replies()
        for cue in (784923, 784929, 784935, 784940, 789320, 789339, 784959, 784968, 784977):
            self.assertIn(event.cue(cue, teacher), packets)
        self.clock.now = event.next_line - .001
        self.sample(194596, 192163)
        dungeon.poll_replies()
        self.assertEqual(event.step, 1)
        self.clock.now = event.next_line
        self.sample(194596, 192163)
        taught = dungeon.poll_replies()
        self.assertIn(0x187, map(fixture.op, taught))
        self.assert_stage_panel(taught, 3, (1, 1, 0, 0))
        self.assertEqual(event.step, 2)
        dialogue_seconds.append(self.clock() - started)
        maximum = self.store.state.powers[1][1]
        original_credit = story_lingyun.credit_flight

        def credit(proposed, status, stage, changes):
            before = proposed.powers[1]
            result = original_credit(proposed, status, stage, changes)
            flight_credits.append(dict(stage=stage, before=before, after=proposed.powers[1]))
            return result

        with patch.object(story_lingyun, 'credit_flight', side_effect=credit):
            OpeningTests.fly_lesson(self, 13, 194297, 192163, 22312)
        self.assertEqual([row['stage'] for row in flight_credits], [1, 2, 3, 4])
        self.assertEqual([row['before'][0] for row in flight_credits],
                         [maximum - 60, maximum - 160, maximum - 360, max(0, maximum - 580)])
        self.assertEqual(event.step, 3)
        self.assertIn(0x3fd, map(fixture.op, self.send(0x4e2f, struct.pack('>i', 0))))
        load(10097)
        cold(10097)
        self.sample(gate['x'], gate['y'])
        self.assertIn(0x3fd, map(fixture.op, poll_story()))
        self.assert_stage_panel(load(521721), 4, (1, 1, 1, 0), join=True)
        dungeon = self.session.dungeon
        event = dungeon.school_event
        self.assertEqual(event.step, 3)
        self.meet(6)
        self.assertIn(event.cue(769459), dungeon.poll_replies())
        self.assertEqual(event.step, 4)
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        load(10097)
        commit(17171, 3486)
        accept = q.build_result(q.ACCEPT_RSP, 5414, 0)
        self.assertNotIn(accept, commit(3486, 5414))
        reject(5414)
        self.assertIn(0x3fd, map(fixture.op, poll_story()))
        self.assertEqual(self.store.state.travel['pending']['teleport_id'], 1031)
        self.assertIn(accept, load(10010))
        cold(10010)
        reject(5414)
        stages = (5414, 5415, 5472, 5661, 5662, 5402, 5607, 5608, 5609, 5403, 10129, 10130, 10128)
        for qid, following in zip(stages, (*stages[1:], 5416)):
            if qid == 5661:
                guide = self.meet(14343)
                function = struct.pack('>QiI', guide, 1010415500, 0)
                self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, function)))
                self.assertEqual(self.store.state.travel['pending']['teleport_id'], 200)
                self.assertNotIn(0x3fd, map(fixture.op, self.send(0x151a, function)))
                load(10010)
                reject(qid)
            for target in SCHOOL_TARGETS[qid]:
                self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(qid, target['index'], target['instance'])))
            commit(qid, following)
        cold(10010)
        reject(5416)
        self.assertEqual(completed, list(path[:path.index(5416)]))
        self.assertEqual((self.session.npcs.map_id, self.store.state.story_opening['quest'],
                          self.store.state.story_opening['bits']), (10010, 5416, 0))
        def function(npc, number):
            return self.send(0x151a, struct.pack('>QiI', npc, number, 0))

        def enter():
            guide = self.meet(9848)
            self.assertFalse(poll_story())
            self.assertIn(0x3fd, map(fixture.op, function(guide, 1010450403)))
            self.assertIn(0x1391, map(fixture.op, load(10755)))

        before_battle = copy.deepcopy(self.store.state)
        enter()
        dungeon = self.session.dungeon
        event = dungeon.hangzhou_battle
        definitions = json.loads((HERE / 'jiuhua_story_npcs.json').read_text('utf-8'))
        original = HANGZHOU['5416']['combat_points']
        self.assertEqual(len(dungeon.rows), 29)
        self.assertEqual([(row['boss_id'], row['template_id'], row['position']['x'], row['position']['y'],
                           row['position']['layer']) for row in dungeon.rows], [tuple(point) for point in original])
        self.assertEqual([row['template_id'] for row in dungeon.rows[:10]], [20104508] * 10)
        self.assertEqual([row['template_id'] for row in dungeon.rows[10:17]], [20104507] * 7)
        self.assertEqual(dungeon.rows[-1]['template_id'], 20104509)
        self.assertFalse(dungeon.poll_replies())
        seller = self.meet(9752)
        self.assertIn(build_npc_function_response(seller, 2010455001, error=-1),
                      function(seller, 2010455001))
        self.assertEqual(self.store.state.wallets, before_battle.wallets)
        self.meet(9761)
        cues = dungeon.poll_replies()
        for number in (22270, 22198, 23057):
            self.assertIn(build_generic_event(0, 17007, number), cues)
        self.assertEqual(event.until, self.clock() + 36)
        waits = [36]
        self.clock.now = event.until - .001
        self.assertFalse(dungeon.poll_replies())
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.clock.now = event.until
        self.assertIn(build_generic_event(0, 17007, 22222), dungeon.poll_replies())
        killed, player_deaths, recovered = [], [], 0
        attacks, requests = 0, 0

        def record_hangzhou(packets):
            nonlocal recovered
            for packet in packets:
                if fixture.op(packet) == 0x533:
                    target = int.from_bytes(packet[16:24], 'big')
                    if target == actor:
                        player_deaths.append(self.clock())
                        continue
                    self.assertNotIn(target, killed)
                    self.assertEqual(dungeon.context['hp'][str(target)][0], 0)
                    killed.append(target)
                elif fixture.op(packet) == 0x53d:
                    recovered += 1
            self.assertCountEqual(dungeon.context['dead'], killed)
            self.assertEqual(self.store.state.story_opening['bits'], len(killed))
            self.assertEqual(dungeon.context['phase'], 'active')
            return packets

        for index, row in enumerate(list(dungeon.rows)):
            point = row['position']
            self.clock.now += 4
            self.sample(point['x'] - 40, point['y'], point['layer'])
            packets = record_hangzhou(dungeon.poll_replies())
            if index in (10, 17):
                self.assertIn(build_generic_event(0, 17007, 23073 if index == 10 else 23079),
                              packets)
                self.assertEqual(event.until, self.clock() + 12)
                waits.append(12)
                self.clock.now = event.until - .001
                self.sample(point['x'] - 40, point['y'], point['layer'])
                self.assertFalse(record_hangzhou(dungeon.poll_replies()))
                self.clock.now = event.until
            for _ in range(3):
                record_hangzhou(dungeon.poll_replies())
            target = actor_id(dungeon.instance, row['boss_id'])
            self.assertEqual(dungeon.index, index)
            self.assertIsNotNone(dungeon.boss, (index, self.fixture.events[-5:]))
            boss = dungeon.boss
            self.assertEqual(boss['actor'], target)
            self.assertEqual(boss['hp'][1], int(definitions[str(row['template_id'])]['nMAX_HP']))
            skills = self.session.active[0]
            with (patch.object(skills, 'clock', self.clock),
                  patch.object(skills.entry_skills, 'clock', self.clock),
                  patch.object(self.session.fashion_summons, 'clock', self.clock)):
                for hit in range(180):
                    physical, _ = unit_position(boss, self.clock())
                    self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                    record_hangzhou(dungeon.poll_replies())
                    if self.store.state.powers[0][0] == 0:
                        health, dead = copy.deepcopy(dungeon.context['hp']), list(dungeon.context['dead'])
                        health[str(target)] = [health[str(target)][1]] * 2
                        progress = copy.deepcopy(self.store.state.story_opening)
                        self.assertIsNotNone(dungeon.dead_at)
                        self.clock.now = max(self.clock(), dungeon.dead_at)
                        revived = record_hangzhou(dungeon.poll_replies())
                        self.assertIn(0x53d, map(fixture.op, revived))
                        self.assertEqual(self.store.state.powers[0][0], self.store.state.powers[0][1])
                        self.assertEqual(dungeon.context['hp'], health)
                        self.assertEqual(dungeon.context['dead'], dead)
                        self.assertEqual(self.store.state.story_opening, progress)
                        boss = dungeon.boss
                        self.assertEqual((boss['actor'], tuple(boss['hp'])), (target, tuple(health[str(target)])))
                        physical, _ = unit_position(boss, self.clock())
                        self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                    attacks += 1
                    requests += 1
                    raw = request(ROOTS[13], 50000 + attacks, target, actor=actor)
                    record_hangzhou(self.session.handle_request(0x172, raw))
                    self.assertTrue(skills.entry_skills.last_result['accepted'],
                                    (index, hit, skills.entry_skills.last_result))
                    for _ in range(14):
                        self.clock.now += .1
                        physical, _ = unit_position(boss, self.clock())
                        self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                        record_hangzhou(dungeon.accepted(skills.poll_replies()))
                        if boss['hp'][0] == 0:
                            break
                        record_hangzhou(dungeon.poll_replies())
                    if boss['hp'][0] == 0:
                        break
                    self.clock.now += 1
                self.assertEqual(boss['hp'][0], 0, (index, attacks, boss['hp']))
                self.assertIn(target, killed)
                snapshot = copy.deepcopy(self.store.state)
                dead = list(dungeon.context['dead'])
                requests += 1
                self.session.handle_request(0x172, raw)
                self.assertEqual(self.store.state.story_opening, snapshot.story_opening)
                self.assertEqual(dungeon.context['dead'], dead)
            print('WANXIANG_HANGZHOU_COMBAT=' + json.dumps(dict(defeated=index + 1, attacks=attacks,
                skill_requests=requests, player_deaths=len(player_deaths), revives=recovered,
                hp=self.store.state.powers[0]), ensure_ascii=False), flush=True)
        self.assertEqual(len(killed), 29)
        self.assertEqual(len(player_deaths), recovered)
        self.assertEqual(self.store.state.wallets, before_battle.wallets)
        self.assertEqual(self.store.state.actor_experience, before_battle.actor_experience)
        self.assertEqual(self.store.state.items, before_battle.items)
        self.assertEqual(self.store.state.equipped, before_battle.equipped)
        persisted = self.persisted().travel['instance']
        self.assertEqual(persisted['dead'], dungeon.context['dead'])
        self.assertEqual(persisted['hp'], dungeon.context['hp'])
        revives += recovered
        encounters.append(dict(map_id=dungeon.context['map_id'], defeated=len(killed), casts=requests,
            attacks=attacks, player_deaths=len(player_deaths), revives=recovered,
            original_waits=waits))
        self.assertIn(build_generic_event(0, 17007, 23085), record_hangzhou(dungeon.poll_replies()))
        self.assertEqual(event.until, self.clock() + 12)
        waits.append(12)
        self.clock.now = event.until - .001
        self.assertFalse(record_hangzhou(dungeon.poll_replies()))
        self.assertNotIn('387', self.store.state.achievements['counters'])
        self.clock.now = event.until
        self.assertIn(build_generic_event(0, 17007, 23228), dungeon.poll_replies())
        self.assertEqual(self.store.state.story_opening['bits'], 30)
        seller = self.meet(9752)
        self.assertIn(build_npc_talk_response(seller, [2010455000], npc_type=1),
                      self.send(0xcdc, struct.pack('>Q', seller)))
        before_claim = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('Hangzhou 5416 claim save failed')):
            failed = function(seller, 2010455001)
            self.assertEqual([p for p in failed if fixture.op(p) == 0x1519],
                             [build_npc_function_response(seller, 2010455001, error=-1)])
        self.assertEqual(self.store.state, before_claim)
        self.assertEqual(self.store.path.read_bytes(), saved)
        claim = function(seller, 2010455001)
        self.assertEqual([p for p in claim if fixture.op(p) == 0x1519],
                         [build_npc_function_response(seller, 2010455001, error=0)])
        self.assertEqual((self.store.state.story_opening['bits'], dungeon.context['phase']), (31, 'complete'))
        self.assertEqual(self.store.state.wallets['bound_silver'], before_claim.wallets['bound_silver'] + 2600)
        self.assertEqual(self.store.state.wallets['xiuwei'], before_claim.wallets.get('xiuwei', 0) + 1000)
        self.assertEqual(self.store.state.actor_experience, before_claim.actor_experience)
        self.assertEqual(self.store.state.achievements['counters'].get('387'), 1)
        self.assertEqual(self.store.state.items, before_claim.items)
        claimed = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        duplicate = function(seller, 2010455001)
        self.assertEqual([p for p in duplicate if fixture.op(p) == 0x1519],
                         [build_npc_function_response(seller, 2010455001, error=-1)])
        self.assertEqual(self.store.state, claimed)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        load(10010)
        before_parent = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('Hangzhou 5416 parent save failed')):
            self.submit(5416, -1)
        self.assertEqual(self.store.state, before_parent)
        self.assertEqual(self.store.path.read_bytes(), saved)
        commit(5416, 5663)
        cold(10010)
        reject(5416)
        reject(5663)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(5663, 1, 9848)))
        commit(5663, 5664)
        area, = catalog().regions(10010, 80018)
        self.sample(area['x'], area['y'], 1)
        poll_story()
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        reject(5664)
        self.sample(area['x'], area['y'], SCHOOL_TARGETS[5664][0]['layer'])
        poll_story()
        commit(5664, 5461)
        before_stronghold = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('Hangzhou 5461 parent save failed')):
            self.submit(5461, -1)
        self.assertEqual(self.store.state, before_stronghold)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(REWARDS[5461], dict(silver=110, experience=200, exp_max_level=31, goods=[]))
        commit(5461, 5613)
        cold(10010)
        reject(5461)
        reject(5416)
        reject(5613)
        self.assertEqual(completed, list(path[:path.index(5613)]))
        self.assertEqual((self.session.npcs.map_id, self.store.state.story_opening['quest'],
                          self.store.state.story_opening['bits']), (10010, 5613, 0))
        self.assertEqual(self.store.state.wallets['bound_silver'] - initial.wallets['bound_silver'],
                         sum(REWARDS[qid]['silver'] for qid in completed if qid in REWARDS) + 2600)
        self.assertEqual(self.store.state.wallets['xiuwei'] - initial.wallets.get('xiuwei', 0),
                         sum(REWARDS[qid].get('xiuwei', 0) for qid in completed if qid in REWARDS) + 1000)
        public_experience = sum(int(definitions[str(template)]['nExperience']) * amount
                                for template, amount in counts.items())
        self.assertEqual(earned(self.store.state) - earned(initial),
                         sum(REWARDS[qid]['experience'] for qid in completed if qid in REWARDS)
                         + public_experience)
        self.assertEqual(self.store.state.items, before_claim.items)
        self.assertEqual(self.store.state.equipped, initial.equipped)
        self.assertEqual(self.store.state.achievements['counters']['21113'], 1)
        self.assertEqual(self.trace.count('create:0x2f8'), 1)
        held, done = rows(self.store.state.story_opening, self.session.role['level'], epoch + self.clock())
        self.assertTrue(set(completed) <= set(done))
        self.assertNotIn(5613, done)
        self.assertIn(5613, {row.quest_id for row in held})
        followup, = SCHOOL_TARGETS[5663]
        self.assertEqual((followup['index'], followup['instance'], followup['name']), (1, 9848, '金十八'))
        self.assertEqual(HANGZHOU['5461']['name'], '当地强龙')
        self.assertEqual(waits, [36, 12, 12, 12])
        self.assertEqual(sum(skill_inputs.values()), public_casts + sum(row['casts'] for row in encounters) + 6)
        self.assertEqual(revives, sum(row['player_deaths'] for row in encounters))
        print('WANXIANG_CREATED_CONTINUOUS_OFFLINE_EVIDENCE=' + json.dumps(dict(
            same_new_actor=True, actor=actor, same_store_path=True, state_reconstructions=0,
            continuous_offline_implementation=True, original_server10200_success_verified=False,
            bamboo_completion='existing offline death transaction / 187101 / six-second return',
            original_rewards_once=True, completed=completed, map_id=10010, next_quest=5613, next_bits=0,
            completed_parent=HANGZHOU['5461']['name'], next_parent=HANGZHOU['5407']['name'],
            prior_conversation=followup['name'],
            parent_5416_claim=dict(silver=2600, xiuwei=1000),
            parent_5416_reward=REWARDS[5416], level=self.session.role['level'],
            experience=self.store.state.actor_experience, silver=self.store.state.wallets['bound_silver'],
            powers=self.store.state.powers, encounters=encounters, public_deaths=len(deaths),
            public_casts=public_casts, dungeon_casts=sum(row['casts'] for row in encounters),
            skill_inputs=dict(skill_inputs), player_deaths=sum(row['player_deaths'] for row in encounters),
            original_revives=revives, cold_logins=cold_logins, original_dialogue_seconds=dialogue_seconds,
            flight_credits=flight_credits, cold_store_session_assets=True, live_powers_equal=True,
            bridge=self.bridge_counts, client_terrain_verified=False,
            elapsed=round(time.perf_counter() - began, 3)), ensure_ascii=False), flush=True)

        def continue_hangzhou_chain():
            from story_hangzhou import ForestEscort

            escort = HANGZHOU['5660']
            region, = catalog().regions(10010, 80061)
            definitions = json.loads((HERE / 'jiuhua_story_npcs.json').read_text('utf-8'))
            self.assertEqual(REWARDS[5407], dict(
                silver=3260, experience=1900, exp_max_level=31, xiuwei=500,
                goods=[dict(career=None, kind='item', id=2002009, count=5, bound=True)]))
            self.assertEqual(REWARDS[5408],
                dict(silver=200, experience=400, exp_max_level=31, goods=[]))
            self.assertEqual((self.session.role['actor_id'], self.store.path,
                              self.store.state.story_opening['quest'],
                              self.store.state.story_opening['bits']),
                             (actor, original_path, 5613, 0))

            def sample_at(x, y, layer=0, *, z=None):
                nonlocal last_sample
                if z is None:
                    z = region['z'] if self.session.npcs.map_id == 10753 else 1000
                payload = dict(self.terrain.context, kind='npc_player_sample',
                    position=[int(x), int(y), int(z / 2), layer],
                    physical_position=[x, y, z], z_factor=2)
                self.assertTrue(self.terrain.receive(payload))
                self.bridge_counts['player_samples'] += 1
                last_sample = (x, y, layer, z)

            grounds = {(x, y, layer): escort['approaches'][str(slot)][0][2]
                       for slot, _, x, y, layer in escort['combat_points']}

            def height_reply(message):
                if message['type'] != 'npc_height_query':
                    return
                query = message['payload']
                points = []
                for point in query['points']:
                    z = (grounds.get((point['x'], point['y'], point['layer']), region['z'])
                         if query['map_id'] == 10753 else 1000)
                    points.append(dict(point, ok=True, wire_z=int(z / 2), physical_z=z, z_factor=2))
                self.assertTrue(self.terrain.receive(dict(query, kind='npc_height_result', points=points)))
                self.bridge_counts['height_responses'] += 1

            self.sample, self.bridge_reply = sample_at, height_reply

            mobs, skills = self.session.world_mobs, self.session.active[0]
            self.assertTrue(mobs.active())
            for _ in range(3):
                mobs.poll_replies()
            active = active_story_groups(self.store.state.story_opening, 10010)
            counts, deaths, public_casts = Counter({20104006: 0, 20104007: 0}), {}, 0
            public_before = copy.deepcopy(self.store.state)

            def record_public_deaths():
                for target, mob in mobs.state['mobs'].items():
                    if mob['template_id'] not in counts or mob['alive']:
                        continue
                    token = f"{mobs.scene}:{target}:{mob['generation']}"
                    if token in deaths:
                        continue
                    self.assertEqual(mob['hp'][0], 0)
                    self.assertIn(token, mobs.state['deaths'])
                    deaths[token] = mob['template_id']
                    counts[mob['template_id']] += 1
                self.assertEqual(school_counts(5613, self.store.state.story_opening['bits']),
                                 [min(9, counts[20104006]), min(9, counts[20104007])])

            with (patch.object(skills, 'clock', self.clock),
                  patch.object(skills.entry_skills, 'clock', self.clock),
                  patch.object(self.session.fashion_summons, 'clock', self.clock)):
                for local, objective in enumerate(SCHOOL_TARGETS[5613]):
                    points = [point for point in mobs.points.values()
                              if point['point_id'] in active
                              and point['template_id'] == objective['target']]
                    self.assertGreaterEqual(len(points), objective['second'])
                    for point in points:
                        if school_counts(5613, self.store.state.story_opening['bits'])[local] == objective['second']:
                            break
                        self.clock.now += 3
                        sample_at(point['x'] - 40, point['y'], point['layer'])
                        for _ in range(3):
                            mobs.poll_replies()
                        entry = mobs.entries[str(point['point_id'])]
                        target = entry['actor']
                        if not entry['alive']:
                            continue
                        self.assertIn(target, mobs.visible)
                        self.assertEqual(entry['hp'][1], int(definitions[str(point['template_id'])]['nMAX_HP']))
                        for hit in range(80):
                            mob = mobs.state['mobs'][target]
                            x, y, z, layer = mob['physical_position']
                            sample_at(x - 40, y, layer, z=z)
                            public_casts += 1
                            raw = request(ROOTS[13], 40000 + public_casts, target, actor=actor)
                            self.session.handle_request(0x172, raw)
                            record_public_deaths()
                            for _ in range(14):
                                self.clock.now += .1
                                sample_at(x - 40, y, layer, z=z)
                                mobs.accepted(skills.poll_replies())
                                record_public_deaths()
                                mobs.poll_replies()
                                record_public_deaths()
                            if not mobs.state['mobs'][target]['alive']:
                                break
                            self.clock.now += 1
                        self.assertFalse(mobs.state['mobs'][target]['alive'],
                                         (point, skills.entry_skills.last_result))
                        self.session.world_experience.settle()
                    self.assertEqual(school_counts(5613, self.store.state.story_opening['bits'])[local],
                                     objective['second'])
            world_experience = sum(int(definitions[str(template)]['nExperience'])
                                   for template in deaths.values())
            self.assertEqual(earned(self.store.state) - earned(public_before), world_experience)
            self.assertFalse(self.store.state.world_experience['pending'])

            commit(5613, 5618)
            self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(5618, 2, 54)))
            commit(5618, 5660)
            cold(10010)
            reject(5660)

            self.sample(region['x'], region['y'], 1)
            self.assertNotIn(0x3fd, map(fixture.op, poll_story()))
            self.sample(0, 0)
            self.assertNotIn(0x3fd, map(fixture.op, poll_story()))
            self.sample(region['x'], region['y'])
            self.assertIn(0x3fd, map(fixture.op, poll_story()))
            self.assertEqual(self.store.state.travel['instance']['plane_id'], 503354)
            load(10753)

            dungeon = self.session.dungeon
            event = dungeon.hangzhou_battle
            rows = list(dungeon.rows)
            self.assertIsInstance(event, ForestEscort)
            self.assertEqual(len(rows), 38)
            self.assertEqual([(row['boss_id'], row['template_id'], row['position']['x'],
                               row['position']['y'], row['position']['layer']) for row in rows],
                             [tuple(point) for point in escort['combat_points']])
            self.assertEqual([row['template_id'] for row in rows], [20104528] * 37 + [20104530])
            self.assertFalse(dungeon.poll_replies())
            self.meet(9802)
            self.meet(9839)
            battle_before = copy.deepcopy(self.store.state)
            killed, segment_killed, player_deaths, revives, casts, waits = [], [], [], 0, 0, []

            def record(packets):
                nonlocal revives
                for packet in packets:
                    if fixture.op(packet) == 0x53d:
                        revives += 1
                    if fixture.op(packet) != 0x533:
                        continue
                    target = int.from_bytes(packet[16:24], 'big')
                    if target == actor:
                        player_deaths.append(self.clock())
                        continue
                    self.assertNotIn(target, killed)
                    self.assertEqual(dungeon.context['hp'][str(target)][0], 0)
                    killed.append(target)
                    segment_killed.append(target)
                self.assertCountEqual(dungeon.context['dead'], segment_killed)
                self.assertEqual(self.store.state.story_opening['bits'], len(killed))
                self.assertEqual(dungeon.context['phase'], 'active')
                return packets

            def listen(step, lines):
                for duration, cues in lines:
                    packets = record(dungeon.poll_replies())
                    for cue in cues:
                        self.assertIn(build_generic_event(0, 17004, cue), packets)
                    self.assertEqual(event.until, self.clock() + duration)
                    waits.append((step, duration))
                    if duration:
                        self.clock.now = event.until - .001
                        sample_at(*last_sample[:3], z=last_sample[3])
                        self.assertFalse(record(dungeon.poll_replies()))
                    self.clock.now = event.until
                    sample_at(*last_sample[:3], z=last_sample[3])
                packets = dungeon.poll_replies()
                if step == 38:
                    self.assertIn(0x3fd, map(fixture.op, packets))
                    return packets
                return record(packets)

            last_sample = (0, 0, 0, region['z'])

            first = rows[0]['position']
            route = escort['approaches'][str(rows[0]['boss_id'])]
            self.clock.now += 4
            sample_at(first['x'] + 4500, first['y'], first['layer'], z=route[0][2])
            listen(0, ((9, (29525,)), (15, (28305, 28311, 28269)), (14, (29971, 6469))))
            skills = self.session.active[0]
            for index, row in enumerate(rows):
                if index == 9:
                    listen(9, ((4, (3545,)), (6, (5760,))))
                if index == 23:
                    self.assertEqual(event.step, 23)
                    cold(10010)
                    reject(5660)
                    self.sample(region['x'], region['y'])
                    self.assertIn(0x3fd, map(fixture.op, poll_story()))
                    load(10753)
                    dungeon = self.session.dungeon
                    event = dungeon.hangzhou_battle
                    skills = self.session.active[0]
                    self.assertEqual((event.step, dungeon.index, dungeon.context['phase']), (23, 23, 'active'))
                    self.assertFalse(dungeon.context['dead'])
                    segment_killed.clear()
                if index == 31:
                    listen(31, ((19, (29929, 30059)), (0, (29971,))))
                point = row['position']
                route = escort['approaches'].get(str(row['boss_id']))
                self.clock.now += 4
                sample_at(point['x'] - 40, point['y'], point['layer'],
                          z=route[0][2] if route else region['z'])
                for _ in range(3):
                    record(dungeon.poll_replies())
                target = actor_id(dungeon.instance, row['boss_id'])
                self.assertEqual(dungeon.index, index)
                self.assertIsNotNone(dungeon.boss, (index, self.fixture.events[-5:]))
                boss = dungeon.boss
                self.assertEqual(boss['actor'], target)
                self.assertEqual(boss['hp'][1],
                                 int(definitions[str(row['template_id'])]['nMAX_HP']))
                with (patch.object(skills, 'clock', self.clock),
                      patch.object(skills.entry_skills, 'clock', self.clock),
                      patch.object(self.session.fashion_summons, 'clock', self.clock)):
                    for hit in range(240):
                        boss = dungeon.boss
                        physical, _ = unit_position(boss, self.clock())
                        sample_at(physical[0] - 40, physical[1], physical[3], z=physical[2])
                        record(dungeon.poll_replies())
                        boss = dungeon.boss
                        if self.store.state.powers[0][0] <= 0:
                            dead, step = list(dungeon.context['dead']), event.step
                            self.assertIsNotNone(dungeon.dead_at)
                            self.clock.now = dungeon.dead_at
                            self.assertIn(0x53d, map(fixture.op, record(dungeon.poll_replies())))
                            self.assertEqual(dungeon.context['dead'], dead)
                            self.assertEqual(event.step, step)
                            self.assertEqual(self.store.state.powers[0][0],
                                             self.store.state.powers[0][1])
                            boss = dungeon.boss
                            physical, _ = unit_position(boss, self.clock())
                            sample_at(physical[0] - 40, physical[1], physical[3], z=physical[2])
                        casts += 1
                        raw = request(ROOTS[13], 60000 + casts, target, actor=actor)
                        record(self.session.handle_request(0x172, raw))
                        self.assertTrue(skills.entry_skills.last_result['accepted'],
                                        (index, hit, skills.entry_skills.last_result))
                        for _ in range(14):
                            self.clock.now += .1
                            physical, _ = unit_position(boss, self.clock())
                            sample_at(physical[0] - 40, physical[1], physical[3], z=physical[2])
                            record(dungeon.accepted(skills.poll_replies()))
                            if boss['hp'][0] == 0:
                                break
                            record(dungeon.poll_replies())
                            if self.store.state.powers[0][0] <= 0:
                                break
                            boss = dungeon.boss
                        if boss['hp'][0] == 0:
                            break
                        self.clock.now += 1
                self.assertEqual(boss['hp'][0], 0, (index, casts, boss['hp']))
                self.assertIn(target, killed)
                self.assertEqual(event.step, index + 1)
                saved_bits = event.step
                record(self.session.handle_request(0x172, raw))
                self.assertEqual(event.step, saved_bits)
                print('WANXIANG_CREATED_ESCORT_COMBAT=' + json.dumps(dict(
                    defeated=index + 1, casts=casts, player_deaths=len(player_deaths),
                    revives=revives), ensure_ascii=False), flush=True)
            self.assertEqual(len(killed), 38)
            self.assertEqual(len(player_deaths), revives)
            for field in ('wallets', 'actor_experience', 'items', 'equipped', 'skill_books'):
                self.assertEqual(getattr(self.store.state, field),
                                 getattr(battle_before, field), field)
            self.clock.now += 60
            sample_at(region['x'], region['y'])
            record(dungeon.poll_replies())
            reject(5660)
            self.meet(9802)
            listen(38, ((31, (29553,)), (3, (21926,))))
            # 离场事务清空当前实例，将完成状态保留在待加载记录中。
            self.assertEqual(event.step, 39)
            self.assertIsNone(self.store.state.travel['instance'])
            pending = self.store.state.travel['pending']
            self.assertEqual((pending['scope'], pending['target']['map_id']), ('instance_exit', 10010))
            previous = pending['previous_instance']
            self.assertEqual((previous['map_id'], previous['plane_id'], previous['phase']),
                             (10753, 503354, 'complete'))
            self.assertCountEqual(previous['dead'], segment_killed)
            self.assertEqual(self.persisted(), self.store.state)
            load(10010)
            self.assertEqual(self.store.state.story_opening['bits'], 39)
            self.assertEqual(self.store.state.achievements['counters']['387'], 2)

            commit(5660, 5407)
            before_parent = copy.deepcopy(self.store.state)
            saved = self.store.path.read_bytes()
            with patch('native_inventory_store.atomic_replace',
                       side_effect=OSError('natural escort parent save failed')):
                self.submit(5407, -1)
            self.assertEqual(self.store.state, before_parent)
            self.assertEqual(self.store.path.read_bytes(), saved)
            commit(5407, 5601)
            count_before = sum(item.count for item in before_parent.items
                               if item.template_id == 2002009)
            count_after = sum(item.count for item in self.store.state.items
                              if item.template_id == 2002009)
            self.assertEqual(count_after, count_before + 5)
            cold(10010)
            reject(5407)
            reject(5601)
            self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.talk(5601, 0, 55)))
            commit(5601, 5408)
            before_parent = copy.deepcopy(self.store.state)
            saved = self.store.path.read_bytes()
            with patch('native_inventory_store.atomic_replace',
                       side_effect=OSError('natural merchant parent save failed')):
                self.submit(5408, -1)
            self.assertEqual(self.store.state, before_parent)
            self.assertEqual(self.store.path.read_bytes(), saved)
            self.assertEqual(REWARDS[5408],
                             dict(silver=200, experience=400, exp_max_level=31, goods=[]))
            commit(5408, 5409)
            cold(10010)
            reject(5408)
            self.assertEqual((self.session.role['actor_id'], self.store.path,
                              self.store.state.story_opening['quest'],
                              self.store.state.story_opening['bits']),
                             (actor, original_path, 5409, 0))
            print('WANXIANG_CREATED_HANGZHOU_5409=' + json.dumps(dict(
                same_new_actor=True, same_store_path=True, completed_parent=5407,
                next_parent_completed=5408, quest=5409, bits=0, map_id=self.session.npcs.map_id,
                level=self.session.role['level'], experience=self.store.state.actor_experience,
                bound_silver=self.store.state.wallets['bound_silver'],
                xiuwei=self.store.state.wallets['xiuwei'], escort_enemies=len(killed),
                public_enemies=len(deaths), public_casts=public_casts, world_experience=world_experience,
                escort_casts=casts, player_deaths=len(player_deaths), revives=revives,
                cold_logins=cold_logins, original_waits=waits, original_rewards_once=True,
                client_terrain_verified=False), ensure_ascii=False), flush=True)

        def continue_land_temple_chain():
            import math

            original = HANGZHOU['5409']
            ground = original['escape_routes']['54'][0][2]
            grounds = {(x, y, layer): original['approaches'][str(slot)][0][2]
                       for slot, _, x, y, layer in original['combat_points'] if str(slot) in original['approaches']}
            last_sample = (0, 0, 0, 1000)

            def sample(x, y, layer=0, *, z=None):
                nonlocal last_sample
                if z is None:
                    z = ground if self.session.npcs.map_id == 10700 else 1000
                last_sample = x, y, layer, z
                self.assertTrue(self.terrain.receive(dict(self.terrain.context, kind='npc_player_sample',
                    position=[int(x), int(y), int(z / 2), layer], physical_position=[x, y, z], z_factor=2)))

            def height_reply(message):
                if message['type'] != 'npc_height_query':
                    return
                query = message['payload']
                points = []
                for point in query['points']:
                    z = grounds.get((point['x'], point['y'], point['layer']), ground) if query['map_id'] == 10700 else 1000
                    points.append(dict(point, ok=True, wire_z=int(z / 2), physical_z=z, z_factor=2))
                self.assertTrue(self.terrain.receive(dict(query, kind='npc_height_result', points=points)))

            self.sample, self.bridge_reply = sample, height_reply
            self.assertEqual((self.session.role['actor_id'], self.store.path,
                              self.store.state.story_opening['quest'],
                              self.store.state.story_opening['bits']), (actor, original_path, 5409, 0))
            cold(10010)
            reject(5409)
            prior_equipped = copy.deepcopy(self.store.state.equipped)
            definitions = json.loads((HERE / 'jiuhua_story_npcs.json').read_text('utf-8'))

            def enter():
                guide = self.meet(56)
                self.assertNotIn(0x3fd, map(fixture.op, self.session.calendar.force_quick.story.poll()))
                self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', guide, 1010401101, 0))))
                self.assertEqual(self.store.state.travel['instance']['plane_id'], 503301)
                load(10700)
                return self.session.dungeon.hangzhou_battle

            event = enter()
            dungeon = self.session.dungeon
            rows = list(dungeon.rows)
            self.assertEqual([(r['boss_id'], r['template_id'], r['position']['x'], r['position']['y'],
                               r['position']['layer']) for r in rows], [tuple(p) for p in original['combat_points']])
            self.assertEqual([dict(Counter(r['template_id'] for r in rows[a:b])) for a, b in ((0, 15), (15, 21), (21, 30), (30, 31))],
                [{20104002: 5, 20104003: 4, 20104053: 2, 20104055: 4}, {20104056: 4, 20104006: 2},
                 {20104001: 5, 20104056: 2, 20104053: 2}, {20104005: 1}])
            battle_before = copy.deepcopy(self.store.state)
            killed, segment_killed, player_deaths, revives, casts, waits = [], [], 0, 0, 0, []

            def record(packets):
                nonlocal player_deaths, revives
                for packet in packets:
                    if fixture.op(packet) == 0x53d:
                        revives += 1
                    if fixture.op(packet) != 0x533:
                        continue
                    target = int.from_bytes(packet[16:24], 'big')
                    if target == actor:
                        player_deaths += 1
                        continue
                    self.assertNotIn(target, killed)
                    self.assertEqual(dungeon.context['hp'][str(target)][0], 0)
                    killed.append(target)
                    segment_killed.append(target)
                self.assertCountEqual(dungeon.context['dead'], segment_killed)
                self.assertEqual(dungeon.context['phase'], 'complete' if event.step == 36 else 'active')
                return packets

            def stand(slot, layer=0):
                world = self.session.npcs
                point = world.points[str(slot)]
                self.clock.now += 3
                self.sample(point['x'], point['y'], layer)
                for _ in range(3):
                    world.poll_replies()
                if layer == point['layer']:
                    self.assertIn(point['actor'], world.visible)

            def refresh():
                x, y, layer, z = last_sample
                self.sample(x, y, layer, z=z)

            def listen(step):
                packets = record(dungeon.poll_replies())
                all_packets = list(packets)
                walk_started = None
                for duration, cue in event.speeches[step]:
                    speaker = self.session.npcs.points['9916']['actor'] if cue in (27859, 27996, 27871) else actor if cue == 26734 else 0
                    self.assertIn(event.cue(cue, speaker), packets)
                    self.assertEqual(event.next_line, self.clock() + duration)
                    waits.append((step, duration, cue))
                    deadline = event.next_line
                    if duration:
                        self.clock.now = deadline - .001
                        refresh()
                        if step == 23 and walk_started is None:
                            walk_started = self.clock()
                        all_packets.extend(record(dungeon.poll_replies()))
                        self.assertEqual(event.step, step)
                        self.assertEqual(event.next_line, deadline)
                    self.clock.now = deadline
                    refresh()
                    packets = record(dungeon.poll_replies())
                    all_packets.extend(packets)
                if step == 23:
                    self.assertEqual(event.step, 23)
                    self.assertEqual(sum(fixture.op(p) == 7 for p in all_packets), 6)
                    for walk in event.merchants:
                        start, end, speed = original['escape_routes'][walk.slot]
                        self.assertEqual(walk.speed, speed)
                        self.assertEqual(walk.route, (start, end))
                        self.assertAlmostEqual(walk.arrival - walk_started, math.dist(start, end) / speed)
                        self.assertGreater(walk.arrival, self.clock())
                    arrival = max(w.arrival for w in event.merchants)
                    self.clock.now = arrival - .001
                    refresh()
                    all_packets.extend(record(dungeon.poll_replies()))
                    self.assertEqual(event.step, 23)
                    self.clock.now = arrival
                    refresh()
                    all_packets.extend(record(dungeon.poll_replies()))
                    self.assertTrue(all(w.arrived for w in event.merchants))
                self.assertEqual(event.step, step + 1)
                return all_packets

            stand(65, 1)
            record(dungeon.poll_replies())
            self.assertFalse(event.next_line)
            self.assertEqual(event.step, 0)
            stand(65)
            listen(0)
            skills = self.session.active[0]
            for index, row in enumerate(rows):
                if index == 15:
                    stand(54, 1)
                    record(dungeon.poll_replies())
                    self.assertFalse(event.next_line)
                    self.assertEqual(event.step, 16)
                    stand(54)
                    listen(16)
                if index == 21:
                    self.assertEqual(event.step, 23)
                    reject(5409)
                    cold(10010)
                    event = enter()
                    dungeon, skills = self.session.dungeon, self.session.active[0]
                    self.assertEqual((event.step, dungeon.index), (23, 21))
                    segment_killed.clear()
                    stand(54)
                    world = self.session.npcs
                    self.assertTrue(all(world.points[w.slot]['actor'] in world.visible for w in event.merchants))
                    listen(23)
                if index == 30:
                    listen(33)
                point = row['position']
                route = original['approaches'].get(str(row['boss_id']))
                self.clock.now += 4
                self.sample(point['x'] - 40, point['y'], point['layer'], z=route[0][2] if route else ground)
                for _ in range(3):
                    record(dungeon.poll_replies())
                target = actor_id(dungeon.instance, row['boss_id'])
                self.assertEqual(dungeon.index, index)
                self.assertIsNotNone(dungeon.boss, (index, self.fixture.events[-5:]))
                boss = dungeon.boss
                self.assertEqual(boss['actor'], target)
                self.assertEqual(boss['hp'][1], int(definitions[str(row['template_id'])]['nMAX_HP']))
                with (patch.object(skills, 'clock', self.clock), patch.object(skills.entry_skills, 'clock', self.clock),
                      patch.object(self.session.fashion_summons, 'clock', self.clock)):
                    for hit in range(240):
                        boss = dungeon.boss
                        physical, _ = unit_position(boss, self.clock())
                        self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                        record(dungeon.poll_replies())
                        boss = dungeon.boss
                        if self.store.state.powers[0][0] <= 0:
                            dead, step = list(dungeon.context['dead']), event.step
                            self.assertIsNotNone(dungeon.dead_at)
                            self.clock.now = dungeon.dead_at
                            self.assertIn(0x53d, map(fixture.op, record(dungeon.poll_replies())))
                            self.assertEqual(dungeon.context['dead'], dead)
                            self.assertEqual(event.step, step)
                            self.assertEqual(self.store.state.powers[0][0], self.store.state.powers[0][1])
                            boss = dungeon.boss
                            physical, _ = unit_position(boss, self.clock())
                            self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                        casts += 1
                        raw = request(ROOTS[13], 50000 + casts, target, actor=actor)
                        record(self.session.handle_request(0x172, raw))
                        self.assertTrue(skills.entry_skills.last_result['accepted'], (index, hit, skills.entry_skills.last_result))
                        for _ in range(14):
                            self.clock.now += .1
                            physical, _ = unit_position(boss, self.clock())
                            self.sample(physical[0] - 40, physical[1], physical[3], z=physical[2])
                            record(dungeon.accepted(skills.poll_replies()))
                            if boss['hp'][0] == 0:
                                break
                            record(dungeon.poll_replies())
                            if self.store.state.powers[0][0] <= 0:
                                break
                            boss = dungeon.boss
                        if boss['hp'][0] == 0:
                            break
                        self.clock.now += 1
                self.assertEqual(boss['hp'][0], 0, (index, casts, boss['hp']))
                self.assertIn(target, killed)
                self.assertEqual(event.step, event.combat_steps[index] + 1)
                saved_bits = event.step
                record(self.session.handle_request(0x172, raw))
                self.assertEqual(event.step, saved_bits)
                print('WANXIANG_CREATED_LAND_TEMPLE_COMBAT=' + json.dumps(dict(defeated=index + 1, casts=casts,
                    player_deaths=player_deaths, revives=revives), ensure_ascii=False), flush=True)
            self.assertEqual(len(killed), 31)
            self.assertEqual(player_deaths, revives)
            for field in ('wallets', 'actor_experience', 'items', 'equipped', 'skill_books'):
                self.assertEqual(getattr(self.store.state, field), getattr(battle_before, field), field)
            stand(9916)
            listen(35)
            self.assertEqual(event.step, 36)
            self.assertEqual(dungeon.context['phase'], 'complete')
            self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
            self.assertIsNone(self.store.state.travel['instance'])
            pending = self.store.state.travel['pending']
            self.assertEqual((pending['scope'], pending['target']['map_id']), ('instance_exit', 10010))
            previous = pending['previous_instance']
            self.assertEqual((previous['map_id'], previous['plane_id'], previous['phase']),
                             (10700, 503301, 'complete'))
            self.assertCountEqual(previous['dead'], segment_killed)
            self.assertEqual(self.persisted(), self.store.state)
            load(10010)
            before = copy.deepcopy(self.store.state)
            saved = self.store.path.read_bytes()
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('land temple parent save failed')):
                reject(5409)
            self.assertEqual(self.store.state, before)
            self.assertEqual(self.store.path.read_bytes(), saved)
            self.assertEqual(REWARDS[5409], dict(silver=480, experience=950, exp_max_level=31,
                goods=[dict(career=None, kind='equip', id=6004003, count=1, bound=True)]))
            commit(5409, 5421)
            self.assertEqual(sum(item.template_id == 6004003 for item in self.store.state.items),
                             sum(item.template_id == 6004003 for item in before.items) + 1)
            self.assertEqual(self.store.state.equipped, prior_equipped)
            for index in (0, 1):
                current, maximum = self.store.state.powers[index]
                previous, previous_max = before.powers[index]
                self.assertEqual(maximum, self.session.profile['powers'][index])
                self.assertLessEqual(abs(current - previous * maximum / previous_max), .5)
            cold(10010)
            reject(5409)
            reject(5421)
            self.assertEqual((self.session.role['actor_id'], self.store.path,
                              self.store.state.story_opening['quest'],
                              self.store.state.story_opening['bits']), (actor, original_path, 5421, 0))
            self.assertEqual(waits, [(0, 2, 186958), (0, 3, 15295), (0, 4, 27889), (0, 0, 13037),
                (16, 2, 23805), (16, 2, 27892), (16, 5, 23812), (16, 0, 13038),
                (23, 2, 27984), (23, 5, 26734), (23, 3, 24157), (23, 0, 13102),
                (33, 3, 24188), (33, 2, 24195), (33, 3, 27952), (33, 5, 24200), (33, 0, 13156),
                (35, 3, 25924), (35, 0, 20537), (35, 4, 27846), (35, 6, 27859), (35, 0, 27996),
                (35, 4, 27866), (35, 8, 27871), (35, 0, 20514), (35, 4, 27884)])
            print('WANXIANG_CREATED_HANGZHOU_5421=' + json.dumps(dict(
                same_new_actor=True, same_store_path=True, state_reconstructions=0,
                completed_parent=5409, quest=5421, bits=0, map_id=self.session.npcs.map_id,
                private_defeated=len(killed), casts=casts, player_deaths=player_deaths, revives=revives,
                original_waits=waits, merchant_routes=len(event.merchants), cold_logins=cold_logins,
                level=self.session.role['level'], experience=self.store.state.actor_experience,
                bound_silver=self.store.state.wallets['bound_silver'], xiuwei=self.store.state.wallets['xiuwei'],
                hp=self.store.state.powers[0], mp=self.store.state.powers[1],
                original_rewards_once=True, client_terrain_verified=False), ensure_ascii=False), flush=True)

        continue_hangzhou_chain()
        continue_land_temple_chain()
        fenghe = self._verify_fenghe_bridge(definitions, lambda: cold(10010), commit)
        print('WANXIANG_CREATED_HANGZHOU_5605=' + json.dumps(dict(
            same_new_actor=True, same_store_path=True, state_reconstructions=0,
            cold_logins=cold_logins, **fenghe), ensure_ascii=False), flush=True)
        phoenix = self._verify_phoenix_parents(definitions, lambda: cold(10010), commit)
        print('WANXIANG_CREATED_HANGZHOU_43436=' + json.dumps(dict(
            same_new_actor=True, same_store_path=True, state_reconstructions=0,
            cold_logins=cold_logins, **phoenix), ensure_ascii=False), flush=True)
        self._verify_hangzhou_level_gate(definitions, lambda: cold(10010), commit, fresh=True)
        self.assertEqual((self.session.role['actor_id'], self.store.path), (actor, original_path))
        print('WANXIANG_CREATED_HANGZHOU_5646=' + json.dumps(dict(
            quest=5646, bits=0, cold_logins=cold_logins, level=self.session.role['level'],
            experience=self.store.state.actor_experience['current'], hp=self.store.state.powers[0],
            mp=self.store.state.powers[1], required_level=20), ensure_ascii=False), flush=True)



class WanxiangVisitCommitRecoveryTests(unittest.TestCase):
    def test_checkpoint_finished_original_dialogues_retry_without_replay(self):
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from story_places import WANXIANG_VISIT
        import story_wanxiang_visit as visit
        from story_opening import PAID, story_path

        # 独立后段检查点，不计入17之后的连续链。
        for step in range(visit.DONE):
            with self.subTest(step=step), TemporaryDirectory() as temporary:
                store = PurchaseStore(Path(temporary) / 'visit.json', 1001, {})
                state = copy.deepcopy(store.state)
                path = story_path(17959, 6)
                state.story_opening.update(quest=17959, route=6, bits=0, since=1000,
                    receipt=[f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(17959)] if qid in PAID],
                    wanxiang=dict(quest=17188, bits=step, since=1000))
                from story_wanxiang_main import TASKS
                place = TASKS[17188]['areas'][visit.STOPS[step]]
                origin = dict(map_id=10097, x=0, y=0, z=0, layer=0, direction=0.0)
                location = dict(origin, map_id=visit.MAP)
                location.update({key: place[key] for key in ('x', 'y', 'z', 'layer')})
                state.travel['location'] = location
                state.travel['instance'] = dict(id=42, plane_id=visit.MAP, map_id=visit.MAP,
                    origin=origin, location=location, created=1000, phase='active',
                    session='wanxiang-visit-retry', hp={}, dead=[], casts=[])
                store._commit(state)
                clock = Clock()
                clock.now = 10
                points = {str(slot): dict(actor=(2 << 48) | slot) for slot in visit.VISIBLE}
                world = SimpleNamespace(points=points, visible={p['actor'] for p in points.values()},
                    height_details={key: dict(z_factor=2, wire_z=0, physical_z=0) for key in points},
                    heights={key: 0 for key in points})
                sample = tuple(place[key] for key in ('x', 'y', 'z', 'layer'))
                dungeon = SimpleNamespace(store=store, clock=clock, c=SimpleNamespace(npcs=world),
                    context=store.state.travel['instance'], instance=42, _sample=lambda: (sample, sample))
                event = visit.WanxiangVisit(dungeon, WANXIANG_VISIT)
                packets = event.poll()
                self.assertTrue(event.next_line)
                while event.lines:
                    clock.now = event.next_line
                    packets += event.poll()
                expected = [event.cue(code, points[str(slot)]['actor'] if slot else 0)
                            for _, code, slot in visit.LINES[step]]
                self.assertEqual([packet for packet in packets if packet in set(expected)], expected)
                deadline = event.next_line
                clock.now = max(deadline, clock.now + 180)
                before, saved = store.state, store.path.read_bytes()
                with patch('native_purchase_store.legacy.atomic_replace',
                           side_effect=OSError('wanxiang visit save failed')) as write:
                    for attempt in range(2):
                        with self.assertRaisesRegex(OSError, 'wanxiang visit save failed'):
                            for _ in range(3):
                                event.poll()
                        self.assertEqual(write.call_count, attempt + 1)
                        self.assertIs(store.state, before)
                        self.assertEqual(store.path.read_bytes(), saved)
                        self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, before)
                        self.assertEqual(event.next_line, deadline)
                        self.assertFalse(event.lines)
                packets = event.poll()
                self.assertEqual(event.step, step + 1)
                self.assertEqual(event.next_line, 0)
                self.assertFalse(set(expected).intersection(packets))
                self.assertEqual(store.state.travel['instance']['phase'],
                                 'complete' if step + 1 == visit.DONE else 'active')
                self.assertEqual(PurchaseStore(store.path, store.actor, store.policies).state, store.state)


if __name__ == '__main__':
    unittest.main()
