"""原修行引导的独立契约与临时角色真实交付回放。"""
import copy
import hashlib
import json
from math import prod
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

import actor_experience_state
from gm_online_level import xp_thresholds
from native_world_npcs import WorldNpcs
import quest_protocol as q
import story_meditation_branch as branch
import story_opening as main


ROOT = Path(__file__).resolve().parents[1]


def request(mid, actor, body):
    return struct.pack('>IIQQI', 28 + len(body), mid, 1, actor, mid) + body


def primary(career, quest_id):
    path = main.SCHOOL_PATHS[career]
    row = dict(quest=quest_id, since=1760000000, bits=0,
               receipt=[f"{'a'*32}.{qid:064x}" for qid in path[:path.index(quest_id)] if qid in main.PAID])
    if str(quest_id) in main.SHARED_STAGES:
        row['route'] = career
    return row


def runtime(career=4):
    qid = branch.BY_CAREER[career]
    definition = branch.TASKS[qid]
    path = main.SCHOOL_PATHS[career]
    following = path[path.index(definition['prerequisite']) + 1]
    state = SimpleNamespace(story_opening=primary(career, following), actor_experience={},
                            gm_history={}, travel=dict(pending=None, instance=None))
    store = SimpleNamespace(state=state)

    def commit(proposed):
        branch.validate(proposed.story_opening[branch.FIELD])
        store.state = copy.deepcopy(proposed)

    store._commit = Mock(side_effect=commit)
    catalog = {}
    branch.add_npcs(catalog)
    manifest, functions = catalog[definition['map_id']]
    role = dict(actor_id=123, career=career, level=60)
    npc = definition['npc']
    position = npc['position']
    terrain = SimpleNamespace(pos=(position['x'], position['y'], position['z'], npc['layer']))

    def sample(*args):
        x, y, z, layer = terrain.pos
        return dict(position=(x, y, z/2, layer), physical_position=(x, y, z), z_factor=2)

    terrain.player_sample = sample
    world = WorldNpcs(role, terrain, lambda *a, **kw: None, manifest=manifest, functions=functions)
    world.scene_ready(definition['map_id'])
    point = world.points[str(npc['instance_id'])]
    world.visible.add(point['actor'])
    world.heights[str(npc['instance_id'])] = position['z']/2
    world.height_details[str(npc['instance_id'])] = dict(z_factor=2, physical_z=position['z'])
    world.talking = point['actor']
    mall = SimpleNamespace(actor=role['actor_id'], store=store, _restore=Mock())
    quick = SimpleNamespace(mall=mall, role=role, nonce='b'*32, clock=lambda: 1760000100,
                            c=SimpleNamespace(scene_ready=True, npcs=world, experience=None))

    def snapshot(proposed):
        row = proposed.story_opening.get(branch.FIELD)
        accepted, done = branch.snapshot(row, role['level']) if row else ([], set())
        return q.build_snapshot(mall.actor, 1760000100, accepted=accepted, committed=done)

    quick.snapshot = snapshot
    service = branch.MeditationBranch(quick)
    service.prepare(state)
    return service, terrain, point


def talk(service, point, *, qid=None, index=0, actor=None):
    identity = branch.BY_CAREER[service.quick.role['career']] if qid is None else qid
    body = struct.pack('>IQi', identity, point['actor'] if actor is None else actor, index)
    wire = request(q.NPC_TALK_REQ, service.quick.mall.actor, body)
    return service.handle(q.NPC_TALK_REQ, wire, identity)


def submit(service, *, actor=None, body=None):
    qid = branch.BY_CAREER[service.quick.role['career']]
    wire = request(q.COMMIT_REQ, service.quick.mall.actor if actor is None else actor,
                   struct.pack('>IBI', qid, 0, 0) if body is None else body)
    return service.handle(q.COMMIT_REQ, wire, qid)


class MeditationSourceTests(unittest.TestCase):
    def test_tasks_and_rewards_are_exact_original_rows(self):
        source = json.loads((ROOT/'static/story_council_meditation_sources.json').read_text('utf8'))
        originals = {row['quest']: row for row in source['quests']}
        for qid, career, predecessor, npc in ((10741, 4, 27155, 20104738), (10743, 2, 1928, 20104736)):
            with self.subTest(quest=qid):
                definition = branch.TASKS[qid]
                evidence = definition['source']
                self.assertEqual(evidence['xml'], originals[qid]['xml'])
                self.assertEqual(evidence['offset'], originals[qid]['offset'])
                self.assertEqual(evidence['sha256'], hashlib.sha256(evidence['xml'].encode()).hexdigest())
                root = ET.fromstring(evidence['xml'].replace('[XlsProp]', 'XlsProp'))
                target = root.find('./request/request')
                self.assertEqual((definition['career'], definition['group'], definition['prerequisite']),
                                 (career, int(root.get('dwGroupID')), predecessor))
                self.assertEqual((target.get('enumGoal'), int(target.get('dwGoalParam1'))), ('QRT_NPC_TALK', npc))
                self.assertEqual(definition['reward'], dict(experience=int(root.get('nExpReward')),
                                                           exp_max_level=int(root.get('nExpMaxLevel'))))
                self.assertEqual(definition['reward']['experience'], 925)
                self.assertEqual(root.get('commitEvent'), '')

    def test_npcs_match_both_original_point_files(self):
        catalog = {}
        branch.add_npcs(catalog)
        branch.add_npcs(catalog)
        for definition in branch.TASKS.values():
            npc = definition['npc']
            source = npc['source']
            points = ET.fromstring((ROOT/source['point_file']).read_text('utf8').replace('[XlsProp]', 'XlsProp'))
            original = next(p for p in points.iter('PointCfg') if p.get('InstanceID') == str(npc['instance_id']))
            self.assertEqual(original.attrib, source['point_attributes'])
            self.assertEqual(npc['position'], {k: int(original.get('Pos' + k.upper())) for k in ('x', 'y', 'z')})
            self.assertEqual(npc['layer'], int(original.get('AlignedLayer')))
            manifest, _ = catalog[definition['map_id']]
            self.assertEqual(len(manifest['npcs']), 1)
            self.assertEqual(manifest['npcs'][0]['template_id'], definition['targets'][0]['target'])


class MeditationBranchTests(unittest.TestCase):
    def test_prepare_requires_delivered_prerequisite_and_keeps_existing_state(self):
        for career in (2, 4):
            with self.subTest(career=career):
                service, _, _ = runtime(career)
                definition = branch.TASKS[branch.BY_CAREER[career]]
                state = SimpleNamespace(story_opening=primary(career, definition['prerequisite']))
                self.assertFalse(service.prepare(state))
                state.story_opening['bits'] = prod(main.SCHOOL_RADICES[definition['prerequisite']]) - 1
                self.assertFalse(service.prepare(state))
                state = copy.deepcopy(service.quick.mall.store.state)
                before = copy.deepcopy(state.story_opening)
                self.assertFalse(service.prepare(state))
                self.assertEqual(state.story_opening, before)
                self.assertEqual(set(state.story_opening[branch.FIELD]), {'quest', 'since', 'bits', 'committed', 'receipt'})
                self.assertEqual(len(state.story_opening[branch.FIELD]['receipt']), 0)

    def test_validation_distinguishes_goal_from_delivery(self):
        service, _, _ = runtime()
        row = service.quick.mall.store.state.story_opening[branch.FIELD]
        for bits in (0, 1):
            candidate = dict(row, bits=bits)
            branch.validate(candidate)
            held, done = branch.snapshot(candidate, 60)
            self.assertEqual(held[0].counters[0], bits)
            self.assertEqual(done, set())
        for change in (dict(bits=True), dict(bits=2), dict(committed=[10741]),
                       dict(receipt=['invalid']), dict(quest=10743, committed=[10741]),
                       dict(committed=[10741], bits=1, receipt=['invalid'])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                branch.validate(dict(row, **change))

    def test_real_npc_range_layer_identity_and_conversation_required(self):
        for career in (2, 4):
            service, terrain, point = runtime(career)
            store = service.quick.mall.store
            original = terrain.pos
            before = copy.deepcopy(store.state)
            for dx, dy, dz, layer in ((300, 0, 0, 0), (0, 300, 0, 0), (0, 0, 300, 0), (0, 0, 0, 1)):
                with self.subTest(career=career, offset=(dx, dy, dz, layer)):
                    x, y, z, ground = original
                    terrain.pos = x + dx, y + dy, z + dz, ground + layer
                    self.assertNotIn(q.build_events([(1, (branch.BY_CAREER[career], 0, 1, None))]), talk(service, point))
                    self.assertEqual(store.state, before)
            terrain.pos = original
            talk(service, point, actor=point['actor'] + 1)
            talk(service, point, index=1)
            self.assertEqual(store.state, before)
            service.quick.c.npcs.talking = None
            talk(service, point)
            self.assertEqual(store.state, before)
            service.quick.c.npcs.talking = point['actor']
            x, y, z, layer = original
            terrain.pos = x + 299, y, z, layer
            expected = q.build_events([(1, (branch.BY_CAREER[career], 0, 1, None))])
            self.assertIn(expected, talk(service, point))
            self.assertNotIn(expected, talk(service, point))
            self.assertEqual(store.state.story_opening[branch.FIELD]['bits'], 1)
            store._commit.assert_called_once()

    def test_delivery_credits_925_once_without_changing_main(self):
        for career in (2, 4):
            with self.subTest(career=career):
                service, _, point = runtime(career)
                store = service.quick.mall.store
                before = copy.deepcopy(store.state.story_opening)
                qid = branch.BY_CAREER[career]
                self.assertIn(q.build_result(q.COMMIT_RSP, qid, -1), submit(service))
                talk(service, point)
                self.assertIn(q.build_result(q.COMMIT_RSP, qid, 0), submit(service))
                row = store.state.story_opening[branch.FIELD]
                self.assertEqual(row['committed'], [qid])
                self.assertEqual(len(row['receipt']), 1)
                self.assertEqual(branch.reward_tokens(store.state.story_opening), row['receipt'])
                self.assertEqual(actor_experience_state.view(store.state, service.quick.role)['current'], 925)
                self.assertEqual(branch.snapshot(row, 60), ([], {qid}))
                self.assertEqual({k: v for k, v in store.state.story_opening.items() if k != branch.FIELD},
                                 {k: v for k, v in before.items() if k != branch.FIELD})
                saved = copy.deepcopy(store.state)
                self.assertIn(q.build_result(q.COMMIT_RSP, qid, -1), submit(service))
                self.assertEqual(store.state, saved)

    def test_save_failure_leaves_goal_and_reward_uncommitted(self):
        service, _, point = runtime()
        store = service.quick.mall.store
        before = copy.deepcopy(store.state)
        with patch.object(store, '_commit', side_effect=OSError('meditation save failure')):
            talk(service, point)
        self.assertEqual(store.state, before)
        talk(service, point)
        before = copy.deepcopy(store.state)
        with patch.object(store, '_commit', side_effect=OSError('meditation reward failure')):
            self.assertIn(q.build_result(q.COMMIT_RSP, 10741, -1), submit(service))
        self.assertEqual(store.state, before)

    def test_upgrade_uses_existing_service_and_missing_service_surfaces(self):
        service, _, point = runtime()
        store, role = service.quick.mall.store, service.quick.role
        store.state.actor_experience = dict(level=60, current=xp_thresholds()[(4, 60)] - 1, extra=0, extra_ratio=0)
        talk(service, point)
        before = copy.deepcopy(store.state)
        with self.assertRaisesRegex(ValueError, '未绑定角色升级服务'):
            submit(service)
        self.assertEqual(store.state, before)

        def upgrade(proposed, source, token):
            self.assertEqual(source, 'story')
            self.assertIn(token, proposed.story_opening[branch.FIELD]['receipt'])
            store._commit(proposed)
            role['level'] = proposed.actor_experience['level']
            return []

        experience = SimpleNamespace(commit=Mock(side_effect=upgrade))
        service.quick.c.experience = experience
        self.assertIn(q.build_result(q.COMMIT_RSP, 10741, 0), submit(service))
        experience.commit.assert_called_once()
        self.assertEqual((role['level'], store.state.actor_experience['current']), (61, 924))

    def test_requests_require_native_actor_envelope_and_automatic_acceptance(self):
        service, _, point = runtime()
        store = service.quick.mall.store
        before = copy.deepcopy(store.state)
        self.assertIn(q.build_result(q.COMMIT_RSP, 10741, -1), submit(service, actor=124))
        for mid, rsp, body in ((q.ACCEPT_REQ, q.ACCEPT_RSP, struct.pack('>IB', 10741, 0)),
                               (q.CANCEL_REQ, q.CANCEL_RSP, struct.pack('>I', 10741))):
            wire = request(mid, 123, body)
            self.assertIn(q.build_result(rsp, 10741, -1), service.handle(mid, wire, 10741))
        talk(service, point, qid=10743)
        self.assertEqual(store.state, before)
        self.assertIsNone(service.handle(q.COMMIT_REQ, b'', 99999))


class MeditationIntegrationTests(unittest.TestCase):
    def start(self, career):
        from gm_online_level import OnlineLevel
        from native_dungeon_runtime import MAPS, POLICY
        from native_travel_catalog import tables, transfer_location
        from static import test_story_opening as opening
        from static.world_mobs.test_world_mob_runtime import Terrain

        h = opening.OpeningTests()
        h.setUp()
        self.addCleanup(h.doCleanups)
        (h.fixture.root/'offline_dungeon_rules.json').write_text(json.dumps(
            dict(version=1, enabled=True, policy=POLICY, maps=sorted(MAPS))), encoding='utf8')
        (h.fixture.root/'offline_world_mob_rules.json').write_text(json.dumps(
            dict(version=1, enabled=True, policy=POLICY, spawns='original-fixed-auto')), encoding='utf8')
        h.session = h.fixture.session = h.fixture.fresh()
        h.fixture.login(h.session)
        h.start(career)
        OnlineLevel(h.session)(h.session.active[2], h.session.role,
                               dict(action='set_level', level=100), 'f'*32)
        definition = branch.TASKS[branch.BY_CAREER[career]]
        school = main.SCHOOLS[career]
        state = copy.deepcopy(h.store.state)
        state.story_opening = primary(career, definition['prerequisite'])
        state.story_opening['bits'] = prod(main.SCHOOL_RADICES[definition['prerequisite']]) - 1
        h.store._commit(state)
        world, dungeon = h.session.npcs, h.session.dungeon
        world.terrain = dungeon.terrain = terrain = Terrain()
        h.session.travel.story_transfer(school['transfer'], transfer_location(tables()[1][school['transfer']]))
        h.late_story_load(definition['map_id'])
        packets = h.submit(definition['prerequisite'])
        self.assertIn(q.build_result(q.ACCEPT_RSP, branch.BY_CAREER[career], 0), packets)
        self.assertIn(branch.FIELD, h.store.state.story_opening, '父级尚未挂接主线交付后的修行支线 prepare')
        self.assertIn(branch.BY_CAREER[career], {r.quest_id for r in main.rows(
            h.store.state.story_opening, h.session.role['level'], h.session.calendar.force_quick.clock())[0]})
        return h, world, dungeon, terrain

    def reload(self, h, terrain):
        saved = copy.deepcopy(h.store.state.story_opening)
        h.session = h.fixture.fresh()
        h.fixture.login(h.session)
        h.fixture.select(h.session, h.role)
        h.store = h.session.active[2].store
        h.session.npcs.terrain = h.session.dungeon.terrain = terrain
        h.late_story_load(h.session.travel.location['map_id'])
        self.assertEqual(h.store.state.story_opening, saved)

    def meet(self, h, terrain):
        qid = branch.BY_CAREER[h.session.role['career']]
        npc = branch.TASKS[qid]['npc']
        p = npc['position']
        terrain.pos = p['x'], p['y'], p['z'], npc['layer']
        h.late_story_poll(h.session.npcs, h.session.dungeon)
        actor = h.session.npcs.points[str(npc['instance_id'])]['actor']
        h.send(0xcdc, struct.pack('>Q', actor))
        self.assertIn(q.build_events([(1, (qid, 0, 1, None))]),
                      h.send(q.NPC_TALK_REQ, struct.pack('>IQi', qid, actor, 0)))

    def replay(self, career):
        from native_travel_catalog import tables, transfer_location

        h, _, _, terrain = self.start(career)
        pending = copy.deepcopy(h.store.state.story_opening[branch.FIELD])
        main_quest = h.store.state.story_opening['quest']
        h.session.travel.story_transfer(1031, transfer_location(tables()[1][1031]))
        h.late_story_load(10010)
        region, = main.area_catalog().regions(10010, 80122)
        terrain.pos = region['x'], region['y'], region['z'], int(region['raw']['AlignedLayer'])
        h.session.calendar.force_quick.story.poll()
        h.submit(main_quest)
        self.assertEqual(h.store.state.story_opening[branch.FIELD], pending)
        self.reload(h, terrain)
        school = main.SCHOOLS[career]
        h.session.travel.story_transfer(school['transfer'], school['destination'])
        h.late_story_load(branch.TASKS[branch.BY_CAREER[career]]['map_id'])
        self.meet(h, terrain)
        self.reload(h, terrain)
        before = copy.deepcopy(h.store.state)
        amount = actor_experience_state.view(before, h.session.role)['current']
        h.submit(branch.BY_CAREER[career])
        self.assertEqual(actor_experience_state.view(h.store.state, h.session.role)['current'], amount + 925)
        self.assertEqual({k: v for k, v in h.store.state.story_opening.items() if k != branch.FIELD},
                         {k: v for k, v in before.story_opening.items() if k != branch.FIELD})
        saved = copy.deepcopy(h.store.state.actor_experience)
        self.reload(h, terrain)
        h.submit(branch.BY_CAREER[career], -1)
        self.assertEqual(h.store.state.actor_experience, saved)
        held, done = main.rows(h.store.state.story_opening, h.session.role['level'], h.session.calendar.force_quick.clock())
        self.assertNotIn(branch.BY_CAREER[career], {r.quest_id for r in held})
        self.assertIn(branch.BY_CAREER[career], done)

    def test_tangmen_main_advance_npc_delivery_and_relogin(self):
        self.replay(4)

    def test_shenwei_main_advance_npc_delivery_and_relogin(self):
        self.replay(2)

    def test_level_reward_role_write_failure_recovers_once_after_relogin(self):
        from native_purchase_store import PurchaseStore

        h, _, _, terrain = self.start(4)
        self.meet(h, terrain)
        state = copy.deepcopy(h.store.state)
        level = h.session.role['level']
        state.actor_experience = dict(level=level, current=xp_thresholds()[(4, level)] - 1, extra=0, extra_ratio=0)
        h.store._commit(state)
        with patch('actor_experience_rewards.save_roles', side_effect=OSError('meditation role write failure')):
            h.submit(10741)
        pending = PurchaseStore(h.store.path, h.store.actor, h.store.policies).state
        self.assertEqual((pending.actor_experience['level'], pending.actor_experience['current']), (level + 1, 924))
        self.assertEqual(pending.story_opening[branch.FIELD]['committed'], [10741])
        self.assertTrue(any(row['result'].get('_pending_role_write') for row in pending.gm_history.values()))
        self.reload(h, terrain)
        self.assertEqual(h.session.role['level'], level + 1)
        h.submit(10741, -1)
        self.assertEqual(h.store.state.actor_experience['current'], 924)
        self.assertFalse(any(row['result'].get('_pending_role_write') for row in h.store.state.gm_history.values()))


if __name__ == '__main__':
    unittest.main()
