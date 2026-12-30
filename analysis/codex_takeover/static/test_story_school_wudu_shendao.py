"""五毒、神刀开场的独立恢复与战斗事务回归；仅使用临时角色。"""
import copy
import json
import struct
import unittest
from collections import Counter
from unittest.mock import patch

from static import test_story_opening as opening
from static.world_mobs.test_world_mob_runtime import Clock, Terrain


class StoryTerrain(Terrain):
    def cancel_height(self, request_id):
        self.results.pop(request_id, None)


class SchoolWuduShendaoTests(unittest.TestCase):
    def setUp(self):
        self.driver = opening.OpeningTests()
        self.driver.setUp()
        self.addCleanup(self.driver.doCleanups)

    def start_stage(self, career, quest):
        from gm_online_level import OnlineLevel
        from native_dungeon_runtime import MAPS, POLICY
        from story_opening import PAID, SCHOOLS, story_path

        t = self.driver
        rules = dict(version=1, enabled=True, policy=POLICY, maps=sorted(MAPS))
        (t.fixture.root / 'offline_dungeon_rules.json').write_text(json.dumps(rules), encoding='utf8')
        t.session = t.fixture.session = t.fixture.fresh()
        t.fixture.login(t.session)
        t.start(career)
        OnlineLevel(t.session)(t.session.active[2], t.session.role,
                               dict(action='set_level', level=18), 'e' * 32)
        state = copy.deepcopy(t.store.state)
        route = story_path(quest)
        state.story_opening.update(quest=quest, bits=0, receipt=[
            f"{'a' * 32}.{qid:064x}" for qid in route[:route.index(quest)] if qid in PAID])
        t.store._commit(state)
        school = SCHOOLS[career]
        t.session.travel.story_transfer(school['transfer'], school['destination'])
        self.load(school['destination']['map_id'])
        self.world, self.d = t.session.npcs, t.session.dungeon
        self.d.clock = self.clock = Clock()
        self.d.terrain, self.world.terrain = StoryTerrain(), Terrain()

    def load(self, mid):
        return self.driver.send(0xd47, struct.pack('>III', mid, 0, 0))

    def ground(self, x, y, z, layer=0):
        world = self.world
        self.d.terrain.pos = world.terrain.pos = x, y, z, layer
        world._refresh_native_position()
        for key, _ in world._nearby():
            world.heights[key] = round(z / 2)
            world.height_details[key] = dict(wire_z=round(z / 2), physical_z=z, z_factor=2)
        world.poll_replies()

    def tick(self):
        self.ground(*self.world.terrain.pos)
        return self.d.poll_replies()

    def play(self, step):
        event = self.d.school_event
        packets = []
        for _ in range(180):
            packets.extend(self.tick())
            if event.step != step:
                return packets
            self.clock.now = max(self.clock.now + 1, event.next_line)
        self.fail(f'剧情未离开阶段 {step}')

    def wave(self, x, y, z):
        self.ground(x, y, z)
        self.tick()
        self.d.terrain.complete()
        self.tick()
        return list(self.d.dungeon_units.values())

    def defeat(self, nodes):
        from native_dungeon_units import stage_hits

        state = copy.deepcopy(self.driver.store.state)
        quotes = [dict(target=n['actor'], damage_plan=dict(
            expected_hp=n['hp'], new_hp=(0, n['hp'][1]), killed=True)) for n in nodes]
        # 报价为测试输入，死亡与剧情进度使用真实事务。
        stage_hits(self.d, state, quotes, self.d.rng)
        self.d._commit(state)
        for node in nodes:
            node['hp'] = tuple(state.travel['instance']['hp'][str(node['actor'])])

    def test_wudu_gate_resume(self):
        self.start_stage(5, 36001)
        self.driver.play_luozang_gate()
        self.driver.submit(36001)
        self.assertEqual(self.driver.store.state.story_opening['quest'], 36002)

    def test_wudu_siyi_resume(self):
        self.start_stage(5, 36007)
        self.driver.play_siyi_hall()
        self.driver.submit(36007)
        self.assertEqual(self.driver.store.state.story_opening['quest'], 36504)

    def test_shendao_sihai_follow_battle_and_reward(self):
        from identity_fishing_waters import catalog
        from native_basic_attacks import ROOTS
        from native_dungeon_runtime import actor_id
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import SCHOOL_TARGETS

        self.start_stage(8, 39612)
        t, d, world = self.driver, self.d, self.world
        story = t.session.calendar.force_quick.story
        skills = t.session.active[0]
        entry = skills.entry_skills
        for owner in (skills, entry, t.session.fashion_summons):
            self.enterContext(patch.object(owner, 'clock', self.clock))

        def enter():
            region, = catalog().regions(10013, 80205)
            with t.area_sample(region['x'], region['y']):
                self.assertIn(0x3fd, map(opening.op, story.poll()))
            self.load(14602)
            return d.school_event

        def arrive(x, y):
            self.ground(x, y, 1000)
            return d.poll_replies()

        def finish_speech(packets, last):
            while event.lines:
                self.clock.now = event.next_line
                packets += d.poll_replies()
            self.assertIn(event.cue(last), packets)
            self.clock.now = event.next_line
            return d.poll_replies()

        event = enter()
        self.assertEqual(Counter(row['template_id'] for row in d.rows),
                         {20123006:5, 20123007:6, 20123008:3,
                          20123009:6, 20123010:6, 20123002:1})
        self.assertFalse(arrive(57921, 96632))
        finish_speech(arrive(57621, 96632), 38260)
        self.assertEqual(event.step, 1)
        for _ in range(4):
            self.assertTrue(arrive(72352, 101032))
            self.clock.now = event.walk.arrival
            self.assertEqual(event.step, 1)
        self.assertFalse(arrive(73552, 101032))
        self.assertIn(event.cue(38262), arrive(72352, 101032))
        restored = 0
        for index, row in enumerate(d.rows):
            if index == 6:
                checkpoint = event.step
                restored = checkpoint-2
                self.assertEqual(set(d.context['dead']),
                                 {actor_id(d.instance, r['boss_id']) for r in d.rows[:restored]})
                self.assertIn(0x3fd, map(opening.op, t.send(0x4e2f, struct.pack('>i', 0))))
                self.load(10013)
                t.submit(39612, -1)
                with t.area_sample(0, 0):
                    story.poll()
                event = enter()
                self.assertEqual((event.step, d.index), (checkpoint, restored))
            if index == 26:
                self.assertEqual(event.step, 28)
                finish_speech(arrive(75500, 100500), 38558)
                self.assertEqual(event.step, 29)
            actor = actor_id(d.instance, row['boss_id'])
            if index < restored or actor in d.context['dead']:
                continue
            position = row['position']
            self.ground(position['x']-40, position['y'], 1000, position['layer'])
            self.clock.now += 4
            spawned = d.poll_replies()
            wave = event.wave.wave
            for _ in range(4):
                if actor in d.dungeon_units:
                    break
                if wave.ground_query is not None:
                    ticket, _ = wave.ground_query
                    self.assertIsNone(d.boss)
                    self.assertEqual(d.terrain.calls[-1][0], ticket)
                    span = event.wave.active(event.step)
                    _, start, stop = span
                    expected = d.rows[start+event.wave.prefix(span):stop]
                    self.assertEqual([p['key'] for p in d.terrain.calls[-1][2]],
                                     [str(r['boss_id']) for r in expected])
                    d.terrain.complete()
                else:
                    corpses = [n['story_dead_until'] for a, n in d.dungeon_units.items()
                               if a in d.context['dead'] and n['visible']]
                    self.assertTrue(corpses, (index, event.step, d.index))
                    self.clock.now = max(self.clock.now, max(corpses))
                spawned += d.poll_replies()
            self.assertIsNone(wave.ground_query)
            self.assertIn(actor, d.dungeon_units, (index, event.step, d.index))
            boss = d.dungeon_units[actor]
            self.assertEqual(boss['row']['boss_id'], row['boss_id'])
            if index == 11:
                self.assertIn(event.cue(38542, boss['actor']), spawned)
            span = next(s for s in event.wave.spans if s[1]<=index<s[2])
            offset = event.wave.prefix(span)
            for hit in range(150):
                self.clock.now += 1
                raw = request(ROOTS[8], 9000+index*150+hit, boss['actor'], actor=t.role['actor_id'])
                t.session.handle_request(0x172, raw)
                self.assertTrue(entry.last_result['accepted'], entry.last_result)
                for _ in range(12):
                    self.clock.now += .1
                    d.accepted(skills.poll_replies())
                if boss['hp'][0] == 0:
                    break
            self.assertEqual(boss['hp'][0], 0, (index, entry.last_result))
            self.assertIn(boss['actor'], d.context['dead'])
            begin, start, stop = span
            killed = sum(actor_id(d.instance, r['boss_id']) in d.context['dead']
                         for r in d.rows[start:stop])
            self.assertEqual(event.step, begin+offset+killed)
            if index == 0:
                checkpoint = event.step
                t.session.handle_request(0x172, raw)
                self.assertEqual(event.step, checkpoint)
        self.assertEqual(t.store.state.travel['instance']['phase'], 'active')
        t.submit(39612, -1)
        finish_speech(arrive(75500, 100500), 38442)
        self.assertIn(0x3fd, map(opening.op, d.poll_replies()))
        self.load(10013)
        t.submit(39612)
        self.assertTrue(any(i.template_id==6805002 and i.flags==1 for i in t.store.state.items))
        t.submit(39612, -1)
        for stage in (39712, 39713, 39727, 39613):
            for target in SCHOOL_TARGETS[stage]:
                point = world.points[str(target['instance'])]
                self.ground(point['x'], point['y'], 1000, point['layer'])
                self.assertIn(opening.build_npc_talk_response(point['actor'], (), npc_type=1),
                              t.send(0xcdc, struct.pack('>Q', point['actor'])))
                packets = t.send(opening.q.NPC_TALK_REQ,
                                 struct.pack('>IQi', stage, point['actor'], target['index']))
                self.assertIn(opening.q.EVENT_NOTIFY, map(opening.op, packets))
            t.submit(stage)
        self.assertEqual(t.store.state.story_opening['quest'], 39614)
        t.submit(39614, -1)

    def test_shendao_sihai_death_retries_after_checkpoint(self):
        from identity_fishing_waters import catalog

        self.start_stage(8, 39612)
        t, d, world = self.driver, self.d, self.world
        story = t.session.calendar.force_quick.story
        region, = catalog().regions(10013, 80205)
        world.position = region['x'], region['y'], 0, 0
        with patch.object(world, '_refresh_native_position',
                          return_value=dict(physical_position=world.position[:3])):
            self.assertIn(0x3fd, map(opening.op, story.poll()))
        state = copy.deepcopy(t.store.state)
        state.story_opening['bits'] = 2
        t.store._commit(state)
        self.load(14602)
        event = d.school_event
        self.assertEqual((event.step, d.index), (2, 0))

        row = d.rows[0]
        self.wave(row['position']['x'] - 40, row['position']['y'], 1000)
        self.assertIsNotNone(d.boss)
        nodes = [d.boss]
        self.assertEqual(nodes[0]['row']['boss_id'], row['boss_id'])
        self.defeat(nodes)
        actor = nodes[0]['actor']
        self.assertEqual(event.step, 3)
        self.assertIn(actor, d.context['dead'])

        hp = t.store.state.powers[0][1]
        state = copy.deepcopy(t.store.state)
        state.powers[0] = (0, hp)
        t.store._commit(state)
        d.poll_replies()
        self.clock.now += 5
        d.poll_replies()
        self.assertEqual(t.store.state.powers[0], (hp, hp))
        self.assertEqual(event.step, 3)
        d.poll_replies()
        self.assertEqual(d.index, 1)
        self.assertIn(actor, d.context['dead'])

    def test_shendao_fengyu_xiao_grounded_damage_resume_and_finale(self):
        import native_career_phase_bridge as bridge
        import story_shendao_fengyu as hall
        from native_career_phase_sources import resolution
        from static.world_mobs.test_world_mob_runtime import request

        self.start_stage(8, 39618)
        t, d, world = self.driver, self.d, self.world
        skills = t.session.active[0]
        entry = skills.entry_skills
        self.enterContext(patch.object(skills, 'clock', self.clock))
        self.enterContext(patch.object(entry, 'clock', self.clock))
        self.enterContext(patch.object(t.session.fashion_summons, 'clock', self.clock))
        state = copy.deepcopy(t.store.state)
        state.story_opening['bits'] = hall.BOSSES
        t.store._commit(state)
        d.rng.seed(1)

        def enter():
            point = world.points['2299']
            self.ground(point['x'], point['y'], 3398, point['layer'])
            t.send(0xcdc, struct.pack('>Q', point['actor']))
            packets = t.send(0x151a, struct.pack('>QiI', point['actor'], 1012307203, 0))
            self.assertIn(0x3fd, map(opening.op, packets))
            self.load(14605)
            return d.school_event

        event = enter()
        bosses = {n['row']['boss_id']: n for n in self.wave(39486, 142946, 11023)}
        self.assertEqual({slot: n['row']['template_id'] for slot, n in bosses.items()},
                         {16: 20123003, 17: 20123004})
        self.assertEqual(resolution(entry, entry.row(19104001)), ((19104001,), ()))
        node = bosses[17]
        x, y, z, layer = node['physical']
        self.ground(x - 42, y, z, layer)
        answered = len(d.terrain.calls)
        quotes = []
        original_quote = bridge.quote_player

        def quote(*args, **kwargs):
            plan = original_quote(*args, **kwargs)
            quotes.append(copy.deepcopy(plan))
            return plan

        def pump(answer_ground):
            nonlocal answered
            for _ in range(80):
                if answer_ground:
                    for key, scene, points in d.terrain.calls[answered:]:
                        d.terrain.results[key] = dict(scene=scene, points=[
                            dict(**p, ok=True, wire_z=z / 2, physical_z=z, z_factor=2)
                            for p in points])
                    answered = len(d.terrain.calls)
                self.clock.now += .05
                d.accepted(skills.poll_replies())
                if not entry.pending and not entry._career_motion_bridge.rows:
                    return
            self.fail('凤羽殿技能阶段未完成')

        def strike(node, flow):
            x, y, z, layer = node['physical']
            self.ground(x - 42, y, z, layer)
            self.clock.now += 8
            before, count = node['hp'][0], len(quotes)
            t.session.handle_request(0x172, request(19104001, flow, node['actor'],
                                                  actor=t.role['actor_id']))
            self.assertTrue(entry.last_result['accepted'], entry.last_result)
            pump(True)
            self.assertEqual(len(quotes), count + 1)
            self.assertGreater(quotes[-1]['damage'], 0)
            self.assertEqual(before - node['hp'][0], quotes[-1]['damage'])
            self.assertEqual(node['hp'], quotes[-1]['new_hp'])

        with patch.object(bridge, 'quote_player', side_effect=quote):
            t.session.handle_request(0x172, request(19104001, 60100, node['actor'],
                                                  actor=t.role['actor_id']))
            self.assertTrue(entry.last_result['accepted'], entry.last_result)
            pump(False)
            self.assertEqual(node['hp'], (313, 313))
            self.assertEqual(quotes, [])
            self.assertEqual(entry._career_motion_bridge.failures[-1]['error'],
                             'Original ground query timeout')
            key, scene, points = d.terrain.calls[-1]
            self.assertEqual(len(points), 4)
            self.assertTrue(all(p['key'].startswith('career-motion:19104001:60100:')
                                for p in points))
            answered = len(d.terrain.calls)
            for flow in range(60101, 60104):
                strike(node, flow)
            self.assertEqual([q['new_hp'][0] for q in quotes], [203, 93, 0])
            self.assertEqual(event.step, hall.BOSSES + 2)
            self.assertEqual(bosses[16]['hp'], (316, 316))
            self.assertIn(node['actor'], d.context['dead'])
            self.assertIn(0x3fd, map(opening.op, t.send(0x4e2f, struct.pack('>i', 0))))
            self.load(10013)
            event = enter()
            self.assertEqual(event.step, hall.BOSSES + 2)
            bosses = {n['row']['boss_id']: n for n in self.wave(39486, 142946, 11023)}
            self.assertEqual(set(bosses), {16})
            answered = len(d.terrain.calls)
            for flow in range(60104, 60107):
                strike(bosses[16], flow)
            self.assertEqual(bosses[16]['hp'][0], 0)
            self.assertEqual(event.step, hall.AFTERMATH)

        self.ground(39486, 142946, 11023)
        self.play(hall.AFTERMATH)
        self.assertEqual(event.step, hall.DONE)
        self.assertIn(0x3fd, map(opening.op, self.tick()))
        self.load(10013)
        self.assertEqual((t.session.travel.location['x'], t.session.travel.location['y']),
                         (39497, 143971))
        t.submit(39618)
        t.submit(39618, -1)
        self.assertEqual(t.store.state.story_opening['quest'], 39719)

    def test_shendao_training_two_waves_and_finale(self):
        import story_shendao_xunying as training

        self.start_stage(8, 39621)
        t = self.driver
        story = t.session.calendar.force_quick.story
        with t.area_sample(84888, 25992, 8864):
            self.assertIn(0x3fd, map(opening.op, story.poll()))
        self.load(14606)
        event = self.d.school_event
        self.ground(83843, 25189, 8817, 1)
        self.tick()
        self.assertEqual(event.step, training.ENTRY)
        self.ground(83843, 25189, 8817)
        self.tick()
        self.play(training.WATCH)
        self.ground(81507, 23008, 8486)
        self.tick()
        self.play(training.AMBUSH)
        first = self.wave(81507, 23008, 8486)
        self.assertEqual(Counter(n['row']['template_id'] for n in first), {20123024:8, 20123025:2})
        self.defeat(first[:3])
        self.assertEqual(event.step, training.FIRST + 7)
        cleared = {n['row']['boss_id'] for n in first[:3]}
        self.assertIn(0x3fd, map(opening.op, t.send(0x4e2f, struct.pack('>i', 0))))
        self.load(10013)
        with t.area_sample(0, 0):
            story.poll()
        with t.area_sample(84888, 25992, 8864):
            self.assertIn(0x3fd, map(opening.op, story.poll()))
        self.load(14606)
        event = self.d.school_event
        self.assertEqual(event.step, training.FIRST + 7)
        remaining = self.wave(81507, 23008, 8486)
        self.assertEqual({n['row']['boss_id'] for n in remaining},
                         {n['row']['boss_id'] for n in first} - cleared)
        self.defeat(remaining)
        self.assertEqual(event.step, training.RETURN)
        self.ground(83843, 25189, 8817)
        self.play(training.RETURN)
        self.play(training.AFTERMATH)
        self.play(training.SECOND_ARRIVAL)
        second = self.wave(81507, 23008, 8486)
        self.assertEqual(Counter(n['row']['template_id'] for n in second), {20123024:6, 20123025:1})
        self.assertTrue({n['row']['boss_id'] for n in first}.isdisjoint(n['row']['boss_id'] for n in second))
        self.defeat(second)
        self.assertEqual(event.step, training.DEPARTURE)
        self.ground(83843, 25189, 8817)
        self.play(training.DEPARTURE)
        self.play(training.YE_ARRIVAL)
        self.assertEqual((self.world.points['6']['x'], self.world.points['6']['y']), (83312, 24825))
        self.play(training.FAREWELL)
        self.assertEqual(t.store.state.travel['instance']['phase'], 'complete')
        self.assertIn(0x3fd, map(opening.op, self.tick()))
        self.load(10013)
        self.assertEqual((t.session.travel.location['x'], t.session.travel.location['y']), (83065, 24621))
        t.submit(39621)
        t.submit(39621, -1)
        self.assertEqual(t.store.state.story_opening['quest'], 39724)


class FreshChainPrefixTests(unittest.TestCase):
    def setUp(self):
        self.driver = opening.OpeningTests()
        self.driver.setUp()
        self.addCleanup(self.driver.doCleanups)

    def replay_bamboo(self, career, *, stop_at_original_boundary=False):
        from native_basic_attacks import ROOTS
        from native_dungeon_runtime import MAPS, POLICY, actor_id
        from static.world_mobs.test_world_mob_runtime import request

        t = self.driver
        rules = dict(version=1, enabled=True, policy=POLICY, maps=sorted(MAPS))
        (t.fixture.root / 'offline_dungeon_rules.json').write_text(
            json.dumps(rules), encoding='utf8')
        t.session = t.fixture.session = t.fixture.fresh()
        t.fixture.login(t.session)
        prior_actors = {role['actor_id'] for role in t.session.roles.roles}
        self.assertEqual(t.start(career), 10001)
        self.assertEqual((t.role['level'], t.store.state.story_opening['quest']), (1, 31))
        equipment = [(i.template_id, i.position) for i in t.store.state.equipped]
        self.assertEqual(equipment, [(6701001, 0), (6702001, 1), (6704001, 4),
                                     (6705001, 6), (6708001, 8)] if career == 5
                         else [(6801001, 0), (6802001, 1), (6804001, 4),
                               (6805001, 6), (6808001, 8)])
        self.audit = dict(career=career, created_level=1, equipped=equipment,
                          committed=[], kills=[], deaths=[], full_chain_replayed=False,
                          original_event_success_verified=False)
        for quest, talks in ((31, ((0, 927),)), (32, ((1, 136), (2, 143))), (1, ())):
            for index, slot in talks:
                t.talk(quest, index, slot)
            t.submit(quest)
            self.audit['committed'].append(quest)
            saved = copy.deepcopy(t.store.state)
            t.submit(quest, -1)
            self.assertEqual(t.store.state, saved)
        self.assertEqual(t.store.state.actor_experience,
                         dict(level=1, current=15, extra=0, extra_ratio=0))
        saved = copy.deepcopy(t.store.state)
        t.submit(2, -1)
        self.assertEqual(t.store.state, saved)
        guide = t.meet(117)
        entered = t.send(0x151a, struct.pack('>QiI', guide, 1010100701, 0))
        self.assertIn(0x3fd, map(opening.op, entered))
        t.send(0xd47, struct.pack('>III', 10042, 0, 0))
        d, world, skills = t.session.dungeon, t.session.npcs, t.session.active[0]
        d.clock = clock = Clock()
        d.terrain = terrain = StoryTerrain()
        world.terrain = Terrain()
        d.rng.seed(1)
        self.assertEqual(Counter(r['template_id'] for r in d.rows),
                         {20101001: 8, 20101002: 14, 20101003: 14,
                          20101005: 2, 20101012: 1})
        # 长时间等待不等于击败原目标；完成位与任务奖励仍须锁住。
        clock.now += 10000
        d.poll_replies()
        self.assertEqual(t.store.state.story_opening['bits'], 0)
        t.submit(2, -1)
        flow = 40000

        def fight(quest, initial_bits):
            nonlocal flow
            with (patch.object(skills, 'clock', clock),
                  patch.object(skills.entry_skills, 'clock', clock),
                  patch.object(t.session.fashion_summons, 'clock', clock)):
                for index, row in enumerate(d.rows):
                    actor = actor_id(d.instance, row['boss_id'])
                    if actor in d.context['dead']:
                        self.assertEqual(t.store.state.travel['instance']['hp'][str(actor)][0], 0)
                        self.audit['kills'].append(dict(quest=quest, template=row['template_id'], hp=row['max_hp']))
                        continue
                    clock.now += 8
                    p = row['position']
                    terrain.pos = world.terrain.pos = (p['x'] - 40, p['y'], 1000, p['layer'])
                    for _ in range(4):
                        d.poll_replies()
                        if actor in d.dungeon_units and d.dungeon_units[actor]['hp'][0]>0:
                            break
                        if terrain.calls:
                            terrain.complete()
                        clock.now += 3
                    self.assertEqual(d.index, next(i for i, r in enumerate(d.rows)
                        if actor_id(d.instance, r['boss_id']) not in d.context['dead']))
                    node = d.dungeon_units[actor]
                    self.assertIsNotNone(node, (career, index))
                    self.assertEqual(node['row']['boss_id'], row['boss_id'])
                    terrain.pos = world.terrain.pos = (node['physical'][0] - 40,
                        *node['physical'][1:])
                    before = node['hp'][0]
                    for _ in range(128):
                        flow += 1
                        clock.now += 1
                        d.poll_replies()
                        if t.store.state.powers[0][0] <= 0:
                            dead = list(d.context['dead'])
                            health = copy.deepcopy(d.context['hp'])
                            progress = copy.deepcopy(t.store.state.story_opening)
                            self.audit['deaths'].append(dict(quest=quest, index=index,
                                template=row['template_id'], enemy_hp=node['hp'][0]))
                            d.poll_replies()
                            clock.now += 5
                            revived = d.poll_replies()
                            self.assertIn(0x53d, map(opening.op, revived))
                            self.assertEqual(t.store.state.powers[0][0], t.store.state.powers[0][1])
                            self.assertEqual(d.context['dead'], dead)
                            self.assertEqual(d.context['hp'], health)
                            self.assertEqual(t.store.state.story_opening, progress)
                            node = d.dungeon_units[actor]
                            self.assertEqual(node['hp'], tuple(health[str(actor)]))
                            if sum(r['quest'] == quest and r['index'] == index for r in self.audit['deaths']) == 2:
                                self.fail(f'{career}级别{t.role["level"]}在原目标{row["template_id"]}'
                                          '连续两次自然死亡，未注入属性或跳过目标')
                        t.session.handle_request(0x172, request(ROOTS[career], flow,
                            node['actor'], actor=t.role['actor_id']))
                        self.assertTrue(skills.entry_skills.last_result['accepted'],
                                        skills.entry_skills.last_result)
                        for _ in range(60):
                            clock.now += .1
                            d.accepted(skills.poll_replies())
                            d.poll_replies()
                            if not skills.entry_skills.pending:
                                break
                        if node['hp'][0] == 0:
                            break
                    self.assertEqual(node['hp'][0], 0,
                                     (career, row['template_id'], before, node['hp']))
                    self.assertIn(node['actor'], d.context['dead'])
                    self.audit['kills'].append(dict(quest=quest, template=row['template_id'], hp=before))
                    if index == 0:
                        t.submit(quest, -1)
                        self.assertEqual(t.store.state.story_opening['bits'], initial_bits)
            self.assertEqual(len(d.context['dead']), len(d.rows))
            self.assertEqual({str(a) for a in d.context['dead']}, set(d.context['hp']))
            self.assertTrue(all(hp[0] == 0 for hp in d.context['hp'].values()))

        fight(2, 0)
        self.assertEqual(len(d.context['dead']), 39)
        self.assertEqual(t.store.state.story_opening['quest'], 2)
        self.assertEqual(t.store.state.wallets, saved.wallets)
        self.assertEqual(t.store.state.actor_experience, saved.actor_experience)
        self.assertEqual([(i.template_id, i.position) for i in t.store.state.equipped], equipment)

        if stop_at_original_boundary:
            from native_purchase_store import PurchaseStore
            from story_opening import REWARDS, reward_tokens

            actor, store_path = t.role['actor_id'], t.store.path
            self.assertEqual(self.audit['committed'], [31, 32, 1])
            self.assertEqual((t.store.state.story_opening['quest'], t.store.state.story_opening['bits']), (2, 1))
            self.assertEqual(t.session.npcs.map_id, 10042)
            self.assertIsNone(t.store.state.travel['pending'])
            self.assertFalse(t.store.state.gm_history)
            self.assertEqual(t.store.state.items, saved.items)
            self.assertEqual(t.store.state.equipped, saved.equipped)
            self.assertEqual(t.store.state.wallets['bound_silver'], 1000000 + REWARDS[1]['silver'])
            self.assertEqual(t.store.state.actor_experience,
                             dict(level=1, current=15, extra=0, extra_ratio=0))
            self.assertEqual(len(reward_tokens(t.store.state.story_opening)), 1)
            for quest in (31, 32, 1, 3, 4, 19, 23 if career == 5 else 24, 5414):
                before = t.store.path.read_bytes()
                t.submit(quest, -1)
                self.assertEqual(t.store.path.read_bytes(), before)
            final = copy.deepcopy(t.store.state)
            final.items.sort(key=lambda item: item.position)
            self.assertEqual(PurchaseStore(store_path, actor, t.store.policies).state, final)
            groups = sorted(t.session.active[0].groups)
            attributes = copy.deepcopy((t.session.profile['primary'], t.session.profile['fight']))
            observed = dict(map=10042, quest=2, bits=1, phase=d.context['phase'],
                            defeated=len(d.context['dead']), return_at=d.return_at,
                            original_success_verified=False, returned_or_submitted_quest2=False)
            session = t.session
            session.close()
            t.session = t.fixture.session = t.fixture.fresh()
            t.fixture.login(t.session)
            t.fixture.select(t.session, t.role)
            t.store = t.session.active[2].store
            t.session.dungeon.clock = clock
            t.send(0xd47, struct.pack('>III', 10042, 0, 0))
            self.assertEqual((t.session.role['actor_id'], t.store.path), (actor, store_path))
            self.assertNotIn(actor, prior_actors)
            self.assertEqual({role['actor_id'] for role in t.session.roles.roles}, prior_actors | {actor})
            self.assertEqual(t.session.npcs.map_id, 10042)
            self.assertEqual(len(t.store.state.travel['instance']['dead']), 39)
            expected_cold = copy.deepcopy(final)
            expected_cold.travel['instance']['session'] = t.session.session_nonce
            self.assertEqual(t.store.state, expected_cold)
            self.assertIsNone(t.store.state.travel['pending'])
            self.assertEqual(sorted(t.session.active[0].groups), groups)
            self.assertEqual((t.session.profile['primary'], t.session.profile['fight']), attributes)
            for field in ('story_opening', 'wallets', 'actor_experience', 'items', 'equipped',
                          'powers', 'world_experience'):
                self.assertEqual(getattr(t.store.state, field), getattr(final, field), field)
            live = t.session.active[1].bag.effect_handler.powers
            for index in (0, 1, 4):
                self.assertEqual(live[index], final.powers[index])
            cold = copy.deepcopy(t.store.state)
            for quest in (1, 3, 4, 19, 23 if career == 5 else 24, 5414):
                t.submit(quest, -1)
                self.assertEqual(t.store.state, cold)
            self.assertEqual(PurchaseStore(store_path, actor, t.store.policies).state, cold)
            self.audit.update(fresh=True, state_reconstructions=0, created_roles=1,
                              reference_roles_before_create=len(prior_actors),
                              actor=actor, current_quest=2, current_bits=1,
                              casts=flow - 40000, cold_store_session_verified=True,
                              observed_before_cold_login=observed)
            print(json.dumps(dict(self.audit, kills=len(self.audit['kills']),
                deaths=len(self.audit['deaths']), level=t.session.role['level'],
                experience=t.store.state.actor_experience, silver=t.store.state.wallets['bound_silver'],
                powers=t.store.state.powers), ensure_ascii=False), flush=True)
            return

        def meet(slot):
            point = world.points[str(slot)]
            terrain.pos = world.terrain.pos = point['x'], point['y'], 100, point['layer']
            return t.meet(slot)

        def submit_once(quest, following):
            t.submit(quest)
            self.audit['committed'].append(quest)
            self.assertEqual(t.store.state.story_opening['quest'], following)
            before = t.store.path.read_bytes()
            t.submit(quest, -1)
            self.assertEqual(t.store.path.read_bytes(), before)

        self.assertEqual((t.store.state.story_opening['bits'], d.context['phase']), (1, 'complete'))
        t.submit(2, -1)
        clock.now += 4
        d.poll_replies()
        self.assertIsNotNone(d.return_at)
        clock.now = d.return_at
        self.assertIn(0x3fd, map(opening.op, d.poll_replies()))
        pending = copy.deepcopy(t.store.state.travel['pending'])
        self.assertEqual(pending['scope'], 'instance_exit')
        self.assertEqual(len(pending['previous_instance']['dead']), 39)
        t.send(0xd47, struct.pack('>III', 10001, 0, 0))
        self.assertIsNone(t.store.state.travel['instance'])
        self.assertIsNone(t.store.state.travel['pending'])
        self.assertEqual(t.store.state.travel['history'][pending['token']], 'complete')
        silver = t.store.state.wallets['bound_silver']
        submit_once(2, 3)
        self.assertEqual(t.store.state.wallets['bound_silver'], silver + 45)

        before = t.store.path.read_bytes()
        t.submit(3, -1)
        t.submit(4, -1)
        self.assertEqual(t.store.path.read_bytes(), before)
        self.assertIn(opening.q.EVENT_NOTIFY, map(opening.op, t.send(
            opening.q.NPC_TALK_REQ, struct.pack('>IQi', 3, meet(146), 0))))
        submit_once(3, 4)
        self.assertEqual(t.store.state.wallets['bound_silver'], silver + 45 + 65)
        weapon, = [i for i in t.store.state.items if i.template_id == (6701002 if career == 5 else 6801002)]
        self.assertEqual(weapon.flags, 1)
        before_water = copy.deepcopy(t.store.state)
        session, actor = t.session, t.role['actor_id']
        story = session.calendar.force_quick.story
        with t.area_sample(270300, 329300, 1000):
            self.assertIn(0x3fd, map(opening.op, story.poll()))
        t.send(0xd47, struct.pack('>III', 10041, 0, 0))
        self.assertIs(t.session.dungeon, d)
        self.assertIs(d.terrain, terrain)
        self.assertEqual(Counter(r['template_id'] for r in d.rows),
                         {20101006:10, 20101007:8, 20101022:1, 20101004:6, 20101016:1})
        self.assertEqual(d.context['dead'], [])
        clock.now += 10000
        d.poll_replies()
        self.assertEqual(t.store.state.story_opening['bits'], 0)
        meet(237)
        d.poll_replies()
        self.assertEqual(t.store.state.story_opening['bits'], 0)
        meet(238)
        d.poll_replies()
        self.assertEqual(t.store.state.story_opening['bits'], 1)
        t.submit(4, -1)
        fight(4, 1)
        self.assertEqual((t.store.state.story_opening['bits'], d.context['phase']), (2, 'complete'))
        self.assertEqual(t.store.state.wallets, before_water.wallets)
        self.assertEqual(t.store.state.actor_experience, before_water.actor_experience)
        self.assertEqual(t.store.state.items, before_water.items)
        t.submit(4, -1)
        with t.area_sample(287904, 309970, 10802):
            d.poll_replies()
        self.assertEqual(t.store.state.story_opening['bits'], 2)
        meet(237)
        d.poll_replies()
        self.assertEqual(t.store.state.story_opening['bits'], 3)
        for x, y, layer in ((287904, 309970, 1), (289905, 309970, 0)):
            with t.area_sample(x, y, 10802, layer):
                d.poll_replies()
            self.assertEqual(t.store.state.story_opening['bits'], 3)
            self.assertIsNone(t.store.state.travel['pending'])
        with t.area_sample(289904, 311970, 10802):
            d.poll_replies()
        self.assertEqual(t.store.state.story_opening['bits'], 4)
        self.assertIn(0x3fd, map(opening.op, d.poll_replies()))
        pending = copy.deepcopy(t.store.state.travel['pending'])
        self.assertEqual(len(pending['previous_instance']['dead']), 26)
        t.send(0xd47, struct.pack('>III', 10001, 0, 0))
        self.assertIsNone(t.store.state.travel['instance'])
        self.assertIsNone(t.store.state.travel['pending'])
        self.assertEqual(t.store.state.travel['history'][pending['token']], 'complete')
        submit_once(4, 17)
        self.assertEqual(t.store.state.wallets['bound_silver'], silver + 45 + 65 + 90)
        armor, = [i for i in t.store.state.items if i.template_id == 6005001]
        medicine, = [i for i in t.store.state.items if i.template_id == 2002013]
        self.assertEqual(armor.flags, 1)
        self.assertEqual((medicine.count, medicine.flags), (5, 1))
        t.submit(17, -1)
        for x, y, layer in ((291800, 307900, 0), (287904, 309970, 1)):
            with t.area_sample(x, y, layer=layer):
                self.assertFalse(story.poll())
        with t.area_sample(287904, 309970):
            self.assertIn(opening.q.EVENT_NOTIFY, map(opening.op, story.poll()))
        submit_once(17, 18)
        t.submit(18, -1)
        self.assertIn(opening.q.EVENT_NOTIFY, map(opening.op, t.send(
            opening.q.NPC_TALK_REQ, struct.pack('>IQi', 18, meet(133), 1))))
        submit_once(18, 19)
        t.submit(19, -1)
        self.assertIs(t.session, session)
        self.assertEqual(t.role['actor_id'], actor)
        from native_purchase_store import PurchaseStore
        from story_opening import reward_tokens, rows

        final = copy.deepcopy(t.store.state)
        self.assertEqual(PurchaseStore(t.store.path, actor, t.store.policies).state, final)
        tokens = reward_tokens(final.story_opening)
        _, completed = rows(final.story_opening, session.role['level'], 100)
        self.assertTrue({31, 32, 1, 2, 3, 4, 17, 18} <= set(completed))
        self.assertNotIn(19, completed)
        session.close()
        t.session = t.fixture.session = t.fixture.fresh()
        t.fixture.login(t.session)
        t.fixture.select(t.session, t.role)
        t.store = t.session.active[2].store
        t.send(0xd47, struct.pack('>III', 10001, 0, 0))
        self.assertEqual(t.session.role['actor_id'], actor)
        for field in ('story_opening', 'wallets', 'actor_experience', 'items', 'equipped'):
            self.assertEqual(getattr(t.store.state, field), getattr(final, field), field)
        self.assertEqual(reward_tokens(t.store.state.story_opening), tokens)
        for quest in (2, 3, 4, 17, 18, 19):
            before = t.store.path.read_bytes()
            t.submit(quest, -1)
            self.assertEqual(t.store.path.read_bytes(), before)
        # 原自然死亡事务允许本地任务链续接；10200原服成功条件仍未核实。
        self.audit.update(current_quest=19, current_bits=t.store.state.story_opening['bits'],
                          level=t.session.role['level'], experience=t.store.state.actor_experience,
                          last_skill=ROOTS[career], casts=flow - 40000, cold_session_verified=True,
                          stopped_before='quest 19 original world targets; 10200 server success unverified')
        print(json.dumps(dict(career=career, committed=self.audit['committed'],
            kills=dict(Counter(k['quest'] for k in self.audit['kills'])),
            casts=flow-40000, deaths=self.audit['deaths'], current_quest=19,
            current_bits=t.store.state.story_opening['bits'],
            level=t.session.role['level'], experience=t.store.state.actor_experience,
            cold_session_verified=True, original_event_success_verified=False), ensure_ascii=False), flush=True)
        return self.audit

    def test_wudu_created_role_replays_bamboo_combat(self):
        self.replay_bamboo(5)

    def test_shendao_created_role_replays_bamboo_combat(self):
        self.replay_bamboo(8)

    def test_wudu_fresh_role_continuous_to10200_original_evidence_boundary(self):
        self.replay_bamboo(5, stop_at_original_boundary=True)

    def test_shendao_fresh_role_continuous_to10200_original_evidence_boundary(self):
        self.replay_bamboo(8, stop_at_original_boundary=True)


class SchoolContinuationCheckpointTests(unittest.TestCase):
    def setUp(self):
        self.driver = opening.OpeningTests()
        self.driver.setUp()
        self.addCleanup(self.driver.doCleanups)

    def continue_from19(self, career, *, continuous=False):
        import time
        import actor_experience_state
        from intro_protocol import build_generic_event
        from native_basic_attacks import ROOTS
        from native_dungeon_runtime import MAPS, POLICY, actor_id
        from native_dungeon_units import position
        from native_purchase_store import Offer, PurchaseStore
        from npc_protocol import build_npc_talk_response
        import quest_protocol as quest
        from static.test_career_session_integration import op
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import PAID, REWARDS, SCHOOLS, SCHOOL_PATHS, SCHOOL_TARGETS, STORY_MOBS, reward_tokens, rows
        from story_skill_rewards import grant

        play = self.driver
        root = play.fixture.root
        (root / 'offline_dungeon_rules.json').write_text(json.dumps(dict(
            version=1, enabled=True, policy=POLICY, maps=sorted(MAPS))), encoding='utf8')
        (root / 'offline_world_mob_rules.json').write_text(json.dumps(dict(
            version=1, enabled=True, policy=POLICY, spawns='original-fixed-auto')), encoding='utf8')
        if not continuous:
            play.session = play.fixture.session = play.fixture.fresh()
            play.fixture.login(play.session)
            play.start(career)
            store = play.store
            initial_silver = store.state.wallets['bound_silver']
            state = copy.deepcopy(store.state)
            # 复建上轮已验19前资产的隔离检查点，不声称重放31至18或原服成功。
            prior = (31, 32, 1, 2, 3, 4, 17, 18)
            state.story_opening.update(quest=19, bits=0, receipt=[
                f"{'a' * 32}.{qid:064x}" for qid in prior if qid in PAID])
            for qid in (1, 2, 3, 4):
                reward = REWARDS[qid]
                state.wallets['bound_silver'] = state.wallets.get('bound_silver', 0) + reward['silver']
                actor_experience_state.credit(state, play.role, reward['experience'])
                grant(state, qid, career, play.role['level'])
                for good in reward['goods']:
                    if good['career'] in (None, career) and good['kind'] != 'skill':
                        offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                        store._offer(offer)
                        store._deliver(state, offer, 1)
            store._commit(state)
            play.session.close()
            play.session = play.fixture.session = play.fixture.fresh()
            play.fixture.login(play.session)
            play.fixture.select(play.session, play.role)
            play.store = store = play.session.active[2].store
            play.send(0xd47, struct.pack('>III', 10001, 0, 0))
        else:
            store = play.store
            initial_silver = store.state.wallets['bound_silver'] - 220
        session, actor = play.session, play.role['actor_id']
        store_path = store.path
        self.assertTrue(store_path.is_relative_to(root))
        self.assertEqual((session.role['level'], store.state.actor_experience['current']), (1, 170))
        self.assertEqual(store.state.wallets['bound_silver'], initial_silver + 220)
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (19, 0))
        rewards = {str(k): v for k, v in REWARDS.items()}
        terrain, clock = StoryTerrain(), Clock()
        clock.now = time.monotonic()
        answered = set()
        flow = 20000
        basic = ROOTS[career]
        audit = dict(checkpoint=not continuous, career=career, completed_steps=[], rewards=[], casts=0,
                     deaths=0, revives=0, dungeon_kills=[], public_deaths=[])
        self.audit, self.clock, self.terrain = audit, clock, terrain
        for owner in (session.npcs, session.dungeon, session.world_mobs):
            self.enterContext(patch.object(owner, 'terrain', terrain))
        for owner in (session.npcs, session.dungeon, session.world_mobs, session.travel,
                      session.active[0], session.active[0].entry_skills, session.fashion_summons):
            self.enterContext(patch.object(owner, 'clock', clock))


        def complete_terrain():
            for key, scene, points in terrain.calls:
                if key not in answered:
                    terrain.results[key] = dict(scene=scene, points=[
                        dict(**p, ok=True, wire_z=500, physical_z=1000, z_factor=2)
                        for p in points])
                    answered.add(key)

        def sample(x, y, z=1000, layer=0):
            terrain.pos = x, y, z, layer

        def meet(slot, template):
            world = session.npcs
            point = world.points[str(slot)]
            self.assertEqual(point['template_id'], template)
            sample(point['x'], point['y'], layer=point['layer'])
            clock.now = max(clock.now + 1, world.retry_at)
            for _ in range(6):
                clock.now = max(clock.now, world.retry_at)
                world.poll_replies()
                complete_terrain()
                if point['actor'] in world.visible:
                    break
            self.assertIn(point['actor'], world.visible, (slot, world.pending, world.retry_at))
            self.assertIn(build_npc_talk_response(point['actor'], npc_type=1),
                          play.send(0xcdc, struct.pack('>Q', point['actor'])))
            self.assertEqual(world.talking, point['actor'])
            return point['actor']

        def reject(qid):
            saved = store.path.read_bytes()
            play.submit(qid, -1)
            self.assertEqual(store.path.read_bytes(), saved, qid)

        def commit(qid, following):
            self.assertEqual(store.state.story_opening['quest'], qid)
            before = copy.deepcopy(store.state)
            tokens = reward_tokens(before.story_opening)
            level = session.role['level']
            play.submit(qid)
            self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']),
                             (following, 0))
            if str(qid) in rewards:
                reward = rewards[str(qid)]
                credit = reward['experience'] if not reward['exp_max_level'] or level <= reward['exp_max_level'] else 0
                self.assertEqual(store.state.wallets['bound_silver'],
                                 before.wallets['bound_silver'] + reward['silver'])
                self.assertEqual(store.state.actor_experience['current'],
                                 before.actor_experience['current'] + credit)
                self.assertEqual(len(reward_tokens(store.state.story_opening)), len(tokens) + int(qid in PAID))
                self.assertEqual(reward_tokens(store.state.story_opening)[:-1] if qid in PAID else reward_tokens(store.state.story_opening), tokens)
                for good in reward['goods']:
                    if good['career'] not in (None, career):
                        continue
                    if good['kind'] == 'skill':
                        self.assertTrue(good['id'] in session.profile['skills'] or
                                        good['id'] in session.active[0].groups)
                    else:
                        prior = sum(1 if good['kind'] == 'equip' else item.count for item in before.items
                                    if item.template_id == good['id'] and item.flags == int(good['bound']))
                        after = sum(1 if good['kind'] == 'equip' else item.count for item in store.state.items
                                    if item.template_id == good['id'] and item.flags == int(good['bound']))
                        self.assertEqual(after, prior + good['count'], (qid, good))
                audit['rewards'].append(dict(quest=qid, silver=reward['silver'],
                                              experience=credit, level_at_commit=level,
                                              experience_cap=reward['exp_max_level']))
            else:
                for field in ('wallets', 'actor_experience', 'items', 'equipped'):
                    self.assertEqual(getattr(store.state, field), getattr(before, field), (qid, field))
                self.assertEqual(reward_tokens(store.state.story_opening), tokens)
            audit['completed_steps'].append(qid)
            audit['phase'] = f'quest{following}'
            reject(qid)
            self.assertIs(play.session, session)
            self.assertIs(play.store, store)
            self.assertEqual(session.role['actor_id'], actor)
            self.assertEqual(store.path, store_path)
            print(f'[school-checkpoint19] committed={qid} next={following} '
                  f'level={session.role["level"]} casts={audit["casts"]}', flush=True)

        def load(mid):
            packets = play.send(0xd47, struct.pack('>III', mid, 0, 0))
            self.assertEqual(session.npcs.map_id, mid)
            self.assertTrue(session.scene_ready)
            self.assertEqual(session.travel.location['map_id'], mid)
            return packets

        def fight(count, prior, finished):
            nonlocal flow
            dungeon, skills = session.dungeon, session.active[0]
            self.assertEqual(len(dungeon.rows), count)
            self.assertEqual(dungeon.context['dead'], [])
            for index, row in enumerate(dungeon.rows):
                target = actor_id(dungeon.instance, row['boss_id'])
                if target in dungeon.context['dead']:
                    self.assertEqual(dungeon.context['hp'][str(target)][0], 0)
                    continue
                point = row['position']
                sample(point['x'] - 40, point['y'], layer=point['layer'])
                clock.now += 4
                for _ in range(6):
                    dungeon.poll_replies()
                    complete_terrain()
                    if target in dungeon.dungeon_units and dungeon.dungeon_units[target]['hp'][0] > 0:
                        break
                    corpses = [n['story_dead_until'] for a, n in dungeon.dungeon_units.items()
                               if a in dungeon.context['dead'] and n['visible']]
                    if corpses:
                        clock.now = max(clock.now, max(corpses))
                self.assertEqual(dungeon.index, next(i for i, r in enumerate(dungeon.rows)
                    if actor_id(dungeon.instance, r['boss_id']) not in dungeon.context['dead']))
                boss = dungeon.dungeon_units[target]
                self.assertEqual(boss['row']['boss_id'], row['boss_id'])
                self.assertEqual(boss['hp'][1], row['max_hp'])
                for _ in range(360):
                    clock.now += 1
                    physical, _ = position(boss, clock())
                    sample(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
                    dungeon.poll_replies()
                    complete_terrain()
                    if store.state.powers[0][0] <= 0:
                        dead = list(dungeon.context['dead'])
                        health = copy.deepcopy(dungeon.context['hp'])
                        progress = copy.deepcopy(store.state.story_opening)
                        audit['deaths'] += 1
                        dungeon.poll_replies()
                        clock.now += 5
                        revived = dungeon.poll_replies()
                        self.assertIn(0x53d, map(op, revived))
                        audit['revives'] += 1
                        self.assertEqual(dungeon.context['dead'], dead)
                        self.assertEqual(dungeon.context['hp'], health)
                        self.assertEqual(store.state.story_opening, progress)
                        boss = dungeon.dungeon_units[target]
                    flow += 1
                    self.assertLess(flow, 65536)
                    session.handle_request(0x172, request(basic, flow, target, actor=actor))
                    self.assertTrue(skills.entry_skills.last_result['accepted'], skills.entry_skills.last_result)
                    audit['casts'] += 1
                    for _ in range(60):
                        clock.now += .1
                        dungeon.accepted(skills.poll_replies())
                        dungeon.poll_replies()
                        complete_terrain()
                        if not skills.entry_skills.pending:
                            break
                    if target in dungeon.context['dead']:
                        break
                self.assertEqual(boss['hp'][0], 0, (index, skills.entry_skills.last_result))
                self.assertEqual(dungeon.context['hp'][str(target)][0], 0)
            self.assertEqual(len(dungeon.context['dead']), count)
            self.assertTrue(all(hp[0] == 0 for hp in dungeon.context['hp'].values()))
            self.assertEqual(store.state.story_opening['bits'], finished)
            self.assertEqual(dungeon.context['phase'], 'complete')
            audit['dungeon_kills'].extend(dict(map=dungeon.context['map_id'], actor=actor)
                                          for actor in dungeon.context['dead'])

        def return_public(mid, count):
            dungeon = session.dungeon
            if mid == 10044:
                packets = play.send(0x4e2f, struct.pack('>i', 0))
            else:
                dungeon.poll_replies()
                self.assertIsNotNone(dungeon.return_at)
                clock.now = max(clock.now, dungeon.return_at)
                packets = dungeon.poll_replies()
            self.assertIn(0x3fd, map(op, packets))
            pending = copy.deepcopy(store.state.travel['pending'])
            self.assertEqual(pending['scope'], 'instance_exit')
            self.assertEqual(pending['target']['map_id'], 10001)
            # 10045只有对白，无敌人击败事务；原离场保留active，目标完成由bits=1约束。
            self.assertEqual(pending['previous_instance']['phase'], 'active' if mid == 10045 else 'complete')
            self.assertEqual(len(pending['previous_instance']['dead']), count)
            load(10001)
            self.assertIsNone(store.state.travel['instance'])
            self.assertIsNone(store.state.travel['pending'])
            self.assertEqual(store.state.travel['history'][pending['token']], 'complete')

        story = session.calendar.force_quick.story
        reject(19)
        mobs = session.world_mobs
        self.assertTrue(mobs.active())
        deaths, counts = {}, {20101023: 0, 20101024: 0}

        def record_deaths():
            for target, mob in mobs.state['mobs'].items():
                key = mob['point_id']
                if mob['template_id'] not in counts or mob['alive']:
                    continue
                token = f'{mobs.scene}:{target}:{mob["generation"]}'
                if token in deaths:
                    continue
                self.assertEqual(mob['hp'][0], 0)
                self.assertIn(token, mobs.state['deaths'])
                point = mobs.points[key]
                source = point.get('source_point', int(key))
                self.assertEqual(mob['template_id'], STORY_MOBS[10001][source][0])
                self.assertEqual(store.state.world_experience['seen'][key], mob['generation'])
                deaths[token] = dict(point=key, actor=target, generation=mob['generation'])
                counts[mob['template_id']] += 1
                audit['public_deaths'].append(dict(token=token, **deaths[token]))
            self.assertEqual(store.state.story_opening['bits'],
                             min(2, counts[20101023]) * 9 + min(8, counts[20101024]))

        for key, required in (('100363', 2), ('100364', 8)):
            template, x, y = STORY_MOBS[10001][int(key)]
            for _ in range(required):
                if counts[template] >= required:
                    break
                reject(19)
                clock.now += 4
                sample(x - 40, y)
                mobs.poll_replies()
                complete_terrain()
                entry = mobs.entries[key]
                if entry['respawn_at'] is not None:
                    clock.now = max(clock.now, entry['respawn_at'])
                for _ in range(3):
                    clock.now = max(clock.now, mobs.retry_at)
                    mobs.poll_replies()
                    complete_terrain()
                target = mobs.entries[key]['actor']
                generation = mobs.entries[key]['generation']
                self.assertIn(target, mobs.visible)
                mob = mobs.state['mobs'][target]
                self.assertEqual((mob['template_id'], mob['alive']), (template, True))
                self.assertGreater(mob['hp'][0], 0)
                token = f'{mobs.scene}:{target}:{generation}'
                for _ in range(120):
                    sample(x - 40, y)
                    flow += 1
                    self.assertLess(flow, 65536)
                    session.handle_request(0x172, request(basic, flow, target, actor=actor))
                    audit['casts'] += 1
                    record_deaths()
                    for _ in range(14):
                        clock.now += .1
                        sample(x - 40, y)
                        mobs.accepted(session.active[0].poll_replies())
                        record_deaths()
                        mobs.poll_replies()
                        complete_terrain()
                        record_deaths()
                    if token in deaths:
                        break
                self.assertIn(token, deaths, (key, counts, session.active[0].entry_skills.last_result))
                saved = copy.deepcopy(store.state.story_opening)
                mobs.accepted([])
                mobs.poll_replies()
                self.assertEqual(store.state.story_opening, saved)
                session.world_experience.settle()
        self.assertGreaterEqual(counts[20101023], 2)
        self.assertGreaterEqual(counts[20101024], 8)
        self.assertEqual(len(deaths), sum(counts.values()))
        self.assertEqual(store.state.story_opening['bits'], 26)
        self.assertFalse(session.world_experience.pending)
        commit(19, 20)
        reject(20)
        npc = meet(134, 10101023)
        self.assertIn(quest.EVENT_NOTIFY, map(op, play.send(
            quest.NPC_TALK_REQ, struct.pack('>IQi', 20, npc, 4))))
        commit(20, 6)
        commit(6, 7)
        reject(7)
        sample(303400, 298700)
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertIn(build_generic_event(0, 10201, 81726), load(10043))
        self.assertEqual(session.dungeon.context['plane_id'], 10102)
        for x, y, layer in ((303788, 298754, 1), (304147, 298754, 0)):
            sample(x, y, layer=layer)
            session.dungeon.poll_replies()
            self.assertEqual(store.state.story_opening['bits'], 0)
        sample(303788, 298754)
        self.assertIn(build_generic_event(0, 10201, 72978), session.dungeon.poll_replies())
        reject(7)
        fight(9, 1, 2)
        return_public(10043, 9)
        commit(7, 21)
        reject(21)
        sample(303768, 292887, layer=1)
        story.poll()
        self.assertEqual(store.state.story_opening['bits'], 0)
        sample(303768, 292887)
        self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        commit(21, 22)
        reject(22)
        npc = meet(212, 10101028)
        self.assertIn(quest.EVENT_NOTIFY, map(op, play.send(
            quest.NPC_TALK_REQ, struct.pack('>IQi', 22, npc, 0))))
        commit(22, 8)
        commit(8, 9)
        reject(9)
        sample(295200, 275700)
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertIn(build_generic_event(0, 26003, 256363), load(10044))
        self.assertEqual(session.dungeon.context['plane_id'], 10103)
        fight(37, 0, 1)
        reject(9)
        for x, y, layer in ((292000, 264500, 0), (292121, 266786, 1), (292321, 266786, 0)):
            sample(x, y, layer=layer)
            session.dungeon.poll_replies()
            self.assertEqual(store.state.story_opening['bits'], 1)
        sample(292121, 266786)
        self.assertIn(build_generic_event(0, 26003, 465908), session.dungeon.poll_replies())
        self.assertEqual(store.state.story_opening['bits'], 2)
        return_public(10044, 37)
        commit(9, 10)
        reject(10)
        meet(137, 10101015)
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertIn(build_generic_event(0, 26004, 2032), load(10045))
        self.assertEqual((session.dungeon.context['plane_id'], session.dungeon.rows), (10104, []))
        session.dungeon.poll_replies()
        self.assertEqual(store.state.story_opening['bits'], 0)
        reject(10)
        meet(211, 10101041)
        self.assertIn(build_generic_event(0, 26004, 33002), session.dungeon.poll_replies())
        self.assertEqual(store.state.story_opening['bits'], 1)
        return_public(10045, 0)
        commit(10, SCHOOLS[career]['quest'])
        school = SCHOOLS[career]
        reject(school['quest'])
        self.assertIn(0x3fd, map(op, story.poll()))
        self.assertEqual(store.state.travel['pending']['target']['map_id'], school['destination']['map_id'])
        load(school['destination']['map_id'])
        self.assertIsNone(store.state.travel['pending'])
        target, = SCHOOL_TARGETS[school['quest']]
        sample(target['x'], target['y'], layer=target['layer'])
        self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
        commit(school['quest'], SCHOOL_PATHS[career][SCHOOL_PATHS[career].index(school['quest']) + 1])
        if career == 8:
            npc = meet(2193, 10123021)
            self.assertIn(quest.EVENT_NOTIFY, map(op, play.send(
                quest.NPC_TALK_REQ, struct.pack('>IQi', 39701, npc, 0))))
            commit(39701, 39702)
            target, = SCHOOL_TARGETS[39702]
            sample(target['x'], target['y'], layer=target['layer'])
            self.assertIn(quest.EVENT_NOTIFY, map(op, story.poll()))
            commit(39702, 39601)
            commit(39601, 39602)
        stop = 36001 if career == 5 else 39602
        self.assertEqual((store.state.story_opening['quest'], store.state.story_opening['bits']), (stop, 0))
        reject(stop)
        final = copy.deepcopy(store.state)
        self.assertEqual(PurchaseStore(store_path, actor, store.policies).state, final)
        session.close()
        play.session = play.fixture.session = play.fixture.fresh()
        play.fixture.login(play.session)
        play.fixture.select(play.session, play.role)
        play.store = play.session.active[2].store
        play.send(0xd47, struct.pack('>III', school['destination']['map_id'], 0, 0))
        self.assertEqual(play.session.role['actor_id'], actor)
        for field in ('story_opening', 'wallets', 'actor_experience', 'items', 'equipped'):
            self.assertEqual(getattr(play.store.state, field), getattr(final, field), field)
        audit.update(quest=stop, bits=0, level=play.session.role['level'], cold_session_verified=True,
                     original_server_success_verified=False)
        print(json.dumps(dict(audit, dungeon_kills=len(audit['dungeon_kills']),
                              public_deaths=len(audit['public_deaths'])), ensure_ascii=False), flush=True)
        return audit

    def test_wudu_checkpoint19_reaches_school_opening(self):
        self.continue_from19(5)

    def test_shendao_checkpoint19_reaches_school_opening(self):
        self.continue_from19(8)


class SchoolOpeningCheckpointTests(unittest.TestCase):
    def setUp(self):
        self.driver = opening.OpeningTests()
        self.driver.setUp()
        self.addCleanup(self.driver.doCleanups)

    def checkpoint(self, career, quest, experience, level=1, world_xp=128):
        import time
        import actor_experience_state
        from native_dungeon_runtime import MAPS, POLICY
        from native_purchase_store import Offer
        from native_role_store import save_roles
        from story_opening import PAID, REWARDS, SCHOOLS, story_path
        from story_skill_rewards import grant

        t = self.driver
        root = t.fixture.root
        for name, rules in (('offline_dungeon_rules', dict(maps=sorted(MAPS))),
                            ('offline_world_mob_rules', dict(spawns='original-fixed-auto'))):
            (root / (name + '.json')).write_text(json.dumps(dict(
                version=1, enabled=True, policy=POLICY, **rules)), encoding='utf8')
        t.session = t.fixture.session = t.fixture.fresh()
        t.fixture.login(t.session)
        t.start(career)
        state = copy.deepcopy(t.store.state)
        prior = story_path(quest)
        prior = prior[:prior.index(quest)]
        state.story_opening.update(quest=quest, bits=0, receipt=[
            f"{'a' * 32}.{qid:064x}" for qid in prior if qid in PAID])
        # 按已验停点重建原奖励及实测野怪阅历；不是原Store或fresh前缀。
        for qid in prior:
            if qid not in REWARDS:
                continue
            reward = REWARDS[qid]
            state.wallets['bound_silver'] += reward['silver']
            actor_experience_state.credit(state, dict(t.role, level=state.actor_experience.get('level', 1)),
                                          reward['experience'])
            grant(state, qid, career, state.actor_experience['level'])
            for good in reward['goods']:
                if good['career'] in (None, career) and good['kind'] != 'skill':
                    offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                    t.store._offer(offer)
                    t.store._deliver(state, offer, 1)
        actor_experience_state.credit(state, dict(t.role, level=state.actor_experience['level']), world_xp)
        self.assertEqual((state.actor_experience['level'], state.actor_experience['current']), (level, experience))
        t.store._commit(state)
        if level != t.role['level']:
            t.role['level'] = level
            save_roles(t.session.roles.store, t.session.roles.roles)
        t.session.close()
        t.session = t.fixture.session = t.fixture.fresh()
        t.fixture.login(t.session)
        t.fixture.select(t.session, t.role)
        t.store = t.session.active[2].store
        school = SCHOOLS[career]
        t.session.travel.story_transfer(school['transfer'], school['destination'])
        self.load(school['destination']['map_id'])
        self.bind_current(career, quest, level)

    def bind_current(self, career, quest, level):
        import time
        t, root = self.driver, self.driver.fixture.root
        self.career, self.actor, self.store_path = career, t.role['actor_id'], t.store.path
        self.session, self.world, self.d = t.session, t.session.npcs, t.session.dungeon
        self.assertTrue(self.store_path.is_relative_to(root))
        self.assertEqual(t.session.role['level'], level)
        self.clock, self.terrain = Clock(), StoryTerrain()
        self.clock.now = time.monotonic()
        self.answered, self.flow = set(), 30000
        self.presented = set()
        def sample(*_):
            x, y, z, layer = self.terrain.pos
            return dict(position=(x, y, round(z / 2), layer),
                        physical_position=(x, y, z), z_factor=2)
        self.enterContext(patch.object(self.terrain, 'player_sample', sample))
        for owner in (self.world, self.d, self.session.world_mobs):
            self.enterContext(patch.object(owner, 'terrain', self.terrain))
        for owner in (self.world, self.d, self.session.world_mobs, self.session.travel,
                      self.session.active[0], self.session.active[0].entry_skills, self.session.fashion_summons):
            self.enterContext(patch.object(owner, 'clock', self.clock))
        self.audit = dict(checkpoint=True, career=career, start=quest, committed=[],
                          casts=0, deaths=0, revives=0, killed=[])

    def check_entry_powers(self, expected):
        state = self.driver.store.state
        actual = state.powers[0], state.powers[1]
        if self.audit['checkpoint']:
            self.assertEqual(actual, expected)
        else:
            self.assertEqual(tuple(value[1] for value in actual), tuple(value[1] for value in expected))
            for index in (0, 1):
                self.assertGreater(state.powers[index][0], 0)
                self.assertLessEqual(state.powers[index][0], state.powers[index][1])
                self.assertEqual(self.session.active[1].bag.effect_handler.powers[index], state.powers[index])

    def load(self, mid):
        return self.driver.send(0xd47, struct.pack('>III', mid, 0, 0))

    def complete_terrain(self):
        for key, scene, points in self.terrain.calls:
            if key not in self.answered:
                z = self.terrain.pos[2]
                self.terrain.results[key] = dict(scene=scene, points=[dict(
                    **p, ok=True, wire_z=round(z / 2), physical_z=z, z_factor=2) for p in points])
                self.answered.add(key)

    def ground(self, x, y, z=1000, layer=0):
        self.terrain.pos = x, y, z, layer
        self.world._refresh_native_position()
        for _ in range(4):
            self.clock.now = max(self.clock.now, self.world.retry_at)
            self.world.poll_replies()
            self.complete_terrain()

    def tick(self):
        self.ground(*self.terrain.pos)
        packets = self.d.poll_replies()
        self.presented.update(packets)
        self.complete_terrain()
        return packets

    def reject(self, quest):
        t = self.driver
        before = t.store.path.read_bytes()
        t.submit(quest, -1)
        self.assertEqual(t.store.path.read_bytes(), before)

    def commit(self, quest):
        from gm_online_level import xp_thresholds
        from story_opening import PAID, REWARDS, story_path, reward_tokens
        t = self.driver
        before = copy.deepcopy(t.store.state)
        route = story_path(quest)
        following = route[route.index(quest) + 1]
        reward = REWARDS.get(quest, dict(silver=0, experience=0, goods=[], exp_max_level=0))
        level = t.session.role['level']
        packets = t.submit(quest)
        after = t.store.state
        self.assertEqual((after.story_opening['quest'], after.story_opening['bits']), (following, 0))
        self.assertEqual(after.wallets['bound_silver'], before.wallets['bound_silver'] + reward['silver'])
        thresholds = xp_thresholds()
        earned = lambda value: value['current'] + sum(thresholds[self.career, i]
                                                     for i in range(1, value['level']))
        credit = reward['experience'] if not reward['exp_max_level'] or level <= reward['exp_max_level'] else 0
        self.assertEqual(earned(after.actor_experience) - earned(before.actor_experience), credit)
        old_tokens, new_tokens = reward_tokens(before.story_opening), reward_tokens(after.story_opening)
        self.assertEqual(len(new_tokens), len(old_tokens) + int(quest in PAID))
        self.assertEqual(new_tokens[:len(old_tokens)], old_tokens)
        for good in reward['goods']:
            if good['career'] not in (None, self.career):
                continue
            if good['kind'] == 'skill':
                self.assertTrue(good['id'] in t.session.profile['skills'] or
                                good['id'] in t.session.active[0].groups)
            else:
                count = lambda state: sum(1 if good['kind'] == 'equip' else item.count
                    for item in state.items if item.template_id == good['id'] and item.flags == int(good['bound']))
                self.assertEqual(count(after) - count(before), good['count'])
        self.audit['committed'].append(quest)
        self.reject(quest)
        self.assertIs(t.session, self.session)
        self.assertEqual(t.store.path, self.store_path)
        print('[school-opening-checkpoint]', dict(career=self.career, committed=quest,
              next=following, bits=0, experience=after.actor_experience, casts=self.audit['casts']), flush=True)
        return packets

    def meet(self, slot, z=1000):
        point = self.world.points[str(slot)]
        self.ground(point['x'], point['y'], z, layer=point['layer'])
        self.assertIn(point['actor'], self.world.visible, (slot, self.world.pending))
        self.driver.send(0xcdc, struct.pack('>Q', point['actor']))
        self.assertEqual(self.world.talking, point['actor'])
        return point['actor']

    def targets(self, quest, z=1000):
        from story_opening import SCHOOL_TARGETS
        from static.world_mobs.test_world_mob_runtime import request
        t, story = self.driver, self.session.calendar.force_quick.story
        for target in SCHOOL_TARGETS[quest]:
            if target['kind'] == 'QRT_NPC_TALK':
                actor = self.meet(target['instance'], z)
                packets = t.send(opening.q.NPC_TALK_REQ, struct.pack('>IQi', quest, actor, target['index']))
            elif target['kind'] == 'QRT_ENTER_AREA':
                self.ground(target['x'], target['y'], layer=target['layer'])
                packets = story.poll()
            else:
                self.assertEqual(target['kind'], 'QRT_WAIT')
                self.flow += 1
                self.session.handle_request(0x172, request(2104001, self.flow, 0, actor=self.actor))
                self.assertTrue(self.session.active[0].entry_skills.last_result['accepted'])
                self.assertFalse(story.poll())
                self.clock.now += target['target'] - .001
                self.assertFalse(story.poll())
                self.clock.now += .001
                packets = story.poll()
                self.flow += 1
                self.session.handle_request(0x172, request(2104001, self.flow, 0, actor=self.actor))
                self.assertTrue(self.session.active[0].entry_skills.last_result['accepted'])
            self.assertIn(opening.q.EVENT_NOTIFY, map(opening.op, packets), (quest, target))

    def enter_scene(self, quest):
        from identity_fishing_waters import catalog
        from story_places import BY_QUEST
        mid, spec = BY_QUEST[quest]
        regions = catalog().regions(spec.world, spec.area)
        region = next(r for r in regions if quest != 36001 or r['instance_id'] == 300424)
        self.ground(region['x'], region['y'], region['z'], region.get('layer', 0))
        self.assertIn(0x3fd, map(opening.op, self.session.calendar.force_quick.story.poll()))
        self.load(mid)
        self.assertEqual((self.d.context['plane_id'], self.d.school_event.step), (spec.plane, 0))
        return self.d.school_event

    def dialogue_until(self, following, seconds=.1):
        event = self.d.school_event
        packets = []
        for _ in range(240):
            packets += self.tick()
            if event.step == following:
                return packets
            self.clock.now = max(self.clock.now + seconds, event.next_line)
        self.fail((event.spec.quest, event.step, following))

    def leave_scene(self, world, expected_dead):
        pending = self.driver.store.state.travel['pending']
        if pending is None:
            self.tick()
            pending = self.driver.store.state.travel['pending']
        self.assertIsNotNone(pending)
        context = pending['previous_instance']
        self.assertEqual(context['phase'], 'complete')
        self.assertEqual(len(context['dead']), expected_dead)
        self.assertEqual(pending['scope'], 'instance_exit')
        self.assertEqual(pending['target']['map_id'], world)
        self.load(world)
        self.assertIsNone(self.driver.store.state.travel['instance'])
        self.assertIsNone(self.driver.store.state.travel['pending'])

    def tour(self, quest):
        from story_places import TOURS
        from story_opening import SCHOOLS
        from intro_protocol import build_generic_event
        mid, tour = next((mid, tour) for mid, tour in TOURS.items() if tour.quest == quest)
        guide = SCHOOLS[self.career]['stages'][str(quest)]['guide']
        npc = self.meet(guide['instance'])
        option = 1012102602 if self.career == 5 else 1012301105
        self.assertIn(0x3fd, map(opening.op, self.driver.send(0x151a, struct.pack('>QiI', npc, option, 0))))
        loaded = self.load(mid)
        for cue in tour.start:
            self.assertIn(build_generic_event(0, tour.event, cue), loaded)
        started = self.d.reference_run_started
        self.clock.now = started + tour.duration - .001
        self.assertFalse(self.d.poll_replies())
        self.reject(quest)
        self.clock.now = started + tour.duration
        packets = self.d.poll_replies()
        self.assertEqual(self.driver.store.state.story_opening['bits'], 1)
        for cue in (*tour.finish, *tour.stop):
            self.assertIn(build_generic_event(0, tour.event, cue), packets)
        self.assertIn(0x3fd, map(opening.op, packets))
        self.load(tour.world)

    def revive(self):
        t = self.driver
        if t.store.state.powers[0][0] > 0:
            return
        dead, hp = list(self.d.context['dead']), copy.deepcopy(self.d.context['hp'])
        progress = copy.deepcopy(t.store.state.story_opening)
        self.audit['deaths'] += 1
        self.d.poll_replies()
        self.clock.now += 5
        packets = self.d.poll_replies()
        self.assertIn(0x53d, map(opening.op, packets))
        self.audit['revives'] += 1
        self.assertEqual(t.store.state.powers[0][0], t.store.state.powers[0][1])
        self.assertEqual(self.d.context['dead'], dead)
        self.assertEqual(self.d.context['hp'], hp)
        self.assertEqual(t.store.state.story_opening, progress)

    def cast(self, skill, target):
        from static.world_mobs.test_world_mob_runtime import request
        skills = self.session.active[0]
        self.clock.now += 1
        self.revive()
        self.flow += 1
        self.assertLess(self.flow, 65536)
        self.session.handle_request(0x172, request(skill, self.flow, target, actor=self.actor))
        self.assertTrue(skills.entry_skills.last_result['accepted'], skills.entry_skills.last_result)
        self.audit['casts'] += 1
        for _ in range(80):
            self.clock.now += .1
            self.d.accepted(skills.poll_replies())
            self.presented.update(self.d.poll_replies())
            self.complete_terrain()
            if not skills.entry_skills.pending:
                break

    def fight_rows(self, rows):
        from native_basic_attacks import ROOTS
        from native_dungeon_runtime import actor_id
        from native_dungeon_units import position
        for row in rows:
            actor = actor_id(self.d.instance, row['boss_id'])
            if actor in self.d.context['dead']:
                continue
            p = row['position']
            self.ground(p['x'] - 40, p['y'], layer=p['layer'])
            for _ in range(8):
                self.tick()
                if actor in self.d.dungeon_units:
                    break
                corpses = [n['story_dead_until'] for a, n in self.d.dungeon_units.items()
                           if a in self.d.context['dead'] and n['visible']]
                if corpses:
                    self.clock.now = max(self.clock.now, max(corpses))
            self.assertIn(actor, self.d.dungeon_units, (row['boss_id'], self.d.school_event.step))
            for _ in range(360):
                self.revive()
                node = self.d.dungeon_units[actor]
                physical, _ = position(node, self.clock())
                self.ground(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
                self.cast(ROOTS[self.career], actor)
                if actor in self.d.context['dead']:
                    break
            self.assertEqual(self.d.context['hp'][str(actor)][0], 0, (row['boss_id'], node['hp']))
        for row in rows:
            actor = actor_id(self.d.instance, row['boss_id'])
            self.assertIn(actor, self.d.context['dead'])
            self.assertEqual(self.d.context['hp'][str(actor)][0], 0)
        self.audit['killed'].extend(row['boss_id'] for row in rows)

    def finish(self, quest, mid):
        from native_purchase_store import PurchaseStore
        t = self.driver
        self.assertEqual((t.store.state.story_opening['quest'], t.store.state.story_opening['bits']), (quest, 0))
        self.reject(quest)
        final = copy.deepcopy(t.store.state)
        skills = sorted(t.session.active[0].groups)
        self.assertEqual(PurchaseStore(t.store.path, self.actor, t.store.policies).state, final)
        t.session.close()
        t.session = t.fixture.session = t.fixture.fresh()
        t.fixture.login(t.session)
        t.fixture.select(t.session, t.role)
        t.store = t.session.active[2].store
        self.load(mid)
        self.assertEqual(t.session.role['actor_id'], self.actor)
        self.assertEqual(sorted(t.session.active[0].groups), skills)
        for field in ('story_opening', 'wallets', 'actor_experience', 'items', 'equipped', 'powers', 'world_experience'):
            self.assertEqual(getattr(t.store.state, field), getattr(final, field))
        print(json.dumps(dict(self.audit, quest=quest, bits=0, killed=len(self.audit['killed']),
              experience=final.actor_experience, bound_silver=final.wallets['bound_silver'], powers=final.powers,
              cold_session_verified=True), ensure_ascii=False), flush=True)

    def test_wudu_checkpoint36001_through_wuyue_battle_and_reward(self):
        import story_wuyue as wuyue
        self.checkpoint(5, 36001, 828)
        while self.driver.store.state.story_opening['quest'] != 36010:
            quest = self.driver.store.state.story_opening['quest']
            if quest not in (36003, 36008, 36009):
                self.reject(quest)
            if quest == 36001:
                self.enter_scene(quest)
                self.ground(259924, 58813, 20326)
                self.dialogue_until(1)
                self.dialogue_until(2)
                self.leave_scene(10006, 0)
            elif quest == 36002:
                self.tour(quest)
            elif quest == 36007:
                self.enter_scene(quest)
                self.ground(350885, 140764, 22286)
                self.dialogue_until(1)
                self.ground(351888, 143914, 22290)
                packets = self.dialogue_until(2)
                self.assertIn(7, map(opening.op, packets))
                self.assertEqual((self.world.points['13']['x'], self.world.points['13']['y']), (350466, 141097))
                self.leave_scene(10006, 0)
            else:
                self.targets(quest)
            self.commit(quest)
        event = self.enter_scene(36010)
        self.ground(360438, 172358, 16558)
        self.dialogue_until(wuyue.AMBUSH)
        self.fight_rows(event.waves[wuyue.AMBUSH])
        self.assertEqual(event.step, wuyue.ASCEND)
        self.ground(361397, 175032, 17360)
        self.tick()
        self.fight_rows(event.waves[wuyue.GUARDS])
        self.fight_rows(event.waves[wuyue.DUEL])
        self.assertEqual(event.step, wuyue.RECOVER)
        self.ground(361791, 176190, 17360)
        self.dialogue_until(wuyue.LESSON)
        learned = self.dialogue_until(wuyue.TRAINING)
        self.assertIn(self.session.active[0].learn_packet, learned)
        self.assertEqual(self.driver.store.state.powers[4][0], 500)
        rows = event.waves[wuyue.TRAINING]
        for _ in range(60):
            self.tick()
            if event.ready_wave == wuyue.TRAINING:
                break
        self.assertEqual(len(self.d.dungeon_units), 14)
        for _ in range(60):
            if event.step == wuyue.VICTORY:
                break
            self.revive()
            node = next(n for n in self.d.dungeon_units.values() if n['hp'][0] > 0)
            self.ground(*node['physical'])
            self.tick()
            self.clock.now += 7
            self.cast(wuyue.XP, 0)
        self.assertEqual(event.step, wuyue.VICTORY)
        self.assertEqual(len(self.d.context['dead']), 29)
        self.audit['killed'].extend(r['boss_id'] for r in rows)
        self.reject(36010)
        self.dialogue_until(wuyue.DONE)
        self.leave_scene(10006, 29)
        self.commit(36010)
        self.finish(36526, 10006)

    def test_shendao_checkpoint39602_through_sihai_battle_and_reward(self):
        self.checkpoint(8, 39602, 953)
        while self.driver.store.state.story_opening['quest'] != 39612:
            quest = self.driver.store.state.story_opening['quest']
            if quest not in (39607, 39609, 39610, 39611):
                self.reject(quest)
            if quest in (39602, 39608):
                event = self.enter_scene(quest)
                point = self.world.points['2']
                self.ground(point['x'], point['y'])
                if quest == 39608:
                    self.ground(34417, 74265)
                self.dialogue_until(event.spec.done)
                self.leave_scene(10013, 0)
            elif quest == 39606:
                self.tour(quest)
            else:
                self.targets(quest)
            self.commit(quest)
        event = self.enter_scene(39612)
        self.ground(57621, 96632)
        self.dialogue_until(1)
        for _ in range(8):
            self.ground(72352, 101032)
            self.tick()
            if event.step == 2:
                break
            self.clock.now = max(self.clock.now, event.walk.arrival)
        self.assertEqual(event.step, 2)
        self.fight_rows(self.d.rows[:11])
        self.fight_rows(self.d.rows[11:26])
        self.assertEqual(event.step, 28)
        self.ground(75500, 100500)
        self.dialogue_until(29)
        self.fight_rows(self.d.rows[26:])
        self.assertEqual(event.step, 30)
        self.reject(39612)
        self.ground(75500, 100500)
        self.dialogue_until(31)
        self.leave_scene(10013, 27)
        self.commit(39612)
        self.finish(39712, 10013)


    def test_wudu_checkpoint36526_clears_shenyue_and_reports_parent36011(self):
        from native_basic_attacks import ROOTS
        from native_travel_catalog import tables, transfer_location
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import SCHOOL_TARGETS, STORY_MOBS, school_counts

        self.checkpoint(5, 36526, 388, level=2)
        self.assertEqual(self.driver.store.state.wallets['bound_silver'], 1001340)
        self.reject(36526)
        self.targets(36526)
        self.commit(36526)
        story = self.session.calendar.force_quick.story
        self.assertIn(0x3fd, map(opening.op, story.poll()))
        pending = self.driver.store.state.travel['pending']
        self.assertEqual(pending['teleport_id'], 18107)
        self.load(10006)
        self.assertEqual(self.driver.store.state.travel['location'], transfer_location(tables()[1][18107]))
        mobs = self.session.world_mobs
        deaths = {}

        def poll():
            self.ground(*self.terrain.pos)
            packets = self.session.poll_replies()
            self.complete_terrain()
            for actor, node in mobs.state['mobs'].items():
                if node['alive'] or node['template_id'] not in (20121017, 20121016):
                    continue
                token = f"{mobs.scene}:{actor}:{node['generation']}"
                self.assertEqual(node['hp'][0], 0)
                self.assertIn(token, mobs.state['deaths'])
                self.assertEqual(self.driver.store.state.world_experience['seen'][node['point_id']], node['generation'])
                deaths[token] = node['template_id']
            counts = [sum(value == target['target'] for value in deaths.values())
                      for target in SCHOOL_TARGETS[36527]]
            self.assertEqual(school_counts(36527, self.driver.store.state.story_opening['bits']),
                             [min(4, counts[0]), min(16, counts[1])])
            return packets

        for index, objective in enumerate(SCHOOL_TARGETS[36527]):
            for key, (template, x, y) in STORY_MOBS[10006].items():
                if school_counts(36527, self.driver.store.state.story_opening['bits'])[index] == objective['second']:
                    break
                if template != objective['target']:
                    continue
                self.reject(36527)
                self.ground(x - 40, y)
                self.clock.now += 3
                for _ in range(4):
                    poll()
                node = mobs.entries[str(key)]
                if not node['alive']:
                    continue
                self.assertIn(node['actor'], mobs.visible)
                for _ in range(360):
                    self.assertGreater(self.driver.store.state.powers[0][0], 0)
                    self.flow += 1
                    self.session.handle_request(0x172, request(ROOTS[5], self.flow, node['actor'], actor=self.actor))
                    self.assertTrue(self.session.active[0].entry_skills.last_result['accepted'],
                                    self.session.active[0].entry_skills.last_result)
                    self.audit['casts'] += 1
                    for _ in range(14):
                        self.clock.now += .1
                        poll()
                    if not node['alive']:
                        break
                self.assertFalse(node['alive'], (key, self.session.active[0].entry_skills.last_result))
                self.session.world_experience.settle()
        self.assertEqual(school_counts(36527, self.driver.store.state.story_opening['bits']), [4, 16])
        self.audit['killed'].extend(deaths)
        self.commit(36527)
        self.commit(36011)
        self.assertEqual(self.driver.store.state.wallets['bound_silver'], 1001395)
        self.assertEqual(sum(item.count for item in self.driver.store.state.items
                             if item.template_id == 2002009 and item.flags & 1), 20)
        self.finish(36012, 10006)

    def test_shendao_checkpoint39712_clears_blade_yard_and_delivers39614(self):
        import story_shendao_blade_yard as yard

        self.checkpoint(8, 39712, 743, level=2)
        self.assertEqual(self.driver.store.state.wallets['bound_silver'], 1009650)
        for quest in (39712, 39713, 39727):
            self.reject(quest)
            self.targets(quest)
            self.commit(quest)
        self.commit(39613)
        self.reject(39614)
        event = self.enter_scene(39614)
        play = lambda step: self.dialogue_until(step, seconds=1)
        self.ground(91410, 102069, 11122)
        self.assertIn(event.cue(74), play(yard.FIRST))
        self.fight_rows(event.waves[yard.FIRST][1])
        play(yard.SECOND)
        self.assertIn(event.cue(38246), self.presented)
        self.fight_rows(event.waves[yard.SECOND][1])
        play(yard.TRAIL)
        self.assertIn(event.cue(38284), self.presented)
        self.assertIn(event.cue(38288), self.presented)
        self.ground(101466, 92481, 9648, layer=1)
        self.tick()
        self.assertEqual(event.step, yard.TRAIL)
        self.ground(101466, 92481, 9648)
        self.tick()
        play(yard.PARLEY)
        self.assertIn(event.cue(80869, self.world.points['2']['actor']), play(yard.BOSS))
        self.fight_rows(event.waves[yard.BOSS][1])
        self.ground(101466, 92481, 9648)
        self.assertIn(event.cue(80931, self.world.points['6']['actor']), play(yard.COVER_MOVE))
        play(yard.COVER)
        self.ground(101825, 91898, 9648)
        self.tick()
        self.assertEqual(event.step, yard.COVER)
        self.ground(101524, 91898, 9648)
        self.tick()
        self.assertIn(event.cue(81036, self.world.points['5']['actor']), play(yard.RETREAT))
        play(yard.TROOP_ARRIVAL)
        play(yard.LESSON)
        self.assertIn(event.cue(81058, self.world.points['6']['actor']), play(yard.DEMO))
        self.assertIn(event.cue(81180, self.world.points['6']['actor']), play(yard.READY))
        self.assertIn(self.session.active[0].learn_packet, play(yard.PRACTICE))
        self.assertIn(yard.ULTIMATE, self.session.active[0].groups)
        self.assertEqual(self.driver.store.state.powers[4][0], 500)
        self.ground(101524, 91898, 9648)
        for _ in range(8):
            self.tick()
            if len(self.d.dungeon_units) == 20:
                break
        self.assertEqual(len(self.d.dungeon_units), 20)
        target = next(n for n in self.d.dungeon_units.values() if n['hp'][0] > 0)
        self.cast(yard.ULTIMATE, target['actor'])
        self.assertEqual(self.driver.store.state.powers[4][0], 0)
        self.fight_rows(event.waves[yard.PRACTICE][1])
        self.assertEqual(event.step, yard.REUNION)
        self.assertEqual(len(self.d.context['dead']), 45)
        self.reject(39614)
        self.ground(100959, 90210, 9632)
        self.tick()
        self.assertEqual(event.step, yard.REUNION)
        self.ground(100658, 90210, 9632)
        self.assertIn(event.cue(81168), play(yard.DONE))
        self.leave_scene(10013, 45)
        self.commit(39614)
        self.assertEqual(self.driver.store.state.wallets['bound_silver'], 1011450)
        self.assertEqual(sum(item.template_id == 6802003 and item.flags & 1
                             for item in self.driver.store.state.items), 1)
        self.finish(39714, 10013)


    def test_wudu_checkpoint36012_clears_xihe_and_delivers_reward(self):
        import story_xihe as xihe

        self.checkpoint(5, 36012, 668, level=2, world_xp=328)
        self.assertEqual(self.driver.store.state.wallets['bound_silver'], 1001395)
        self.reject(36012)
        event = self.enter_scene(36012)
        play = lambda step: self.dialogue_until(step, seconds=1)
        self.ground(363483, 72623, 16066)
        self.assertIn(event.cue(1456, self.world.points['2']['actor']), play(xihe.PATROL))
        self.fight_rows(event.waves[xihe.PATROL])
        self.assertEqual(event.step, xihe.CROSS)
        self.ground(358182, 67949, 16066, layer=0)
        self.tick()
        self.assertEqual(event.step, xihe.CROSS)
        self.ground(358182, 67949, 16066, layer=1)
        self.assertIn(event.cue(13407), self.tick())
        self.fight_rows(event.waves[xihe.REINFORCEMENTS])
        self.assertEqual(event.step, xihe.DESCEND)
        self.ground(351396, 67344, 16066, layer=1)
        self.tick()
        self.assertEqual(event.step, xihe.DESCEND)
        self.ground(351396, 67344, 16066)
        self.tick()
        self.assertIn(event.cue(13567, self.world.points['15']['actor']), play(xihe.APPROACH))
        play(xihe.CHALLENGE)
        self.assertEqual((self.world.points['25']['x'], self.world.points['25']['layer']), (347515, 1))
        self.assertEqual((self.world.points['26']['x'], self.world.points['26']['layer']), (347547, 1))
        self.ground(347531, 66586, 16066, layer=1)
        self.assertIn(event.cue(14164, self.world.points['25']['actor']), play(xihe.DUEL))
        self.fight_rows(event.waves[xihe.DUEL])
        self.assertEqual(len(self.d.context['dead']), 19)
        self.reject(36012)
        play(xihe.OBSERVE)
        self.ground(346669, 66006, 16066, layer=0)
        self.tick()
        self.assertEqual(event.step, xihe.OBSERVE)
        self.ground(346669, 66006, 16066, layer=1)
        self.tick()
        play(xihe.DONE)
        self.assertIn(event.cue(13752, self.world.points['15']['actor']), self.presented)
        self.assertIn(event.cue(2547), self.presented)
        self.leave_scene(10006, 19)
        self.commit(36012)
        self.assertEqual(self.driver.store.state.wallets['bound_silver'], 1001485)
        self.assertEqual(self.driver.store.state.actor_experience,
                         dict(level=2, current=798, extra=0, extra_ratio=0))
        self.finish(36510, 10006)

    def test_shendao_checkpoint39714_completes_parent39615_and_original_bridge_buff(self):
        from native_buff_protocol import build_buff_add, build_buff_remove

        self.checkpoint(8, 39714, 923, level=2)
        self.assertEqual(self.driver.store.state.wallets['bound_silver'], 1011450)
        story = self.session.calendar.force_quick.story
        self.enterContext(patch.object(story.quick, 'clock', self.clock))
        for quest in (39714, 39715):
            self.reject(quest)
            self.reject(39615)
            self.targets(quest)
            self.commit(quest)
        self.clock.now = round(self.clock.now) + 1
        packets = self.commit(39615)
        scene, stage, buff, serial, until = story.bridge_effect
        self.assertEqual((stage, buff, until), (39616, 18007, self.clock.now + 25))
        self.assertEqual(scene, self.world.scene)
        self.assertIn(build_buff_add(self.actor, 18007, self.actor, serial, 25000), packets)
        self.clock.now = until - .001
        self.assertEqual(story.bridge_effect_packets(self.driver.store.state.story_opening), [])
        self.assertEqual(story.bridge_effect[-1], until)
        self.clock.now = until
        self.assertIn(build_buff_remove(self.actor, 18007, serial),
                      story.bridge_effect_packets(self.driver.store.state.story_opening))
        self.assertIsNone(story.bridge_effect)
        self.assertEqual(story.bridge_effect_packets(self.driver.store.state.story_opening), [])
        self.assertEqual(self.driver.store.state.wallets['bound_silver'], 1011950)
        self.assertEqual(self.driver.store.state.actor_experience,
                         dict(level=2, current=973, extra=0, extra_ratio=0))
        self.finish(39716, 10013)


    def test_wudu_checkpoint36510_completes_parent36013_and_relogin(self):
        self.checkpoint(5, 36510, 798, level=2, world_xp=328)
        state = self.driver.store.state
        self.assertEqual(state.wallets['bound_silver'], 1001485)
        self.check_entry_powers(((461, 461), (520, 520)))
        powers = copy.deepcopy(state.powers)
        items = sum(item.template_id == 6704002 and item.flags & 1 for item in state.items)
        for quest in (36510, 36511):
            self.reject(36013)
            self.reject(quest)
            self.targets(quest, z=16470)
            self.commit(quest)
        self.commit(36013)
        state = self.driver.store.state
        self.assertEqual(state.wallets['bound_silver'], 1001525)
        self.assertEqual(state.actor_experience, dict(level=2, current=848, extra=0, extra_ratio=0))
        self.assertEqual(sum(item.template_id == 6704002 and item.flags & 1 for item in state.items), items + 1)
        self.assertEqual(state.powers, powers)
        self.finish(36512, 10006)

    def test_shendao_checkpoint39716_completes_parent39616_and_relogin(self):
        from story_opening import SCHOOL_TARGETS

        self.checkpoint(8, 39716, 973, level=2)
        state = self.driver.store.state
        self.assertEqual(state.wallets['bound_silver'], 1011950)
        self.check_entry_powers(((481, 481), (520, 520)))
        powers = copy.deepcopy(state.powers)
        count = lambda value: sum(item.count for item in value.items
                                  if item.template_id == 2002013 and item.flags & 1)
        before = count(state)
        story = self.session.calendar.force_quick.story
        target, = SCHOOL_TARGETS[39716]
        region = target['region']
        saved = self.driver.store.path.read_bytes()
        for x, layer in ((region['x'], 1), (region['x'] + region['radius'] + 1, 0)):
            self.ground(x, region['y'], 1650, layer=layer)
            self.assertNotIn(opening.q.EVENT_NOTIFY, map(opening.op, story.poll()))
            self.assertEqual(self.driver.store.path.read_bytes(), saved)
        self.reject(39716)
        self.reject(39616)
        self.ground(region['x'], region['y'], 1650, layer=target['layer'])
        self.assertIn(opening.q.EVENT_NOTIFY, map(opening.op, story.poll()))
        self.commit(39716)
        for quest in (39717, 39718):
            self.reject(39616)
            self.reject(quest)
            self.targets(quest, z=1648)
            self.commit(quest)
        self.commit(39616)
        state = self.driver.store.state
        self.assertEqual(state.wallets['bound_silver'], 1012450)
        self.assertEqual(state.actor_experience, dict(level=2, current=1023, extra=0, extra_ratio=0))
        self.assertEqual(count(state), before + 5)
        self.assertEqual(state.powers, powers)
        self.finish(39617, 10013)


    def test_wudu_checkpoint36512_completes_parent36014_and_relogin(self):
        from story_opening import SCHOOL_TARGETS

        self.checkpoint(5, 36512, 848, level=2, world_xp=328)
        state = self.driver.store.state
        self.assertEqual(state.wallets['bound_silver'], 1001525)
        self.check_entry_powers(((461, 461), (520, 520)))
        powers, items = copy.deepcopy(state.powers), copy.deepcopy(state.items)
        story = self.session.calendar.force_quick.story
        target, = SCHOOL_TARGETS[36512]
        region = target['region']
        saved = self.driver.store.path.read_bytes()
        for x, layer in ((region['x'], 1), (region['x'] + region['radius'] + 1, 0)):
            self.ground(x, region['y'], 8114, layer=layer)
            self.assertNotIn(opening.q.EVENT_NOTIFY, map(opening.op, story.poll()))
            self.assertEqual(self.driver.store.path.read_bytes(), saved)
        self.reject(36512)
        self.reject(36014)
        self.ground(region['x'], region['y'], 8114, layer=target['layer'])
        self.assertIn(opening.q.EVENT_NOTIFY, map(opening.op, story.poll()))
        self.commit(36512)
        self.reject(36513)
        self.reject(36014)
        self.targets(36513, z=8168)
        self.commit(36513)
        self.commit(36014)
        state = self.driver.store.state
        self.assertEqual(state.wallets['bound_silver'], 1001575)
        self.assertEqual(state.actor_experience, dict(level=2, current=918, extra=0, extra_ratio=0))
        self.assertEqual(state.powers, powers)
        self.assertEqual(state.items, items)
        self.finish(36514, 10006)

    def test_shendao_checkpoint39617_clears_cottage_and_delivers_reward(self):
        from collections import Counter
        import story_shendao_cottage as cottage

        self.checkpoint(8, 39617, 1023, level=2)
        state = self.driver.store.state
        self.assertEqual(state.wallets['bound_silver'], 1012450)
        self.check_entry_powers(((481, 481), (520, 520)))
        count = lambda value: sum(item.template_id == 6804002 and item.flags & 1 for item in value.items)
        before = count(state)
        self.reject(39617)
        event = self.enter_scene(39617)
        play = lambda step: self.dialogue_until(step, seconds=1)
        self.ground(78830, 143466, 3410, layer=1)
        self.tick()
        self.assertEqual(event.step, cottage.ENTRY)
        self.ground(78830, 143466, 3410)
        self.tick()
        play(cottage.FIGHT)
        self.assertIn(event.cue(38267), self.presented)
        self.assertEqual((self.world.points['8']['x'], self.world.points['8']['layer']), (78301, 0))
        for _ in range(8):
            self.tick()
            if len(self.d.dungeon_units) == 12:
                break
        self.assertEqual(Counter(n['row']['template_id'] for n in self.d.dungeon_units.values()),
                         {20123016: 5, 20123017: 5, 20123018: 2})
        self.fight_rows(event.enemies)
        self.assertEqual(event.step, cottage.ARRIVAL)
        self.ground(78830, 143466, 3410)
        play(cottage.PARLEY)
        play(cottage.BOSS)
        self.assertIn(event.cue(38664, self.world.points['14']['actor']), self.presented)
        self.ground(78443, 145662, 3408)
        for _ in range(8):
            self.tick()
            if self.d.dungeon_units:
                break
        self.assertEqual([n['row']['template_id'] for n in self.d.dungeon_units.values()], [20123005])
        self.fight_rows(event.boss)
        self.assertEqual(event.step, cottage.OBSERVE)
        self.assertEqual(len(self.d.context['dead']), 13)
        self.reject(39617)
        self.ground(78443, 145662, 3408)
        play(cottage.EAGLE)
        self.assertIn(event.cue(38682, self.world.points['13']['actor']), self.presented)
        play(cottage.FAREWELL)
        self.assertEqual((self.world.points['17']['x'], self.world.points['17']['y']), (77758, 148202))
        play(cottage.DONE)
        self.assertIn(event.cue(38442), self.presented)
        self.leave_scene(10013, 13)
        self.assertEqual((self.session.travel.location['x'], self.session.travel.location['y']), (78589, 146541))
        self.commit(39617)
        state = self.driver.store.state
        self.assertEqual(state.wallets['bound_silver'], 1013750)
        self.assertEqual(state.actor_experience, dict(level=2, current=1153, extra=0, extra_ratio=0))
        self.assertEqual(count(state), before + 1)
        self.assertEqual(self.audit['deaths'], self.audit['revives'])
        self.finish(39618, 10013)


    def test_wudu_checkpoint36514_clears_feie_parent36015_and_relogin(self):
        self.checkpoint(5, 36514, 918, level=2, world_xp=328)
        self.complete_wudu_feie_parent36015()

    def complete_wudu_feie_parent36015(self):
        from native_basic_attacks import ROOTS
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import SCHOOL_TARGETS, active_story_groups, school_counts

        state = self.driver.store.state
        self.assertEqual(state.wallets['bound_silver'], 1001575)
        self.check_entry_powers(((461, 461), (520, 520)))
        count = lambda value: sum(item.template_id == 6708002 and item.flags & 1 for item in value.items)
        before = count(state)
        mobs = self.session.world_mobs
        deaths = {}

        def poll():
            self.ground(*self.terrain.pos)
            packets = self.session.poll_replies()
            self.complete_terrain()
            for actor, node in mobs.state['mobs'].items():
                if node['alive'] or node['template_id'] not in (20121018, 20121019, 20121020, 20121021, 20121022):
                    continue
                token = f"{mobs.scene}:{actor}:{node['generation']}"
                self.assertEqual(node['hp'][0], 0)
                self.assertIn(token, mobs.state['deaths'])
                self.assertEqual(self.driver.store.state.world_experience['seen'][node['point_id']], node['generation'])
                deaths[token] = node['template_id']
            return packets

        for quest in (36514, 36515, 36516):
            self.reject(quest)
            self.reject(36015)
            if quest == 36515:
                self.targets(quest, z=8714)
            else:
                poll()
                active = active_story_groups(self.driver.store.state.story_opening, 10006)
                for index, target in enumerate(SCHOOL_TARGETS[quest]):
                    points = [point for point in mobs.points.values()
                              if point['point_id'] in active and point['template_id'] == target['target']]
                    self.assertGreaterEqual(len(points), target['second'])
                    for point in points:
                        if school_counts(quest, self.driver.store.state.story_opening['bits'])[index] == target['second']:
                            break
                        self.ground(point['x'] - 40, point['y'], layer=point['layer'])
                        self.clock.now += 3
                        for _ in range(4):
                            poll()
                        key = str(point['point_id'])
                        node = mobs.entries[key]
                        if not node['alive']:
                            continue
                        actor = node['actor']
                        self.assertIn(actor, mobs.visible)
                        for _ in range(360):
                            self.assertGreater(self.driver.store.state.powers[0][0], 0)
                            node = mobs.state['mobs'][actor]
                            x, y, z, layer = node['physical_position']
                            self.ground(x - 40, y, z, layer)
                            self.flow += 1
                            self.session.handle_request(0x172, request(ROOTS[5], self.flow, actor, actor=self.actor))
                            self.assertTrue(self.session.active[0].entry_skills.last_result['accepted'],
                                            self.session.active[0].entry_skills.last_result)
                            self.audit['casts'] += 1
                            for _ in range(14):
                                self.clock.now += .1
                                poll()
                            if not mobs.entries[key]['alive']:
                                break
                        self.assertFalse(mobs.entries[key]['alive'], (quest, key, mobs.entries[key]['hp']))
                        self.session.world_experience.settle()
                    self.assertEqual(school_counts(quest, self.driver.store.state.story_opening['bits'])[index],
                                     target['second'])
                counts = [min(target['second'], sum(template == target['target'] for template in deaths.values()))
                          for target in SCHOOL_TARGETS[quest]]
                self.assertEqual(school_counts(quest, self.driver.store.state.story_opening['bits']), counts)
            self.commit(quest)
        self.audit['killed'].extend(deaths)
        self.assertGreaterEqual(len(deaths), 43)
        self.session.world_experience.settle()
        self.commit(36015)
        state = self.driver.store.state
        self.assertEqual(state.wallets['bound_silver'], 1001665)
        self.assertEqual(count(state), before + 1)
        self.assertFalse(state.world_experience['pending'])
        self.assertGreater(state.powers[0][0], 0)
        self.assertEqual(state.powers[1], (520, 520))
        self.finish(36016, 10006)

    def test_wudu_checkpoint36512_continues_to36016_after_relogin(self):
        self.test_wudu_checkpoint36512_completes_parent36014_and_relogin()
        t = self.driver
        role_and_store = self.actor, self.store_path
        self.assertEqual((t.session.role['actor_id'], t.store.path), role_and_store)
        self.bind_current(5, 36514, 2)
        self.audit['checkpoint'] = False
        self.complete_wudu_feie_parent36015()
        self.assertEqual((t.session.role['actor_id'], t.store.path), role_and_store)

    def test_shendao_checkpoint39618_clears_fengyu_and_delivers_reward(self):
        from npc_protocol import build_npc_function_response
        import story_shendao_fengyu as hall

        self.checkpoint(8, 39618, 1153, level=2)
        state = self.driver.store.state
        self.assertEqual(state.wallets['bound_silver'], 1013750)
        self.check_entry_powers(((481, 481), (520, 520)))
        count = lambda value: sum(item.template_id == 6808002 and item.flags & 1 for item in value.items)
        before = count(state)
        self.reject(39618)

        def choose(actor, function, error=0):
            packets = self.driver.send(0x151a, struct.pack('>QiI', actor, function, 0))
            self.assertIn(build_npc_function_response(actor, function, error=error), packets)
            return packets

        guide = self.meet(2299, z=3398)
        self.assertIn(0x3fd, map(opening.op, choose(guide, 1012307203)))
        self.load(14605)
        event = self.d.school_event
        self.assertEqual((self.d.context['plane_id'], event.step), (522305, hall.COLD))
        cold = self.meet(27, z=3398)
        saved = self.driver.store.path.read_bytes()
        choose(cold, 1012301002, error=-1)
        self.assertEqual(self.driver.store.path.read_bytes(), saved)
        choose(cold, 1012307802)
        self.assertEqual(event.step, hall.EAGLE)
        eagle = self.meet(2, z=3740)
        choose(eagle, 1012301002)
        self.assertEqual(event.step, hall.FLIGHT)
        play = lambda step: self.dialogue_until(step, seconds=1)
        play(hall.ANUAN)
        for cue in (80803, 80862, 80867, 80870, 80873, 80876, 80884, 80900):
            self.assertIn(event.cue(cue), self.presented)
        self.assertEqual((self.world.points['2']['x'], self.world.points['2']['y']), (40391, 135310))
        self.ground(39382, 132379, 13797, layer=1)
        self.tick()
        self.assertEqual(event.step, hall.ANUAN)
        self.ground(39382, 132379, 13797)
        play(hall.FIRST_ARRIVAL)
        self.assertIn(event.cue(38776, self.world.points['3']['actor']), self.presented)
        play(hall.FIRST)

        def fight(first, x, y, z, expected):
            self.ground(x, y, z)
            rows = event.waves[first][1]
            for _ in range(8):
                self.tick()
                if len(self.d.dungeon_units) == len(rows):
                    break
            self.assertEqual(Counter(node['row']['template_id'] for node in self.d.dungeon_units.values()), expected)
            self.fight_rows(rows)
            self.assertEqual(event.step, event.waves[first][0])
            self.reject(39618)

        fight(hall.FIRST, 39382, 132379, 13797, {20123019: 9, 20123020: 3})
        self.ground(39382, 132379, 13797)
        play(hall.PLAZA)
        self.assertIn(event.cue(38642), self.presented)
        self.ground(39787, 142946, 11023)
        self.tick()
        self.assertEqual(event.step, hall.PLAZA)
        self.ground(39486, 142946, 11023)
        play(hall.SECOND)
        fight(hall.SECOND, 39486, 142946, 11023, {20123020: 6, 20123021: 2})
        self.ground(39486, 142946, 11023)
        play(hall.PARLEY)
        play(hall.BOSSES)
        self.assertIn(event.cue(38649, self.world.points['16']['actor']), self.presented)
        self.assertIn(event.cue(38630, self.world.points['17']['actor']), self.presented)
        fight(hall.BOSSES, 39486, 142946, 11023, {20123003: 1, 20123004: 1})
        self.assertEqual(len(self.d.context['dead']), 22)
        self.ground(39486, 142946, 11023)
        for _ in range(240):
            if event.cue(38722) in self.tick():
                break
            self.clock.now = max(self.clock.now + 1, event.next_line)
        else:
            self.fail(('凤羽殿最后五秒对白未开始', event.step))
        self.assertEqual(event.step, hall.AFTERMATH)
        self.clock.now = event.next_line - .001
        self.tick()
        self.assertEqual(event.step, hall.AFTERMATH)
        self.reject(39618)
        self.clock.now += .001
        play(hall.DONE)
        self.leave_scene(10013, 22)
        self.assertEqual((self.session.travel.location['x'], self.session.travel.location['y']), (39497, 143971))
        self.commit(39618)
        state = self.driver.store.state
        self.assertEqual(state.wallets['bound_silver'], 1015050)
        self.assertEqual(state.actor_experience, dict(level=2, current=1283, extra=0, extra_ratio=0))
        self.assertEqual(count(state), before + 1)
        self.assertEqual(self.audit['deaths'], self.audit['revives'])
        self.finish(39719, 10013)


    def reach_region(self, quest, z):
        from story_opening import SCHOOL_TARGETS
        target, = SCHOOL_TARGETS[quest]
        region = target['region']
        story = self.session.calendar.force_quick.story
        saved = self.driver.store.path.read_bytes()
        outside = region['x'] + (region['radius'] if 'radius' in region else region['half_x']) + 1
        for x, layer in ((region['x'], target['layer'] + 1), (outside, target['layer'])):
            self.ground(x, region['y'], z, layer)
            story.poll()
            self.assertEqual(self.driver.store.path.read_bytes(), saved)
        self.reject(quest)
        self.ground(region['x'], region['y'], z, target['layer'])
        self.assertIn(opening.q.EVENT_NOTIFY, map(opening.op, story.poll()))

    def fight_world(self, quest):
        from native_basic_attacks import ROOTS
        from static.world_mobs.test_world_mob_runtime import request
        from story_opening import SCHOOL_TARGETS, active_story_groups, school_counts
        mobs = self.session.world_mobs
        targets = SCHOOL_TARGETS[quest]
        templates = {target['target'] for target in targets}
        deaths = {}

        def poll():
            self.ground(*self.terrain.pos)
            packets = self.session.poll_replies()
            self.complete_terrain()
            for actor, node in mobs.state['mobs'].items():
                if node['alive'] or node['template_id'] not in templates:
                    continue
                token = f"{mobs.scene}:{actor}:{node['generation']}"
                self.assertEqual(node['hp'][0], 0)
                self.assertIn(token, mobs.state['deaths'])
                self.assertEqual(self.driver.store.state.world_experience['seen'][node['point_id']], node['generation'])
                deaths[token] = node['template_id']
            return packets

        poll()
        active = active_story_groups(self.driver.store.state.story_opening, mobs.map_id)
        for index, target in enumerate(targets):
            points = [point for point in mobs.points.values()
                      if point['point_id'] in active and point['template_id'] == target['target']]
            self.assertGreaterEqual(len(points), target['second'])
            for point in points:
                if school_counts(quest, self.driver.store.state.story_opening['bits'])[index] == target['second']:
                    break
                self.ground(point['x'] - 40, point['y'], layer=point['layer'])
                self.clock.now += 3
                for _ in range(4):
                    poll()
                key = str(point['point_id'])
                if not mobs.entries[key]['alive']:
                    continue
                actor = mobs.entries[key]['actor']
                self.assertIn(actor, mobs.visible)
                for _ in range(360):
                    self.assertGreater(self.driver.store.state.powers[0][0], 0)
                    node = mobs.state['mobs'][actor]
                    x, y, z, layer = node['physical_position']
                    self.ground(x - 40, y, z, layer)
                    self.flow += 1
                    self.session.handle_request(0x172, request(ROOTS[self.career], self.flow, actor, actor=self.actor))
                    self.assertTrue(self.session.active[0].entry_skills.last_result['accepted'],
                                    self.session.active[0].entry_skills.last_result)
                    self.audit['casts'] += 1
                    for _ in range(14):
                        self.clock.now += .1
                        poll()
                    if not mobs.entries[key]['alive']:
                        break
                self.assertFalse(mobs.entries[key]['alive'], (quest, key, mobs.entries[key]['hp']))
                self.session.world_experience.settle()
            self.assertEqual(school_counts(quest, self.driver.store.state.story_opening['bits'])[index], target['second'])
        counts = [min(target['second'], sum(template == target['target'] for template in deaths.values()))
                  for target in targets]
        self.assertEqual(school_counts(quest, self.driver.store.state.story_opening['bits']), counts)
        self.audit['killed'].extend(deaths)
        self.assertGreaterEqual(len(deaths), sum(target['second'] for target in targets))
        self.session.world_experience.settle()
        self.assertFalse(self.driver.store.state.world_experience['pending'])
        print('[school-world-checkpoint]', dict(career=self.career, quest=quest, counts=counts,
              killed=len(deaths), casts=self.audit['casts']), flush=True)

    def test_wudu_checkpoint36016_liusheng_and_parents36019_36020(self):
        import story_liusheng as residence

        self.checkpoint(5, 36016, 2008, level=2, world_xp=1288)
        self.assertEqual(self.driver.store.state.wallets['bound_silver'], 1001665)
        self.check_entry_powers(((461, 461), (520, 520)))
        self.reject(36016)
        self.targets(36016, z=13416)
        self.commit(36016)
        self.reject(36017)
        actor = self.meet(1193, z=13416)
        self.assertIn(0x3fd, map(opening.op, self.driver.send(0x151a, struct.pack('>QiI', actor, 1012103501, 0))))
        self.load(14304)
        event = self.d.school_event
        self.assertEqual((self.d.context['plane_id'], event.step), (520304, residence.LOOKOUT))
        play = lambda step: self.dialogue_until(step, seconds=1)
        self.ground(313517, 48001, 16188, layer=1)
        self.tick()
        self.assertEqual(event.step, residence.LOOKOUT)
        self.ground(313517, 48001, 16188)
        play(residence.CONFRONT)
        self.assertIn(event.cue(9511, self.world.points['7']['actor']), self.presented)
        self.ground(314488, 41534, 16022)
        self.tick()
        self.assertEqual(event.step, residence.CONFRONT)
        self.ground(314488, 41534, 16022, layer=1)
        play(residence.FIRST)
        self.assertIn(event.cue(13984), self.presented)

        def fight(first, x, y, expected):
            self.ground(x, y, 16022, layer=1)
            rows = event.waves[first]
            for _ in range(8):
                self.tick()
                if len(self.d.dungeon_units) == len(rows):
                    break
            self.assertEqual(Counter(node['row']['template_id'] for node in self.d.dungeon_units.values()), expected)
            self.fight_rows(rows)
            self.reject(36017)

        fight(residence.FIRST, 314488, 41534, {20121011: 8, 20121012: 2, 20121013: 2})
        self.assertEqual(event.step, residence.SEARCH)
        self.ground(315392, 39165, 16022)
        self.tick()
        self.assertEqual(event.step, residence.SEARCH)
        self.ground(315392, 39165, 16022, layer=1)
        play(residence.SECOND)
        self.assertIn(event.cue(14024, self.world.points['7']['actor']), self.presented)
        fight(residence.SECOND, 315392, 39165, {20121011: 6, 20121012: 2})
        self.assertEqual(event.step, residence.CHALLENGE)
        play(residence.DUEL)
        self.assertIn(event.cue(13851, self.world.points['7']['actor']), self.presented)
        fight(residence.DUEL, 315392, 39165, {20121000: 1})
        self.assertEqual(event.step, residence.DISCUSS)
        self.assertEqual(len(self.d.context['dead']), 21)
        self.meet(27, z=15458)
        play(residence.DONE)
        self.assertIn(event.cue(13903, self.world.points['27']['actor']), self.presented)
        self.assertIn(event.cue(14183), self.presented)
        self.leave_scene(10006, 21)
        self.commit(36017)
        self.assertIn(2101001, self.session.active[0].groups)
        self.assertEqual(sum(item.template_id == 6009023 and item.flags & 1 for item in self.driver.store.state.items), 1)
        self.reject(36019)
        self.targets(36517, z=18004)
        self.commit(36517)
        self.reach_region(36518, 15770)
        self.commit(36518)
        self.fight_world(36519)
        self.commit(36519)
        self.commit(36019)
        self.reach_region(36520, 17412)
        self.commit(36520)
        self.ground(285036, 22262)
        mobs = self.session.world_mobs
        for _ in range(4):
            self.clock.now = max(self.clock.now, mobs.retry_at)
            mobs.poll_replies()
            self.complete_terrain()
        self.fight_world(36521)
        self.commit(36521)
        self.commit(36020)
        state = self.driver.store.state
        self.assertEqual(state.wallets['bound_silver'], 1001975)
        self.assertEqual(sum(item.template_id == 6015023 and item.flags & 1 for item in state.items), 1)
        self.assertEqual(self.audit['deaths'], self.audit['revives'])
        self.finish(36021, 10006)

    def test_shendao_checkpoint39719_parents39619_39620_and_xunying39621(self):
        from native_travel_catalog import tables, transfer_location
        import story_shendao_xunying as training

        self.checkpoint(8, 39719, 1283, level=2)
        self.assertEqual(self.driver.store.state.wallets['bound_silver'], 1015050)
        self.check_entry_powers(((481, 481), (520, 520)))
        self.reject(39619)
        self.targets(39719, z=11032)
        self.commit(39719)
        self.reach_region(39720, 11048)
        self.commit(39720)
        self.reject(39619)
        self.session.calendar.force_quick.story.poll()
        pending = self.driver.store.state.travel['pending']
        self.assertEqual(pending['target'], transfer_location(tables()[1][18007]))
        self.load(10013)
        self.assertEqual((self.session.travel.location['x'], self.session.travel.location['y']), (134146, 27796))
        self.commit(39619)
        self.assertIn(2101001, self.session.active[0].groups)
        self.assertEqual(sum(item.template_id == 6009023 and item.flags & 1 for item in self.driver.store.state.items), 1)
        for quest in (39721, 39722):
            self.reject(quest)
            self.reject(39620)
            self.fight_world(quest)
            self.commit(quest)
        self.commit(39620)
        self.assertEqual(sum(item.template_id == 6015023 and item.flags & 1 for item in self.driver.store.state.items), 1)
        self.reject(39621)
        event = self.enter_scene(39621)
        play = lambda step: self.dialogue_until(step, seconds=1)
        self.ground(84144, 25189, 8818)
        self.tick()
        self.assertEqual(event.step, training.ENTRY)
        self.ground(83843, 25189, 8818)
        play(training.FIELD)
        self.assertIn(event.cue(25014, self.world.points['2']['actor']), self.presented)
        self.assertIn(event.cue(38091, self.world.points['3']['actor']), self.presented)
        self.ground(81507, 23008, 8486, layer=1)
        self.tick()
        self.assertEqual(event.step, training.FIELD)
        self.ground(81507, 23008, 8486)
        play(training.FIRST)
        self.assertIn(event.cue(38495, self.world.points['5']['actor']), self.presented)

        def fight(first, expected):
            self.ground(81507, 23008, 8486)
            rows = event.waves[first][1]
            for _ in range(8):
                self.tick()
                if len(self.d.dungeon_units) == len(rows):
                    break
            self.assertEqual(Counter(node['row']['template_id'] for node in self.d.dungeon_units.values()), expected)
            self.fight_rows(rows)
            self.assertEqual(event.step, event.waves[first][0])
            self.reject(39621)

        fight(training.FIRST, {20123024: 8, 20123025: 2})
        self.ground(83843, 25189, 8818)
        play(training.AFTERMATH)
        play(training.SECOND)
        self.assertIn(event.cue(38540, self.world.points['17']['actor']), self.presented)
        fight(training.SECOND, {20123024: 6, 20123025: 1})
        self.ground(83843, 25189, 8818)
        play(training.YE_ARRIVAL)
        self.assertIn(event.cue(38291, self.world.points['19']['actor']), self.presented)
        play(training.FAREWELL)
        self.assertEqual((self.world.points['6']['x'], self.world.points['6']['y']), (83312, 24825))
        play(training.DONE)
        self.assertIn(event.cue(38317, self.world.points['6']['actor']), self.presented)
        self.leave_scene(10013, 17)
        self.assertEqual((self.session.travel.location['x'], self.session.travel.location['y']), (83065, 24621))
        self.commit(39621)
        self.targets(39724, z=8808)
        self.commit(39724)
        self.commit(39622)
        self.assertEqual(self.driver.store.state.wallets['bound_silver'], 1018150)
        self.assertEqual(self.audit['deaths'], self.audit['revives'])
        self.finish(39623, 10013)

    def test_wudu_checkpoint36021_finishes_school_and_hands_over5414(self):
        from native_travel_catalog import tables, transfer_location
        from npc_protocol import build_npc_function_response
        import story_wudu_finale as finale

        self.checkpoint(5, 36021, 663, level=3, world_xp=2483)
        self.assertEqual(self.driver.store.state.wallets['bound_silver'], 1001975)
        self.check_entry_powers(((604, 604), (540, 540)))
        self.reject(36021)
        event = self.enter_scene(36021)
        play = lambda step: self.dialogue_until(step, seconds=1)
        self.ground(293481, 28476, 18280)
        self.tick()
        self.assertEqual(event.step, finale.ELDER)
        self.ground(293481, 28476, 18280, layer=1)
        play(finale.ALARM)
        self.assertIn(event.cue(14063, self.world.points['5']['actor']), self.presented)
        play(finale.TRAIL)
        self.assertIn(event.cue(14089, self.world.points['7']['actor']), self.presented)
        self.assertEqual((self.world.points['7']['x'], self.world.points['7']['layer']), (293507, 1))
        self.ground(324582, 16294, 29688, layer=1)
        self.tick()
        self.clock.now = event.track_started + max(times[-1] for times in event.tracks.times.values())
        self.tick()
        self.assertEqual(event.step, finale.TRAIL)
        self.ground(324582, 16294, 29688)
        play(finale.FIGHT)
        self.assertIn(event.cue(14138, self.world.points['41']['actor']), self.presented)
        for _ in range(8):
            self.tick()
            if len(self.d.dungeon_units) == 13:
                break
        self.assertEqual(Counter(node['row']['template_id'] for node in self.d.dungeon_units.values()),
                         {20121014: 11, 20121015: 2})
        self.fight_rows(event.enemies)
        self.assertEqual((event.step, len(self.d.context['dead'])), (finale.OBSERVE, 13))
        self.reject(36021)
        self.ground(344357, 22029, 20965, layer=1)
        self.tick()
        self.assertEqual(event.step, finale.OBSERVE)
        self.ground(344357, 22029, 20965)
        for _ in range(8):
            if event.cue(14260) in self.tick():
                break
            self.clock.now = max(self.clock.now + .1, event.next_line)
        else:
            self.fail('月陨天华原电影未开始')
        self.assertAlmostEqual(event.next_line - self.clock.now, finale.MOON_MOVIE_SECONDS)
        self.clock.now = event.next_line - .001
        self.tick()
        self.assertEqual(event.step, finale.MOVIE)
        self.reject(36021)
        self.clock.now += .001
        play(finale.MOON_DONE)
        self.assertIn(event.cue(14302), self.presented)
        self.leave_scene(10006, 13)
        self.commit(36021)
        self.assertIn(0x3fd, map(opening.op, self.session.calendar.force_quick.story.poll()))
        self.assertEqual(self.driver.store.state.travel['pending']['target'], transfer_location(tables()[1][16240]))
        self.load(10006)
        for quest in (36522, 36523):
            self.reject(quest)
            self.targets(quest, z=22322)
            self.commit(quest)
        self.commit(36022)
        self.reject(36023)
        actor = self.meet(1441, z=22322)
        packets = self.driver.send(0x151a, struct.pack('>QiI', actor, 1012100801, 0))
        self.assertIn(build_npc_function_response(actor, 1012100801, error=0), packets)
        self.assertEqual(self.driver.store.state.travel['pending']['target'], transfer_location(tables()[1][18106]))
        self.load(14306)
        event = self.d.school_event
        self.ground(347550, 131385, 19196, layer=1)
        self.tick()
        self.assertEqual(event.step, finale.PARTING)
        self.ground(347550, 131385, 19196)
        play(finale.DEPART)
        self.assertIn(event.cue(13609, self.world.points['2']['actor']), self.presented)
        self.tick()
        self.assertIn(event.cue(13621), self.presented)
        end = event.track_started + max(times[-1] for times in event.tracks.times.values())
        self.clock.now = end - .001
        self.tick()
        self.assertEqual(event.step, finale.DEPART)
        self.reject(36023)
        self.clock.now = end + .001
        self.tick()
        self.assertEqual(event.step, finale.COUNTDOWN)
        self.assertEqual((self.world.points['2']['x'], self.world.points['6']['x']), (345248, 345447))
        self.tick()
        self.assertIn(event.cue(2547), self.presented)
        self.assertAlmostEqual(event.next_line - self.clock.now, 5)
        self.clock.now = event.next_line - .001
        self.tick()
        self.assertEqual(event.step, finale.COUNTDOWN)
        self.reject(36023)
        self.clock.now += .001
        play(finale.FAREWELL_DONE)
        self.leave_scene(10006, 0)
        self.commit(36023)
        for quest, z in ((36524, 19202), (36525, 22322)):
            self.reject(quest)
            self.targets(quest, z=z)
            self.commit(quest)
        self.commit(36024)
        self.assertIn(2110001, self.session.active[0].groups)
        self.assertEqual(sum(item.count for item in self.driver.store.state.items
                             if item.template_id == 1000572 and item.flags & 1), 1)
        self.reject(36025)
        actor = self.meet(1199, z=18153)
        packets = self.driver.send(0x151a, struct.pack('>QiI', actor, 1012103001, 0))
        self.assertIn(build_npc_function_response(actor, 1012103001, error=0), packets)
        self.assertEqual(self.driver.store.state.travel['pending']['target'], transfer_location(tables()[1][1031]))
        self.load(10010)
        story = self.session.calendar.force_quick.story
        saved = self.driver.store.path.read_bytes()
        for x, layer in ((137680, 1), (140681, 0)):
            self.ground(x, 85739, 10082, layer)
            story.poll()
            self.assertEqual(self.driver.store.path.read_bytes(), saved)
        self.reject(36025)
        self.ground(137680, 85739, 10082)
        self.assertIn(opening.q.EVENT_NOTIFY, map(opening.op, story.poll()))
        self.commit(36025)
        self.assertEqual(self.driver.store.state.wallets['bound_silver'], 1002340)
        self.assertEqual(self.driver.store.state.actor_experience,
                         dict(level=3, current=1203, extra=0, extra_ratio=0))
        self.assertEqual(self.audit['deaths'], self.audit['revives'])
        self.finish(5414, 10010)

    def test_shendao_checkpoint39623_finishes_school_and_hands_over5414(self):
        from native_travel_catalog import tables, transfer_location
        from npc_protocol import build_npc_function_response
        import story_shendao_departure as departure

        self.checkpoint(8, 39623, 2973, level=2, world_xp=1508)
        self.assertEqual(self.driver.store.state.wallets['bound_silver'], 1018150)
        self.check_entry_powers(((481, 481), (520, 520)))

        def enter(slot, function, transfer, mid):
            actor = self.meet(slot, z=24898)
            packets = self.driver.send(0x151a, struct.pack('>QiI', actor, function, 0))
            self.assertIn(build_npc_function_response(actor, function, error=0), packets)
            self.assertEqual(self.driver.store.state.travel['pending']['target'], transfer_location(tables()[1][transfer]))
            self.load(mid)
            return self.d.school_event

        self.reject(39623)
        event = enter(2263, 1012300003, 94, 14607)
        for x, layer in ((78936, 1), (79237, 0)):
            self.ground(x, 138462, 3393, layer)
            self.tick()
            self.assertEqual(event.step, departure.RETURN_ENTRY)
        self.ground(78936, 138462, 3393)
        for _ in range(8):
            if event.cue(80851) in self.tick():
                break
            self.clock.now = max(self.clock.now + .1, event.next_line)
        else:
            self.fail('浪子归家原电影未开始')
        for cue in (3854, 3865, 3917, 80845, 80842):
            self.assertIn(event.cue(cue), self.presented)
        self.assertAlmostEqual(event.next_line - self.clock.now, departure.RETURN_MOVIE_SECONDS)
        self.clock.now = event.next_line - .001
        self.tick()
        self.assertEqual(event.step, departure.RETURN_MOVIE)
        self.reject(39623)
        self.clock.now += .001
        self.dialogue_until(departure.RETURN_DONE, seconds=1)
        self.assertIn(event.cue(80832), self.presented)
        self.assertIn(event.cue(3913), self.presented)
        self.leave_scene(10013, 0)
        self.commit(39623)
        for quest in (39725, 39726):
            self.reject(quest)
            self.targets(quest, z=24898)
            self.commit(quest)
        self.commit(39625)
        self.assertIn(2110001, self.session.active[0].groups)
        self.reject(39624)
        event = enter(2305, 1012307303, 95, 14608)
        self.ground(40944, 72213, 24721, layer=1)
        self.tick()
        self.assertEqual(event.step, departure.FAREWELL_TALK)
        self.ground(40944, 72213, 24721)
        self.dialogue_until(departure.FAREWELL_WALK, seconds=1)
        for cue, slot in ((38251, 2), (38807, 5), (38815, 8), (38819, 3), (38823, 4)):
            self.assertIn(event.cue(cue, self.world.points[str(slot)]['actor']), self.presented)
        self.tick()
        self.assertIn(event.cue(38855), self.presented)
        end = event.started + max(times[-1] for times in event.tracks.times.values())
        self.clock.now = end - .001
        self.tick()
        self.assertEqual(event.step, departure.FAREWELL_WALK)
        self.assertNotIn(event.cue(38885), self.presented)
        self.reject(39624)
        self.clock.now = end + .001
        self.tick()
        self.assertEqual(event.step, departure.FAREWELL_DONE)
        self.assertIn(event.cue(38885), self.presented)
        self.assertEqual((self.world.points['4']['x'], self.world.points['7']['layer']), (49256, 0))
        self.leave_scene(10013, 0)
        self.commit(39624)
        self.assertEqual(sum(item.count for item in self.driver.store.state.items
                             if item.template_id == 1000572 and item.flags & 1), 1)
        self.assertIn(0x3fd, map(opening.op, self.session.calendar.force_quick.story.poll()))
        self.assertEqual(self.driver.store.state.travel['pending']['target'], transfer_location(tables()[1][1031]))
        self.load(10010)
        story = self.session.calendar.force_quick.story
        saved = self.driver.store.path.read_bytes()
        for x, layer in ((137680, 1), (140681, 0)):
            self.ground(x, 85739, 10082, layer)
            story.poll()
            self.assertEqual(self.driver.store.path.read_bytes(), saved)
        self.reject(39627)
        self.ground(137680, 85739, 10082)
        self.assertIn(opening.q.EVENT_NOTIFY, map(opening.op, story.poll()))
        self.commit(39627)
        self.assertEqual(self.driver.store.state.wallets['bound_silver'], 1021500)
        self.assertEqual(self.driver.store.state.actor_experience,
                         dict(level=3, current=308, extra=0, extra_ratio=0))
        self.assertEqual(self.audit['casts'], 0)
        self.assertEqual(self.audit['deaths'], 0)
        self.finish(5414, 10010)


class FreshLocalOfflineIntegrationTests(unittest.TestCase):
    """同一新角色的离线重建集成；10200生产计时返回不代表原服务端成功图。"""

    def setUp(self):
        self.driver = opening.OpeningTests()
        self.driver.setUp()
        self.addCleanup(self.driver.doCleanups)

    def replay_to5414(self, career):
        import time
        from native_purchase_store import PurchaseStore
        from story_opening import story_path, rows

        began = time.perf_counter()
        t = self.driver
        from native_dungeon_runtime import POLICY
        (t.fixture.root / 'offline_world_mob_rules.json').write_text(json.dumps(dict(
            version=1, enabled=True, policy=POLICY, spawns='original-fixed-auto')), encoding='utf8')
        prefix = FreshChainPrefixTests()
        prefix.driver = t
        prefix_audit = prefix.replay_bamboo(career)
        actor, store_path = t.role['actor_id'], t.store.path
        role_ids = {role['actor_id'] for role in t.session.roles.roles}
        self.assertFalse(t.store.state.gm_history)
        public = SchoolContinuationCheckpointTests()
        public.driver = t
        self.addCleanup(public.doCleanups)
        public_audit = public.continue_from19(career, continuous=True)
        school = SchoolOpeningCheckpointTests()
        school.driver = t
        self.addCleanup(school.doCleanups)
        stages = []

        def bind(career, quest, experience, level=1, world_xp=128):
            # 只接受本角色正式提交自然到达的入口，不读取检查点或重建任何资产。
            self.assertEqual((t.role['actor_id'], t.store.path), (actor, store_path))
            self.assertEqual((t.store.state.story_opening['quest'], t.store.state.story_opening['bits']), (quest, 0))
            self.assertEqual((t.session.role['level'], t.store.state.actor_experience['current']), (level, experience))
            self.assertIsNone(t.store.state.travel['pending'])
            self.assertIsNone(t.store.state.travel['instance'])
            school.bind_current(career, quest, level)
            school.audit.update(checkpoint=False, source_kind='fresh_local_offline_reconstruction')

        def finish(quest, mid):
            before = copy.deepcopy(t.store.state)
            before.items.sort(key=lambda item: item.position)
            attributes = copy.deepcopy((t.session.profile['primary'], t.session.profile['fight']))
            SchoolOpeningCheckpointTests.finish(school, quest, mid)
            self.assertEqual((t.session.role['actor_id'], t.store.path), (actor, store_path))
            self.assertEqual({role['actor_id'] for role in t.session.roles.roles}, role_ids)
            self.assertEqual(t.store.state, before)
            self.assertEqual((t.session.profile['primary'], t.session.profile['fight']), attributes)
            for index in (0, 1, 4):
                self.assertEqual(t.session.active[1].bag.effect_handler.powers[index], before.powers[index])
            stages.append(copy.deepcopy(school.audit))

        methods = (
            ('test_wudu_checkpoint36001_through_wuyue_battle_and_reward',
             'test_wudu_checkpoint36526_clears_shenyue_and_reports_parent36011',
             'test_wudu_checkpoint36012_clears_xihe_and_delivers_reward',
             'test_wudu_checkpoint36510_completes_parent36013_and_relogin',
             'test_wudu_checkpoint36512_completes_parent36014_and_relogin',
             'test_wudu_checkpoint36514_clears_feie_parent36015_and_relogin',
             'test_wudu_checkpoint36016_liusheng_and_parents36019_36020',
             'test_wudu_checkpoint36021_finishes_school_and_hands_over5414') if career == 5 else
            ('test_shendao_checkpoint39602_through_sihai_battle_and_reward',
             'test_shendao_checkpoint39712_clears_blade_yard_and_delivers39614',
             'test_shendao_checkpoint39714_completes_parent39615_and_original_bridge_buff',
             'test_shendao_checkpoint39716_completes_parent39616_and_relogin',
             'test_shendao_checkpoint39617_clears_cottage_and_delivers_reward',
             'test_shendao_checkpoint39618_clears_fengyu_and_delivers_reward',
             'test_shendao_checkpoint39719_parents39619_39620_and_xunying39621',
             'test_shendao_checkpoint39623_finishes_school_and_hands_over5414'))
        with patch.object(school, 'checkpoint', side_effect=bind), patch.object(school, 'finish', side_effect=finish):
            for method in methods:
                started = time.perf_counter()
                getattr(school, method)()
                print(json.dumps(dict(source_kind='fresh_local_offline_reconstruction', career=career,
                    stage=method, elapsed=round(time.perf_counter() - started, 3)), ensure_ascii=False), flush=True)
        committed = prefix_audit['committed'] + public_audit['completed_steps']
        committed += [qid for stage in stages for qid in stage['committed']]
        route = story_path(5414, career)
        self.assertEqual(committed, list(route[:route.index(5414)]))
        self.assertEqual((t.store.state.story_opening['quest'], t.store.state.story_opening['bits']), (5414, 0))
        self.assertEqual(t.session.npcs.map_id, 10010)
        from actor_experience_rewards import KIND, validate_journals
        journals = sorted(t.store.state.gm_history.values(), key=lambda entry: entry['result']['previous_level'])
        self.assertEqual(len(journals), 2)
        self.assertEqual([(entry['command']['action'], entry['command']['source'],
                           entry['result']['_kind'], entry['result']['previous_level'], entry['result']['level'],
                           entry['result']['career'], entry['result']['_pending_role_write']) for entry in journals],
                         [('experience_reward', source, KIND, previous, previous + 1, career, False)
                          for previous, source in enumerate(('story', 'world' if career == 5 else 'story'), 1)])
        validate_journals(t.store.state, actor)
        _, completed = rows(t.store.state.story_opening, t.session.role['level'], 1000)
        self.assertTrue(set(committed) <= set(completed))
        self.assertNotIn(5414, completed)
        final = copy.deepcopy(t.store.state)
        final.items.sort(key=lambda item: item.position)
        self.assertEqual(PurchaseStore(store_path, actor, t.store.policies).state, final)
        print(json.dumps(dict(source_kind='fresh_local_offline_reconstruction', fresh=True,
            state_reconstructions=0, created_roles=1, actor=actor, quest=5414, bits=0, map=10010,
            committed=committed, casts=prefix_audit['casts'] + public_audit['casts'] + sum(s['casts'] for s in stages),
            kills=len(prefix_audit['kills']) + len(public_audit['dungeon_kills']) + len(public_audit['public_deaths'])
                  + sum(len(s['killed']) for s in stages),
            deaths=len(prefix_audit['deaths']) + public_audit['deaths'] + sum(s['deaths'] for s in stages),
            experience=final.actor_experience, silver=final.wallets['bound_silver'], powers=final.powers,
            cold_store_session_all_state=True, original_event_success_verified=False,
            event10200_transition='existing_production_six_second_return_and_formal_submit_only',
            elapsed=round(time.perf_counter() - began, 3)), ensure_ascii=False), flush=True)
        root = t.fixture.root
        self.doCleanups()
        self.assertFalse(root.exists())
        print('fresh local offline temporary store cleaned', flush=True)

    def test_wudu_fresh_role_local_offline_continuous_to5414(self):
        self.replay_to5414(5)

    def test_shendao_fresh_role_local_offline_continuous_to5414(self):
        self.replay_to5414(8)


class PlaybackCommitRecoveryTests(unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from native_purchase_store import PurchaseStore

        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.store = PurchaseStore(Path(temporary.name) / 'school.json', (1 << 48) + 1001, {},
                                   wall_clock=lambda: 1000, mono_clock=lambda: 100)
        self.clock = Clock()

    def event(self, cls, spec, step):
        from types import SimpleNamespace
        from story_opening import PAID, story_path
        from story_places import BY_QUEST
        from story_wudu import LuozangGate, SiyiHall

        state = copy.deepcopy(self.store.state)
        route = story_path(spec.quest)
        state.story_opening = dict(quest=spec.quest, since=1000, bits=step, receipt=[
            f"{'a' * 32}.{qid:064x}" for qid in route[:route.index(spec.quest)] if qid in PAID])
        origin = dict(map_id=spec.world, x=0, y=0, z=0, layer=0, direction=0.0)
        location = dict(origin, map_id=BY_QUEST[spec.quest][0])
        state.powers[4] = (0, 500)
        state.travel.update(location=location, pending=None, instance=dict(
            id=1, plane_id=spec.plane, map_id=location['map_id'], origin=origin,
            location=location, created=1000, phase='active', session='school-test',
            hp={}, dead=[], casts=[]))
        self.store._commit(state)
        points = {str(i): dict(actor=(2 << 48)+i, x=0, y=0, layer=0) for i in range(1, 70)}
        world = SimpleNamespace(points=points, visible={p['actor'] for p in points.values()},
            heights={k: 0 for k in points}, talking=None,
            height_details={k: dict(z_factor=2, physical_z=0, wire_z=0) for k in points})
        instances = SimpleNamespace(designer_instance=1, designer_logic=spec.event,
                                    _leave=lambda _: [])
        dungeon = SimpleNamespace(store=self.store, mall=SimpleNamespace(actor=self.store.actor),
            c=SimpleNamespace(npcs=world, instances=instances,
                              active=[SimpleNamespace(learn_packet=b'learn')]), instance=1,
            context=self.store.state.travel['instance'], clock=self.clock, dungeon_units={},
            effect=SimpleNamespace(powers=copy.deepcopy(state.powers)),
            _camp=lambda rows=(): b'camp')
        return cls(dungeon) if cls in (LuozangGate, SiyiHall) else cls(dungeon, spec)

    def test_dialogue_save_failure_keeps_finished_checkpoint(self):
        import story_shendao_blade_yard as blade
        import story_shendao_cottage as cottage
        import story_shendao_departure as departure
        import story_shendao_fengyu as fengyu
        import story_shendao_xunying as training
        import story_wudu_finale as wudu
        from native_purchase_store import PurchaseStore
        from story_places import (ANUAN_FAREWELL, BLADE_YARD, FALLING_FLOWER_COTTAGE,
            FENGYU_HALL, MOONFALL, WANDERING_RETURN, WUDU_FAREWELL, XUNYING_GROUND)

        cases = (
            (wudu.Moonfall, MOONFALL, wudu.RECKONING, True),
            (wudu.LastFarewell, WUDU_FAREWELL, wudu.COUNTDOWN, False),
            (blade.BladeYard, BLADE_YARD, blade.REUNION, True),
            (blade.BladeYard, BLADE_YARD, blade.READY, True),
            (cottage.FallingFlowerCottage, FALLING_FLOWER_COTTAGE, cottage.FAREWELL, True),
            (fengyu.FengyuHall, FENGYU_HALL, fengyu.AFTERMATH, True),
            (training.EagleTrainingGround, XUNYING_GROUND, training.FAREWELL, True),
            (departure.WanderingReturn, WANDERING_RETURN, departure.RETURN_MOVIE, False),
            (departure.AnuanFarewell, ANUAN_FAREWELL, departure.FAREWELL_TALK, False),
        )
        for cls, spec, step, combat in cases:
            with self.subTest(scene=cls.__name__):
                event = self.event(cls, spec, step)
                if isinstance(event, departure.WanderingReturn):
                    event.environment_active = True
                event.next_line = self.clock.now
                poll = (lambda: event.poll(lambda: [])) if combat else event.poll
                before = copy.deepcopy(self.store.state)
                saved = self.store.path.read_bytes()
                with patch('native_purchase_store.legacy.atomic_replace',
                           side_effect=OSError('school-dialogue-save')) as write:
                    with self.assertRaisesRegex(OSError, 'school-dialogue-save'):
                        poll()
                write.assert_called_once()
                self.assertEqual(self.store.state, before)
                self.assertEqual(self.store.path.read_bytes(), saved)
                self.assertEqual(event.next_line, self.clock.now)
                if isinstance(event, departure.WanderingReturn):
                    self.assertTrue(event.environment_active)
                self.assertEqual(event.d.effect.powers, before.powers)
                with patch.object(event, 'dialogue', wraps=event.dialogue) as replay:
                    poll()
                replay.assert_not_called()
                self.assertEqual(event.step, step+1)
                self.assertEqual(event.next_line, 0)
                if isinstance(event, departure.WanderingReturn):
                    self.assertFalse(event.environment_active)
                if cls is blade.BladeYard and step == blade.READY:
                    self.assertEqual(self.store.state.powers[4], (500, 500))
                    self.assertEqual(event.d.effect.powers[4], (500, 500))
                if step+1 == spec.done:
                    self.assertEqual(self.store.state.travel['instance']['phase'], 'complete')
                cold = PurchaseStore(self.store.path, self.store.actor, self.store.policies)
                self.assertEqual(cold.state.story_opening, self.store.state.story_opening)
                self.assertEqual(cold.state.travel['instance']['phase'],
                                 self.store.state.travel['instance']['phase'])

    def test_route_save_failure_keeps_completed_tracks(self):
        import story_shendao_blade_yard as blade
        import story_shendao_cottage as cottage
        import story_shendao_fengyu as fengyu
        import story_shendao_xunying as training
        from native_purchase_store import PurchaseStore
        from story_dialogue import SceneTracks
        from story_places import (BLADE_YARD, FALLING_FLOWER_COTTAGE,
                                  FENGYU_HALL, XUNYING_GROUND)

        cases = (
            (blade.BladeYard, BLADE_YARD, (blade.ARRIVAL, blade.COVER_MOVE,
                                          blade.RETREAT, blade.TROOP_ARRIVAL)),
            (cottage.FallingFlowerCottage, FALLING_FLOWER_COTTAGE,
             (cottage.AMBUSH, cottage.ARRIVAL, cottage.EAGLE)),
            (fengyu.FengyuHall, FENGYU_HALL, (fengyu.FLIGHT, fengyu.FIRST_ARRIVAL,
                fengyu.GUIDE, fengyu.SECOND_ARRIVAL, fengyu.WATCH)),
            (training.EagleTrainingGround, XUNYING_GROUND, (training.AMBUSH,
                training.RETURN, training.SECOND_ARRIVAL, training.YE_ARRIVAL)),
        )
        for cls, spec, steps in cases:
            for step in steps:
                with self.subTest(scene=cls.__name__, step=step):
                    event = self.event(cls, spec, step)
                    world = event.d.c.npcs
                    call = (lambda: event.play_routes(event.cast_slots[step])) if cls is blade.BladeYard else (
                        lambda: event.move_cast(step, world))
                    call()
                    tracks = event.tracks
                    self.assertIsNotNone(tracks)
                    self.clock.now = event.started + max(t[-1] for t in tracks.times.values()) + 1
                    before = copy.deepcopy(self.store.state)
                    saved = self.store.path.read_bytes()
                    with patch('native_purchase_store.legacy.atomic_replace',
                               side_effect=OSError('school-route-save')) as write:
                        with self.assertRaisesRegex(OSError, 'school-route-save'):
                            call()
                    write.assert_called_once()
                    self.assertEqual(self.store.state, before)
                    self.assertEqual(self.store.path.read_bytes(), saved)
                    self.assertIs(event.tracks, tracks)
                    with patch(cls.__module__ + '.SceneTracks', wraps=SceneTracks) as replay:
                        call()
                    replay.assert_not_called()
                    self.assertEqual(event.step, step+1)
                    self.assertIsNone(event.tracks)
                    for slot, route in tracks.routes.items():
                        x, y, _, layer, *_ = route[-1]
                        self.assertEqual((world.points[slot]['x'], world.points[slot]['y'],
                                          world.points[slot]['layer']), (x, y, layer))
                    cold = PurchaseStore(self.store.path, self.store.actor, self.store.policies)
                    self.assertEqual(cold.state.story_opening, self.store.state.story_opening)

    def test_wuyue_full_dialogues_retry_failed_save_without_replay(self):
        from types import SimpleNamespace
        from native_purchase_store import PurchaseStore
        from story_places import WUYUE
        from story_wuyue import WuyueAltar, CHALLENGE, AMBUSH, RECOVER, LESSON, TRAINING, VICTORY, DONE

        for step, following in ((CHALLENGE, AMBUSH), (RECOVER, LESSON),
                                (LESSON, TRAINING), (VICTORY, DONE)):
            with self.subTest(step=step):
                event = self.event(WuyueAltar, WUYUE, step)
                event.d.c.profile = {'_role_gender': 0}
                event.d._commit = self.store._commit
                event.d.c.active[0].entry_skills = SimpleNamespace(pending=False)
                event.arrived = True
                self.clock.now += 100
                cues = event.lines_for(step)
                packets = event.dialogue([(duration, [event.cue(cue,
                    event.d.c.npcs.points[str(slot)]['actor'] if slot else 0)])
                    for duration, cue, slot in cues])
                while event.lines:
                    self.clock.now = event.next_line
                    packets += event.poll(lambda: [])
                last = cues[-1]
                self.assertIn(event.cue(last[1], event.d.c.npcs.points[str(last[2])]['actor']
                                        if last[2] else 0), packets)
                self.assertEqual(event.step, step)
                deadline = event.next_line
                self.clock.now = deadline - .001
                event.poll(lambda: [])
                self.assertEqual(event.step, step)
                self.clock.now = deadline
                before, saved = copy.deepcopy(self.store.state), self.store.path.read_bytes()
                for _ in range(2):
                    with patch('native_purchase_store.legacy.atomic_replace',
                               side_effect=OSError('wuyue-dialogue-save')) as write:
                        with self.assertRaisesRegex(OSError, 'wuyue-dialogue-save'):
                            event.poll(lambda: [])
                    write.assert_called_once()
                    self.assertEqual(self.store.state, before)
                    self.assertEqual(self.store.path.read_bytes(), saved)
                    self.assertEqual(event.next_line, deadline)
                    self.assertEqual(event.lines, [])
                    self.assertEqual(PurchaseStore(self.store.path, self.store.actor,
                                                   self.store.policies).state, before)
                with patch.object(event, 'dialogue', wraps=event.dialogue) as replay:
                    finished = event.poll(lambda: [])
                replay.assert_not_called()
                self.assertEqual(event.step, following)
                self.assertEqual(event.next_line, 0)
                if step == RECOVER:
                    self.assertEqual(self.store.state.powers[0][0], self.store.state.powers[0][1])
                    self.assertEqual(event.d.effect.powers[0], self.store.state.powers[0])
                if step == LESSON:
                    self.assertIn(event.d.c.active[0].learn_packet, finished)
                    self.assertEqual(self.store.state.powers[4], (500, 500))
                if following == DONE:
                    self.assertEqual(self.store.state.travel['instance']['phase'], 'complete')
                self.assertEqual(PurchaseStore(self.store.path, self.store.actor,
                                               self.store.policies).state, self.store.state)

    def test_xihe_full_dialogues_retry_failed_save_without_replay(self):
        from native_purchase_store import PurchaseStore
        from story_places import XIHE
        import story_xihe as xihe

        for step, cues in xihe.LINES.items():
            with self.subTest(step=step):
                event = self.event(xihe.XiheValley, XIHE, step)
                self.clock.now += 100
                packets = event.dialogue([(duration, [event.cue(cue,
                    event.d.c.npcs.points[str(slot)]['actor'] if slot else 0)])
                    for duration, cue, slot in cues])
                while event.lines:
                    self.clock.now = event.next_line
                    packets += event.poll(lambda: [])
                duration, cue, slot = cues[-1]
                self.assertIn(event.cue(cue, event.d.c.npcs.points[str(slot)]['actor'] if slot else 0), packets)
                deadline = event.next_line
                self.clock.now = deadline - .001
                event.poll(lambda: [])
                self.assertEqual(event.step, step)
                self.clock.now = deadline
                before, saved = copy.deepcopy(self.store.state), self.store.path.read_bytes()
                for _ in range(2):
                    with patch('native_purchase_store.legacy.atomic_replace',
                               side_effect=OSError('xihe-dialogue-save')) as write:
                        with self.assertRaisesRegex(OSError, 'xihe-dialogue-save'):
                            event.poll(lambda: [])
                    write.assert_called_once()
                    self.assertEqual(self.store.state, before)
                    self.assertEqual(self.store.path.read_bytes(), saved)
                    self.assertEqual(event.next_line, deadline)
                    self.assertEqual(event.lines, [])
                    self.assertEqual(PurchaseStore(self.store.path, self.store.actor,
                                                   self.store.policies).state, before)
                with patch.object(event, 'dialogue', wraps=event.dialogue) as replay:
                    event.poll(lambda: [])
                replay.assert_not_called()
                self.assertEqual(event.step, step + 1)
                self.assertEqual(event.next_line, 0)
                if step + 1 == xihe.DONE:
                    self.assertEqual(self.store.state.travel['instance']['phase'], 'complete')
                self.assertEqual(PurchaseStore(self.store.path, self.store.actor,
                                               self.store.policies).state, self.store.state)

    def test_liusheng_full_dialogues_retry_failed_save_without_replay(self):
        from native_purchase_store import PurchaseStore
        from story_places import LIUSHENG
        import story_liusheng as residence

        for step in (residence.LOOKOUT, residence.CONFRONT, residence.AMBUSH,
                     residence.CHALLENGE, residence.DISCUSS):
            with self.subTest(step=step):
                event = self.event(residence.LiushengResidence, LIUSHENG, step)
                event.d.c.profile = dict(_role_gender=0)
                self.clock.now += 100
                cues = event.lines_for(step)
                packets = event.dialogue([(duration, [event.cue(cue,
                    event.d.c.npcs.points[str(slot)]['actor'] if slot else 0)])
                    for duration, cue, slot in cues])
                while event.lines:
                    self.clock.now = event.next_line
                    packets += event.poll(lambda: [])
                duration, cue, slot = cues[-1]
                self.assertIn(event.cue(cue, event.d.c.npcs.points[str(slot)]['actor'] if slot else 0), packets)
                deadline = event.next_line
                self.clock.now = deadline - .001
                event.poll(lambda: [])
                self.assertEqual(event.step, step)
                self.clock.now = deadline
                before, saved = copy.deepcopy(self.store.state), self.store.path.read_bytes()
                for _ in range(2):
                    with patch('native_purchase_store.legacy.atomic_replace',
                               side_effect=OSError('liusheng-dialogue-save')) as write:
                        with self.assertRaisesRegex(OSError, 'liusheng-dialogue-save'):
                            event.poll(lambda: [])
                    write.assert_called_once()
                    self.assertEqual(self.store.state, before)
                    self.assertEqual(self.store.path.read_bytes(), saved)
                    self.assertEqual(event.next_line, deadline)
                    self.assertEqual(event.lines, [])
                    self.assertEqual(PurchaseStore(self.store.path, self.store.actor,
                                                   self.store.policies).state, before)
                with patch.object(event, 'dialogue', wraps=event.dialogue) as replay:
                    event.poll(lambda: [])
                replay.assert_not_called()
                self.assertEqual(event.step, step + 1)
                self.assertEqual(event.next_line, 0)
                if step + 1 == residence.DONE:
                    self.assertEqual(self.store.state.travel['instance']['phase'], 'complete')
                self.assertEqual(PurchaseStore(self.store.path, self.store.actor,
                                               self.store.policies).state, self.store.state)

    def test_siyi_save_failure_keeps_exhausted_sequence(self):
        from native_purchase_store import PurchaseStore
        from story_places import SIYI
        from story_wudu import SiyiHall

        for step in (0, 1):
            with self.subTest(step=step):
                event = self.event(SiyiHall, SIYI, step)
                sequence = event.sequence = iter(())
                event.next_line = self.clock.now
                saved = self.store.path.read_bytes()
                before = copy.deepcopy(self.store.state)
                with patch('native_purchase_store.legacy.atomic_replace',
                           side_effect=OSError('siyi-sequence-save')) as write:
                    with self.assertRaisesRegex(OSError, 'siyi-sequence-save'):
                        event.poll()
                write.assert_called_once()
                self.assertEqual(self.store.state, before)
                self.assertEqual(self.store.path.read_bytes(), saved)
                self.assertIs(event.sequence, sequence)
                event.poll()
                self.assertEqual(event.step, step+1)
                self.assertIsNone(event.sequence)
                cold = PurchaseStore(self.store.path, self.store.actor, self.store.policies)
                self.assertEqual(cold.state.story_opening, self.store.state.story_opening)
                if step+1 == SIYI.done:
                    self.assertEqual(cold.state.travel['instance']['phase'], 'complete')


if __name__ == '__main__':
    unittest.main()
