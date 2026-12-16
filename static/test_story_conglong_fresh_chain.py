"""从龙创角至竹林、水榭的连续证据；仅模拟地形输入与时钟。"""
from pathlib import Path
import copy
from datetime import datetime
import hashlib
import json
import shutil
import socket
import struct
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from career_session import create_career_handlers
from native_basic_attacks import ROOTS
from native_dungeon_units import position
from native_dungeon_runtime import actor_id
from native_purchase_store import PurchaseStore
from npc_terrain import TerrainBridge
from skill_protocol import decode_learn_all
from static import test_career_session_integration as fixture
from static.world_mobs import test_world_mob_runtime as combat_fixture
import quest_protocol as quest
import story_opening as story

OUTPUT = ROOT / 'static/story_conglong_fresh_chain_audit.json'
COMMAND = 'E:/Python315/python.exe -B static/test_story_conglong_fresh_chain.py --write-audit'
INPUTS = ('career_session.py', 'story_opening.py', 'story_places.py', 'native_travel.py',
          'native_gameplay.py', 'native_dungeon_runtime.py', 'native_dungeon_units.py',
          'native_basic_attacks.py', 'npc_terrain.py', 'offline_dungeon_rules.json',
          'static/story_quest_rewards.json', 'static/careers/career_runtime_profiles.json',
          'static/careers/equipment_profiles.json', 'static/careers/build_equipment_profiles.py',
          'static/test_story_opening.py', 'static/test_story_conglong_2622_skill_source.py',
          'static/story_conglong_2622_skill_source_audit.json',
          'static/story_modern_careers_route_source_audit.json')


def snapshots():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in INPUTS}


def source_link(name, text):
    line = next(i for i, value in enumerate((ROOT / name).read_text('utf8').splitlines(), 1) if text in value)
    return dict(path=(ROOT / name).as_posix(), line=line)


class ConglongFreshChainTests(unittest.TestCase):
    def setUp(self):
        type(self).audit = self.audit = dict(
            schema='story-conglong-fresh-chain-audit-v1', canonical=ROOT.as_posix(),
            audited_at=datetime.now().astimezone().isoformat(), career=10,
            input_sha256_before=snapshots(),
            reused_evidence=[
                dict(path='static/story_conglong_2622_skill_source_audit.json',
                     coverage='技能原条件、标准预授与2601检查点；不是fresh连续流程'),
                dict(path='static/story_modern_careers_route_source_audit.json',
                     coverage='九华交接后的原父任务/桥段顺序；不是fresh运行证据')],
            prior_test_limits=[
                dict(**source_link('static/test_story_opening.py', 'def test_conglong_leaves_youye_for_shaolin'),
                     limit='调用return_from_jiuhua，预置九华末尾quest10/bits/receipts'),
                dict(**source_link('static/test_story_conglong_2622_skill_source.py', 'state.story_opening = dict(quest=2601'),
                     limit='预置2601可提交检查点，没有回放其前置战斗/原事件')],
            runtime_links=[source_link('native_travel.py', 'Original planes disallow restoring a disconnected private map.'),
                           source_link('story_places.py', '10042: Scene(2, 10101, 10200')],
            harness=dict(session='正式create_career_handlers，socketpair绑定，fresh/login/select/D47',
                terrain='真实TerrainBridge.receive；仅合成npc_player_sample和npc_height_result，物理Z1000/倍率2为测试输入',
                clock='单调模拟时钟；不以等待冒充事件成功',
                rules='原offline_dungeon_rules.json原样复制进临时目录',
                progress_injection=False, skill_deletion=False, level_or_hp_or_damage_override=False,
                real_save_access=False, game_started=False, game_restarted=False, game_injected=False,
                subagents_used=False, production_files_written=[], shared_progress_written=False),
            sessions=[], checkpoints=[], committed=[], refusals=[], bridge=dict(samples=0, heights=0),
            battles={}, death_packets={}, player_death_packets=[],
            full_bamboo_completion_verified=False, full_school_chain_verified=False,
            original_event_18586_success_verified=False, shortest_uncovered_segment=None)
        self.fx = fixture.CareerSessionTests()
        self.fx.setUp()
        self.addCleanup(self.fx.tearDown)
        self.fx.session.close()
        shutil.copyfile(ROOT / 'offline_dungeon_rules.json', self.fx.root / 'offline_dungeon_rules.json')
        self.clock = combat_fixture.Clock()
        self.clock.now = time.monotonic()
        self.session = None
        self.sockets = []
        self.addCleanup(self.close_session)
        self.open_session()

    def close_session(self):
        try:
            if self.session is not None:
                self.session.close()
        finally:
            self.session = None
            for connection in self.sockets:
                connection.close()
            self.sockets = []

    def bridge_reply(self, message):
        if message['type'] == 'npc_height_query':
            self.audit['bridge']['heights'] += 1
            query = message['payload']
            self.assertTrue(self.terrain.receive(dict(query, kind='npc_height_result',
                points=[dict(point, ok=True, wire_z=500, physical_z=1000, z_factor=2)
                        for point in query['points']])))

    def open_session(self):
        self.terrain = TerrainBridge(self.clock)
        self.terrain.bind(self.bridge_reply)
        self.session = self.fx.session = create_career_handlers(fixture.CANDIDATE,
            lambda *a, **kw: self.fx.events.append((a, kw)), terrain=self.terrain,
            partner_record_projection=fixture.partner_record_projection)[0]
        self.sockets = list(socket.socketpair())
        self.session.bind_connection(self.sockets[0])
        self.fx.login(self.session)
        self.audit['sessions'].append(dict(fresh=True, login=True))

    @property
    def store(self):
        return self.session.active[2].store

    def send(self, mid, payload):
        return self.session.handle_request(mid, fixture.partner_request(mid, self.role['actor_id'], payload))

    def select(self):
        packets = self.fx.select(self.session, self.role)
        self.role = self.session.role
        self.assertTrue(self.store.path.is_relative_to(self.fx.root))
        self.assertEqual(self.session.active[0].skillbar.root.resolve(), self.fx.root.resolve())
        self.audit['sessions'][-1]['select'] = True
        return packets

    def load(self, map_id):
        self.clock.now = max(self.clock.now, time.monotonic())
        skills = self.session.active[0]
        skills.clock = skills.entry_skills.clock = self.clock
        self.session.dungeon.clock = self.session.npcs.clock = self.session.travel.clock = self.clock
        self.session.fashion_summons.clock = self.clock
        if self.session.world_mobs is not None:
            self.session.world_mobs.clock = self.clock
        packets = self.send(0xd47, struct.pack('>III', map_id, 0, 0))
        self.assertEqual(self.session.npcs.map_id, map_id)
        self.assertTrue(self.session.scene_ready)
        self.audit['sessions'][-1].setdefault('d47', []).append(map_id)
        return packets

    def sample(self, x, y, z=1000, layer=0):
        self.assertTrue(self.terrain.receive(dict(self.terrain.context, kind='npc_player_sample',
            position=[x, y, round(z / 2), layer], physical_position=[x, y, z], z_factor=2)))
        self.audit['bridge']['samples'] += 1

    def meet(self, slot):
        world = self.session.npcs
        point = world.points[str(slot)]
        self.clock.now = max(self.clock.now + 1, world.retry_at)
        self.sample(point['x'], point['y'], layer=point['layer'])
        for _ in range(3):
            world.poll_replies()
        self.assertIn(point['actor'], world.visible)
        packets = self.send(0xcdc, struct.pack('>Q', point['actor']))
        self.assertIn(0xce5, map(fixture.op, packets))
        self.assertEqual(world.talking, point['actor'])
        return point['actor']

    def submit(self, qid, expected=0):
        before = self.store.path.read_bytes()
        packets = self.send(quest.COMMIT_REQ, struct.pack('>IBI', qid, 0, 0))
        reply, = [p for p in packets if fixture.op(p) == quest.COMMIT_RSP]
        self.assertEqual(struct.unpack_from('>Ii', reply, 12), (qid, expected))
        if expected == 0:
            self.audit['committed'].append(qid)
        else:
            self.assertEqual(self.store.path.read_bytes(), before)
            self.audit['refusals'].append(dict(quest=qid, result=expected, store_bytes_unchanged=True))
        return packets

    def skill_checkpoint(self, label, packets):
        skills = self.session.active[0]
        wanted = (ROOTS[10], 11117001)
        actor, entries = decode_learn_all(skills.learn_packet)
        self.assertEqual(actor, self.role['actor_id'])
        selected = [dict(group=e.group_id, rank=e.level, skill=e.skill_id) for e in entries if e.skill_id in wanted]
        self.assertEqual(sorted(e['skill'] for e in selected), sorted(wanted))
        for sid in wanted:
            self.assertIn(sid, self.session.profile['skills'])
            self.assertIn(sid, skills.groups)
            self.assertIn(sid, skills.spells)
        self.audit['checkpoints'].append(dict(label=label,
            quest=copy.deepcopy(self.store.state.story_opening), level=self.role['level'], skills=selected,
            emitted_187=[sum(e.skill_id == 11117001 for e in decode_learn_all(p)[1])
                         for p in packets if fixture.op(p) == 0x187]))

    def cold_login(self, *, exit_instance=True):
        before = copy.deepcopy(self.store.state)
        loaded = PurchaseStore(self.store.path, self.store.actor, self.store.policies).state
        self.assertEqual(loaded, before)
        had_instance = before.travel['instance'] is not None
        self.close_session()
        self.open_session()
        packets = self.select()
        map_id = self.session.travel.location['map_id']
        packets += self.load(map_id)
        for field in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped'):
            self.assertEqual(getattr(self.store.state, field), getattr(before, field))
        if had_instance:
            context = before.travel['instance']
            self.assertEqual(map_id, context['map_id'])
            self.assertEqual(self.session.travel.disconnected_instance, context)
            self.assertEqual(self.session.travel.restored_instance_id, context['id'])
            for field in ('id', 'plane_id', 'map_id', 'phase', 'hp', 'dead'):
                self.assertEqual(self.store.state.travel['instance'][field], context[field])
            self.assertTrue(self.session.dungeon.active())
        if had_instance and exit_instance:
            self.submit(before.story_opening['quest'], -1)
            leaving = self.send(0x4e2f, struct.pack('>i', 0))
            self.assertIn(0x3fd, map(fixture.op, leaving))
            map_id = self.session.travel.location['map_id']
            self.assertEqual(map_id, 10001)
            pending = copy.deepcopy(self.store.state.travel['pending'])
            self.assertEqual(pending['scope'], 'instance_exit')
            self.assertEqual(self.send(0xd47, struct.pack('>III', context['map_id'], 0, 0)), [])
            self.assertEqual(self.store.state.travel['pending'], pending)
            packets += leaving + self.load(map_id)
            self.assertIsNone(self.store.state.travel['pending'])
            self.assertIsNone(self.store.state.travel['instance'])
        self.audit['sessions'][-1].update(cold_progress_equal=True, private_instance_resumed=had_instance,
                                        explicit_instance_exit=had_instance and exit_instance)
        return packets

    def combat_packets(self, packets):
        dungeon = self.session.dungeon
        mid = dungeon.context['map_id']
        killed = self.audit['death_packets'].setdefault(mid, [])
        targets = {actor_id(dungeon.instance, row['boss_id']) for row in dungeon.rows}
        for packet in packets:
            if fixture.op(packet) == 0x533:
                actor = int.from_bytes(packet[16:24], 'big')
                if actor == self.role['actor_id']:
                    self.assertEqual(self.store.state.powers[0][0], 0)
                    self.audit['player_death_packets'].append(mid)
                    continue
                self.assertIn(actor, targets)
                self.assertNotIn(actor, killed)
                self.assertEqual(dungeon.dungeon_units[actor]['hp'][0], 0)
                self.assertEqual(dungeon.context['hp'][str(actor)][0], 0)
                killed.append(actor)
        self.assertEqual(set(dungeon.context['dead']), set(killed))
        return packets

    def finish_battle(self):
        dungeon = self.session.dungeon
        mid = dungeon.context['map_id']
        baseline = copy.deepcopy(self.store.state)
        observed = self.audit['battles'][mid] = dict(casts=0, player_deaths=[], batches=[])
        skills = self.session.active[0]
        for index, row in enumerate(dungeon.rows):
            actor = actor_id(dungeon.instance, row['boss_id'])
            if actor in dungeon.context['dead']:
                self.assertEqual(dungeon.context['hp'][str(actor)][0], 0)
                continue
            point = row['position']
            self.clock.now += 4
            self.sample(point['x'] - 40, point['y'], layer=point['layer'])
            for _ in range(4):
                self.sample(point['x'] - 40, point['y'], layer=point['layer'])
                self.combat_packets(dungeon.poll_replies())
                query = dungeon.jiuhua_wave.wave.ground_query
                if query is not None:
                    batch = len(self.terrain.waiting[query[0]][1]['points'])
                    observed['batches'].append(batch)
                    print('conglong wave:', mid, batch, 'defeated', len(dungeon.context['dead']), flush=True)
                if actor in dungeon.dungeon_units and dungeon.dungeon_units[actor]['hp'][0] > 0:
                    break
                self.clock.now += 3
            self.assertIn(actor, dungeon.dungeon_units,
                (mid, index, dungeon.index, dungeon.jiuhua_wave.wave.ground_query, self.fx.events[-5:]))
            node = dungeon.dungeon_units[actor]
            self.assertEqual(node['row']['boss_id'], row['boss_id'])
            for _ in range(128):
                self.clock.now += 1
                physical, _ = position(node, self.clock())
                self.sample(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
                self.combat_packets(dungeon.poll_replies())
                if self.store.state.powers[0][0] == 0:
                    health = copy.deepcopy(dungeon.context['hp'])
                    dead = list(dungeon.context['dead'])
                    progress = copy.deepcopy(self.store.state.story_opening)
                    observed['player_deaths'].append(index)
                    self.combat_packets(dungeon.poll_replies())
                    self.clock.now += 5
                    revived = self.combat_packets(dungeon.poll_replies())
                    self.assertIn(0x53d, map(fixture.op, revived))
                    self.assertEqual(self.store.state.powers[0][0], self.store.state.powers[0][1])
                    self.assertEqual(dungeon.context['hp'], health)
                    self.assertEqual(dungeon.context['dead'], dead)
                    self.assertEqual(self.store.state.story_opening, progress)
                    node = dungeon.dungeon_units[actor]
                physical, _ = position(node, self.clock())
                self.sample(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
                observed['casts'] += 1
                self.combat_packets(self.session.handle_request(0x172, combat_fixture.request(
                    ROOTS[10], (20000 if mid == 10042 else 40000) + observed['casts'], node['actor'],
                    actor=self.role['actor_id'])))
                self.assertTrue(skills.entry_skills.last_result['accepted'], skills.entry_skills.last_result)
                for _ in range(60):
                    self.clock.now += .1
                    physical, _ = position(node, self.clock())
                    self.sample(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
                    self.combat_packets(self.session.poll_replies())
                    if not skills.entry_skills.pending or self.store.state.powers[0][0] == 0:
                        break
                if node['hp'][0] == 0:
                    break
            self.assertEqual(node['hp'][0], 0, (mid, index, observed, self.fx.events[-5:]))
            self.assertIn(actor, dungeon.context['dead'])
            self.assertEqual(self.store.state.wallets, baseline.wallets)
            self.assertEqual(self.store.state.actor_experience, baseline.actor_experience)
        targets = {actor_id(dungeon.instance, row['boss_id']) for row in dungeon.rows}
        self.assertEqual(set(dungeon.context['dead']), targets)
        self.assertEqual(set(self.audit['death_packets'][mid]), targets)
        self.assertTrue(all(hp[0] == 0 for hp in dungeon.context['hp'].values()))
        self.assertEqual(dungeon.context['phase'], 'complete')
        self.assertEqual(self.store.state.equipped, baseline.equipped)
        self.assertEqual(self.store.state.items, baseline.items)
        observed.update(defeated=len(targets), final_player_hp=list(self.store.state.powers[0]))

    def reward_checkpoint(self, qid, cumulative_experience):
        from gm_online_level import xp_thresholds
        silver = self.store.state.wallets['bound_silver']
        packets = self.submit(qid)
        self.assertEqual(self.store.state.wallets['bound_silver'], silver + story.REWARDS[qid]['silver'])
        value = self.store.state.actor_experience
        thresholds = xp_thresholds()
        total = sum(thresholds[(10, level)] for level in range(1, value['level'])) + value['current']
        self.assertEqual(total, cumulative_experience)
        self.assertEqual(self.session.role['level'], value['level'])
        saved = copy.deepcopy(self.store.state)
        self.submit(qid, -1)
        self.assertEqual(self.store.state, saved)
        self.skill_checkpoint('parent%d_reward_handoff' % qid, packets)
        return packets

    def start_verified17_checkpoint(self):
        # 上轮TemporaryDirectory已清理；此处只重建已验17前的奖励/授招，非fresh回放。
        shutil.copyfile(ROOT / 'offline_world_mob_rules.json', self.fx.root / 'offline_world_mob_rules.json')
        self.close_session()
        self.open_session()
        self.role = self.fx.create(10)
        self.select()
        self.load(10001)
        self.audit['harness']['progress_injection'] = True
        self.audit['checkpoint_origin'] = dict(quest=17, bits=0,
            kind='reconstructed_verified_checkpoint', fresh=False, original_temporary_store_retained=False,
            prior_verified='31/32/1/2/3/4自然完成，65敌；本用例不重放该前缀',
            initial_hp='正常创角HP；未复制上轮受伤HP，不当作原档无缝续跑')
        initial_silver = self.store.state.wallets['bound_silver']
        for qid, bits, experience in ((1, 0, 15), (2, 1, 50), (3, 1, 100), (4, 4, 170)):
            proposed = copy.deepcopy(self.store.state)
            proposed.story_opening.update(quest=qid, bits=bits)
            self.store._commit(proposed)
            self.reward_checkpoint(qid, experience)
        self.audit['checkpoint_seeded_rewards'] = self.audit['committed'][:]
        self.audit['committed'].clear()
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (17, 0))
        self.assertEqual(self.store.state.wallets['bound_silver'], initial_silver + 220)
        self.skill_checkpoint('reconstructed17_checkpoint_cold_login', self.cold_login())

    def next_commit(self, qid, following):
        from gm_online_level import xp_thresholds
        before = copy.deepcopy(self.store.state)
        value = before.actor_experience
        thresholds = xp_thresholds()
        earned = sum(thresholds[(10, level)] for level in range(1, value['level'])) + value['current']
        reward = story.REWARDS.get(qid)
        if reward:
            packets = self.reward_checkpoint(qid, earned + reward['experience'])
            for good in reward['goods']:
                if good['career'] not in (None, 10):
                    continue
                if good['kind'] == 'skill':
                    self.assertIn(good['id'], self.session.active[0].groups)
                    continue
                old = [item for item in before.items if item.template_id == good['id']]
                new = [item for item in self.store.state.items if item.template_id == good['id']]
                count = len if good['kind'] == 'equip' else lambda items: sum(item.count for item in items)
                self.assertEqual(count(new) - count(old), good['count'])
                self.assertTrue(all(bool(item.flags & 1) == good['bound'] for item in new))
        elif qid == 26005:
            packets = self.submit(qid)
            self.assertEqual(story.EVENT_REWARDS[qid], (18586, 0, 0, (10610070, 10517320, 10517300)))
            for name in ('wallets', 'actor_experience', 'equipped'):
                self.assertEqual(getattr(self.store.state, name), getattr(before, name))
            for template in story.EVENT_REWARDS[qid][3]:
                old = sum(item.count for item in before.items if item.template_id == template)
                new = [item for item in self.store.state.items if item.template_id == template]
                self.assertEqual(sum(item.count for item in new), old + 1)
                self.assertTrue(all(item.flags == 1 for item in new))
            self.assertEqual(len(self.store.state.items), len(before.items) + 3)
            self.submit(qid, -1)
        else:
            packets = self.submit(qid)
            for name in ('wallets', 'actor_experience', 'items', 'equipped'):
                self.assertEqual(getattr(self.store.state, name), getattr(before, name))
            self.submit(qid, -1)
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (following, 0))
        self.assertEqual(PurchaseStore(self.store.path, self.store.actor, self.store.policies).state, self.store.state)
        print('conglong checkpoint commit:', qid, '->', following,
              self.store.state.actor_experience, flush=True)
        return packets

    def public19_battle(self):
        mobs = self.session.world_mobs
        self.assertIsNotNone(mobs)
        self.assertTrue(mobs.active())
        mobs.clock = self.clock
        mobs.rng.seed(1)
        observed = self.audit.setdefault('public19', dict(casts=0, deaths=[], counts={20101023: 0, 20101024: 0}))
        counts = observed['counts']
        killed = {death['token'] for death in observed['deaths']}
        skills = self.session.active[0]
        for _ in range(10):
            if counts[20101023] >= 2 and counts[20101024] >= 8:
                break
            self.sample(294501, 308985)
            for _ in range(3):
                mobs.poll_replies()
            key = '100363' if counts[20101023] < 2 else '100364'
            entry = mobs.entries[key]
            if not entry['alive']:
                self.clock.now = max(self.clock.now, entry['respawn_at'])
                self.sample(294501, 308985)
                mobs.poll_replies()
                mobs.poll_replies()
            target = entry['actor']
            self.assertIn(target, mobs.visible)
            self.submit(19, -1)
            mob = mobs.state['mobs'][target]
            for _ in range(128):
                physical = mob['physical_position']
                self.sample(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
                observed['casts'] += 1
                self.session.handle_request(0x172, combat_fixture.request(
                    ROOTS[10], 10000 + observed['casts'], target, actor=self.role['actor_id']))
                for _ in range(14):
                    self.clock.now += .1
                    physical = mob['physical_position']
                    self.sample(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
                    self.session.accepted_combat(skills.poll_replies())
                    mobs.poll_replies()
                    self.assertGreater(self.store.state.powers[0][0], 0, observed)
                    for point in ('100363', '100364'):
                        node = mobs.entries[point]
                        token = f"{mobs.scene}:{node['actor']}:{node['generation']}"
                        if node['alive'] or token in killed:
                            continue
                        self.assertEqual(node['hp'][0], 0)
                        self.assertIn(token, mobs.state['deaths'])
                        killed.add(token)
                        template = mobs.points[point]['template_id']
                        counts[template] += 1
                        observed['deaths'].append(dict(point=point, template=template, token=token))
                    self.assertEqual(self.store.state.story_opening['bits'],
                                     min(2, counts[20101023]) * 9 + min(8, counts[20101024]))
                    if not entry['alive']:
                        break
                if not entry['alive']:
                    break
            self.assertFalse(entry['alive'], (observed, skills.entry_skills.last_result))
            progress = copy.deepcopy(self.store.state.story_opening)
            mobs.accepted([])
            self.assertEqual(self.store.state.story_opening, progress)
            self.session.world_experience.settle()
            self.clock.now += 5
        self.assertGreaterEqual(len(killed), 10)
        self.assertEqual(self.store.state.story_opening['bits'], 26)
        self.assertEqual(self.session.world_experience.settle(), [])
        print('conglong public19:', json.dumps(observed, ensure_ascii=False), flush=True)

    def continue_public_to_school(self):
        qid = self.store.state.story_opening['quest']
        self.audit['continuation_start'] = copy.deepcopy(self.store.state.story_opening)
        if qid == 17:
            for x, y, layer in ((291800, 307900, 0), (287904, 309970, 1)):
                self.sample(x, y, layer=layer)
                self.session.calendar.force_quick.story.poll()
                self.assertEqual(self.store.state.story_opening['bits'], 0)
            self.sample(287904, 309970)
            self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, self.session.calendar.force_quick.story.poll()))
            self.next_commit(17, 18)
        if self.store.state.story_opening['quest'] == 18:
            actor = self.meet(133)
            self.assertIn(quest.EVENT_NOTIFY, map(fixture.op,
                self.send(quest.NPC_TALK_REQ, struct.pack('>IQi', 18, actor, 1))))
            self.next_commit(18, 19)
        if self.store.state.story_opening['quest'] == 19:
            self.public19_battle()
            self.next_commit(19, 20)
        if self.store.state.story_opening['quest'] == 20:
            actor = self.meet(134)
            self.assertIn(quest.EVENT_NOTIFY, map(fixture.op,
                self.send(quest.NPC_TALK_REQ, struct.pack('>IQi', 20, actor, 4))))
            self.next_commit(20, 6)
        if self.store.state.story_opening['quest'] == 6:
            self.next_commit(6, 7)
            self.skill_checkpoint('cold_login_after_public19_reward', self.cold_login())
        if self.store.state.story_opening['quest'] == 7:
            if self.store.state.story_opening['bits'] == 0:
                self.sample(303400, 298700)
                self.assertIn(0x3fd, map(fixture.op, self.session.calendar.force_quick.story.poll()))
                self.load(10043)
                self.sample(303788, 298754, layer=1)
                self.session.dungeon.poll_replies()
                self.assertEqual(self.store.state.story_opening['bits'], 0)
                self.sample(303788, 298754)
                self.session.dungeon.poll_replies()
                self.assertEqual(self.store.state.story_opening['bits'], 1)
            if self.store.state.story_opening['bits'] == 1:
                self.finish_battle()
            dungeon = self.session.dungeon
            self.assertEqual(self.store.state.story_opening['bits'], 2)
            if self.store.state.travel['pending'] is None:
                dungeon.poll_replies()
                self.assertIsNotNone(dungeon.return_at)
                self.clock.now = max(self.clock.now, dungeon.return_at)
                self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
            self.load(10001)
            self.next_commit(7, 21)
        if self.store.state.story_opening['quest'] == 21:
            self.sample(303768, 292887)
            self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, self.session.calendar.force_quick.story.poll()))
            self.next_commit(21, 22)
        if self.store.state.story_opening['quest'] == 22:
            actor = self.meet(212)
            self.assertIn(quest.EVENT_NOTIFY, map(fixture.op,
                self.send(quest.NPC_TALK_REQ, struct.pack('>IQi', 22, actor, 0))))
            self.next_commit(22, 8)
        if self.store.state.story_opening['quest'] == 8:
            self.next_commit(8, 9)
        if self.store.state.story_opening['quest'] == 9:
            self.sample(295200, 275700)
            self.assertIn(0x3fd, map(fixture.op, self.session.calendar.force_quick.story.poll()))
            self.load(10044)
            self.finish_battle()
            self.assertEqual(self.store.state.story_opening['bits'], 1)
            self.sample(292121, 266786, layer=1)
            self.session.dungeon.poll_replies()
            self.assertEqual(self.store.state.story_opening['bits'], 1)
            self.sample(292121, 266786)
            self.session.dungeon.poll_replies()
            self.assertEqual(self.store.state.story_opening['bits'], 2)
            self.assertIn(0x3fd, map(fixture.op, self.send(0x4e2f, struct.pack('>i', 0))))
            self.load(10001)
            self.next_commit(9, 10)
        if self.store.state.story_opening['quest'] == 10:
            self.meet(137)
            self.assertIn(0x3fd, map(fixture.op, self.session.calendar.force_quick.story.poll()))
            self.load(10045)
            self.assertEqual(self.session.dungeon.rows, [])
            self.meet(211)
            self.session.dungeon.poll_replies()
            self.assertEqual(self.store.state.story_opening['bits'], 1)
            self.session.dungeon.poll_replies()
            self.clock.now = max(self.clock.now, self.session.dungeon.return_at)
            self.assertIn(0x3fd, map(fixture.op, self.session.dungeon.poll_replies()))
            self.load(10001)
            self.next_commit(10, 26000)
        self.assertEqual(self.store.state.story_opening['quest'], 26000)
        self.skill_checkpoint('cold_login_at_school_handoff', self.cold_login())
        print('conglong checkpoint stage reached:', self.store.state.story_opening,
              'battles', self.audit['battles'], flush=True)

    def test_checkpoint17_public_to_school_handoff(self):
        self.start_verified17_checkpoint()
        self.continue_public_to_school()
        self.continue_conglong_school()

    def start_verified_school_checkpoint(self, checkpoint):
        from native_purchase_store import Offer
        from native_travel_catalog import tables, transfer_location
        from story_skill_rewards import grant
        self.role = self.fx.create(10)
        self.select()
        self.load(10001)
        prior = story.SCHOOL_PATHS[10][:story.SCHOOL_PATHS[10].index(checkpoint)]
        state = copy.deepcopy(self.store.state)
        state.story_opening = dict(quest=checkpoint, bits=0,
            since=int(self.session.calendar.force_quick.clock()),
            receipt=['a' * 32 + '.' + format(qid, '064x') for qid in prior if qid in story.PAID])
        if checkpoint in (25093, 25094, 25260, 25265):
            state.story_opening['route'] = 10
        state.actor_experience = dict(level=1, current=828, extra=0, extra_ratio=0)
        for qid in prior:
            reward = story.REWARDS.get(qid)
            if reward:
                state.wallets['bound_silver'] += reward['silver']
                if reward.get('xiuwei'):
                    state.wallets['xiuwei'] = state.wallets.get('xiuwei', 0) + reward['xiuwei']
                grant(state, qid, 10, 1)
                for good in reward['goods']:
                    if good['career'] not in (None, 10) or good['kind'] == 'skill':
                        continue
                    offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                    self.store._offer(offer)
                    self.store._deliver(state, offer, 1)
            if qid in story.EVENT_REWARDS:
                event, silver, xiuwei, items = story.EVENT_REWARDS[qid]
                self.assertEqual((silver, xiuwei), (0, 0))
                for template in items:
                    offer = Offer(f'story.{event}', template, 1, 'points', 0, 1)
                    self.store._offer(offer)
                    self.store._deliver(state, offer, 1)
        self.store._commit(state)
        self.audit['harness']['progress_injection'] = True
        self.audit['checkpoint_origin'] = dict(quest=checkpoint, bits=0,
            kind='reconstructed_verified_checkpoint', fresh=False, original_temporary_store_retained=False,
            seeded_prior=list(prior), seeded_receipts=True, experience=828,
            initial_hp='正常创角HP；未复制旧现场受伤HP，不当作原Store续跑')
        school = story.SCHOOLS[10]
        transfer, destination = school['transfer'], school['destination']
        if checkpoint in (25093, 25094, 25260, 25265):
            transfer, destination = 1034, transfer_location(tables()[1][1034])
        self.session.travel.story_transfer(transfer, destination)
        self.load(destination['map_id'])
        self.skill_checkpoint(f'reconstructed{checkpoint}_checkpoint_cold_login', self.cold_login())
        silver, xiuwei = {25331: (1000940, 0), 25093: (2600940, 130000),
                         25094: (4200940, 260000), 25260: (5800940, 390000),
                         25265: (7400940, 520000)}[checkpoint]
        self.assertEqual(self.store.state.wallets['bound_silver'], silver)
        self.assertEqual(self.store.state.wallets.get('xiuwei', 0), xiuwei)
        self.assertEqual(self.store.state.actor_experience['current'], 828)
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (checkpoint, 0))
        self.assertEqual(self.audit['committed'], [])
        print(f'conglong reconstructed checkpoint: {checkpoint}/bits0; not fresh; prior targets not replayed', flush=True)

    def test_checkpoint25331_completes_parent25109_and_rewards(self):
        from identity_fishing_waters import catalog
        from jingmai_protocol import build_xiuwei_sync
        self.start_verified_school_checkpoint(25331)
        actor = self.role['actor_id']
        baseline = copy.deepcopy(self.store.state)
        quick = self.session.calendar.force_quick
        since = self.store.state.story_opening['since']
        if self.audit['harness']['progress_injection']:
            epoch = since - self.clock()
            quick.clock = lambda: epoch + self.clock()
        self.assertEqual(story.SCHOOL_TARGETS[25331],
                         [dict(index=0, kind='QRT_WAIT', target=15, second=0)])
        deadline = self.clock() + since + 15 - quick.clock()
        self.assertGreater(deadline, self.clock())
        self.clock.now = deadline - .001
        quick.story.poll()
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.submit(25331, -1)
        self.clock.now = deadline + .001
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, quick.story.poll()))
        self.next_commit(25331, 25332)
        self.submit(25332, -1)
        self.assertIn(0x3fd, map(fixture.op, quick.story.poll()))
        self.assertEqual(self.store.state.travel['pending']['teleport_id'], 1034)
        self.load(10034)
        gate, = catalog().regions(10034, 80037)
        self.sample(gate['x'], gate['y'], layer=1)
        quick.story.poll()
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.submit(25332, -1)
        self.sample(gate['x'], gate['y'])
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, quick.story.poll()))
        self.next_commit(25332, 25333)
        for qid, following in ((25333, 25334), (25334, 25109)):
            self.submit(qid, -1)
            target, = story.SCHOOL_TARGETS[qid]
            self.assertEqual(target['kind'], 'QRT_NPC_TALK')
            npc = self.meet(target['instance'])
            packets = self.send(quest.NPC_TALK_REQ, struct.pack('>IQi', qid, npc, target['index']))
            self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, packets))
            self.next_commit(qid, following)
        self.assertEqual(story.SCHOOL_TARGETS[25109], [])
        silver = self.store.state.wallets['bound_silver']
        xiuwei = self.store.state.wallets.get('xiuwei', 0)
        self.assertEqual(story.REWARDS[25109],
                         dict(silver=1600000, experience=0, exp_max_level=105, goods=[], xiuwei=130000))
        packets = self.next_commit(25109, 25093)
        self.assertIn(build_xiuwei_sync(xiuwei + 130000), packets)
        self.assertEqual(self.store.state.wallets['bound_silver'], silver + 1600000)
        self.assertEqual(self.store.state.wallets['xiuwei'], xiuwei + 130000)
        for field in ('items', 'equipped', 'actor_experience'):
            self.assertEqual(getattr(self.store.state, field), getattr(baseline, field))
        self.assertEqual(self.store.state.story_opening['route'], 10)
        held, done = story.rows(self.store.state.story_opening, self.role['level'], quick.clock())
        self.assertIn(25109, done)
        self.assertNotIn(25111, done)
        self.assertIn(25093, {row.quest_id for row in held})
        self.skill_checkpoint('cold_login_after_parent25109', self.cold_login())
        self.assertEqual(self.role['actor_id'], actor)
        self.assertEqual((self.role['level'], self.store.state.story_opening['quest'],
                          self.store.state.story_opening['bits']), (1, 25093, 0))
        self.assertEqual(self.audit['committed'], [25331, 25332, 25333, 25334, 25109])
        self.assertEqual(self.audit['battles'], {})
        print('conglong parent25109 complete: quest25093/bits0 level1 experience828 '
              f"silver={self.store.state.wallets['bound_silver']} xiuwei={self.store.state.wallets['xiuwei']} "
              f"combat_targets=0 reconstructed_checkpoint={self.audit['harness']['progress_injection']}", flush=True)

    def test_checkpoint25093_completes_bolan_wuai_and_relogin(self):
        from jingmai_protocol import build_xiuwei_sync
        self.start_verified_school_checkpoint(25093)
        actor = self.role['actor_id']
        baseline = copy.deepcopy(self.store.state)
        quick = self.session.calendar.force_quick
        held, done = story.rows(self.store.state.story_opening, self.role['level'], quick.clock())
        self.assertIn(25109, done)
        self.assertNotIn(25111, done)
        self.assertIn(25093, {row.quest_id for row in held})
        self.assertEqual(self.store.state.story_opening['route'], 10)
        self.assertEqual(story.SCHOOL_TARGETS[25093], [dict(
            index=0, kind='QRT_NPC_TALK', target=20130055, second=0, instance=119,
            x=105396, y=152089, layer=0, level=20, name='灵境', avatar=20000536)])
        self.assertIsNone(story.EVENT_END.get(25093))
        self.assertIsNone(story.PUBLIC_EVENT_COMPLETION.get(25093))
        self.submit(25093, -1)
        npc = self.meet(119)
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.submit(25093, -1)
        packets = self.send(quest.NPC_TALK_REQ, struct.pack('>IQi', 25093, npc, 0))
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, packets))
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (25093, 1))
        self.assertEqual(story.REWARDS[25093],
                         dict(silver=1600000, experience=0, exp_max_level=105, goods=[], xiuwei=130000))
        packets = self.next_commit(25093, 25094)
        self.assertIn(build_xiuwei_sync(baseline.wallets['xiuwei'] + 130000), packets)
        self.assertEqual(self.store.state.wallets['bound_silver'], baseline.wallets['bound_silver'] + 1600000)
        self.assertEqual(self.store.state.wallets['xiuwei'], baseline.wallets['xiuwei'] + 130000)
        for field in ('items', 'equipped', 'actor_experience'):
            self.assertEqual(getattr(self.store.state, field), getattr(baseline, field))
        self.skill_checkpoint('cold_login_after_parent25093', self.cold_login())
        self.assertEqual(self.role['actor_id'], actor)
        self.assertEqual((self.role['level'], self.store.state.story_opening['quest'],
                          self.store.state.story_opening['bits']), (1, 25094, 0))
        held, done = story.rows(self.store.state.story_opening, self.role['level'],
                                self.session.calendar.force_quick.clock())
        self.assertIn(25093, done)
        self.assertIn(25094, {row.quest_id for row in held})
        self.assertEqual(self.audit['committed'], [25093])
        self.assertEqual(self.audit['battles'], {})
        print('conglong parent25093 complete: quest25094/bits0 level1 experience828 '
              f"silver={self.store.state.wallets['bound_silver']} xiuwei={self.store.state.wallets['xiuwei']} "
              f"combat_targets=0 reconstructed_checkpoint={self.audit['harness']['progress_injection']}", flush=True)

    def test_checkpoint25094_completes_dianzuo_cixin_and_relogin(self):
        from jingmai_protocol import build_xiuwei_sync
        self.start_verified_school_checkpoint(25094)
        actor = self.role['actor_id']
        baseline = copy.deepcopy(self.store.state)
        learned = decode_learn_all(self.session.active[0].learn_packet)
        quick = self.session.calendar.force_quick
        held, done = story.rows(self.store.state.story_opening, self.role['level'], quick.clock())
        self.assertIn(25093, done)
        self.assertNotIn(25111, done)
        self.assertIn(25094, {row.quest_id for row in held})
        self.assertEqual(self.store.state.story_opening['route'], 10)
        self.assertEqual(self.session.npcs.map_id, 10034)
        self.assertEqual(story.SCHOOL_TARGETS[25094], [dict(
            index=0, kind='QRT_NPC_TALK', target=20130230, second=0, instance=123,
            x=82603, y=172384, layer=0, level=20, name='一涯', avatar=20000806)])
        self.assertIsNone(story.EVENT_END.get(25094))
        self.assertIsNone(story.PUBLIC_EVENT_COMPLETION.get(25094))
        self.submit(25094, -1)
        npc = self.meet(123)
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.submit(25094, -1)
        packets = self.send(quest.NPC_TALK_REQ, struct.pack('>IQi', 25094, npc, 0))
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, packets))
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (25094, 1))
        self.assertEqual(story.REWARDS[25094],
                         dict(silver=1600000, experience=0, exp_max_level=105, goods=[], xiuwei=130000))
        packets = self.next_commit(25094, 25260)
        wallets = copy.deepcopy(baseline.wallets)
        wallets['bound_silver'] += 1600000
        wallets['xiuwei'] += 130000
        self.assertEqual(packets.count(build_xiuwei_sync(wallets['xiuwei'])), 1)
        self.assertEqual(self.store.state.wallets, wallets)
        for field in ('items', 'equipped', 'actor_experience'):
            self.assertEqual(getattr(self.store.state, field), getattr(baseline, field))
        self.skill_checkpoint('cold_login_after_parent25094', self.cold_login())
        self.assertEqual(self.role['actor_id'], actor)
        self.assertEqual(decode_learn_all(self.session.active[0].learn_packet), learned)
        self.assertEqual((self.role['level'], self.store.state.story_opening['quest'],
                          self.store.state.story_opening['bits']), (1, 25260, 0))
        self.assertEqual(self.store.state.story_opening['route'], 10)
        held, done = story.rows(self.store.state.story_opening, self.role['level'],
                                self.session.calendar.force_quick.clock())
        self.assertIn(25094, done)
        self.assertNotIn(25095, done)
        self.assertTrue({25095, 25260} <= {row.quest_id for row in held})
        after = copy.deepcopy(self.store.state)
        self.submit(25094, -1)
        self.assertEqual(self.store.state, after)
        self.assertEqual(self.audit['committed'], [25094])
        self.assertEqual(self.audit['battles'], {})
        print('conglong parent25094 complete: quest25260/bits0 level1 experience828 '
              f"silver={self.store.state.wallets['bound_silver']} xiuwei={self.store.state.wallets['xiuwei']} "
              f"combat_targets=0 reconstructed_checkpoint={self.audit['harness']['progress_injection']}", flush=True)

    def test_checkpoint25260_completes_parent25095_and_relogin(self):
        from jingmai_protocol import build_xiuwei_sync
        self.start_verified_school_checkpoint(25260)
        actor = self.role['actor_id']
        baseline = copy.deepcopy(self.store.state)
        learned = decode_learn_all(self.session.active[0].learn_packet)
        quick = self.session.calendar.force_quick
        held, done = story.rows(self.store.state.story_opening, self.role['level'], quick.clock())
        self.assertIn(25094, done)
        self.assertNotIn(25111, done)
        self.assertTrue({25095, 25260} <= {row.quest_id for row in held})
        self.assertEqual(story.SCHOOLS[10]['stages']['25095']['children'], [25260, 25261, 25262])
        self.assertEqual(story.SCHOOL_TARGETS[25095], [])
        self.submit(25095, -1)
        for qid, following, index, template, slot in (
                (25260, 25261, 0, 20130089, 101),
                (25261, 25262, 1, 20130098, 103),
                (25262, 25095, 2, 20130094, 102)):
            target, = story.SCHOOL_TARGETS[qid]
            self.assertEqual((target['kind'], target['index'], target['target'], target['instance']),
                             ('QRT_NPC_TALK', index, template, slot))
            self.assertIsNone(story.EVENT_END.get(qid))
            self.assertIsNone(story.PUBLIC_EVENT_COMPLETION.get(qid))
            self.submit(qid, -1)
            if qid == 25261:
                token = quick.story.transfer_token(self.store.state.story_opening)
                npc = self.meet(slot)
                before = copy.deepcopy(self.store.state)
                packets = self.send(quest.NPC_TALK_REQ, struct.pack('>IQi', qid, npc, index))
                self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op, packets))
                self.assertEqual(self.store.state, before)
                self.assertIn(0x3fd, map(fixture.op, quick.story.poll()))
                pending = copy.deepcopy(self.store.state.travel['pending'])
                self.assertEqual((pending['teleport_id'], pending['token']), (2013004, token))
                self.assertEqual(pending['costs'], {})
                self.assertEqual(self.send(0xd47, struct.pack('>III', 10038, 0, 0)), [])
                self.assertEqual(self.store.state.travel['pending'], pending)
                self.assertEqual(self.store.state.story_opening['bits'], 0)
                self.load(10034)
                self.assertIsNone(self.store.state.travel['pending'])
                self.assertEqual(self.store.state.travel['history'][token], 'complete')
                self.skill_checkpoint('cold_login_after_original_transfer2013004', self.cold_login())
                quick = self.session.calendar.force_quick
                self.assertEqual(self.store.state.travel['history'][token], 'complete')
                self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (qid, 0))
            npc = self.meet(slot)
            self.assertEqual(self.store.state.story_opening['bits'], 0)
            packets = self.send(quest.NPC_TALK_REQ, struct.pack('>IQi', qid, npc, index))
            self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, packets))
            self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (qid, 1))
            self.next_commit(qid, following)
            self.assertEqual(self.store.state.wallets, baseline.wallets)
        self.assertEqual(story.REWARDS[25095],
                         dict(silver=1600000, experience=0, exp_max_level=105, goods=[], xiuwei=130000))
        packets = self.next_commit(25095, 25265)
        wallets = copy.deepcopy(baseline.wallets)
        wallets['bound_silver'] += 1600000
        wallets['xiuwei'] += 130000
        self.assertEqual(packets.count(build_xiuwei_sync(wallets['xiuwei'])), 1)
        self.assertEqual(self.store.state.wallets, wallets)
        for field in ('items', 'equipped', 'actor_experience', 'powers'):
            self.assertEqual(getattr(self.store.state, field), getattr(baseline, field))
        self.skill_checkpoint('cold_login_after_parent25095', self.cold_login())
        self.assertEqual(self.role['actor_id'], actor)
        self.assertEqual(decode_learn_all(self.session.active[0].learn_packet), learned)
        self.assertEqual((self.role['level'], self.store.state.story_opening['quest'],
                          self.store.state.story_opening['bits']), (1, 25265, 0))
        self.assertEqual(self.store.state.story_opening['route'], 10)
        held, done = story.rows(self.store.state.story_opening, self.role['level'],
                                self.session.calendar.force_quick.clock())
        self.assertTrue({25260, 25261, 25262, 25095} <= set(done))
        self.assertNotIn(25096, done)
        self.assertTrue({25096, 25265} <= {row.quest_id for row in held})
        after = copy.deepcopy(self.store.state)
        for qid in (25260, 25261, 25262, 25095):
            self.submit(qid, -1)
            self.assertEqual(self.store.state, after)
        self.assertEqual(self.audit['committed'], [25260, 25261, 25262, 25095])
        self.assertEqual(self.audit['battles'], {})
        self.assertEqual(self.audit['player_death_packets'], [])
        print('conglong parent25095 complete: quest25265/bits0 level1 experience828 '
              f"silver={self.store.state.wallets['bound_silver']} xiuwei={self.store.state.wallets['xiuwei']} "
              f"combat_inputs=0 deaths=0 reconstructed_checkpoint={self.audit['harness']['progress_injection']}", flush=True)

    def test_checkpoint25265_completes_parent25096_and_snowbound_event(self):
        from jingmai_protocol import build_xiuwei_sync
        from story_places import SNOWBOUND_TEMPLE
        from story_snowbound_temple import SnowboundTemple
        self.start_verified_school_checkpoint(25265)
        actor = self.role['actor_id']
        baseline = copy.deepcopy(self.store.state)
        learned = decode_learn_all(self.session.active[0].learn_packet)
        self.assertEqual(story.SCHOOLS[10]['stages']['25096']['children'], [25265, 25266])
        self.submit(25096, -1)
        self.submit(25265, -1)
        target, = story.SCHOOL_TARGETS[25265]
        self.assertEqual((target['kind'], target['target'], target['instance']),
                         ('QRT_NPC_TALK', 20130231, 124))
        npc = self.meet(target['instance'])
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, self.send(
            quest.NPC_TALK_REQ, struct.pack('>IQi', 25265, npc, target['index']))))
        self.next_commit(25265, 25266)
        self.assertEqual(story.SCHOOL_TARGETS[25266],
                         [dict(index=1, kind='QRT_COMPLETE_EVENT', target=18527, second=0)])
        self.assertEqual((SNOWBOUND_TEMPLE.quest, SNOWBOUND_TEMPLE.plane,
                          SNOWBOUND_TEMPLE.event, SNOWBOUND_TEMPLE.done), (25266, 517227, 18527, 2))
        self.submit(25266, -1)
        for step, center, lines, duration in (
                (0, (105009, 118641), SnowboundTemple.approach, 17),
                (1, (63007, 94081), SnowboundTemple.assembly, 166)):
            guide = self.meet(121)
            self.assertNotIn(0x3fd, map(fixture.op, self.session.calendar.force_quick.story.poll()))
            self.assertIn(0x3fd, map(fixture.op, self.send(
                0x151a, struct.pack('>QiI', guide, 2013019004, 0))))
            packets = self.load(13827)
            dungeon = self.session.dungeon
            event = dungeon.school_event
            self.assertIsInstance(event, SnowboundTemple)
            self.assertEqual((event.step, dungeon.rows), (step, []))
            self.assertIn(event.cue(651435), packets)
            self.clock.now = event.intro_until - .001
            self.sample(*center)
            for _ in range(3):
                self.session.npcs.poll_replies()
            self.assertNotIn(event.cue(lines[0][1], self.session.npcs.points[str(lines[0][2])]['actor']
                            if lines[0][2] else 0), dungeon.poll_replies())
            self.assertFalse(event.lines)
            self.clock.now = event.intro_until
            self.sample(center[0] + 300, center[1])
            dungeon.poll_replies()
            self.assertFalse(event.lines)
            self.assertEqual(event.step, step)
            self.sample(*center)
            for _ in range(3):
                self.session.npcs.poll_replies()
            started = self.clock()
            packets = dungeon.poll_replies()
            expected = [event.cue(cue, self.session.npcs.points[str(slot)]['actor'] if slot else 0)
                        for _, cue, slot in lines]
            self.assertIn(expected[0], packets)
            while event.lines:
                self.clock.now = event.next_line
                packets += dungeon.poll_replies()
            self.assertEqual([packet for packet in packets if packet in expected], expected)
            self.assertEqual(event.next_line - started, duration)
            self.clock.now = event.next_line - .001
            dungeon.poll_replies()
            self.assertEqual(event.step, step)
            self.clock.now = event.next_line
            dungeon.poll_replies()
            self.assertEqual(event.step, step + 1)
            self.assertEqual(self.store.state.travel['instance']['phase'],
                             'complete' if step == 1 else 'active')
            self.assertEqual(PurchaseStore(self.store.path, self.store.actor, self.store.policies).state, self.store.state)
            if step == 0:
                packets = self.send(0x4e2f, struct.pack('>i', 0))
                self.assertIn(event.cue(648909), packets)
                self.assertIn(0x3fd, map(fixture.op, packets))
                self.load(10034)
                self.skill_checkpoint('cold_login_after_snowbound_approach', self.cold_login())
                self.assertEqual(self.store.state.powers, baseline.powers)
                self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (25266, 1))
                self.submit(25266, -1)
            else:
                self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
                self.load(10034)
        self.next_commit(25266, 25096)
        self.assertEqual(story.REWARDS[25096],
                         dict(silver=1600000, experience=0, exp_max_level=105, goods=[], xiuwei=130000))
        packets = self.next_commit(25096, 25098)
        wallets = copy.deepcopy(baseline.wallets)
        wallets['bound_silver'] += 1600000
        wallets['xiuwei'] += 130000
        self.assertEqual(packets.count(build_xiuwei_sync(wallets['xiuwei'])), 1)
        self.assertEqual(self.store.state.wallets, wallets)
        for field in ('items', 'equipped', 'actor_experience', 'powers'):
            self.assertEqual(getattr(self.store.state, field), getattr(baseline, field))
        powers = copy.deepcopy(self.store.state.powers)
        self.assertEqual(story.SCHOOL_TARGETS[25098],
                         [dict(index=0, kind='QRT_LEVEL_UP', target=100, second=0)])
        self.assertEqual((self.role['level'], self.store.state.actor_experience['level']), (1, 1))
        before = copy.deepcopy(self.store.state)
        for _ in range(2):
            self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op, self.submit(25098, -1)))
            self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op, self.session.calendar.force_quick.story.poll()))
            self.assertEqual(self.store.state, before)
        self.assertEqual(PurchaseStore(self.store.path, self.store.actor, self.store.policies).state, before)
        packets = self.cold_login()
        self.skill_checkpoint('cold_login_after_parent25096', packets)
        self.assertEqual(self.store.state.powers, powers)
        power_sync = next(p for p in packets if fixture.op(p) == 0xda3 and p[22] == 26)
        mask, count = struct.unpack_from('>IB', power_sync, 23)
        indices = [i for i in range(15) if mask & (1 << i)]
        self.assertEqual(count, len(indices))
        self.assertEqual({i: struct.unpack_from('>ii', power_sync, 28 + 8 * j)
                          for j, i in enumerate(indices) if i in powers}, powers)
        self.assertEqual(self.role['actor_id'], actor)
        self.assertEqual(decode_learn_all(self.session.active[0].learn_packet), learned)
        self.assertEqual((self.role['level'], self.store.state.story_opening['quest'],
                          self.store.state.story_opening['bits']), (1, 25098, 0))
        self.assertEqual(self.store.state.story_opening['route'], 10)
        held, done = story.rows(self.store.state.story_opening, self.role['level'],
                                self.session.calendar.force_quick.clock())
        self.assertTrue({25265, 25266, 25096} <= set(done))
        self.assertTrue({25098, 25099}.isdisjoint(done))
        self.assertIn(25098, {row.quest_id for row in held})
        before = copy.deepcopy(self.store.state)
        self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op, self.session.calendar.force_quick.story.poll()))
        for qid in (25265, 25266, 25096, 25098, 25098):
            self.assertNotIn(quest.EVENT_NOTIFY, map(fixture.op, self.submit(qid, -1)))
            self.assertEqual(self.store.state, before)
        self.assertEqual(PurchaseStore(self.store.path, self.store.actor, self.store.policies).state, before)
        self.assertEqual(self.audit['committed'], [25265, 25266, 25096])
        self.assertEqual(self.audit['battles'], {})
        self.assertEqual(self.audit['player_death_packets'], [])
        print('conglong parent25096 complete: quest25098/bits0 level1 experience828 '
              f"silver={self.store.state.wallets['bound_silver']} xiuwei={self.store.state.wallets['xiuwei']} "
              f"powers={self.store.state.powers} combat_inputs=0 deaths=0 "
              f"reconstructed_checkpoint={self.audit['harness']['progress_injection']} "
              'level100_gate_rejected_twice_before_and_after_cold_login=True', flush=True)

    def continue_conglong_school(self):
        from identity_fishing_waters import catalog
        from intro_protocol import build_generic_event
        from story_places import TOURS
        quick = self.session.calendar.force_quick
        if self.session.npcs.map_id == 10001:
            self.assertEqual(self.store.state.story_opening['quest'], 26000)
            self.assertIn(0x3fd, map(fixture.op, quick.story.poll()))
            self.assertEqual(self.store.state.travel['pending']['teleport_id'], 1038)
            self.load(10038)
        for qid, following in ((26000, 27), (27, 26001), (26001, 26002),
                               (26002, 26003), (26003, 26004), (26004, 26005)):
            if self.store.state.story_opening['quest'] != qid:
                continue
            for target in story.SCHOOL_TARGETS[qid]:
                self.submit(qid, -1)
                if target['kind'] == 'QRT_ENTER_AREA':
                    self.sample(target['x'], target['y'], layer=1)
                    quick.story.poll()
                    self.assertEqual(self.store.state.story_opening['bits'], 0)
                    self.sample(target['x'], target['y'], layer=target['layer'])
                    packets = quick.story.poll()
                else:
                    self.assertEqual(target['kind'], 'QRT_NPC_TALK')
                    actor = self.meet(target['instance'])
                    packets = self.send(quest.NPC_TALK_REQ,
                                        struct.pack('>IQi', qid, actor, target['index']))
                self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, packets))
            self.next_commit(qid, following)
        self.skill_checkpoint('cold_login_before_18586', self.cold_login())
        quick = self.session.calendar.force_quick
        self.assertEqual(self.store.state.story_opening['quest'], 26005)
        tour = TOURS[13886]
        gate, = catalog().regions(tour.world, tour.area)
        self.sample(gate['x'], gate['y'], layer=1)
        quick.story.poll()
        self.assertIsNone(self.store.state.travel['pending'])
        self.sample(gate['x'], gate['y'])
        self.assertIn(0x3fd, map(fixture.op, quick.story.poll()))
        packets = self.load(13886)
        self.assertEqual([p for p in packets if fixture.op(p) == 0x138d],
                         [build_generic_event(0, 18586, cue) for cue in tour.start])
        dungeon = self.session.dungeon
        self.assertEqual(dungeon.rows, [])
        started = dungeon.reference_run_started
        before = copy.deepcopy(self.store.state)
        self.clock.now = started + tour.duration - .01
        self.assertEqual(dungeon.poll_replies(), [])
        self.submit(26005, -1)
        self.clock.now = started + tour.duration
        packets = dungeon.poll_replies()
        self.assertEqual(packets, [build_generic_event(0, 18586, cue) for cue in tour.finish])
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        deadline = dungeon.tour_finish_at
        self.clock.now = deadline - .01
        self.assertEqual(dungeon.poll_replies(), [])
        self.submit(26005, -1)
        saved_bytes = self.store.path.read_bytes()
        self.clock.now = deadline
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('18586 replacement failure')):
            with self.assertRaisesRegex(OSError, '18586 replacement failure'):
                dungeon.poll_replies()
        self.assertEqual(self.store.path.read_bytes(), saved_bytes)
        self.assertEqual(self.store.state, before)
        self.assertEqual(dungeon.tour_finish_at, deadline)
        self.assertEqual(PurchaseStore(self.store.path, self.store.actor, self.store.policies).state, before)
        packets = dungeon.poll_replies()
        self.assertIn(0x3fd, map(fixture.op, packets))
        self.assertEqual([p for p in packets if fixture.op(p) == 0x138d],
                         [build_generic_event(0, 18586, cue) for cue in tour.stop])
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        self.load(10038)
        self.next_commit(26005, 2601)
        self.finish_conglong_parent()

    def finish_conglong_parent(self):
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (2601, 0))
        for template in (10610070, 10517320, 10517300):
            items = [item for item in self.store.state.items if item.template_id == template]
            self.assertEqual(sum(item.count for item in items), 1)
            self.assertTrue(all(item.flags == 1 for item in items))
        self.submit(26005, -1)
        self.skill_checkpoint('cold_login_after_18586', self.cold_login())
        self.next_commit(2601, 25331)
        self.skill_checkpoint('cold_login_after_2601', self.cold_login())
        self.verify_conglong_completion()

    def verify_conglong_completion(self):
        from story_places import TOURS
        tour = TOURS[13886]
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (25331, 0))
        status = story.quest_status(self.store.state.story_opening, self.role['level'],
                                   self.session.calendar.force_quick.clock())
        self.assertIn(2601, status['committed'])
        self.assertNotIn(2622, status['accepted'] | status['committed'])
        saved_bytes = self.store.path.read_bytes()
        self.assertIsNone(self.send(quest.COMMIT_REQ, struct.pack('>IBI', 2622, 0, 0)))
        self.assertEqual(self.store.path.read_bytes(), saved_bytes)
        self.audit['original_event_18586_success_verified'] = True
        self.audit['school_stage'] = dict(quest=25331, bits=0, tour=18586,
            natural_duration=tour.duration, finish_delay=tour.finish_delay,
            failed_replace_kept_deadline=True, immediate_retry=True,
            conditional2622='标准预授11117001，缺技条件为假；未删技能制造入口')
        print('conglong school stage reached:', self.audit['school_stage'], flush=True)

    def test_fresh_dialogue_reward_skill_handoff_and_first_real_battle(self):
        self.role = self.fx.create(10)
        self.assertEqual((self.role['level'], self.role['map_id']), (1, 10001))
        packets = self.select() + self.load(10001)
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (31, 0))
        self.assertFalse(self.store.state.story_opening['receipt'])
        held, completed = story.rows(self.store.state.story_opening, self.role['level'], self.clock())
        self.assertEqual({row.quest_id for row in held}, {1, 31})
        self.assertFalse(completed)
        self.audit['initial'] = dict(level=self.role['level'],
            story=copy.deepcopy(self.store.state.story_opening), powers=copy.deepcopy(self.store.state.powers),
            equipment=[item.template_id for item in self.store.state.equipped])
        self.skill_checkpoint('created_selected_loaded', packets)
        for qid in (31, 32, 2):
            self.submit(qid, -1)
        for qid, index, slot in ((31, 0, 927), (32, 1, 136), (32, 2, 143)):
            self.assertEqual(self.store.state.story_opening['quest'], qid)
            actor = self.meet(slot)
            talked = self.send(quest.NPC_TALK_REQ, struct.pack('>IQi', qid, actor, index))
            self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, talked))
            if slot == 136:
                self.submit(32, -1)
            else:
                self.submit(qid)
        silver = self.store.state.wallets.get('bound_silver', 0)
        item_count = sum(i.template_id == 6006001 for i in self.store.state.items)
        packets = self.submit(1)
        self.assertEqual(self.store.state.story_opening['quest'], 2)
        self.assertEqual(self.store.state.actor_experience, dict(level=1, current=15, extra=0, extra_ratio=0))
        self.assertEqual(self.store.state.wallets['bound_silver'], silver + 20)
        self.assertEqual(sum(i.template_id == 6006001 for i in self.store.state.items), item_count + 1)
        self.skill_checkpoint('parent1_reward_handoff', packets)
        self.submit(1, -1)
        self.submit(2, -1)
        self.skill_checkpoint('cold_login_before_private_map', self.cold_login())
        self.submit(1, -1)
        self.submit(2, -1)
        self.audit['reward_once'] = dict(quest=1, silver_delta=20, experience=15, item=6006001,
                                        count_delta=1, repeat_before_and_after_cold_login_rejected=True)
        guide = self.meet(117)
        stale_sample = dict(self.terrain.context, kind='npc_player_sample',
            position=[0, 0, 500, 0], physical_position=[0, 0, 1000], z_factor=2)
        entered = self.send(0x151a, struct.pack('>QiI', guide, 1010100701, 0))
        self.assertIn(0x3fd, map(fixture.op, entered))
        self.load(10042)
        self.assertFalse(self.terrain.receive(stale_sample))
        dungeon = self.session.dungeon
        self.assertTrue(dungeon.active())
        self.assertEqual((dungeon.context['map_id'], dungeon.context['plane_id'], dungeon.index), (10042, 10101, 0))
        self.assertEqual(len(dungeon.rows), 39)
        dungeon.rng.seed(1)
        self.assertEqual(dungeon.context['dead'], [])
        unchanged = copy.deepcopy(self.store.state.story_opening)
        self.clock.now += 120
        dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening, unchanged)
        self.assertEqual(dungeon.context['phase'], 'active')
        self.submit(2, -1)
        row = dungeon.rows[0]
        point = row['position']
        self.sample(point['x'] - 40, point['y'], layer=point['layer'])
        for _ in range(3):
            dungeon.poll_replies()
        self.assertEqual({unit['row']['boss_id'] for unit in dungeon.dungeon_units.values()}, set(range(1, 25)))
        node = dungeon.dungeon_units[actor_id(dungeon.instance, row['boss_id'])]
        self.assertIsNotNone(node)
        self.assertEqual(node['row']['boss_id'], row['boss_id'])
        self.assertEqual(node['hp'], (row['max_hp'], row['max_hp']))
        skills = self.session.active[0]
        baseline = copy.deepcopy(self.store.state)
        observed = self.audit['first_battle'] = dict(map=10042, plane=10101,
            row=copy.deepcopy(row), basic_root=ROOTS[10], initial_hp=node['hp'][0],
            starting_player_hp=list(baseline.powers[0]), requests=0, max_requests=16)
        for attack in range(16):
            physical, _ = position(node, self.clock())
            self.sample(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
            self.combat_packets(self.session.handle_request(0x172, combat_fixture.request(
                ROOTS[10], 1000 + attack, node['actor'], actor=self.role['actor_id'])))
            observed['requests'] += 1
            for _ in range(14):
                self.clock.now += .1
                physical, _ = position(node, self.clock())
                self.sample(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
                self.combat_packets(self.session.poll_replies())
                if node['hp'][0] == 0 or self.store.state.powers[0][0] == 0:
                    break
            if node['hp'][0] == 0 or self.store.state.powers[0][0] == 0:
                break
        observed.update(remaining_hp=node['hp'][0], final_player_hp=list(self.store.state.powers[0]),
            credited_dead=list(dungeon.context['dead']), last_cast_result=repr(skills.entry_skills.last_result),
            original_event_complete=dungeon.context['phase'] == 'complete')
        self.assertLess(node['hp'][0], observed['initial_hp'], observed)
        self.assertEqual(dungeon.context['hp'][str(node['actor'])][0], node['hp'][0])
        self.assertEqual(node['actor'] in dungeon.context['dead'], node['hp'][0] == 0)
        self.assertEqual(self.store.state.story_opening, baseline.story_opening)
        self.assertEqual(self.store.state.wallets, baseline.wallets)
        self.assertEqual(self.store.state.actor_experience, baseline.actor_experience)
        self.assertEqual(self.role['level'], 1)
        self.assertFalse(observed['original_event_complete'])
        self.submit(2, -1)
        self.skill_checkpoint('cold_login_after_first_battle_resumes', self.cold_login(exit_instance=False))
        self.submit(1, -1)
        self.submit(2, -1)
        dungeon = self.session.dungeon
        self.assertEqual(dungeon.context['dead'], observed['credited_dead'])
        self.assertEqual(dungeon.context['hp'][str(node['actor'])][0], observed['remaining_hp'])
        self.finish_battle()
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        self.audit['full_bamboo_completion_verified'] = True
        print('fresh conglong bamboo:', json.dumps(self.audit['battles'][10042], ensure_ascii=False), flush=True)
        self.submit(2, -1)
        self.clock.now += 4
        self.combat_packets(dungeon.poll_replies())
        self.assertIsNotNone(dungeon.return_at)
        self.clock.now = dungeon.return_at
        returning = dungeon.poll_replies()
        self.assertNotIn(0x533, map(fixture.op, returning))
        self.assertIn(0x3fd, map(fixture.op, returning))
        pending = copy.deepcopy(self.store.state.travel['pending'])
        self.assertEqual(pending['scope'], 'instance_exit')
        self.assertEqual(self.send(0xd47, struct.pack('>III', 10042, 0, 0)), [])
        self.assertEqual(self.store.state.travel['pending'], pending)
        self.load(10001)
        self.assertIsNone(self.store.state.travel['instance'])
        self.reward_checkpoint(2, 50)
        self.assertEqual(self.store.state.story_opening['quest'], 3)
        self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == 2002009), 5)
        self.skill_checkpoint('cold_login_after_bamboo_reward', self.cold_login())
        self.submit(2, -1)
        self.submit(3, -1)
        actor = self.meet(146)
        talked = self.send(quest.NPC_TALK_REQ, struct.pack('>IQi', 3, actor, 0))
        self.assertIn(quest.EVENT_NOTIFY, map(fixture.op, talked))
        self.reward_checkpoint(3, 100)
        self.assertEqual(self.store.state.story_opening['quest'], 4)
        weapon, = [item for item in self.store.state.items if item.template_id == 7201002]
        self.assertEqual(weapon.flags, 0)
        self.assertIn(2104001, self.session.active[0].groups)
        self.submit(4, -1)
        self.sample(270300, 329300)
        entered = self.session.calendar.force_quick.story.poll()
        self.assertIn(0x3fd, map(fixture.op, entered))
        self.load(10041)
        dungeon = self.session.dungeon
        self.assertEqual((dungeon.context['map_id'], dungeon.context['plane_id']), (10041, 10100))
        self.assertEqual(len(dungeon.rows), 26)
        self.meet(238)
        dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        self.finish_battle()
        self.assertEqual(self.store.state.story_opening['bits'], 2)
        self.submit(4, -1)
        self.skill_checkpoint('cold_login_after_water_combat', self.cold_login(exit_instance=False))
        dungeon = self.session.dungeon
        self.meet(237)
        dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 3)
        for x, y, layer in ((287904, 309970, 1), (289905, 309970, 0), (287949, 318528, 0)):
            self.sample(x, y, layer=layer)
            self.assertEqual(dungeon.poll_replies(), [])
            self.assertEqual(self.store.state.story_opening['bits'], 3)
        self.sample(289904, 311970)
        self.assertTrue(dungeon.poll_replies())
        self.assertEqual(self.store.state.story_opening['bits'], 4)
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.load(10001)
        self.assertIsNone(self.store.state.travel['instance'])
        self.reward_checkpoint(4, 170)
        self.assertEqual(self.store.state.story_opening['quest'], 17)
        self.assertEqual(len([item for item in self.store.state.items if item.template_id == 6005001]), 1)
        self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == 2002013), 5)
        self.skill_checkpoint('cold_login_after_water_reward', self.cold_login())
        for qid in (1, 2, 3, 4, 17):
            self.submit(qid, -1)
        held, completed = story.rows(self.store.state.story_opening, self.session.role['level'], self.clock())
        self.assertTrue({31, 32, 1, 2, 3, 4} <= set(completed))
        self.assertEqual({row.quest_id for row in held}, {6, 17})
        self.audit['shortest_uncovered_segment'] = dict(quest=17, bits=0,
            next='公共17及其后续；从龙2601/2622与18586尚未由本次fresh到达',
            school_return_2601_and_event18586_fresh_verified=False,
            lock_policy='只由原目标战斗事务、NPC交谈、区域目标及正常返图推进；未注入原服成功回调')
        print('fresh conglong chain:', json.dumps(dict(
            committed=self.audit['committed'], battles=self.audit['battles'],
            death_packets={mid:len(actors) for mid, actors in self.audit['death_packets'].items()},
            final_quest=self.store.state.story_opening, experience=self.store.state.actor_experience,
            original_server_callback_verified=False), ensure_ascii=False), flush=True)
        print('fresh conglong:', json.dumps(observed, ensure_ascii=False), flush=True)


    def test_fresh_role_local_offline_continuous_to25098_level100_boundary(self):
        # 同一正式新角色/Store；10200仅验证既有离线自然返程，不声称恢复原成功图。
        from actor_experience_rewards import validate_journals
        from story_opening import reward_tokens, story_path

        began = time.perf_counter()
        root = self.fx.root
        shutil.copyfile(ROOT / 'offline_world_mob_rules.json', root / 'offline_world_mob_rules.json')
        self.close_session()
        self.open_session()
        prior_actors = {role['actor_id'] for role in self.session.roles.roles}
        epoch = time.time() - self.clock()
        selected = self.select
        cold = self.cold_login
        origin = []
        audit = self.audit
        audit.update(source_kind='fresh_local_offline_reconstruction', state_reconstructions=0,
                     original_server10200_success_verified=False, stages=[])

        def select_current():
            packets = selected()
            calendar = self.session.calendar
            for owner in (calendar.daily, calendar.weekly, calendar.force,
                          calendar.activity, calendar.force_quick):
                owner.clock = lambda: epoch + self.clock()
            identity = (self.role['actor_id'], self.store.path)
            if origin:
                self.assertEqual(identity, origin[0])
            else:
                origin.append(identity)
                self.assertNotIn(identity[0], prior_actors)
            self.assertEqual({role['actor_id'] for role in self.session.roles.roles},
                             prior_actors | {identity[0]})
            return packets

        def cold_current(*, exit_instance=True):
            before = copy.deepcopy(self.store.state)
            before.items.sort(key=lambda item: item.position)
            attributes = copy.deepcopy((self.session.profile['primary'], self.session.profile['fight']))
            learned = decode_learn_all(self.session.active[0].learn_packet)
            packets = cold(exit_instance=exit_instance)
            if before.travel['instance'] is not None:
                self.assertFalse(exit_instance)
                self.assertNotEqual(before.travel['instance']['session'], self.session.session_nonce)
                # Travel.__init__正式重连只更换实例所有者nonce；其他State字段保持。
                before.travel['instance']['session'] = self.session.session_nonce
            self.assertEqual(self.store.state, before)
            self.assertEqual((self.session.profile['primary'], self.session.profile['fight']), attributes)
            self.assertEqual(decode_learn_all(self.session.active[0].learn_packet), learned)
            self.assertEqual((self.session.role['actor_id'], self.store.path), origin[0])
            live = self.session.active[1].bag.effect_handler.powers
            for index, pair in before.powers.items():
                self.assertEqual(live[index], pair)
            return packets

        def verify_entry(checkpoint):
            # 只核对本角色正式提交后的当前入口，绝不进入旧检查点重建实现。
            self.assertEqual((self.session.role['actor_id'], self.store.path), origin[0])
            self.assertEqual((self.store.state.story_opening['quest'],
                              self.store.state.story_opening['bits']), (checkpoint, 0))
            self.assertEqual(self.store.state.actor_experience,
                             dict(level=1, current=828, extra=0, extra_ratio=0))
            self.assertIsNone(self.store.state.travel['pending'])
            self.assertIsNone(self.store.state.travel['instance'])
            self.assertFalse(self.audit['harness']['progress_injection'])
            self.assertEqual(PurchaseStore(self.store.path, self.store.actor, self.store.policies).state,
                             self.store.state)

        with (
            patch.object(self, 'select', side_effect=select_current),
            patch.object(self, 'cold_login', side_effect=cold_current),
            patch.object(self, 'start_verified_school_checkpoint', side_effect=verify_entry),
        ):
            self.test_fresh_dialogue_reward_skill_handoff_and_first_real_battle()
            self.continue_public_to_school()
            self.continue_conglong_school()
            methods = (
                'test_checkpoint25331_completes_parent25109_and_rewards',
                'test_checkpoint25093_completes_bolan_wuai_and_relogin',
                'test_checkpoint25094_completes_dianzuo_cixin_and_relogin',
                'test_checkpoint25260_completes_parent25095_and_relogin',
                'test_checkpoint25265_completes_parent25096_and_snowbound_event')
            for name in methods:
                started = time.perf_counter()
                stage = dict(audit, committed=[], battles={}, player_death_packets=[])
                with patch.object(self, 'audit', stage):
                    getattr(self, name)()
                audit['committed'].extend(stage['committed'])
                audit['stages'].append(dict(method=name, committed=stage['committed'],
                    elapsed=round(time.perf_counter() - started, 3)))
                print('conglong continuous offline stage:', audit['stages'][-1], flush=True)
            route = story_path(25098, 10)
            self.assertEqual(audit['committed'], list(route[:route.index(25098)]))
            self.assertEqual((self.role['level'], self.session.npcs.map_id,
                              self.store.state.story_opening['quest'],
                              self.store.state.story_opening['bits']), (1, 10034, 25098, 0))
            self.assertEqual(self.store.state.actor_experience,
                             dict(level=1, current=828, extra=0, extra_ratio=0))
            self.assertEqual(self.store.state.wallets['bound_silver'], 9000940)
            self.assertEqual(self.store.state.wallets['xiuwei'], 650000)
            self.assertEqual(len(reward_tokens(self.store.state.story_opening)),
                             sum(qid in story.PAID for qid in audit['committed']))
            validate_journals(self.store.state, self.role['actor_id'])
            self.assertFalse(self.store.state.gm_history)
            self.cold_login()
            final = copy.deepcopy(self.store.state)
            final.items.sort(key=lambda item: item.position)
            self.assertEqual(PurchaseStore(self.store.path, self.store.actor, self.store.policies).state, final)
            saved = self.store.path.read_bytes()
            for qid in (*audit['committed'], 25098):
                self.submit(qid, -1)
                self.assertEqual(self.store.path.read_bytes(), saved)
            held, done = story.rows(final.story_opening, self.role['level'],
                                    self.session.calendar.force_quick.clock())
            self.assertTrue(set(audit['committed']) <= set(done))
            self.assertTrue({25098, 25099}.isdisjoint(done))
            self.assertIn(25098, {row.quest_id for row in held})
            self.assertFalse(audit['harness']['progress_injection'])
            print('conglong fresh continuous offline final:', json.dumps(dict(
                source_kind=audit['source_kind'], actor=self.role['actor_id'], created_roles=1,
                state_reconstructions=0, quest=25098, bits=0, map=10034,
                committed=audit['committed'], stages=audit['stages'],
                casts=audit['first_battle']['requests'] + audit['public19']['casts']
                      + sum(battle['casts'] for battle in audit['battles'].values()),
                defeated=sum(len(actors) for actors in audit['death_packets'].values())
                         + len(audit['public19']['deaths']),
                player_deaths=len(audit['player_death_packets']),
                verified_revives=sum(len(battle['player_deaths']) for battle in audit['battles'].values()),
                battles=audit['battles'],
                experience=final.actor_experience, wallets=final.wallets, powers=final.powers,
                reward_receipts=len(reward_tokens(final.story_opening)),
                cold_store_session_all_state=True, live_powers_equal=True,
                original_server10200_success_verified=False,
                event10200_transition='existing_production187101_six_second_return_and_formal_submit',
                level100_boundary_preserved=True, elapsed=round(time.perf_counter() - began, 3)),
                ensure_ascii=False), flush=True)
        self.doCleanups()
        self.assertFalse(root.exists())
        self.assertIsNone(self.session)
        self.assertEqual(self.sockets, [])
        print('conglong continuous offline TemporaryDirectory and sockets cleaned', flush=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['--write-audit']:
        previous = json.loads(OUTPUT.read_text('utf8')) if OUTPUT.exists() else None
        result = unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(ConglongFreshChainTests))
        report = ConglongFreshChainTests.audit
        report['prior_attempts'] = ([] if previous is None else [
            *previous.get('prior_attempts', []), dict(audited_at=previous['audited_at'],
                validation=previous['validation'])])
        report['fixture_corrections'] = [
            '首轮夹具混用单调时间/日历时间；日历保留正式wall clock，场景单调时钟在D47时向前对齐。',
            '6006001是EquipmentItem，每条为一件；按条数核对，不读取不存在的count字段。']
        report['validation'] = dict(command=COMMAND, testcase='ConglongFreshChainTests',
            tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
            passed=result.wasSuccessful(), failure_details=[text for _, text in result.failures],
            error_details=[text for _, text in result.errors])
        report['input_sha256_after'] = snapshots()
        report['observed_external_input_changes'] = [name for name in INPUTS
            if report['input_sha256_before'][name] != report['input_sha256_after'][name]]
        with OUTPUT.open('w', encoding='utf8', newline='\n') as file:
            file.write(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        print('audit:', OUTPUT)
        raise SystemExit(0 if result.wasSuccessful() else 1)
    unittest.main()
