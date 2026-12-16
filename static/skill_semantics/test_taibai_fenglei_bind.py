"""风雷 161070 首帧定身。施放方随穿行，受方随实际命中各自提交。"""
import struct
import unittest
from unittest.mock import patch

import native_taibai_mechanics as tb
from native_buff_protocol import build_buff_add
from native_zhenwu_visual_resources import npc_shangshan_move_until, npc_shangshan_cast_until
from static.skill_semantics import test_taibai_contact_floor as floor
from static.skill_semantics import test_taibai_contact_shared as shared
from static.skill_semantics import test_player_combat_taibai_fenglei as player
from static.world_mobs.test_world_mob_runtime import request


def binding(state, actor):
    return state['buffs'].get(str(actor), {}).get('1002')


def walk(owner):
    before = owner.call(lambda: tuple(owner.c.movement.position))
    requested = (before[0]+25, *before[1:])
    owner.request(0xc, struct.pack('>iiiB', *requested))
    return owner.call(lambda: tuple(owner.c.movement.position))[0] - before[0]


class NpcBindTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        floor.TaibaiContactFloorTests.setUpClass()
        cls.profiles = floor.TaibaiContactFloorTests.profiles

    ready = floor.TaibaiContactFloorTests.ready
    cast = floor.TaibaiContactFloorTests.cast
    pump = floor.TaibaiContactFloorTests.pump
    contact = floor.TaibaiContactFloorTests.contact

    def test_fenglei_at_floor_only_stops_target_movement_on_contact(self):
        for miss, armor in ((False, False), (True, False), (False, True)):
            with self.subTest(miss=miss, armor=armor):
                f, e = self.ready(miss=miss)
                node = f.r.boss
                node['superarmor'] = armor
                node['dingli'] = (0, 100000)
                self.cast(f, e, tb.FENGLEI, 7911)
                self.assertIsNone(binding(e.state, e.actor))
                start = f.clock()
                self.pump(f, .05)
                self.contact(f, landed=not miss)
                self.assertAlmostEqual(binding(e.state, e.actor)['until'], start+.6)
                enemy = binding(e.state, node['actor'])
                if miss or armor:
                    self.assertIsNone(enemy)
                    self.assertLessEqual(npc_shangshan_move_until(node), start)
                else:
                    self.assertEqual(enemy['source'], e.actor)
                    self.assertAlmostEqual(enemy['until'], start+1)
                    self.assertAlmostEqual(npc_shangshan_move_until(node), start+1)
                self.assertLessEqual(npc_shangshan_cast_until(node), start)
                self.assertFalse(e.controlled(node['actor']))
                self.doCleanups()

    def test_boss_can_attack_and_resumes_chase_at_one_second(self):
        f, e = self.ready()
        node = f.r.boss
        node['dingli'] = (0, 100000)
        x, y, z, layer = f.f.terrain.point
        far = (x+3000, y, z, layer)
        self.cast(f, e, tb.FENGLEI, 7918)
        start = f.clock()
        self.pump(f, .05)
        self.assertAlmostEqual(npc_shangshan_move_until(node), start+1)
        self.assertTrue(f.r._attack(tuple(f.f.terrain.point)))
        f.clock.now = start+.999
        f.r._walk(node, far, e, f.clock())
        self.assertIsNone(f.r.pending_height)
        f.clock.now = start+1
        f.r._walk(node, far, e, f.clock())
        self.assertEqual(f.r.pending_height['kind'], 'move')

    def test_wuqu_bind_and_suppression_keep_separate_deadlines_after_retry(self):
        f, e = self.ready((16107100,))
        node = f.r.boss
        actor = node['actor']
        node['dingli'] = (0, 100000)
        self.cast(f, e, tb.FENGLEI, 7912)
        with patch.object(f.store, '_commit', side_effect=OSError('风雷主击保存失败')):
            self.pump(f, .1)
        self.assertIsNone(binding(e.state, e.actor))
        self.assertIsNone(binding(e.state, actor))
        self.assertFalse(e.controlled(actor))
        error, = [row for kind, row in f.events if kind == 'career_description_phase_exception']
        self.assertTrue(error['retry'] and error['store_unchanged'])
        f.clock.advance(.21)
        save = f.store._commit
        times = []

        def slow(draft):
            save(draft)
            f.clock.advance(1.25)
            times.append(f.clock())

        with patch.object(f.store, '_commit', side_effect=slow):
            self.pump(f, .05)
        installed, = times
        self.assertAlmostEqual(binding(e.state, e.actor)['until'], installed+.6)
        self.assertAlmostEqual(binding(e.state, actor)['until'], installed+1)
        self.assertAlmostEqual(e.state['status']['career_controls'][str(actor)]['until'], installed+2)
        f.clock.now = installed+1.999
        self.assertTrue(e.controlled(actor))
        f.clock.now = installed+2
        self.assertFalse(e.controlled(actor))


class SharedBindTests(unittest.TestCase):
    def exercise(self, armor):
        game = shared.SharedTaibaiContactTests()
        self.addCleanup(game.doCleanups)
        game.setUp()
        actor = game.ready_floor()

        def broken():
            r = game.a.c.dungeon
            r.boss['dingli'] = (0, 100000)
            r.shared_npc.publish()

        game.a.call(broken)
        game.flush(2)
        raw = game.prepare_skill_hit(tb.FENGLEI, 7913)
        job = game.a.call(lambda: game.a.c.shared_npc.encounter.combat_active)
        offsets = {o: len(game.sent[o.e.actor]) for o in (game.a, game.b)}
        save = game.a.store._commit

        def commit(draft):
            save(draft)
            if job['status'] == 'target_committing':
                game.now += 1.25
                if armor:
                    game.a.c.dungeon.boss['superarmor'] = True

        with patch.object(game.a.store, '_commit', side_effect=commit):
            game.record(game.a, game.a.pump())
        self.assertEqual(job['status'], 'committed')
        impact = job['target_committed_at']
        game.now += .15
        game.flush(4)
        self.assertEqual(job['status'], 'settled')
        state = game.b.dungeon_state()['entry']
        own = binding(state, game.b.e.actor)
        self.assertAlmostEqual(own['until'], game.now+.6)
        node = game.a.dungeon_state()['boss']
        enemy = binding(state, actor)
        self.assertFalse(game.b.call(lambda: game.b.e.controlled(actor)))
        if armor:
            self.assertIsNone(enemy)
            self.assertLessEqual(npc_shangshan_move_until(node), impact)
        else:
            self.assertAlmostEqual(enemy['until'], impact+1)
            self.assertAlmostEqual(npc_shangshan_move_until(node), impact+1)
            self.assertLessEqual(npc_shangshan_cast_until(node), impact)
        game.record(game.b, game.b.dispatch(raw))
        game.flush(3)
        for o, offset in offsets.items():
            packets = [p for p in game.sent[o.e.actor][offset:] if int.from_bytes(p[4:8],'big') == 0x161
                       and int.from_bytes(p[12:20],'big') == actor and int.from_bytes(p[24:28],'big') == 1002]
            self.assertEqual(len(packets), int(not armor))
        self.assertEqual(binding(game.b.dungeon_state()['entry'], game.b.e.actor), own)

    def test_shared_binding_uses_receiver_deadline_before_caster_ack(self):
        self.exercise(False)

    def test_shared_armor_gained_at_store_rejects_target_binding_only(self):
        self.exercise(True)


class PlayerBindTests(unittest.TestCase):
    ready = player.FengleiPlayerTests.ready
    dispatch = player.FengleiPlayerTests.dispatch

    def test_duel_each_binding_stops_only_movement_until_exact_deadline(self):
        x = self.ready(group=None, distance=450, dingli=100000)
        start = x.now
        raw = self.dispatch(x, 7914)
        x.flush(6)
        x.a.dispatch(raw)
        x.flush(3)
        for owner, ms in ((x.a, 600), (x.b, 1000)):
            row = binding(owner.state()['entry'], owner.e.actor)
            self.assertEqual(row['career_effect_source'], tb.FENGLEI)
            self.assertAlmostEqual(row['until'], start+ms/1000)
            packet = build_buff_add(owner.e.actor, 1002, x.a.e.actor, row['serial'], ms, statuses=((12,1),))
            self.assertEqual(x.sent[owner.e.actor].count(packet), 1)
            self.assertFalse(owner.call(lambda: owner.e.controlled(owner.e.actor)))
            x.now = start+(ms-1)/1000
            self.assertEqual(walk(owner), 0)
            x.now = start+ms/1000
            self.assertEqual(walk(owner), 25)

    def test_duel_binding_allows_normal_skill_during_first_second(self):
        x = self.ready(group=None, distance=450, dingli=100000, defender=1)
        self.dispatch(x, 7915)
        x.flush(6)
        self.assertEqual(walk(x.b), 0)
        x.b.dispatch(request(tb.WUHEN, 7916, 0, actor=x.b.e.actor, direction=0.))
        result = x.b.call(lambda: x.b.e.last_result)
        self.assertTrue(result['accepted'], result)
        self.assertEqual((result['spell'], result['flow']), (tb.WUHEN, 7916))

    def test_duel_accepted_hit_after_store_retry_binds_once(self):
        x = self.ready(group=None, distance=450, dingli=100000)
        with patch.object(x.b.store, '_commit', side_effect=OSError('切磋风雷主击未保存')):
            raw = self.dispatch(x, 7917)
            x.flush(3)
            for owner in (x.a, x.b):
                self.assertIsNone(binding(owner.state()['entry'], owner.e.actor))
        x.now += .25
        x.flush(6)
        source = binding(x.a.state()['entry'], x.a.e.actor)
        target = binding(x.b.state()['entry'], x.b.e.actor)
        self.assertAlmostEqual(target['until'], x.now+1)
        self.assertAlmostEqual(source['until'], x.now+.6)
        x.now += .05
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual(binding(x.a.state()['entry'], x.a.e.actor), source)
        self.assertEqual(binding(x.b.state()['entry'], x.b.e.actor), target)
