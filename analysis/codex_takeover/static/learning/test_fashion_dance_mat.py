"""欲舞的原落点约束、舞毯生成和到期清理。"""
import copy
import math
import struct
import unittest
from unittest.mock import patch

from cooldown_protocol import CooldownRow, decode_cooldown
from fashion_dance_mat import OFFER_BUFF, ROOT, START
from fashion_multi_interact import CLOSE_SYNC, INFO_SYNC
from fashion_multi_performance import DANCE_RIGHT_BUTTONS
from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave
from skill_protocol import build_cast_visual_probe
import test_fashion_panda_summons as fixture


class DanceMatTests(unittest.TestCase):
    case = fixture.PandaSummonTests.case
    error = fixture.PandaSummonTests.error
    sample = fixture.PandaSummonTests.sample
    queue = fixture.PandaSummonTests.queue
    height = fixture.PandaSummonTests.height
    space = fixture.PandaSummonTests.space

    @classmethod
    def setUpClass(cls):
        fixture.PandaSummonTests.setUpClass()
        cls.catalog = fixture.PandaSummonTests.catalog
        cls.profiles = fixture.PandaSummonTests.profiles

    def start(self):
        fixture.PandaSummonTests.start(self, book=2020087)

    def placement(self, flow, *, cylinder=True):
        self.queue(flow, spell=ROOT, x=10699)
        self.height(delta=15)
        self.assertEqual(self.m.poll(), [])
        query = self.sent[-1]['payload']
        self.assertEqual((query['skill_id'], query['position']), (ROOT, [10699., 20000., 3030.]))
        self.space(cylinder=cylinder, summon=None)

    def test_learned_point_cast_places_the_mat_and_six_original_braziers(self):
        self.start()
        self.assertIn(ROOT, self.c.profile['_literal_book_skills'])
        self.placement(1)
        output = self.m.poll()
        group = self.m.groups[ROOT]
        actor, *braziers = group['actors']
        spawns = [p for p in output if int.from_bytes(p[4:8], 'big') == 0x58d]
        wire = spawns[0][12:]
        delta = struct.unpack_from('>I', wire, 0x36)[0] - 7
        self.assertEqual(struct.unpack_from('>iii', wire, 0x19), (10699, 20000, 1515))
        self.assertEqual(struct.unpack_from('>Q', wire, 0x2e)[0], actor)
        npc, heading, level = struct.unpack_from('>ifB', wire, 0x41 + delta)
        self.assertEqual((npc, level, group['until']), (20186092, 90, 400.))
        self.assertAlmostEqual(heading, math.radians(270), places=6)
        self.assertIn(build_buff_add(actor, 401439, actor, 1, 299900), output)
        self.assertEqual(group['room_spawn'], spawns[0])
        self.assertEqual(group['room_position'], (10699, 20000, 1515, 0))
        self.assertEqual(group['templates'], tuple(range(20186092, 20186099)))
        self.assertEqual(len(spawns), 7)
        positions = ((10699, 19500), (11132, 19750), (11132, 20250),
                     (10699, 20500), (10266, 20250), (10266, 19750))
        removals = [build_buff_remove(actor, 401439, 1)]
        for i, (fire, spawn, point) in enumerate(zip(braziers, spawns[1:], positions, strict=True)):
            body = spawn[12:]
            name_delta = struct.unpack_from('>I', body, 0x36)[0]-7
            self.assertEqual(struct.unpack_from('>iiiB', body, 0x19), (*point, 1515, 0))
            self.assertEqual(struct.unpack_from('>Q', body, 0x2e)[0], fire)
            self.assertEqual(struct.unpack_from('>I', body, 0x41+name_delta)[0], 20186093+i)
            self.assertIn(build_buff_add(fire, 401445+i, fixture.ACTOR, 1, 299900), output)
            removals.append(build_buff_remove(fire, 401445+i, 1))
        cooldown, = [p for p in output if int.from_bytes(p[4:8], 'big') == 0x4269]
        self.assertEqual(decode_cooldown(cooldown)[1], [CooldownRow(1, ROOT, 300000, 300000)])
        self.assertEqual(self.c.handle_request(0x172, fixture.request(spell=ROOT, x=10699)), [])

        self.now = 400.
        close = struct.pack('>IIIIQQ', 32, CLOSE_SYNC, CLOSE_SYNC, 308, actor, fixture.ACTOR)
        self.assertEqual(self.m.poll(), [close, *removals, *(build_npc_leave(rid) for rid in reversed(group['actors']))])
        self.assertEqual(self.m.poll(), [])

    def test_failed_brazier_height_preserves_the_mat_and_other_braziers(self):
        self.start()
        self.queue(1, spell=ROOT, x=10699)
        self.height(bad='carrier')
        denied = self.m.poll()
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in denied], [0x17d, 0x1343])
        self.assertNotIn(ROOT, self.m.groups)
        self.queue(1, spell=ROOT, x=10699)
        self.height(bad='20186095')
        self.assertEqual(self.m.poll(), [])
        self.space(summon=None)
        output = self.m.poll()
        group = self.m.groups[ROOT]
        self.assertEqual(group['templates'], (20186092, 20186093, 20186094, 20186096, 20186097, 20186098))
        self.assertIn(build_buff_add(group['actors'][3], 401448, fixture.ACTOR, 1, 299900), output)
        self.assertFalse(any(int.from_bytes(p[24:28], 'big') == 401447
                             for p in output if int.from_bytes(p[4:8], 'big') == 0x161))
        self.assertEqual(group['room'].host, group['actors'][0])

    def test_invalid_placement_or_failed_commit_leaves_no_mat_or_cooldown(self):
        self.start()
        before = copy.deepcopy(self.e.state)
        disk = self.store.path.read_bytes()
        failed = self.c.handle_request(0x172, fixture.request(1, spell=ROOT, x=10701))
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in failed], [0x17d, 0x1343])
        for flow, cylinder in ((2, False), (3, True)):
            self.placement(flow, cylinder=cylinder)
            with patch.object(self.store, '_commit', side_effect=OSError('test write failure')) as commit:
                output = self.m.poll()
            self.assertEqual(commit.call_count, int(cylinder))
            self.assertEqual([int.from_bytes(p[4:8], 'big') for p in output], [0x17d, 0x1343])
            self.assertFalse(self.m.groups or self.m.cooldowns)
            self.assertEqual(self.e.state, before)
            self.assertEqual(self.store.path.read_bytes(), disk)

    def test_owner_can_start_from_the_nearby_mat_offer_without_selecting_npc(self):
        self.start()
        self.placement(1)
        self.m.poll()
        host = self.m.groups[ROOT]['room'].host
        raw = fixture.selected_cast(START)
        self.assertEqual(int.from_bytes(self.c.handle_request(0x172, raw)[0][4:8], 'big'), 0x17d)
        self.sample(x=10499, z=3030)
        granted = self.m.poll()
        offer = self.m.dance_offer
        self.assertIn(build_buff_add(fixture.ACTOR, OFFER_BUFF, host, offer.serial, 1200), granted)
        self.sample(x=10498, z=3030)
        self.assertEqual(int.from_bytes(self.c.handle_request(0x172, raw)[0][4:8], 'big'), 0x17d)
        self.assertIn(build_buff_remove(fixture.ACTOR, OFFER_BUFF, offer.serial), self.m.poll())
        self.sample(x=10499, z=3030)
        self.m.poll()
        offer = self.m.dance_offer
        joined = self.c.handle_request(0x172, raw)
        self.assertIn(build_cast_visual_probe(START, fixture.ACTOR, 2, routine=0x101,
                                             caster_direction=0., target=host), joined)
        self.assertIn(build_buff_remove(fixture.ACTOR, OFFER_BUFF, offer.serial), joined)
        self.assertIsNone(self.m.dance_offer)

    def test_closing_mat_revokes_its_live_offer_immediately(self):
        self.start()
        self.placement(1)
        self.m.poll()
        self.sample(x=10699, z=3030)
        self.m.poll()
        offer = self.m.dance_offer
        self.assertIn(build_buff_remove(fixture.ACTOR, OFFER_BUFF, offer.serial), self.m.clear_group(ROOT))
        self.assertIsNone(self.m.dance_offer)

    def test_authored_dance_slots_and_outros_release_the_exact_pose(self):
        for slot, join, pose_id, finish in ((1, 20201312, 401440, 20201314), (2, 20201329, 401478, 20201330)):
            with self.subTest(slot=slot):
                self.start()
                self.sample(x=10699)
                self.placement(1)
                self.m.poll()
                group = self.m.groups[ROOT]
                host = group['actors'][0]
                raw = fixture.selected_cast(join, selected=host)
                self.sample(x=10398)
                denied = self.c.handle_request(0x172, raw)
                self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
                self.sample(x=10699)
                out = self.c.handle_request(0x172, raw)
                self.assertIn(build_cast_visual_probe(join, fixture.ACTOR, 2, routine=0x101,
                                                     caster_direction=0., target=host), out)
                state = self.e.state['buffs'][str(fixture.ACTOR)]
                pose = state[str(pose_id)]
                self.assertAlmostEqual(pose['until'] - self.now, 55.15)
                self.assertIn(build_buff_add(fixture.ACTOR, pose_id, fixture.ACTOR, pose['serial'], 0,
                                             statuses=((12,1),(54,1)), run_forever=True), out)
                info, = [p[12:] for p in out if int.from_bytes(p[4:8], 'big') == INFO_SYNC]
                self.assertEqual(struct.unpack_from('>Q', info, 20 + 8 * slot), (fixture.ACTOR,))
                temporary = build_skill_change(20201330, forget=False, source_type=1)
                self.assertNotIn(temporary, out)
                rotate = build_skill_change(20201319, forget=False, source_type=1)
                self.assertNotIn(rotate, out)
                buttons = group['performance'].get('right_buttons')
                if slot == 2:
                    self.assertIn(build_buff_add(fixture.ACTOR, DANCE_RIGHT_BUTTONS, fixture.ACTOR, buttons, 55150), out)
                else:
                    self.assertIsNone(buttons)
                end = pose['until']
                self.now = end - .001
                self.sample(x=10699)
                wrong = 20201330 if slot == 1 else 20201314
                denied = self.c.handle_request(0x172, fixture.selected_cast(wrong, flow=3, selected=host))
                self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
                finish_request = fixture.selected_cast(finish, flow=4, selected=host)
                with patch.object(self.store, '_commit', side_effect=OSError('test write failure')):
                    denied = self.c.handle_request(0x172, finish_request)
                self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
                self.assertEqual(self.e.state['buffs'][str(fixture.ACTOR)][str(pose_id)]['until'], end)
                if slot == 2:
                    self.assertEqual(group['performance']['right_buttons'], buttons)
                    self.assertNotIn(build_buff_remove(fixture.ACTOR, DANCE_RIGHT_BUTTONS, buttons), denied)
                out = self.c.handle_request(0x172, finish_request)
                self.assertIn(build_cast_visual_probe(finish, fixture.ACTOR, 4, routine=0x101, caster_direction=0.), out)
                for skill in (20201330, 20201319):
                    self.assertNotIn(build_skill_change(skill, forget=True, source_type=1), out)
                if slot == 2:
                    self.assertIn(build_buff_remove(fixture.ACTOR, DANCE_RIGHT_BUTTONS, buttons), out)
                    self.assertNotIn('right_buttons', group['performance'])
                self.assertIn(CooldownRow(0, 0, 3000, 3000),
                              [r for p in self.m.sync_cooldown() for r in decode_cooldown(p)[1]])
                state = self.e.state['buffs'][str(fixture.ACTOR)]
                self.assertAlmostEqual(state['401477']['until'] - self.now, 9.2)
                self.assertEqual(state[str(pose_id)]['until'], state['401477']['until'])
                serials = {bid: state[str(bid)]['serial'] for bid in (pose_id, 401477, 1002)}
                self.now = end
                self.assertEqual(self.m.poll(), [])
                if slot == 2:
                    self.now += 3.1
                    self.sample(x=10699)
                    denied = self.c.handle_request(0x172, fixture.selected_cast(20201319, flow=5))
                    self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
                self.now = state['401477']['until']
                cleanup = self.m.poll()
                for bid, serial in serials.items():
                    self.assertIn(build_buff_remove(fixture.ACTOR, bid, serial), cleanup)
                if slot == 2:
                    self.assertNotIn(build_buff_remove(fixture.ACTOR, DANCE_RIGHT_BUTTONS, buttons), cleanup)
                self.assertEqual(group['room'].owner_slot, 0)
                self.assertIn(group['room'].sync(), cleanup)

    def test_right_slot_rotates_original_effect_and_preserves_the_draw_on_write_failure(self):
        self.start()
        self.sample(x=10699)
        self.placement(1)
        self.m.poll()
        group = self.m.groups[ROOT]
        host = group['actors'][0]
        request = fixture.selected_cast(20201319, selected=host)
        denied = self.c.handle_request(0x172, request)
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)

        self.c.handle_request(0x172, fixture.selected_cast(20201329, selected=host))
        pose = self.e.state['buffs'][str(fixture.ACTOR)]['401478']
        self.now += 2
        self.sample(x=10498, z=3030)
        request = fixture.selected_cast(20201319, flow=4)
        denied = self.c.handle_request(0x172, request)
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        self.sample(x=10499, z=3030)
        wrong_target = fixture.selected_cast(20201319, flow=4, selected=host + 1)
        denied = self.c.handle_request(0x172, wrong_target)
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        for flow, (seed, child) in enumerate(((0,20201325),(1,20201326),(5,20201320)), 5):
            with self.subTest(child=child):
                self.now += 2
                self.sample(x=10499, z=3030)
                self.e.cosmetic_rng.seed(seed)
                before = self.e.cosmetic_rng.getstate()
                request = fixture.selected_cast(20201319, flow=flow)
                with patch.object(self.store, '_commit', side_effect=OSError('test write failure')):
                    denied = self.c.handle_request(0x172, request)
                self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
                self.assertEqual(self.e.cosmetic_rng.getstate(), before)
                output = self.c.handle_request(0x172, request)
                self.assertIn(build_cast_visual_probe(child, fixture.ACTOR, flow, routine=0x101,
                                                     caster_direction=0., target=host), output)
                self.assertNotEqual(self.e.cosmetic_rng.getstate(), before)
                owned = self.e.state['buffs'][str(fixture.ACTOR)]
                self.assertEqual((owned['401478']['serial'], owned['401478']['until']), (pose['serial'],pose['until']))
                self.assertIn(build_buff_add(fixture.ACTOR,401476,fixture.ACTOR,owned['401476']['serial'],3000),output)
                self.assertEqual(self.c.handle_request(0x172, request), [])

    def test_right_buttons_follow_natural_end_and_room_close(self):
        for close in (False, True):
            with self.subTest(close=close):
                self.start()
                self.sample(x=10699)
                self.placement(1)
                self.m.poll()
                group = self.m.groups[ROOT]
                host = group['room'].host
                self.c.handle_request(0x172, fixture.selected_cast(20201329, selected=host))
                serial = group['performance']['right_buttons']
                if close:
                    ended = self.m.clear_group(ROOT)
                    self.assertIn(build_cast_visual_probe(20201314, fixture.ACTOR, 0, routine=0x101,
                                                         caster_direction=0.), ended)
                else:
                    self.now = self.e.state['buffs'][str(fixture.ACTOR)]['401478']['until']
                    ended = self.m.poll()
                    self.assertEqual(group['room'].owner_slot, 0)
                self.assertIn(build_buff_remove(fixture.ACTOR, DANCE_RIGHT_BUTTONS, serial), ended)
                self.assertNotIn(build_buff_remove(fixture.ACTOR, DANCE_RIGHT_BUTTONS, serial), self.m.poll())
