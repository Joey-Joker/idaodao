"""赏玩通过正常学习、衣柜和施放入口驱动原滑翔载具。"""

from copy import copy, deepcopy
import struct
import unittest
from unittest.mock import patch

import fashion_lotus_aircraft as aircraft
import fashion_multi_interact as multi
import fashion_shangwan as shangwan
from fashion_protocol import build_set_wire
from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from native_career_speed_owner import decode as decode_speed
from native_mount_status import FASHION_RIDE
from npc_protocol import build_npc_leave
from native_raid_team import Registry
from skill_support import SKILL_RESTRICTED
from static.mall.emulate_empty_actor import CPU, OUTPUT
import test_fashion_panda_summons as panda
import test_fashion_spatial_cast as fixture


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class ShangwanTests(unittest.TestCase):
    online = panda.PandaSummonTests.online
    guest = panda.PandaSummonTests.guest
    answer = fixture.SpatialTests.answer

    def sample(self, **kwargs):
        fixture.SpatialTests.sample(self, **kwargs)
        return dict(self.terrain.latest_player[1], kind='npc_player_sample')

    def bamboo_air(self, z, x=10000, *, airborne=True):
        sample=self.sample(x=x)
        self.sequence+=1
        sample.update(placement_sequence=self.sequence, position=[x,20000,z//2,0], physical_position=[x,20000,z],
                      native_air=dict(known=True, policy='original-owned-air-fields-read-only',
                                      value=airborne, flags=0x40000 if airborne else 0, forced=0, extra=0))
        self.assertTrue(self.terrain.receive(sample))

    def setUp(self):
        fixture.SpatialTests.start(self, shangwan.ROOT)
        self.m = self.c.fashion_summons
        self.m.clock = lambda: self.now

    def wear(self, fashion, *, slot=12, mount=0):
        draft = deepcopy(self.store.state)
        outfit = [0] * 35
        outfit[slot] = fashion
        if fashion:
            draft.fashion_owned[fashion] = 0
        if mount:
            outfit[13] = mount
            draft.fashion_owned[mount] = 0
        index = 1 if draft.fashion_active != 1 else 2
        draft.fashion_sets[index] = build_set_wire(outfit).hex()
        self.store._commit(draft)
        self.mall._restore()
        body = struct.pack('>BBi', 3, index, 0)
        packet = struct.pack('>IIQQI', 28 + len(body), 0x48a, 0, self.owner, 0x48a) + body
        replies = self.c.handle_request(0x48a, packet)
        self.assertTrue(any(opcode(reply) == 0x48b and not int.from_bytes(reply[12:16], 'big') for reply in replies))
        return replies

    def cast(self, spell, flow):
        return self.c.handle_request(0x172, fixture.request(spell, flow=flow, actor=self.owner))

    def wait_shangwan_shared_cooldown(self):
        self.now = max([self.now] + [
            until for (actor, group), until in self.m.cooldowns.items()
            if actor == self.owner and group in (0, 67)])

    def test_snowball_checks_space_then_rolls_and_stops(self):
        spell, buff = shangwan.SNOWBALL_START, shangwan.SNOWBALL_PREPARATION
        rolling, stop = shangwan.SNOWBALL_ROLL, shangwan.SNOWBALL_STOP
        self.wear(shangwan.SNOWBALL_FASHION)
        self.assertIn(0x17D, map(opcode, self.cast(spell, 1)))
        self.assertIn(0x17D, map(opcode, self.cast(stop, 1)))
        self.m.poll()
        self.assertEqual(self.cast(shangwan.ROOT, 2), [])
        self.assertEqual(self.cast(shangwan.ROOT, 2), [])
        queries = [item['payload'] for item in self.sent if item['type'] == 'fashion_placement_query']
        self.assertEqual([item['skill_id'] for item in queries], [spell])
        self.answer(cylinder=False)
        self.assertIn(0x17D, map(opcode, self.m.poll()))
        self.assertNotIn(str(buff), self.e.state['buffs'][str(self.owner)])

        self.assertEqual(self.cast(shangwan.ROOT, 2), [])
        self.answer()
        self.sample(x=10001)
        self.assertIn(0x17D, map(opcode, self.m.poll()))
        self.assertNotIn(str(buff), self.e.state['buffs'][str(self.owner)])
        self.sample()
        self.assertEqual(self.cast(shangwan.ROOT, 2), [])
        self.answer()
        before, serial = deepcopy(self.e.state), self.e.serial
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            self.assertIn(0x17D, map(opcode, self.m.poll()))
        self.assertEqual((self.e.state, self.e.serial), (before, serial))

        self.assertEqual(self.cast(shangwan.ROOT, 2), [])
        self.answer()
        out = self.m.poll()
        marker = self.e.state['buffs'][str(self.owner)][str(buff)]
        self.assertEqual(marker['until'], self.now + 3)
        self.assertEqual((marker['literal_book_source'], marker['literal_book_anchor']), (spell, shangwan.ROOT))
        self.assertIn(build_buff_add(self.owner, buff, self.owner, marker['serial'], 3000, statuses=((54, 1),)), out)
        self.assertEqual([struct.unpack_from('>I', p, 12)[0] for p in out if opcode(p) == 0x15F],
                         [shangwan.ROOT, spell])
        self.assertEqual(self.m.groups, {})
        self.assertEqual(self.cast(shangwan.ROOT, 2), [])

        self.now += 2.9
        self.sample()
        self.assertEqual(self.m.poll(), [])
        self.assertNotIn(str(rolling), self.e.state['buffs'][str(self.owner)])
        self.assertIn(0x17D, map(opcode, self.cast(stop, 3)))
        self.assertIn(0x17D, map(opcode, self.cast(shangwan.ROOT, 3)))

        self.now = marker['until']
        self.sample()
        transition = self.c.poll_replies()
        ball = self.e.state['buffs'][str(self.owner)][str(rolling)]
        added = build_buff_add(self.owner, rolling, self.owner, ball['serial'], 0,
                               statuses=((54, 1),), run_forever=True)
        self.assertIn(added, transition)
        self.assertIn(build_buff_remove(self.owner, buff, marker['serial']), transition)
        self.assertEqual(CPU(added[12:]).run(0x3BF05B0), (0, len(added)-12))
        self.assertNotIn(str(buff), self.e.state['buffs'][str(self.owner)])
        self.assertIn(0x17D, map(opcode, self.cast(shangwan.ROOT, 3)))
        stopped = self.cast(stop, 3)
        self.assertIn(build_buff_remove(self.owner, rolling, ball['serial']), stopped)
        visual, = (packet for packet in stopped if opcode(packet) == 0x15F)
        self.assertEqual(CPU(visual[12:]).run(0x3BEFEF0), (0, len(visual)-12))
        self.assertEqual(self.cast(stop, 3), [])
        self.assertNotIn(str(rolling), self.e.state['buffs'][str(self.owner)])

        self.assertEqual(self.cast(shangwan.ROOT, 3), [])
        self.answer()
        self.m.poll()
        marker = self.e.state['buffs'][str(self.owner)][str(buff)]
        self.wear(0)
        self.assertIn(build_buff_remove(self.owner, buff, marker['serial']), self.m.poll())
        self.assertNotIn(str(buff), self.e.state['buffs'].get(str(self.owner), {}))
        self.now = marker['until']
        self.sample()
        self.assertNotIn(str(rolling), self.e.state['buffs'].get(str(self.owner), {}))

    def test_snowball_jump_swaps_ground_effect_and_keeps_air_state_scoped(self):
        self.wear(shangwan.SNOWBALL_FASHION)
        self.m.poll()
        self.assertEqual(self.cast(shangwan.ROOT, 1), [])
        self.answer()
        self.m.poll()
        self.now += 3
        self.sample()
        self.m.poll()
        roll, trigger, air = shangwan.SNOWBALL_ROLL, shangwan.SNOWBALL_JUMP_MARKER, shangwan.SNOWBALL_AIR
        scope = self.m._scope()
        actor = self.owner
        ground = 400603
        state = self.e.fresh_state(scope)
        own = state['buffs'][str(actor)]
        roll_serial = own[str(roll)]['serial']
        self.e.add_buff(state, actor, ground, 10000, [])
        ground_serial = own[str(ground)]['serial']
        out = []
        self.e.add_buff(state, actor, trigger, 2000, out)
        self.e.state = state
        airborne = own[str(air)]
        self.assertIn(build_buff_remove(actor, ground, ground_serial), out)
        self.assertIn(build_buff_add(actor,air,actor,airborne['serial'],2000,statuses=((54,1),)),out)
        self.assertNotIn(str(ground), own)
        self.assertEqual(own[str(roll)]['serial'], roll_serial)
        self.assertEqual(airborne['snowball_air_pair'], (roll_serial, own[str(trigger)]['serial']))

        del own[str(trigger)]
        self.assertIn(build_buff_remove(actor,air,airborne['serial']), self.m.poll())
        self.assertNotIn(str(air), own)
        self.assertIn(str(roll), own)
        self.e.add_buff(self.e.state, actor, trigger, 2000, [])
        new_air = own[str(air)]['serial']
        self.assertNotEqual(new_air, airborne['serial'])
        out = self.cast(shangwan.SNOWBALL_STOP, 2)
        self.assertIn(build_buff_remove(actor,roll,roll_serial), out)
        self.assertIn(build_buff_remove(actor,air,new_air), out)
        own = self.e.state['buffs'][str(actor)]
        self.assertIn(str(trigger), own)
        self.e.add_buff(self.e.state, actor, trigger, 1000, [])
        self.assertNotIn(str(air), own)

    def test_snowball_ordinary_jump_enters_air_only_after_commit(self):
        from native_first_jump import FIRST
        from static.movement.test_jump_self_selection_candidate import selected_frame

        self.wear(shangwan.SNOWBALL_FASHION)
        self.m.poll()
        self.assertEqual(self.cast(shangwan.ROOT, 1), [])
        self.answer()
        self.m.poll()
        self.now += 3
        self.sample()
        self.m.poll()
        roll, trigger, air = shangwan.SNOWBALL_ROLL, shangwan.SNOWBALL_JUMP_MARKER, shangwan.SNOWBALL_AIR
        roll_serial = self.e.state['buffs'][str(self.owner)][str(roll)]['serial']
        request = selected_frame(FIRST, self.owner, 2, selected=0)
        before = self.store.state.powers[1][0]
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            rejected = self.c.handle_request(0x172, request)
        self.assertNotIn(0x161, map(opcode, rejected))
        self.assertEqual(self.store.state.powers[1][0], before)
        self.assertNotIn(str(air), self.e.state['buffs'][str(self.owner)])
        out = self.c.handle_request(0x172, request)
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        self.assertEqual(self.store.state.powers[1][0], before - 10)
        visual, = (i for i, p in enumerate(out) if opcode(p) == 0x15F and p[37] == 2 and p[45] == 45)
        ids = {int.from_bytes(p[24:28], 'big'): i for i, p in enumerate(out) if opcode(p) == 0x161}
        self.assertIn(trigger, ids)
        self.assertIn(air, ids)
        self.assertLess(visual, ids[trigger])
        self.assertLess(ids[trigger], ids[air])
        buffs = self.e.state['buffs'][str(self.owner)]
        jump_serial, air_serial = (buffs[str(buff)]['serial'] for buff in (trigger, air))
        self.assertEqual(buffs[str(air)]['snowball_air_pair'], (roll_serial, jump_serial))
        self.assertEqual(self.c.handle_request(0x172, request), [])

        facts = self.c.skill_facts
        facts.clock = lambda: self.now
        self.now += .3
        self.sample()
        facts.poll()
        query = next(item['payload'] for item in reversed(self.sent)
                     if item['type'] == 'npc_height_query' and item['payload']['points'][0]['key'] == 'skill-ground-proof')
        point = dict(query['points'][0], ok=True, wire_z=1500, physical_z=3000, z_factor=2)
        self.assertTrue(self.terrain.receive(dict(query, kind='npc_height_result', points=[point])))
        landed = facts.poll()
        self.assertIn(build_buff_remove(self.owner, trigger, jump_serial), landed)
        self.assertIn(build_buff_remove(self.owner, air, air_serial), landed)
        buffs = self.e.state['buffs'][str(self.owner)]
        self.assertEqual(buffs[str(roll)]['serial'], roll_serial)
        self.assertNotIn(str(trigger), buffs)
        self.assertNotIn(str(air), buffs)
        second = self.c.handle_request(0x172, selected_frame(FIRST, self.owner, 3, selected=0))
        self.assertIn(air, [int.from_bytes(p[24:28], 'big') for p in second if opcode(p) == 0x161])

    def test_snowball_rolling_state_clears_on_scene_exit_wardrobe_change_and_death(self):
        self.wear(shangwan.SNOWBALL_FASHION)
        self.m.poll()
        rolling = shangwan.SNOWBALL_ROLL
        for flow, reason in enumerate(('scene', 'wardrobe', 'death'), 1):
            with self.subTest(reason=reason):
                self.assertEqual(self.cast(shangwan.ROOT, flow), [])
                self.answer()
                self.m.poll()
                self.now += 3
                self.sample()
                self.m.poll()
                ball = self.e.state['buffs'][str(self.owner)][str(rolling)]
                if reason == 'scene':
                    out = self.m.clear()
                elif reason == 'wardrobe':
                    self.wear(0)
                    out = self.m.poll()
                else:
                    draft = deepcopy(self.store.state)
                    draft.powers[0] = (0, draft.powers[0][1])
                    self.store._commit(draft)
                    out = self.m.poll()
                self.assertIn(build_buff_remove(self.owner, rolling, ball['serial']), out)
                self.assertNotIn(str(rolling), self.e.state['buffs'].get(str(self.owner), {}))
                if reason == 'wardrobe':
                    self.wear(shangwan.SNOWBALL_FASHION)
                self.m.poll()

    def test_ground_rides_use_original_state_and_restore_speed_on_wardrobe_change(self):
        def speed_packets(packets):
            return [decode_speed(p) for p in packets if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11]

        baseline, = speed_packets(self.c.roles.scene_packets)
        styles = ((5560, 20201510, 401813), (5561, 20201513, 401814), (5686, 20201569, 401892),
                  (6362, 20201777, 402174), (6370, 20201779, 402179), (6371, 20201781, 402181),
                  (6372, 20201783, 402183), (6373, 20201785, 402185), (8196, 20202058, 402643))
        for flow, (fid, skill, buff) in enumerate(styles, 1):
            with self.subTest(fid=fid):
                self.wear(fid)
                self.wait_shangwan_shared_cooldown()
                self.sample()
                self.assertIn(build_skill_change(skill, forget=False, source_type=1), self.m.poll())
                out = self.cast(shangwan.ROOT if flow % 2 else skill, flow)
                self.assertIn(skill, {struct.unpack_from('>I', p, 12)[0] for p in out if opcode(p) == 0x15F})
                riding, = speed_packets(out)
                self.assertEqual((riding['walk'], riding['back']), (baseline['walk'] + 500, baseline['back']))
                row = self.e.state['buffs'][str(self.owner)][str(buff)]
                self.assertEqual(row['literal_book_anchor'], shangwan.ROOT)
                self.assertIn(0x17D, map(opcode, self.cast(skill, flow + 20)))

                off = self.wear(0)
                self.assertIn(build_buff_remove(self.owner, buff, row['serial']), off)
                restored, = speed_packets(off)
                self.assertEqual((restored['walk'], restored['back']), (baseline['walk'], baseline['back']))
                self.assertIn(build_skill_change(skill, forget=True, source_type=1), self.m.poll())
                self.assertNotIn(str(buff), self.e.state['buffs'][str(self.owner)])

    def test_unmounted_ground_pose_group67_alone_blocks_until_exact_expiry(self):
        from cooldown_protocol import CooldownRow, decode_cooldown
        from native_skill_cooldowns import binding

        actor, spell, flow = self.owner, 20201777, 1
        baseline, = (decode_speed(p) for p in self.c.roles.scene_packets
                     if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11)
        self.assertIn(shangwan.ROOT, self.c.profile['_literal_book_skills'])
        self.assertNotIn(spell, self.c.profile['_literal_book_skills'])
        self.wear(6362)
        self.sample()
        self.assertIn(build_skill_change(spell, forget=False, source_type=1), self.m.poll())
        self.assertIn('402173', self.e.state['buffs'][str(actor)])
        ride = shangwan.equipped(self.c)
        self.assertEqual((ride.permit, ride.summon, ride.riding_buffs, ride.mount_status),
                         (402173, spell, (402174,), False))
        cd = binding(spell)
        self.assertEqual((cd['cd_id'], cd['native_cd_ms']), (spell, 1500))
        self.assertEqual([(g['id'], int(g['duration_ms'])) for g in cd['groups']],
                         [(0, 1500), (67, 1500)])
        self.assertEqual(self.m.cooldowns, {})
        self.m.cooldowns[(actor, 67)] = 101.5
        self.now = 101.4375
        self.sample()
        disk = self.store.path.read_bytes()
        stored, before = deepcopy(self.store.state), deepcopy(self.e.state)
        entry_scope, entry_serial = self.e.scope, self.e.serial
        entry_pending = deepcopy(self.e.pending)
        serial, seen, sent = self.m.serial, deepcopy(self.m.seen), len(self.sent)

        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer, \
             patch.object(self.m, '_reject', wraps=self.m._reject) as reject:
            out = self.cast(spell, flow)
        writer.assert_not_called()
        reject.assert_called_once()
        self.assertIn('共享冷却', str(reject.call_args.args[2]))
        self.assertIn(0x17D, map(opcode, out))
        self.assertFalse({aircraft.AIR_ENTER, aircraft.SYNC_GETON, 0x15F, 0xDA3, 0x4269}.intersection(map(opcode, out)))
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(self.store.state, stored)
        self.assertEqual(self.e.state, before)
        self.assertEqual((self.e.scope, self.e.serial), (entry_scope, entry_serial))
        self.assertEqual(self.e.pending, entry_pending)
        self.assertEqual(self.m.serial, serial)
        self.assertEqual(self.m.seen, seen)
        self.assertEqual(self.m.groups, {})
        self.assertIsNone(self.m.pending)
        self.assertEqual(self.m.cooldowns, {(actor, 67): 101.5})
        self.assertEqual(self.m.shared_group_records, {})
        self.assertEqual(self.m.shared_group_sources, {})
        self.assertIsNone(self.m.performance_gcd)
        self.assertEqual(len(self.sent), sent)

        self.now = 101.5
        self.sample()
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.cast(spell, flow)
            self.assertEqual(self.cast(spell, flow), [])
        writer.assert_called_once()
        self.assertNotIn(0x17D, map(opcode, out))
        self.assertEqual([struct.unpack_from('>I', p, 12)[0] for p in out if opcode(p) == 0x15F], [spell])
        riding, = (decode_speed(p) for p in out if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11)
        self.assertEqual((riding['walk'], riding['back']), (baseline['walk'] + 500, baseline['back']))
        own = self.e.state['buffs'][str(actor)]
        pose = own['402174']
        self.assertEqual((pose['source'], pose['literal_book_source'], pose['literal_book_anchor']),
                         (actor, spell, shangwan.ROOT))
        self.assertNotIn('11017', own)
        self.assertNotIn(FASHION_RIDE, self.e.state['status'])
        self.assertEqual(self.m.groups, {})
        self.assertEqual(self.m.serial, serial)
        self.assertFalse({aircraft.AIR_ENTER, aircraft.SYNC_GETON}.intersection(map(opcode, out)))
        self.assertEqual([r for p in out if opcode(p) == 0x4269 for r in decode_cooldown(p)[1]],
                         [CooldownRow(0, 0, 1500, 1500), CooldownRow(0, 67, 1500, 1500)])
        self.assertEqual(self.m.cooldowns, {(actor, spell): 103., (actor, 0): 103., (actor, 67): 103.})
        self.assertEqual(self.m.shared_group_records, {(actor, 67): (103., 1500)})
        self.assertEqual(self.m.shared_group_sources, {(actor, 67): (spell, 103., 1500)})
        self.assertEqual(self.m.performance_gcd, (actor, 103., 1500))
        self.assertEqual([r for p in self.m.sync_cooldown() for r in decode_cooldown(p)[1]],
                         [CooldownRow(0, 0, 1500, 1500), CooldownRow(0, 67, 1500, 1500)])
        self.now = 101.625
        self.assertEqual([r for p in self.m.sync_cooldown() for r in decode_cooldown(p)[1]],
                         [CooldownRow(0, 0, 1375, 1500), CooldownRow(0, 67, 1375, 1500)])
        self.now = 102.9375
        self.assertEqual([r for p in self.m.sync_cooldown() for r in decode_cooldown(p)[1]],
                         [CooldownRow(0, 0, 63, 1500), CooldownRow(0, 67, 63, 1500)])
        self.now = 103.
        self.assertEqual(self.m.sync_cooldown(), [])

    def test_bamboo_ride_applies_both_original_speeds_and_dismounts(self):
        def speed(packets):
            row, = [decode_speed(p) for p in packets if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11]
            return row['walk'], row['back']

        walk, back = speed(self.c.roles.scene_packets)
        self.wear(3177)
        self.sample()
        self.assertIn(0x17D, map(opcode, self.cast(20182805, 1)))
        out = self.cast(shangwan.ROOT, 2)
        self.assertEqual(speed(out), (walk + 300, back + 300))
        buffs = self.e.state['buffs'][str(self.owner)]
        pose = buffs['400636']
        self.assertIn(build_buff_add(self.owner, 400636, self.owner, pose['serial'], 0,
                                     statuses=((54, 1),), run_forever=True), out)
        self.assertNotIn(aircraft.AIR_ENTER, map(opcode, out))

        before = deepcopy(self.e.state)
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            self.assertIn(0x17D, map(opcode, self.cast(20182805, 3)))
        self.assertEqual(self.e.state, before)
        out = self.cast(20182805, 3)
        self.assertIn(build_buff_remove(self.owner, 400636, pose['serial']), out)
        self.assertEqual(speed(out), (walk, back))
        self.assertNotIn('400636', self.e.state['buffs'][str(self.owner)])

        self.now += 2
        self.sample()
        self.assertEqual(speed(self.cast(shangwan.ROOT, 4)), (walk + 300, back + 300))
        current = self.e.state['buffs'][str(self.owner)]['400636']
        out = self.wear(0)
        self.assertIn(build_buff_remove(self.owner, 400636, current['serial']), out)
        self.assertEqual(speed(out), (walk, back))

    def test_bamboo_jump_uses_original_window_stacks_heights_and_cleanup(self):
        from common_motion_protocol import append_events, build_descend_event
        from native_first_jump import soar_packet
        from skill_behavior_protocol import with_behavior
        from skill_protocol import build_cast_visual_probe

        def jump(flow, height, behavior=None):
            visual = build_cast_visual_probe(20182803, self.owner, flow, routine=1, caster_direction=0.)
            if behavior is not None:
                visual = with_behavior(visual, behavior)
            out = self.cast(20182803, flow)
            self.assertIn(soar_packet(visual, height), out)
            self.bamboo_air(3000+height-20)
            self.assertNotIn(0x15F,map(opcode,self.m.poll()))
            self.bamboo_air(3000+height)
            slide=append_events(visual,[build_descend_event(gravity=980,speed_factor=1.,
                velocity=0,velocity_max={150:400,350:500,650:650,950:800}[height],start_time=0)])
            self.assertIn(slide,self.m.poll())
            cpu=CPU(slide[12:])
            self.assertEqual(cpu.run(0x3BEFEF0),(0,len(slide)-12))
            self.assertNotIn(0x15F,map(opcode,self.m.poll()))
            return out

        def speed(packets):
            row, = [decode_speed(p) for p in packets if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11]
            return row['walk'], row['back']

        def tick(seconds):
            self.now += seconds
            self.sample()

        walk, back = speed(self.c.roles.scene_packets)
        self.wear(3177)
        self.sample()
        self.assertIn(0x17D, map(opcode, self.cast(20182804, 1)))
        self.cast(shangwan.ROOT, 2)
        out = jump(3, 150)
        air = self.e.state['buffs'][str(self.owner)]['400637']
        self.assertEqual(air['until'], self.now + 5)
        self.assertIn(build_buff_add(self.owner, 400637, self.owner, air['serial'], 5000, statuses=((11, 1),)), out)
        self.assertIn(build_buff_remove(self.owner, 400637, air['serial']), self.cast(20182806, 4))

        for step, (height, behavior) in enumerate(((350, 20182821), (650, 20182823), (950, 20182824)), 1):
            with self.subTest(step=step):
                tick(1)
                flow = step * 10
                self.assertIn(0x15F, map(opcode, self.cast(20182804, flow)))
                held = self.e.state['buffs'][str(self.owner)]['400639']
                self.assertEqual(held['until'], self.now + 0.5)
                if step == 1:
                    saved, serial = deepcopy(self.e.state), self.e.serial
                    with patch.object(self.store, '_commit', side_effect=OSError('disk')):
                        rejected = self.cast(20182803, flow + 1)
                    self.assertIn(0x17D, map(opcode, rejected))
                    self.assertEqual((self.e.state, self.e.serial), (saved, serial))
                out = jump(flow + 1, height, behavior)
                own = self.e.state['buffs'][str(self.owner)]
                self.assertEqual(own['400640']['layers'], min(2, step))
                self.assertNotIn('400639', own)
                self.assertIn(str((400641, 400644, 400645)[step - 1]), own)
                if step == 1:
                    self.assertEqual(speed(out), (walk + 590, back + 590))

        tick(1)
        self.cast(20182804, 41)
        tick(0.6)
        out = jump(42, 150)
        own = self.e.state['buffs'][str(self.owner)]
        self.assertNotIn('400640', own)
        self.assertNotIn('400647', own)
        self.assertIn('400643', own)
        self.assertEqual(speed(out), (walk + 300, back + 300))

        tick(1)
        self.cast(20182804, 51)
        jump(52, 350, 20182821)
        off = self.cast(20182805, 53)
        self.assertEqual(speed(off), (walk, back))
        self.assertFalse({str(bid) for bid in shangwan.BAMBOO_STAGE_EFFECTS} & self.e.state['buffs'][str(self.owner)].keys())

        tick(1)
        self.cast(shangwan.ROOT, 54)
        self.cast(20182804, 55)
        jump(56, 350, 20182821)
        self.assertEqual(speed(self.wear(0)), (walk, back))
        self.assertFalse({str(bid) for bid in shangwan.BAMBOO_STAGE_EFFECTS} & self.e.state['buffs'][str(self.owner)].keys())

        self.wear(3177)
        tick(1)
        self.cast(shangwan.ROOT, 57)
        self.cast(20182804, 58)
        self.assertIn(0x15F,map(opcode,self.cast(20182803,59)))
        self.assertIsNotNone(self.m.bamboo_motion)
        self.cast(20182806, 60)
        self.bamboo_air(3350)
        self.assertNotIn(0x15F,map(opcode,self.m.poll()))
        self.assertIsNone(self.m.bamboo_motion)
        self.sample()
        self.assertIn(0x17D, map(opcode, self.cast(1107002, 61)))
        draft = self.e.fresh_state(self.e.scope)
        worker = copy(self.e)
        worker.state = draft
        incoming = []
        worker.add_buff(draft, self.owner, 1012, 1000, incoming)
        from fashion_speed_skills import stage
        context = self.e.authority('snapshot', dict(spell=20182805, flow=62, target=0, observe_only=True))
        draft = stage(self.e, draft, context, incoming)
        self.assertEqual(speed(incoming), (walk, back))
        self.assertFalse({'400636', *map(str, shangwan.BAMBOO_STAGE_EFFECTS)} & draft['buffs'][str(self.owner)].keys())

    def test_bamboo_dismount_requires_checked_path_and_releases_on_scope_change(self):
        from common_motion_protocol import append_events, build_ascend_event, build_descend_event
        from skill_movement_protocol import MovePoint, build_move_event
        from skill_protocol import build_cast_visual_probe

        self.wear(shangwan.BAMBOO_FASHION)
        for flow, outcome in ((1,'flight'), (10,'blocked'), (20,'grounded'), (30,'wardrobe'), (40,'scene')):
            with self.subTest(outcome=outcome):
                self.now+=6
                self.sample()
                self.cast(shangwan.ROOT,flow)
                visual=build_cast_visual_probe(shangwan.BAMBOO_DISMOUNT,self.owner,flow+1,
                                               routine=1,caster_direction=0.)
                if outcome=='flight':
                    sent=len(self.sent)
                    with patch.object(self.store,'_commit',side_effect=OSError('disk')):
                        self.assertIn(0x17D,map(opcode,self.cast(shangwan.BAMBOO_DISMOUNT,flow+1)))
                    self.assertEqual(len(self.sent),sent)
                    self.assertIsNone(self.m.bamboo_motion)
                    self.assertIn('400636',self.e.state['buffs'][str(self.owner)])
                self.assertNotIn(0x15F,map(opcode,self.cast(shangwan.BAMBOO_DISMOUNT,flow+1)))
                self.assertNotIn('400636',self.e.state['buffs'][str(self.owner)])
                query=next(v['payload'] for v in reversed(self.sent) if v['type']=='npc_height_query')
                self.assertEqual([p['x'] for p in query['points']],[10000,9875,9750,9625,9500])
                points=[]
                for index,p in enumerate(query['points']):
                    points.append(dict(key=p['key'],x=p['x'],y=p['y'],ok=not (outcome=='blocked' and index==2),
                                       wire_z=1500,physical_z=3000,z_factor=2))
                answer = dict(query,kind='npc_height_result',points=points)
                self.assertTrue(self.terrain.receive(answer))
                if outcome in ('wardrobe', 'scene'):
                    if outcome=='scene':
                        self.c.npcs.scene='b'*32
                    else:
                        self.wear(0)
                    self.assertNotIn(visual,self.m.poll())
                    self.assertIsNone(self.m.bamboo_motion)
                    self.assertNotIn(query['request_id'],self.terrain.waiting)
                    self.assertNotIn(query['request_id'],self.terrain.results)
                    self.assertFalse(self.terrain.receive(answer))
                    if outcome=='wardrobe':
                        self.wear(shangwan.BAMBOO_FASHION)
                elif outcome=='blocked':
                    self.assertIn(visual,self.m.poll())
                    self.assertIsNone(self.m.bamboo_motion)
                else:
                    path=[MovePoint(p['x'],20000,z,0) for p,z in zip(points,(1500,1538,1575,1612,1650),strict=True)]
                    rise=append_events(visual,[build_ascend_event(),build_move_event(path,0.)])
                    self.assertIn(rise,self.m.poll())
                    self.assertEqual(CPU(rise[12:]).run(0x3BEFEF0),(0,len(rise)-12))
                    if outcome=='grounded':
                        self.bamboo_air(3200,x=9600)
                        self.assertNotIn(0x15F,map(opcode,self.m.poll()))
                        self.bamboo_air(3000,x=9500,airborne=False)
                        self.assertNotIn(0x15F,map(opcode,self.m.poll()))
                        self.assertIsNone(self.m.bamboo_motion)
                        continue
                    self.bamboo_air(3300,x=9500)
                    slide=append_events(visual,[build_descend_event(gravity=980,speed_factor=1.,
                                                                   velocity=300,velocity_max=630,start_time=0)])
                    self.assertIn(slide,self.m.poll())
                    self.assertIsNone(self.m.bamboo_motion)

    def test_ground_ride_failed_save_leaves_speed_and_pose_unchanged(self):
        self.wear(5560)
        self.m.poll()
        state = deepcopy(self.e.state)
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            failed = self.cast(shangwan.ROOT, 1)
        self.assertIn(0x17D, map(opcode, failed))
        self.assertNotIn(0xDA3, map(opcode, failed))
        self.assertEqual(self.e.state, state)
        self.assertIn(0xDA3, map(opcode, self.cast(shangwan.ROOT, 1)))

    def test_teeterboard_outfit_opens_original_mode_menu(self):
        from cooldown_protocol import CooldownRow, decode_cooldown

        self.wear(4049)
        self.sample(battle=True)
        self.assertIn(0x17D, map(opcode, self.cast(shangwan.ROOT, 1)))
        self.assertNotIn('400460', self.e.state['buffs'][str(self.owner)])
        self.sample()
        state, serial = deepcopy(self.e.state), self.e.serial
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            self.assertIn(0x17D, map(opcode, self.cast(shangwan.ROOT, 1)))
        self.assertEqual((self.e.state, self.e.serial), (state, serial))
        self.assertEqual(shangwan.root_cooldown(self.m, self.owner), [])

        out = self.cast(shangwan.ROOT, 1)
        menu = self.e.state['buffs'][str(self.owner)]['400460']
        self.assertEqual(menu['until'], self.now + 60)
        self.assertEqual((menu['literal_book_source'], menu['literal_book_anchor']), (20182633, shangwan.ROOT))
        self.assertIn(build_buff_add(self.owner, 400460, self.owner, menu['serial'], 60000), out)
        self.assertNotIn(aircraft.AIR_ENTER, map(opcode, out))
        self.assertNotIn(0xDA3, map(opcode, out))
        rows = [r for p in out if opcode(p) == 0x4269 for r in decode_cooldown(p)[1]]
        self.assertEqual(rows, [CooldownRow(0, 0, 1000, 1000), CooldownRow(0, 67, 1000, 1000)])
        self.assertEqual(self.cast(shangwan.ROOT, 1), [])
        self.now += 0.5
        self.sample()
        self.assertIs(self.e.state['buffs'][str(self.owner)]['400460'], menu)
        synced = [r for p in self.m.sync_cooldown() if opcode(p) == 0x4269 for r in decode_cooldown(p)[1]]
        self.assertEqual(set(synced), {CooldownRow(0, 0, 500, 1000), CooldownRow(0, 67, 500, 1000)})

        self.wear(0)
        self.assertIn(build_buff_remove(self.owner, 400460, menu['serial']), self.m.poll())
        self.assertNotIn('400460', self.e.state['buffs'][str(self.owner)])
        self.assertIn(0x17D, map(opcode, self.cast(shangwan.ROOT, 2)))

        self.wear(4049)
        self.now += 0.5
        self.sample()
        self.cast(shangwan.ROOT, 3)
        menu = self.e.state['buffs'][str(self.owner)]['400460']
        self.now += 60
        self.assertEqual(self.m.poll(), [build_buff_remove(self.owner, 400460, menu['serial'])])
        self.assertNotIn('400460', self.e.state['buffs'][str(self.owner)])

    def test_teeterboard_modes_place_original_rooms_after_terrain_check(self):
        self.wear(4049)
        self.sample()
        variants = ((20182624, 2), (20182646, 3))
        actors = []
        closed = []

        def place(spell, flow):
            return self.c.handle_request(0x172, panda.request(flow, actor=self.owner, spell=spell))

        self.assertIn(0x17D, map(opcode, place(20182624, 1)))
        for flow, (spell, kind) in enumerate(variants, 2):
            with self.subTest(spell=spell):
                self.assertIn(0x161, map(opcode, self.cast(shangwan.ROOT, flow)))
                menu = self.e.state['buffs'][str(self.owner)]['400460']
                removed = build_buff_remove(self.owner, 400460, menu['serial'])
                self.now = self.m.cooldowns[self.owner, 0]
                self.sample()
                self.assertEqual(place(spell, flow), [])
                panda.PandaSummonTests.height(self)
                self.assertEqual(self.m.poll(), [])
                panda.PandaSummonTests.space(self, summon=None, cylinder=False)
                self.assertIn(0x17D, map(opcode, self.m.poll()))
                self.assertEqual(self.e.state['buffs'][str(self.owner)]['400460'], menu)
                self.assertNotIn(spell, self.m.groups)

                self.assertEqual(place(spell, flow), [])
                panda.PandaSummonTests.height(self)
                self.assertEqual(self.m.poll(), [])
                panda.PandaSummonTests.space(self, summon=None)
                out = self.m.poll()
                group = self.m.groups[spell]
                host, pet = group['actors']
                actors.extend((host, pet))
                room = group['room']
                self.assertEqual(group['templates'], (20185001, 20185002))
                self.assertEqual((room.kind, room.host, room.master), (kind, host, self.owner))
                self.assertEqual(room.occupants()[:4], [host, 0, 0, pet])
                info = room.sync()
                self.assertIn(info, out)
                cpu = CPU(info[12:])
                self.assertEqual(cpu.run(0x3947820), (0, len(info) - 12))
                self.assertEqual(cpu.read(OUTPUT, 4), kind)
                self.assertEqual(cpu.read(OUTPUT + 4, 8), host)
                self.assertEqual(cpu.read(OUTPUT + 44, 8), pet)
                self.assertIn(build_buff_add(host, 400472, host, 1, 299900), out)
                self.assertIn(build_buff_add(pet, 400472, pet, 1, 0, run_forever=True), out)
                self.assertIn(removed, out)
                self.assertNotIn('400460', self.e.state['buffs'][str(self.owner)])
                self.assertEqual(self.m.cooldowns[self.owner, spell], self.now + 300)
                self.assertEqual(self.m.cooldowns[self.owner, 53], self.now + 300)
                self.now = self.m.cooldowns[self.owner, 53]
                closed.extend(self.m.poll())
                self.sample()

        for spell, kind in variants:
            room_packets = [p for p in closed if opcode(p) == multi.CLOSE_SYNC and
                            int.from_bytes(p[12:16], 'big') == kind]
            self.assertEqual(len(room_packets), 1)
            self.assertNotIn(spell, self.m.groups)
        for actor in actors:
            self.assertIn(build_npc_leave(actor), closed)

    def connect_teeterboard_guest(self):
        panda.PandaSummonTests.setUpClass()
        self.catalog, self.profiles = panda.PandaSummonTests.catalog, panda.PandaSummonTests.profiles
        registry = Registry(clock=lambda: self.now)
        role, npcs = self.c.role, self.c.npcs
        self.online(registry, self.c, self.owner, npcs.scene)
        self.c.role, self.c.npcs = role, npcs
        self.terrain.activate(npcs.scene, self.owner, npcs.map_id)
        guest_id = self.owner + 1
        guest, update, _ = self.guest(registry, guest_id, '7' * 32)
        for coordinator in (self.c, guest):
            snapshot = coordinator.team_member
            coordinator.team_member = lambda previous=snapshot: dict(previous(), x=10000, y=20000)
            coordinator.team._publish()
        return registry, guest, update

    def place_teeterboard(self, spell):
        self.sample()
        self.cast(shangwan.ROOT, 1)
        self.now = self.m.cooldowns[self.owner, 0]
        self.sample()
        self.assertEqual(self.c.handle_request(0x172, panda.request(2, actor=self.owner, spell=spell)), [])
        panda.PandaSummonTests.height(self)
        self.m.poll()
        panda.PandaSummonTests.space(self, summon=None)
        self.m.poll()
        self.now = self.m.cooldowns[self.owner, 0]
        self.sample()
        return self.m.groups[spell]

    def test_teeterboard_leisure_seats_invited_guest_and_releases_both_players(self):
        self.wear(4049)
        registry, guest, update = self.connect_teeterboard_guest()
        guest_id = guest.role['actor_id']
        group = self.place_teeterboard(20182646)
        host, pet = group['actors']
        guest_manager = guest.fashion_summons
        guest_entry = guest.active[0].entry_skills

        def cast(coordinator, spell, flow, selected=host):
            request = fixture.request(spell, flow, actor=coordinator.role['actor_id'], selected=selected)
            return coordinator.handle_request(0x172, request)

        self.now += 3
        self.sample()
        self.assertTrue(update(placement_sequence=self.sequence))
        self.assertIn(0x17D, map(opcode, cast(guest, 20182647, 3)))
        out = cast(self.c, 20182648, 3)
        self.assertEqual(group['room'].occupants()[:4], [host, 0, self.owner, pet])
        wait = self.e.state['buffs'][str(self.owner)]['400471']
        self.assertIn(build_buff_add(self.owner, 400471, host, wait['serial'], 0,
                                     statuses=((12, 1), (54, 1)), run_forever=True), out)

        packet = struct.pack('>IIQQIQQI', 48, multi.INVITE, multi.INVITE, self.owner, multi.INVITE, host, guest_id, 1)
        reply, = self.c.handle_request(multi.INVITE, packet)
        self.assertEqual(struct.unpack_from('>iQ', reply, 12), (0, guest_id))
        self.assertIn(build_buff_add(pet, 400472, pet, 1, 0, run_forever=True), guest_manager.poll())
        self.assertIn(0x17D, map(opcode, cast(guest, 20182648, 4)))

        store = guest.active[2].store
        with patch.object(store, '_commit', side_effect=OSError('disk')):
            self.assertIn(0x17D, map(opcode, cast(guest, 20182647, 4)))
        self.assertEqual(group['room'].occupants()[:4], [host, 0, self.owner, pet])
        self.assertEqual(self.e.state['buffs'][str(self.owner)]['400471'], wait)

        out = cast(guest, 20182647, 4)
        self.assertIn(0x15F, map(opcode, out))
        self.assertEqual(group['room'].occupants()[:4], [host, guest_id, self.owner, pet])
        host_effects = group['duet_seats'][guest_id]['host_effects']
        self.assertEqual(set(host_effects), {'400455', '400475'})
        self.assertIn('400473', guest_entry.state['buffs'][str(guest_id)])
        owner_out = self.m.poll()
        self.assertIn(build_buff_remove(self.owner, 400471, wait['serial']), owner_out)
        for effect, source in ((host_effects['400455'], guest_id), (host_effects['400475'], host)):
            notice = build_buff_add(host, effect['id'], source, effect['serial'], 0, run_forever=True)
            self.assertIn(notice, out)
            self.assertIn(notice, owner_out)
        self.assertIn('400474', self.e.state['buffs'][str(self.owner)])

        self.now += 3
        self.sample()
        self.assertTrue(update(placement_sequence=self.sequence))
        self.assertIn(0x15F, map(opcode, cast(self.c, 20182652, 5, selected=0)))
        partner_out = guest_manager.poll()
        self.assertIn(20182653, {struct.unpack_from('>I', p, 12)[0] for p in partner_out if opcode(p) == 0x15F})
        owner_out = self.m.poll()
        for effect in host_effects.values():
            removed = build_buff_remove(host, effect['id'], effect['serial'])
            self.assertIn(removed, partner_out)
            self.assertIn(removed, owner_out)
        self.assertEqual(group['room'].occupants()[:4], [host, 0, 0, pet])
        self.assertNotIn('400474', self.e.state['buffs'][str(self.owner)])
        self.assertNotIn('400473', guest_entry.state['buffs'][str(guest_id)])
        self.assertNotIn('duet', group)

        self.now += 2
        self.sample()
        self.assertTrue(update(placement_sequence=self.sequence))
        reply, = self.c.handle_request(multi.INVITE, packet)
        self.assertEqual(struct.unpack_from('>iQ', reply, 12), (0, guest_id))
        guest_manager.poll()
        self.assertIn(0x15F, map(opcode, cast(guest, 20182647, 6)))
        self.now += 2
        self.sample()
        self.assertTrue(update(placement_sequence=self.sequence))
        out = cast(guest, 20182649, 7, selected=0)
        self.assertIn(0x15F, map(opcode, out))
        prop_effects = group['duet_seats'][guest_id]['prop_effects']
        effect, = (effect for actor, effect in prop_effects if actor == pet and effect['id'] == 400477)
        panda_pose = build_buff_add(pet, 400477, host, effect['serial'], round((group['until'] - self.now) * 1000))
        self.assertIn(panda_pose, out)
        self.assertIn(panda_pose, self.m.poll())
        invitation = registry.interaction_invites.inbox[guest.team.lease.token][host]
        self.assertIs(invitation.group, group)
        self.assertIn(panda_pose, registry.interaction_invites._scene_spawn(invitation, guest_id))
        self.assertIn(0x17D, map(opcode, cast(self.c, 20182648, 8)))
        self.m.clear_group(20182646)
        closed = guest_manager.poll()
        self.assertIn(20182652, {struct.unpack_from('>I', p, 12)[0] for p in closed if opcode(p) == 0x15F})
        for actor, effect in prop_effects:
            self.assertIn(build_buff_remove(actor, effect['id'], effect['serial']), closed)
        self.assertNotIn('400473', guest_entry.state['buffs'][str(guest_id)])

    def test_teeterboard_leisure_panda_uses_opposite_pose_and_clears_on_exit(self):
        self.wear(4049)
        group = self.place_teeterboard(20182646)
        host, pet = group['actors']
        self.assertIn(0x17D, map(opcode, self.cast(20182649, 3)))

        for seat, join, player_pose, panda_pose in ((1, 20182647, 400473, 400477), (2, 20182648, 400474, 400478)):
            with self.subTest(seat=seat):
                flow = seat * 10
                packet = fixture.request(join, flow, actor=self.owner, selected=host)
                self.assertIn(0x15F, map(opcode, self.c.handle_request(0x172, packet)))
                wait = self.e.state['buffs'][str(self.owner)]['400471']
                self.assertIn(0x17D, map(opcode, self.cast(20182649, flow + 1)))
                self.now += 2
                self.sample(battle=True)
                self.assertIn(0x17D, map(opcode, self.cast(20182649, flow + 1)))
                self.sample()
                state = deepcopy(self.e.state)
                with patch.object(self.store, '_commit', side_effect=OSError('disk')):
                    self.assertIn(0x17D, map(opcode, self.cast(20182649, flow + 1)))
                self.assertEqual(self.e.state, state)
                self.assertEqual(group['performance']['pose'], (400471, wait['serial']))

                out = self.cast(20182649, flow + 1)
                self.assertIn(build_buff_remove(self.owner, 400471, wait['serial']), out)
                self.assertIn(0x15F, map(opcode, out))
                self.assertEqual(group['room'].slot_of(self.owner), seat)
                self.assertEqual(group['room'].occupants()[3], pet)
                performance = group['performance']
                self.assertEqual(set(performance['host_effects']), {'400455', '400475'})
                self.assertEqual(performance['pose'][0], player_pose)
                prop_effects = {effect['id']: effect for actor, effect in performance['prop_effects'] if actor == pet}
                self.assertEqual(set(prop_effects), {400454, panda_pose})
                self.assertIn(build_buff_add(pet, 400454, self.owner, prop_effects[400454]['serial'], 0,
                                             run_forever=True), out)
                self.assertIn(build_buff_add(pet, panda_pose, host, prop_effects[panda_pose]['serial'],
                                             round((group['until'] - self.now) * 1000)), out)

                self.now += 2
                self.sample()
                self.assertIn(0x17D, map(opcode, self.cast(20182649, flow + 2)))
                out = self.cast(20182652, flow + 3)
                self.assertIn(0x15F, map(opcode, out))
                for bid, serial in performance['host_buffs']:
                    self.assertIn(build_buff_remove(host, bid, serial), out)
                for bid, effect in prop_effects.items():
                    self.assertIn(build_buff_remove(pet, bid, effect['serial']), out)
                self.assertNotIn(str(player_pose), self.e.state['buffs'][str(self.owner)])
                self.assertEqual(group['room'].occupants()[:4], [host, 0, 0, pet])
                self.now += 2
                self.sample()

    def test_teeterboard_competitive_invitation_countdown_and_forfeit(self):
        from skill_behavior_protocol import with_behavior
        from skill_protocol import build_cast_visual_probe

        self.wear(4049)
        _, guest, update = self.connect_teeterboard_guest()
        guest_id = guest.role['actor_id']
        group = self.place_teeterboard(20182624)
        host, pet = group['actors']
        remote = guest.fashion_summons
        guest_entry = guest.active[0].entry_skills

        def cast(coordinator, spell, flow, selected=host):
            request = fixture.request(spell, flow, actor=coordinator.role['actor_id'], selected=selected)
            return coordinator.handle_request(0x172, request)

        self.now += 2
        self.sample(x=9690)
        self.assertIn(0x17D, map(opcode, cast(self.c, 20182627, 3)))
        self.sample()
        self.assertTrue(update(placement_sequence=self.sequence))
        out = cast(self.c, 20182627, 3)
        visual = build_cast_visual_probe(20182627, self.owner, 3, routine=0x101, caster_direction=0.0, target=host)
        self.assertIn(with_behavior(visual, 20182738), out)
        waiting = self.e.state['buffs'][str(self.owner)]
        ready, solo = waiting['400451'], waiting['400453']
        self.assertIn(build_buff_add(self.owner, 400451, host, ready['serial'], 0,
                                     statuses=((12, 1), (54, 1)), run_forever=True), out)
        self.assertEqual(group['room'].occupants()[:4], [host, self.owner, 0, pet])
        tilt = group['performance']['host_effects']['400462']

        self.assertIn(0x17D, map(opcode, cast(guest, 20182631, 4)))
        payload = struct.pack('>IIQQIQQI', 48, multi.INVITE, multi.INVITE, self.owner, multi.INVITE, host, guest_id, 2)
        reply, = self.c.handle_request(multi.INVITE, payload)
        self.assertEqual(struct.unpack_from('>iQ', reply, 12), (0, guest_id))
        self.assertIn(build_buff_add(host, 400462, self.owner, tilt['serial'], 0, run_forever=True), remote.poll())
        self.assertIn(0x17D, map(opcode, cast(guest, 20182627, 4)))
        with patch.object(guest.active[2].store, '_commit', side_effect=OSError('disk')):
            self.assertIn(0x17D, map(opcode, cast(guest, 20182631, 4)))
        self.assertEqual(group['room'].occupants()[:4], [host, self.owner, 0, pet])
        self.assertNotIn('duet', group)

        out = cast(guest, 20182631, 4)
        guest_buffs = guest_entry.state['buffs'][str(guest_id)]
        countdown = guest_buffs['400452']
        self.assertEqual(guest_buffs['400451']['source'], guest_id)
        self.assertEqual(countdown['until'], self.now + 3)
        self.assertIn(build_buff_add(guest_id, 400452, guest_id, countdown['serial'], 3000,
                                     statuses=((12, 1), (54, 1))), out)
        leave = build_skill_change(20182630, forget=False, source_type=1)
        self.assertIn(leave, out)
        owner_out = self.m.poll()
        self.assertIn(leave, owner_out)
        self.assertIn(build_buff_remove(self.owner, 400453, solo['serial']), owner_out)
        self.assertEqual(group['room'].occupants()[:4], [host, self.owner, guest_id, pet])

        self.now += 3
        start = build_cast_visual_probe(20182640, guest_id, 0, routine=0x101,
                                        caster_direction=0.0, target=self.owner)
        self.assertTrue(update(placement_sequence=self.sequence + 1))
        self.assertNotIn(start, remote.poll())
        self.sample()
        before = self.e.state
        guest_out = remote.poll()
        self.assertIn(start, guest_out)
        self.assertIs(self.e.state, before)
        self.assertIn(build_buff_remove(host, 400462, tilt['serial']), guest_out)
        opposing_tilt = group['duet_seats'][guest_id]['host_effects']['400461']
        self.assertIn(build_buff_add(host, 400461, guest_id, opposing_tilt['serial'], 0, run_forever=True), guest_out)
        owner_out = self.m.poll()
        self.assertIn(start, owner_out)
        buffs = self.e.state['buffs'][str(self.owner)]
        self.assertEqual((buffs['400456']['source'], buffs['400458']['layers']), (guest_id, 1))
        qte = build_buff_add(self.owner, 400456, guest_id, buffs['400456']['serial'], 0, run_forever=True)
        self.assertIn(qte, owner_out)
        guest_buffs = guest_entry.state['buffs'][str(guest_id)]
        self.assertNotIn('400456', guest_buffs)
        self.assertNotIn('400452', guest_buffs)
        self.assertEqual((buffs['400484']['until'], guest_buffs['400484']['until']), (self.now + 12, self.now + 12))
        guest_out = remote.poll()
        self.assertIn(qte, guest_out)
        self.assertNotIn(start, guest_out)
        self.assertNotIn(start, self.m.poll())

        out = cast(self.c, 20182630, 5, selected=0)
        self.assertIn(build_buff_remove(self.owner, 400456, buffs['400456']['serial']), out)
        guest_out = remote.poll()
        self.assertIn(build_buff_remove(host, 400461, opposing_tilt['serial']), guest_out)
        forget = build_skill_change(20182630, forget=True, source_type=1)
        self.assertIn(forget, out)
        self.assertIn(forget, guest_out)
        self.assertIn(20182656, {struct.unpack_from('>I', p, 12)[0] for p in guest_out if opcode(p) == 0x15F})
        self.assertNotIn('400451', guest_entry.state['buffs'][str(guest_id)])
        self.assertNotIn('400452', guest_entry.state['buffs'][str(guest_id)])
        self.assertNotIn('400484', guest_entry.state['buffs'][str(guest_id)])
        self.assertEqual(group['room'].occupants()[:4], [host, 0, 0, pet])
        balance = group['stage']['birth_buffs']['400457']
        notice = build_buff_add(host, 400457, host, balance['serial'], 0, run_forever=True)
        self.assertIn(notice, guest_out)
        self.assertIn(notice, self.m.poll())

        self.now += 3
        self.sample()
        self.assertTrue(update(placement_sequence=self.sequence))
        reply, = self.c.handle_request(multi.INVITE, payload[:-4] + struct.pack('>I', 1))
        self.assertEqual(struct.unpack_from('>iQ', reply, 12), (0, guest_id))
        remote.poll()
        out = cast(guest, 20182627, 6)
        self.assertIn(build_buff_remove(host, 400457, balance['serial']), out)
        self.assertIn('400462', group['duet_seats'][guest_id]['host_effects'])
        self.assertNotIn('400457', group['stage']['birth_buffs'])
        self.assertIn(0x15F, map(opcode, cast(self.c, 20182631, 6)))

        self.now += 3
        self.sample()
        self.assertTrue(update(placement_sequence=self.sequence))
        start = build_cast_visual_probe(20182640, self.owner, 0, routine=0x101,
                                        caster_direction=0.0, target=guest_id)
        before = guest_entry.state
        self.assertIn(start, self.m.poll())
        self.assertIs(guest_entry.state, before)
        self.assertIn(start, remote.poll())
        self.assertEqual(guest_entry.state['buffs'][str(guest_id)]['400456']['source'], self.owner)
        self.assertIn(0x15F, map(opcode, cast(guest, 20182630, 7, selected=0)))
        self.m.poll()
        self.assertEqual(group['room'].occupants()[:4], [host, 0, 0, pet])

    def test_teeterboard_competitive_alternates_qte_results_and_settles_the_loser(self):
        self.wear(4049)
        _, guest, update = self.connect_teeterboard_guest()
        guest_id = guest.role['actor_id']
        group = self.place_teeterboard(20182624)
        host, pet = group['actors']
        remote = guest.fashion_summons
        guest_entry = guest.active[0].entry_skills

        def cast(coordinator, spell, flow, selected=0):
            request = fixture.request(spell, flow, actor=coordinator.role['actor_id'], selected=selected)
            return coordinator.handle_request(0x172, request)

        def tick(seconds):
            self.now += seconds
            self.sample()
            self.assertTrue(update(placement_sequence=self.sequence))

        def visual_ids(packets):
            return [struct.unpack_from('>I', p, 12)[0] for p in packets if opcode(p) == 0x15F]

        tick(1)
        self.assertIn(20182627, visual_ids(cast(self.c, 20182627, 3, host)))
        invite = struct.pack('>IIQQIQQI', 48, multi.INVITE, multi.INVITE, self.owner, multi.INVITE, host, guest_id, 2)
        reply, = self.c.handle_request(multi.INVITE, invite)
        self.assertEqual(struct.unpack_from('>iQ', reply, 12), (0, guest_id))
        remote.poll()
        self.assertIn(20182631, visual_ids(cast(guest, 20182631, 4, host)))
        self.assertIn(0x17D, map(opcode, cast(self.c, 20182625, 5)))
        tick(3)
        remote.poll()
        self.m.poll()
        self.assertEqual(group['duet']['turn'], self.owner)
        self.assertIn(0x17D, map(opcode, cast(guest, 20182625, 5)))

        old = deepcopy(self.e.state)
        rng = self.e.cosmetic_rng.getstate()
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            self.assertIn(0x17D, map(opcode, cast(self.c, 20182625, 5)))
        self.assertEqual((self.e.state, self.e.cosmetic_rng.getstate()), (old, rng))
        self.assertEqual(group['duet']['turn'], self.owner)

        for flow, caster, receiver, target_entry, spell, child, layers in (
                (5, self.c, remote, guest_entry, 20182625, 20182632, 1),
                (6, guest, self.m, self.e, 20182629, 20182632, 2),
                (7, self.c, remote, guest_entry, 20182625, 20182632, 2),
                (8, guest, self.m, self.e, 20182625, 20182632, 3),
                (9, self.c, remote, guest_entry, 20182625, 20182654, 4)):
            with self.subTest(flow=flow):
                if flow == 5:
                    self.now += 2
                    self.sample()
                else:
                    tick(1)
                rng = caster.active[0].entry_skills.cosmetic_rng
                rng.seed(20 if child == 20182654 else 0)
                unchanged = target_entry.state
                out = cast(caster, spell, flow)
                self.assertEqual(visual_ids(out), [spell, child])
                self.assertIs(target_entry.state, unchanged)
                self.assertIsNone(group['duet']['turn'])
                self.assertEqual(visual_ids(cast(caster, spell, flow)), [])
                buffs = target_entry.state['buffs'][str(target_entry.actor)]
                self.assertNotIn('400456', buffs)
                if flow == 5:
                    receiver.poll()
                    self.assertIs(target_entry.state, unchanged)
                    self.assertTrue(update(placement_sequence=self.sequence))
                received = receiver.poll()
                buffs = target_entry.state['buffs'][str(target_entry.actor)]
                self.assertEqual(buffs['400458']['layers'], layers)
                self.assertEqual(buffs['400456']['source'], caster.role['actor_id'])
                self.assertIn(build_buff_add(target_entry.actor, 400458, buffs['400458']['source'],
                                             buffs['400458']['serial'], 0, layers=layers, run_forever=True), received)
                self.assertEqual(group['duet']['turn'], target_entry.actor)

        self.assertIn('400480', guest_entry.state['buffs'][str(guest_id)])
        tick(1)
        lost = cast(guest, 20182629, 10)
        self.assertEqual(visual_ids(lost), [20182629, 20182657, 20182658])
        self.assertEqual(group['room'].occupants()[:4], [host, self.owner, 0, pet])
        self.assertIn(20182656, visual_ids(self.m.poll()))
        self.assertEqual(group['room'].occupants()[:4], [host, 0, 0, pet])
        self.assertNotIn('duet', group)
        for actor_entry in (self.e, guest_entry):
            active = actor_entry.state['buffs'][str(actor_entry.actor)]
            self.assertFalse({'400451', '400456', '400458', '400480', '400484'} & active.keys())

    def test_teeterboard_competitive_panda_countdown_counterturn_and_cleanup(self):
        self.wear(4049)
        group = self.place_teeterboard(20182624)
        host, pet = group['actors']

        def tick(seconds):
            self.now += seconds
            self.sample()
            return self.m.poll()

        def casts(packets):
            return [struct.unpack_from('>I', packet, 12)[0] for packet in packets if opcode(packet) == 0x15F]

        def sit(spell, flow):
            request = fixture.request(spell, flow, actor=self.owner, selected=host)
            return self.c.handle_request(0x172, request)

        self.assertIn(0x17D, map(opcode, self.cast(20182628, 3)))
        self.assertEqual(casts(sit(20182627, 3)), [20182627])
        tick(1)
        old = deepcopy(self.e.state)
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            self.assertIn(0x17D, map(opcode, self.cast(20182628, 4)))
        self.assertEqual(self.e.state, old)
        self.assertNotIn('duet', group)
        self.assertEqual(casts(self.cast(20182628, 4)), [20182628])
        state = self.e.state['buffs'][str(self.owner)]
        self.assertNotIn('400453', state)
        self.assertEqual(state['400463']['until'], self.now + 5)
        self.assertNotIn(20182645, casts(tick(4)))
        self.assertIn(0x17D, map(opcode, self.cast(20182625, 5)))
        self.assertEqual(casts(tick(1)), [20182645])
        state = self.e.state['buffs'][str(self.owner)]
        self.assertEqual((state['400456']['source'], state['400458']['layers']), (pet, 1))
        self.assertEqual(group['room'].occupants()[:4], [host, self.owner, 0, pet])
        self.assertIn('400455', group['performance']['host_effects'])
        self.assertEqual({effect['id'] for _, effect in group['performance']['prop_effects']}, {400454, 400469})
        self.assertEqual(casts(self.m.poll()), [])

        for flow, result, layers in ((5, 20182625, 2), (6, 20182629, 3)):
            with self.subTest(result=result):
                self.assertEqual(casts(self.cast(result, flow)), [result, 20182632])
                self.assertEqual(group['duet']['turn'], pet)
                self.assertIn(0x17D, map(opcode, self.cast(result, flow + 10)))
                self.assertEqual(casts(tick(1)), [])
                self.assertEqual(casts(tick(1)), [20182632])
                self.assertEqual(group['duet']['turn'], self.owner)
                state = self.e.state['buffs'][str(self.owner)]
                self.assertEqual((state['400456']['source'], state['400458']['layers']), (pet, layers))

        self.e.cosmetic_rng.seed(20)
        self.assertEqual(casts(self.cast(20182625, 7)), [20182625, 20182654])
        panda_buffs = {effect['id']: effect for _, effect in group['performance']['prop_effects']}
        self.assertEqual(panda_buffs[400458]['layers'], 4)
        self.assertIn(400480, panda_buffs)
        self.assertEqual(casts(tick(2)), [20182632])
        effects = group['performance']['prop_effects']
        out = self.cast(20182629, 8)
        self.assertEqual(casts(out), [20182629, 20182657])
        for actor, effect in effects:
            self.assertIn(build_buff_remove(actor, effect['id'], effect['serial']), out)
        self.assertEqual(group['room'].occupants()[:4], [host, 0, 0, pet])
        self.assertNotIn('duet', group)
        self.assertFalse({'400451', '400456', '400458', '400463', '400484'} & self.e.state['buffs'][str(self.owner)].keys())
        self.assertNotIn('400457', group['stage']['birth_buffs'])
        self.assertEqual(casts(tick(1)), [])
        reset = tick(1)
        self.assertEqual(casts(reset), [20182641])
        balance = group['stage']['birth_buffs']['400457']
        self.assertIn(build_buff_add(host, 400457, pet, balance['serial'], 0, run_forever=True), reset)
        self.assertEqual(casts(self.m.poll()), [])

        self.assertEqual(casts(sit(20182631, 9)), [20182631])
        tick(1)
        self.assertEqual(casts(self.cast(20182628, 10)), [20182628])
        tick(1)
        self.assertEqual(casts(self.cast(20182630, 11)), [20182630])
        self.assertEqual(casts(tick(5)), [])
        self.assertNotIn('duet', group)
        self.assertEqual(group['room'].occupants()[:4], [host, 0, 0, pet])

    def test_ground_ride_ends_when_rolling(self):
        self.wear(5560)
        self.sample()
        self.assertIn(0xDA3, map(opcode, self.cast(shangwan.ROOT, 1)))
        row = self.e.state['buffs'][str(self.owner)]['401813']
        out = self.cast(1107002, 2)
        self.assertIn(build_buff_remove(self.owner, 401813, row['serial']), out, self.e.last_result)
        self.assertNotIn('401813', self.e.state['buffs'][str(self.owner)])
        speed, = (decode_speed(packet) for packet in out if len(packet) == 32 and opcode(packet) == 0xDA3 and packet[22] == 11)
        baseline = next(decode_speed(packet) for packet in self.c.roles.scene_packets
                        if len(packet) == 32 and opcode(packet) == 0xDA3 and packet[22] == 11)
        self.assertEqual((speed['walk'], speed['back']), (baseline['walk'], baseline['back']))

    def test_wood_train_ride_and_leave_clear_both_original_effects(self):
        def speeds(packets):
            row, = (decode_speed(p) for p in packets if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11)
            return row['walk'], row['back']

        walk, back = speeds(self.c.roles.scene_packets)
        self.wear(5559)
        self.sample()
        grants = self.m.poll()
        for spell in (20201521, 20201522, 20201523):
            self.assertIn(build_skill_change(spell, forget=False, source_type=1), grants)
        self.assertEqual(speeds(self.cast(shangwan.ROOT, 1)), (walk + 500, max(0, back - 360)))
        before = deepcopy(self.e.state)
        own = before['buffs'][str(self.owner)]
        effects = [build_buff_remove(self.owner, bid, own[str(bid)]['serial']) for bid in (401824, 401828)]
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            failed = self.cast(20201523, 2)
        self.assertIn(0x17D, map(opcode, failed))
        self.assertNotIn(0xDA3, map(opcode, failed))
        self.assertEqual(self.e.state, before)
        stopped = self.cast(20201523, 2)
        self.assertEqual(speeds(stopped), (walk, back))
        for effect in effects:
            self.assertIn(effect, stopped)

        self.now += 1.01
        self.sample()
        self.assertEqual(speeds(self.cast(20201521, 3)), (walk + 500, max(0, back - 360)))
        self.assertEqual(speeds(self.wear(0)), (walk, back))
        for bid in ('401824', '401828'):
            self.assertNotIn(bid, self.e.state['buffs'][str(self.owner)])
        self.assertIn(0x17D, map(opcode, self.cast(20201523, 4)))

    def test_wood_train_incoming_buff_keeps_original_block_and_releases_tail_on_exit(self):
        from fashion_speed_skills import stage

        self.wear(5559)
        self.sample()
        self.cast(shangwan.ROOT, 1)
        before = deepcopy(self.e.state)
        state = deepcopy(before)
        worker = copy(self.e)
        packets = []
        with self.assertRaisesRegex(ValueError, 'original_shangwan_train_BuffIn_blocked'):
            worker.add_buff(state, self.owner, 401060, 1000, packets)
        self.assertEqual(state, before)
        self.assertEqual(packets, [])

        worker.add_buff(state, self.owner + 1, 1012, 1000, packets)
        self.assertIn('401828', state['buffs'][str(self.owner)])
        worker.add_buff(state, self.owner, 1012, 1000, packets)
        for bid in (401824, 401828):
            row = before['buffs'][str(self.owner)][str(bid)]
            self.assertIn(build_buff_remove(self.owner, bid, row['serial']), packets)
            self.assertNotIn(str(bid), state['buffs'][str(self.owner)])
        context = self.e.authority('snapshot', dict(spell=0, flow=0, target=0, observe_only=True))
        stage(self.e, state, context, packets)
        baseline = next(p for p in self.c.roles.scene_packets if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11)
        self.assertIn(baseline, packets)
        self.assertEqual(self.e.state, before)

    def test_snow_sled_gallop_requires_mana_and_ends_with_its_ride(self):
        def speeds(packets):
            return [(row['walk'], row['back']) for row in (
                decode_speed(p) for p in packets if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11)]

        (walk, back), = speeds(self.c.roles.scene_packets)
        self.wear(shangwan.SNOW_SLED)
        self.sample()
        start, stop = shangwan.GALLOP_START, shangwan.GALLOP_STOP
        self.assertIn(0x17D, map(opcode, self.cast(start, 1)))
        self.assertEqual(speeds(self.cast(shangwan.ROOT, 2)), [(walk + 420, back)])
        draft = deepcopy(self.store.state)
        maximum = draft.powers[1][1]
        draft.powers[1] = (60, maximum)
        self.store._commit(draft)
        failed = self.cast(start, 3)
        self.assertIn(0x17D, map(opcode, failed))
        self.assertEqual(speeds(failed), [])
        self.assertNotIn('11018', self.e.state['buffs'][str(self.owner)])

        draft = deepcopy(self.store.state)
        draft.powers[1] = (61, maximum)
        self.store._commit(draft)
        before, serial = deepcopy(self.e.state), self.e.serial
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            failed = self.cast(start, 3)
        self.assertIn(0x17D, map(opcode, failed))
        self.assertEqual((self.e.state, self.e.serial), (before, serial))
        self.assertEqual(speeds(failed), [])

        started = self.cast(start, 3)
        first = self.e.state['buffs'][str(self.owner)]['11018']
        self.assertIn(build_buff_add(self.owner, 11018, self.owner, first['serial'], 86400000,
                                     statuses=((22, 1),)), started)
        self.assertEqual(speeds(started), [(walk + 920, back)])
        self.assertEqual(self.store.state.powers[1], (61, maximum))
        from native_common_skills import mana_restore_blocked
        self.assertTrue(mana_restore_blocked(self.e, self.e.state, {}))
        self.assertEqual(speeds(self.cast(start, 4)), [])
        self.assertEqual(self.e.state['buffs'][str(self.owner)]['11018'], first)

        controlled, packets = deepcopy(self.e.state), []
        worker = copy(self.e)
        worker.state = controlled
        worker.add_buff(controlled, self.owner + 1, 3100, 1000, packets)
        self.assertIn('11018', controlled['buffs'][str(self.owner)])
        worker.add_buff(controlled, self.owner, 3100, 1000, packets)
        self.assertIn(FASHION_RIDE, controlled['status'])
        self.assertNotIn('11018', controlled['buffs'][str(self.owner)])
        self.assertIn(build_buff_remove(self.owner, 11018, first['serial']), packets)

        cancelled = self.cast(stop, 5)
        self.assertEqual(speeds(cancelled), [(walk + 420, back)])
        self.assertIn(build_buff_remove(self.owner, 11018, first['serial']), cancelled)
        self.assertFalse(mana_restore_blocked(self.e, self.e.state, {}))
        self.assertEqual(speeds(self.cast(stop, 6)), [])

        self.assertEqual(speeds(self.cast(start, 7)), [(walk + 920, back)])
        gallop = self.e.state['buffs'][str(self.owner)]['11018']
        off = self.cast(1108002, 8)
        off.extend(self.c.accepted_combat(self.c.active[0].poll_replies()))
        self.assertEqual(speeds(off), [(walk, back)])
        self.assertIn(build_buff_remove(self.owner, 11018, gallop['serial']), off)

        self.now += 3
        self.sample()
        self.assertEqual(speeds(self.cast(shangwan.ROOT, 9)), [(walk + 420, back)])
        self.assertEqual(speeds(self.cast(start, 10)), [(walk + 920, back)])
        gallop = self.e.state['buffs'][str(self.owner)]['11018']
        off = self.wear(0)
        self.assertEqual(speeds(off), [(walk, back)])
        self.assertIn(build_buff_remove(self.owner, 11018, gallop['serial']), off)

    def test_mount_charge_requires_native_gallop_and_preserves_normal_mount(self):
        from cooldown_protocol import CooldownRow, decode_cooldown
        from fashion_mount_charge import ROOT as charge
        from native_items import NormalItem
        from role_fashion_projection import _catalog

        self.assertIn(0x17D, map(opcode, self.cast(charge, 15)))
        self.c.role['level'] = 30
        draft = deepcopy(self.store.state)
        used = {item.position for item in draft.items}
        pos = next(p for p in range(draft.bag_slots) if p not in used)
        draft.items.append(NormalItem(2410212, draft.next_guid, 1, pos, flags=1))
        draft.next_guid += 1
        draft.powers[1] = (61, draft.powers[1][1])
        self.store._commit(draft)
        self.mall._restore()
        learned = self.c.handle_request(0x3E80, fixture.books.use(position=pos, flow=15, actor=self.owner))
        self.assertEqual(struct.unpack_from('>i', next(p for p in learned if opcode(p) == 0x3E81), 13)[0], 0)
        self.e = self.c.active[0].entry_skills
        self.e.clock = lambda: self.now
        self.assertIn(charge, self.c.profile['_literal_book_skills'])
        self.assertIn(0x17D, map(opcode, self.cast(charge, 15)))

        self.wear(shangwan.SNOW_SLED)
        self.sample()
        self.cast(shangwan.ROOT, 16)
        self.cast(shangwan.GALLOP_START, 17)
        self.assertIn('11018', self.e.state['buffs'][str(self.owner)])
        self.assertIn(0x17D, map(opcode, self.cast(charge, 18)))
        self.assertNotIn((self.owner, charge), self.m.cooldowns)

        mount = next(row['fashion_id'] for row in _catalog()['fashions'].values()
                     if row['item_id'] == 4013001 and 13 in row['allowed_set_slots'])
        self.wear(0, mount=mount)
        self.sample()
        self.cast(1108001, 19)
        self.c.accepted_combat(self.c.active[0].poll_replies())
        self.now += 1.21
        self.sample()
        self.c.accepted_combat(self.c.active[0].poll_replies())
        ride = self.e.state['buffs'][str(self.owner)]['11017']
        self.assertIn(0x17D, map(opcode, self.cast(charge, 20)))

        body = struct.pack('>IIHBBffQB', 0, shangwan.GALLOP_START, 21, 0, 0x33, 2.0740778, 0., 0, 0)
        packet = struct.pack('>IIQQI', 28 + len(body), 0x172, 0, self.owner, 0x172) + body
        started = self.c.handle_request(0x172, packet)
        gallop = self.e.state['buffs'][str(self.owner)]['11018']
        self.assertEqual(gallop['gallop_ride_serial'], ride['serial'])
        self.assertIn(build_buff_add(self.owner, 11018, self.owner, gallop['serial'], 86400000,
                                     statuses=((22, 1),)), started)
        self.assertEqual([decode_speed(p)['walk'] for p in started
                          if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11],
                         [decode_speed(p)['walk'] + 1100 for p in self.c.roles.scene_packets
                          if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11])
        for blocked_by in (12080, 8048, 8047):
            state, serial = deepcopy(self.e.state), self.e.serial
            self.e.add_buff(self.e.state, self.owner, blocked_by, 1000, [])
            self.assertIn(0x17D, map(opcode, self.cast(charge, 22)))
            self.e.state, self.e.serial = state, serial

        before = deepcopy(self.e.state)
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            failed = self.cast(charge, 22)
        self.assertIn(0x17D, map(opcode, failed))
        self.assertEqual(self.e.state, before)
        self.assertNotIn((self.owner, charge), self.m.cooldowns)

        request = bytearray(fixture.request(charge, 22, actor=self.owner))
        struct.pack_into('>f', request, 39, 0.75)
        out = self.c.handle_request(0x172, bytes(request))
        visual, = (p for p in out if opcode(p) == 0x15F)
        self.assertEqual(struct.unpack_from('>IQQBHHB', visual, 12), (charge, self.owner, 0, 0, 22, 0x101, 1))
        self.assertEqual(struct.unpack_from('>BBfB', visual, 38), (36, 0, 0.75, 1))
        self.assertEqual(CPU(visual[12:]).run(0x3BEFEF0), (0, len(visual)-12))
        self.assertEqual(self.e.state['buffs'][str(self.owner)]['11017'], ride)
        self.assertEqual(self.e.state['buffs'][str(self.owner)]['11018'], gallop)
        self.assertEqual([r for p in out if opcode(p) == 0x4269 for r in decode_cooldown(p)[1]],
                         [CooldownRow(1, charge, 60000, 60000), CooldownRow(0, 0, 700, 700),
                          CooldownRow(0, 9, 300, 300)])
        self.assertEqual(self.c.handle_request(0x172, bytes(request)), [])
        self.assertIn(0x17D, map(opcode, self.cast(charge, 23)))

        self.now += 0.35
        synced = {r.id: r for p in self.m.sync_cooldown() for r in decode_cooldown(p)[1]}
        self.assertNotIn(9, synced)
        self.assertEqual(synced[0].total, 700)
        self.assertLess(synced[charge].left, 60000)
        self.now += 60
        self.sample()
        stopped = self.cast(shangwan.GALLOP_STOP, 24)
        self.assertIn(build_buff_remove(self.owner, 11018, gallop['serial']), stopped)
        self.assertIn(0x17D, map(opcode, self.cast(charge, 25)))
        self.cast(shangwan.GALLOP_START, 26)
        gallop = self.e.state['buffs'][str(self.owner)]['11018']
        self.assertIn(build_buff_remove(self.owner, 11018, gallop['serial']), self.wear(0))
        self.assertNotIn('11018', self.e.state['buffs'][str(self.owner)])

    def test_legacy_wood_ox_exchange_collect_wear_and_drive(self):
        from native_purchase_store import Offer
        from static.test_campaign_coin_exchange import request as market_request
        from static.test_mall_voucher_exchange import request as role_request
        from static.test_native_market import error

        draft = deepcopy(self.store.state)
        self.store._deliver(draft, Offer('fixture.wood.ox.coin', 1801418, 105, 'points', 0, 1), 1)
        self.store._commit(draft)
        self.mall._restore()
        opened = market_request(self.owner, 1, 4259)
        self.c.handle_request(0x37de, opened)
        order = market_request(self.owner, 2, 4259, shelf=14400, sequence=14400)
        self.assertEqual(error(self.c.handle_request(0x37de, order)), 0)
        item = next(i for i in self.store.state.items if i.template_id == 8103198)
        self.assertEqual(item.flags & 1, 1)
        self.assertFalse(any(i.template_id == 1801418 for i in self.store.state.items))
        body = struct.pack('>BBHi', 1, 2, item.position, 8103198)
        packets = self.c.handle_request(0x48a, role_request(self.owner, 0x48a, 8103198, body))
        collected = next(p for p in packets if opcode(p) == 0x48b)
        self.assertEqual(struct.unpack_from('>iBi', collected, 12), (0, 1, 4610))
        self.assertFalse(any(i.template_id == 8103198 for i in self.store.state.items))

        self.wear(4610)
        self.sample()
        self.m.poll()
        baseline = next(decode_speed(p) for p in self.c.roles.scene_packets
                        if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11)
        ridden = self.cast(shangwan.ROOT, 101)
        values = self.e.state['buffs'][str(self.owner)]
        pose, mount = values['400919'], values['11017']
        self.assertEqual(self.e.state['status'][FASHION_RIDE], (400919, pose['serial'], mount['serial']))
        self.assertEqual([struct.unpack_from('>I', p, 12)[0] for p in ridden if opcode(p) == 0x15F],
                         [20170000, 20200810])
        speed, = (decode_speed(p) for p in ridden if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11)
        self.assertEqual((speed['walk'], speed['back']), (baseline['walk']+500, baseline['back']))
        boosted = self.cast(20200813, 102)
        speed, = (decode_speed(p) for p in boosted if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11)
        self.assertEqual(speed['walk'], baseline['walk']+1500)
        boost = self.e.state['buffs'][str(self.owner)]['400922']
        off = self.cast(1108002, 103)
        off.extend(self.c.accepted_combat(self.c.active[0].poll_replies()))
        self.assertIn(build_buff_remove(self.owner, 400919, pose['serial']), off)
        self.assertNotIn(FASHION_RIDE, self.e.state['status'])
        self.assertIn(build_skill_change(20200813, forget=True, source_type=1), off)
        speed, = (decode_speed(p) for p in off if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11)
        self.assertEqual(speed['walk'], baseline['walk']+1000)
        self.now += 3.01
        self.sample()
        ended = self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertIn(build_buff_remove(self.owner, 400922, boost['serial']), ended)
        speed, = (decode_speed(p) for p in ended if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11)
        self.assertEqual((speed['walk'], speed['back']), (baseline['walk'], baseline['back']))

    def test_mounted_fashion_uses_original_model_and_dismounts(self):
        variants = ((4296, 20200768, (400838,) * 3, 420, False),
                    (4610, 20200810, (400919, 400919, 400920), 500, False),
                    (5030, 20200878, (400983, 400984, 400985), 500, True),
                    (5780, 20201573, (401909, 401909, 401910), 500, True),
                    (5811, 20201586, (401954, 401960, 401961), 500, True),
                    (6000, 20201627, (401999,) * 3, 420, False),
                    (6014, 20201637, (402020, 402021, 402022), 420, False),
                    (6357, 20201772, (402161, 402162, 402163), 420, False),
                    (6458, 20201836, (402277,) * 3, 920, True),
                    (6970, 20201968, (402529, 402536, 402537), 500, True))
        for gender in range(3):
            if gender:
                fixture.SpatialTests.start(self, shangwan.ROOT, gender=gender)
                self.m = self.c.fashion_summons
                self.m.clock = lambda: self.now
            baseline = next(decode_speed(p) for p in self.c.roles.scene_packets
                            if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11)
            for flow, (fid, skill, models, bonus, learned) in enumerate(variants, 1):
                with self.subTest(gender=gender, fid=fid):
                    self.wear(fid)
                    self.wait_shangwan_shared_cooldown()
                    self.sample()
                    self.assertEqual(build_skill_change(skill, forget=False, source_type=1) in self.m.poll(), learned)
                    if not learned:
                        self.assertIn(0x17D, map(opcode, self.cast(skill, flow + 20)))
                    out = self.cast(skill if learned else shangwan.ROOT, flow)
                    own = self.e.state['buffs'][str(self.owner)]
                    ride = own['11017']
                    pose = own[str(models[gender])]
                    self.assertIn(build_buff_add(self.owner, 11017, self.owner, ride['serial'], 86400000,
                                                 statuses=((23, 1),)), out)
                    self.assertEqual(self.e.state['status'][FASHION_RIDE], (pose['id'], pose['serial'], ride['serial']))
                    speed, = (decode_speed(p) for p in out if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11)
                    self.assertEqual((speed['walk'], speed['back']), (baseline['walk'] + bonus, baseline['back']))
                    self.assertTrue(self.e.handles(1108002))
                    if fid in (4296, 6000):
                        self.now += 1.501
                        self.sample()
                        blocked = self.cast(shangwan.ROOT, flow + 40)
                        self.assertIn(0x17D, map(opcode, blocked))
                        self.assertIs(self.e.state['buffs'][str(self.owner)][str(pose['id'])], pose)
                    out = self.cast(1108002, flow + 10)
                    out.extend(self.c.accepted_combat(self.c.active[0].poll_replies()))
                    for row in (ride, pose):
                        self.assertIn(build_buff_remove(self.owner, row['id'], row['serial']), out, self.e.last_result)
                        self.assertNotIn(str(row['id']), self.e.state['buffs'][str(self.owner)])
                    self.assertNotIn(FASHION_RIDE, self.e.state['status'])
                    speed, = (decode_speed(p) for p in out if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11)
                    self.assertEqual((speed['walk'], speed['back']), (baseline['walk'], baseline['back']))

    def test_ride_temporary_speed_skills_use_original_lifetime_and_cooldown(self):
        def walk(packets):
            speed, = (decode_speed(p) for p in packets if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11)
            return speed['walk']

        base = walk(self.c.roles.scene_packets)
        variants = ((5780, True, ((20201575, 401911), (20201576, 401912))),
                    (4610, False, ((20200812, 400921), (20200813, 400922))))
        for index, (fid, grant_on_wear, effects) in enumerate(variants):
            with self.subTest(fid=fid):
                flow = 100 * index
                self.wear(fid)
                self.sample()
                worn = self.m.poll()
                grants = [build_skill_change(spell, forget=False, source_type=1) for spell, _ in effects]
                self.assertEqual([packet in worn for packet in grants], [grant_on_wear] * 2)
                if not grant_on_wear:
                    self.assertIn(0x17D, map(opcode, self.cast(effects[0][0], flow + 7)))
                mounted = self.cast(shangwan.ROOT, flow + 1)
                self.assertEqual(walk(mounted), base + 500)
                self.assertEqual([packet in mounted for packet in grants], [not grant_on_wear] * 2)
                pair = self.e.state['status'][FASHION_RIDE]
                for request_flow, ((spell, buff), amount) in enumerate(zip(effects, (-600, 1000), strict=True), flow + 2):
                    self.sample(battle=True)
                    self.assertIn(0x17D, map(opcode, self.cast(spell, request_flow + 20)))
                    self.sample()
                    self.assertEqual(walk(self.cast(spell, request_flow)), base + 500 + amount)
                    row = self.e.state['buffs'][str(self.owner)][str(buff)]
                    self.assertEqual(row['until'], self.now + 3)
                    self.assertEqual(self.m.cooldowns[self.owner, spell], self.now + 10)
                    self.assertEqual(self.e.state['status'][FASHION_RIDE], pair)
                    self.assertIn(0x17D, map(opcode, self.cast(spell, request_flow + 10)))
                    self.now += 3.01
                    self.sample()
                    expired = self.c.accepted_combat(self.c.active[0].poll_replies())
                    self.assertIn(build_buff_remove(self.owner, buff, row['serial']), expired)
                    self.assertEqual(walk(expired), base + 500)
                self.now += 7.01
                self.sample()
                self.assertEqual(walk(self.cast(effects[-1][0], flow + 6)), base + 1500)
                removed = self.wear(0)
                self.assertEqual(walk(removed), base)
                self.assertNotIn(str(effects[-1][1]), self.e.state['buffs'][str(self.owner)])
                if not grant_on_wear:
                    for spell, _ in effects:
                        self.assertIn(build_skill_change(spell, forget=True, source_type=1), removed)
                        self.assertFalse(self.e.handles(spell))

    def test_mounted_fashion_uses_original_11017_incoming_buff_exit(self):
        self.wear(6014)
        self.sample()
        self.cast(shangwan.ROOT, 1)
        state = deepcopy(self.e.state)
        worker = copy(self.e)
        packets = []
        bid, pose_serial, ride_serial = state['status'][FASHION_RIDE]
        worker.add_buff(state, self.owner + 1, 1012, 1000, packets)
        self.assertIn(FASHION_RIDE, state['status'])
        worker.add_buff(state, self.owner, 1012, 1000, packets)
        self.assertNotIn(FASHION_RIDE, state['status'])
        self.assertIn(build_buff_remove(self.owner, bid, pose_serial), packets)
        self.assertIn(build_buff_remove(self.owner, 11017, ride_serial), packets)
        self.assertIn(FASHION_RIDE, self.e.state['status'])

    def test_mounted_fashion_ignores_normal_mount_and_restores_speed(self):
        from role_fashion_projection import _catalog
        mount = next(row['fashion_id'] for row in _catalog()['fashions'].values()
                     if row['item_id'] == 4017508 and 13 in row['allowed_set_slots'])

        def speed(packets):
            p, = (decode_speed(p) for p in packets if len(p) == 32 and opcode(p) == 0xDA3 and p[22] == 11)
            return p['walk'], p['back']

        base_walk, base_back = speed(self.c.roles.scene_packets)
        for fid, ordinary in ((5811, 0), (6970, mount)):
            self.wear(fid, mount=ordinary)
            self.wait_shangwan_shared_cooldown()
            self.sample()
            self.m.poll()
            with patch.object(self.store, '_commit', side_effect=OSError('disk')):
                before = deepcopy(self.e.state)
                failed = self.cast(shangwan.ROOT, fid)
            self.assertIn(0x17D, map(opcode, failed))
            self.assertEqual(self.e.state, before)
            self.assertEqual(speed(self.cast(shangwan.ROOT, fid)), (base_walk + 500, base_back))
            self.assertNotIn('402394', self.e.state['buffs'][str(self.owner)])
            out = self.wear(0, mount=ordinary)
            self.assertEqual(speed(out), (base_walk, base_back))
            self.assertNotIn(FASHION_RIDE, self.e.state['status'])
            self.assertNotIn('11017', self.e.state['buffs'][str(self.owner)])

    def test_root_uses_white_feather_and_direct_child_uses_autumn_leaf(self):
        self.assertIn(0x17D, map(opcode, self.cast(shangwan.ROOT, 1)))
        self.wear(4465)
        glider = shangwan.GLIDERS[4465]
        grant = build_skill_change(glider.summon, forget=False, source_type=1)
        self.assertIn(grant, self.m.poll())
        self.assertIn(0x17D, map(opcode, self.cast(20201386, 2)))
        spawned = self.cast(shangwan.ROOT, 3)
        enter, = (p for p in spawned if opcode(p) == aircraft.AIR_ENTER)
        board, = (p for p in spawned if opcode(p) == aircraft.SYNC_GETON)
        rid = self.m.groups[shangwan.ROOT]['aircraft']
        cpu = CPU(enter[8:])
        self.assertEqual(cpu.run(0x3BD91A0), (0, len(enter)-8))
        self.assertEqual(struct.unpack('<IQIQQIiiiiiB', cpu.bytes(OUTPUT, 57)),
                         (aircraft.AIR_ENTER, rid, 16, self.owner, 0, 1_000_000,
                          0, 0, 10000, 20000, 1600, 0))
        cpu = CPU(board[8:])
        self.assertEqual(cpu.run(0x3C01F60), (0, len(board)-8))
        self.assertEqual(struct.unpack('<IIQBQ', cpu.bytes(OUTPUT, 25)),
                         (aircraft.SYNC_GETON, 19, rid, 1, self.owner))
        self.assertEqual(struct.unpack('<i', cpu.bytes(OUTPUT + 0xD9, 4)), (1,))
        self.assertEqual(self.cast(shangwan.ROOT, 3), [])

        self.wear(4482)
        cleaned = self.m.poll()
        self.assertEqual(cleaned[:2], [aircraft.getoff(rid, self.owner, vehicle=19), aircraft.leave(rid)])
        self.assertIn(build_skill_change(20201345, forget=True, source_type=1), cleaned)
        self.assertIn(build_skill_change(20201386, forget=False, source_type=1), cleaned)
        self.wait_shangwan_shared_cooldown()
        self.sample()
        cast = self.cast(20201386, 4)
        enter, = (p for p in cast if opcode(p) == aircraft.AIR_ENTER)
        self.assertEqual(struct.unpack_from('>I', enter, 20), (18,))
        self.assertIn('401616', self.e.state['buffs'][str(self.owner)])

    def test_direct_child_group67_alone_blocks_until_exact_expiry(self):
        from cooldown_protocol import CooldownRow, decode_cooldown
        from native_skill_cooldowns import binding

        actor, spell, flow = self.owner, 20201386, 1
        self.assertIn(shangwan.ROOT, self.c.profile['_literal_book_skills'])
        self.assertNotIn(spell, self.c.profile['_literal_book_skills'])
        self.wear(4482)
        self.assertIn(build_skill_change(spell, forget=False, source_type=1), self.m.poll())
        self.assertIn('401615', self.e.state['buffs'][str(actor)])
        cd = binding(spell)
        self.assertEqual((cd['cd_id'], cd['native_cd_ms']), (spell, 0))
        self.assertEqual([(g['id'], int(g['duration_ms'])) for g in cd['groups']],
                         [(0, 1000), (67, 1000)])
        self.assertEqual(self.m.cooldowns, {})
        self.m.cooldowns[(actor, 67)] = 101.
        self.now = 100.9375
        self.sample()
        disk = self.store.path.read_bytes()
        stored, before = deepcopy(self.store.state), deepcopy(self.e.state)
        entry_scope, entry_serial = self.e.scope, self.e.serial
        serial, seen, sent = self.m.serial, deepcopy(self.m.seen), len(self.sent)

        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer, \
             patch.object(self.m, '_reject', wraps=self.m._reject) as reject:
            out = self.cast(spell, flow)
        writer.assert_not_called()
        reject.assert_called_once()
        self.assertIn('共享冷却', str(reject.call_args.args[2]))
        self.assertIn(0x17D, map(opcode, out))
        self.assertFalse({aircraft.AIR_ENTER, aircraft.SYNC_GETON, 0x15F, 0x4269}.intersection(map(opcode, out)))
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(self.store.state, stored)
        self.assertEqual(self.e.state, before)
        self.assertEqual((self.e.scope, self.e.serial), (entry_scope, entry_serial))
        self.assertEqual(self.m.serial, serial)
        self.assertEqual(self.m.seen, seen)
        self.assertEqual(self.m.groups, {})
        self.assertIsNone(self.m.pending)
        self.assertEqual(self.m.cooldowns, {(actor, 67): 101.})
        self.assertEqual(self.m.shared_group_records, {})
        self.assertEqual(self.m.shared_group_sources, {})
        self.assertIsNone(self.m.performance_gcd)
        self.assertEqual(len(self.sent), sent)

        self.now = 101.
        self.sample()
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.cast(spell, flow)
            self.assertEqual(self.cast(spell, flow), [])
        writer.assert_called_once()
        self.assertNotIn(0x17D, map(opcode, out))
        self.assertIn(0x15F, map(opcode, out))
        group = self.m.groups[shangwan.ROOT]
        self.assertEqual((group['glider'].summon, group['glider'].config), (spell, 18))
        enter, = (p for p in out if opcode(p) == aircraft.AIR_ENTER)
        self.assertEqual(struct.unpack_from('>I', enter, 20), (18,))
        self.assertIn(aircraft.board(group['aircraft'], actor, vehicle=21, seat=1), out)
        self.assertIn('401616', self.e.state['buffs'][str(actor)])
        self.assertEqual(self.m.serial, serial + 1)
        self.assertEqual([r for p in out if opcode(p) == 0x4269 for r in decode_cooldown(p)[1]],
                         [CooldownRow(0, 0, 1000, 1000), CooldownRow(0, 67, 1000, 1000)])
        self.assertEqual(self.m.cooldowns, {(actor, 0): 102., (actor, 67): 102.})
        self.assertEqual(self.m.shared_group_records, {(actor, 67): (102., 1000)})
        self.assertEqual(self.m.shared_group_sources, {(actor, 67): (spell, 102., 1000)})
        self.assertEqual(self.m.performance_gcd, (actor, 102., 1000))
        self.assertEqual([r for p in self.m.sync_cooldown() for r in decode_cooldown(p)[1]],
                         [CooldownRow(0, 0, 1000, 1000), CooldownRow(0, 67, 1000, 1000)])
        self.now = 101.125
        self.assertEqual([r for p in self.m.sync_cooldown() for r in decode_cooldown(p)[1]],
                         [CooldownRow(0, 0, 875, 1000), CooldownRow(0, 67, 875, 1000)])
        self.now = 101.9375
        self.assertEqual([r for p in self.m.sync_cooldown() for r in decode_cooldown(p)[1]],
                         [CooldownRow(0, 0, 63, 1000), CooldownRow(0, 67, 63, 1000)])
        self.now = 102.
        self.assertEqual(self.m.sync_cooldown(), [])

    def test_failed_commit_can_retry_and_getoff_runs_after_original_delay(self):
        self.wear(4482)
        self.m.poll()
        original = deepcopy(self.e.state)
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            failed = self.cast(shangwan.ROOT, 1)
        self.assertEqual(opcode(failed[0]), 0x17D)
        self.assertEqual(self.e.state, original)
        self.assertNotIn(shangwan.ROOT, self.m.groups)

        self.sample(battle=True)
        self.assertIn(0x17D, map(opcode, self.cast(shangwan.ROOT, 1)))
        self.sample()
        self.assertIn(aircraft.AIR_ENTER, map(opcode, self.cast(shangwan.ROOT, 1)))
        rid = self.m.groups[shangwan.ROOT]['aircraft']
        self.assertEqual(list(map(opcode, self.cast(20201387, 2))), [0x15F])
        self.now += 0.1
        self.assertEqual(self.m.poll(), [])
        self.now += 0.11
        self.assertEqual(self.m.poll()[:2], [aircraft.getoff(rid, self.owner, vehicle=21), aircraft.leave(rid)])
        self.assertNotIn('401616', self.e.state['buffs'][str(self.owner)])
        self.assertNotIn(shangwan.ROOT, self.m.groups)

        self.sample()
        self.assertIn(0x17D, map(opcode, self.cast(shangwan.ROOT, 3)))
        self.now = self.m.cooldowns[self.owner, 0]
        self.sample()
        self.assertIn(aircraft.AIR_ENTER, map(opcode, self.cast(shangwan.ROOT, 3)))
        out = self.m.clear()
        self.assertIn(build_skill_change(20201386, forget=True, source_type=1), out)
        self.assertEqual(self.m.groups, {})

    def test_carpet_uses_its_own_config_buff_and_leave_delay(self):
        self.wear(4985)
        out = self.cast(shangwan.ROOT, 1)
        enter, = (p for p in out if opcode(p) == aircraft.AIR_ENTER)
        board, = (p for p in out if opcode(p) == aircraft.SYNC_GETON)
        rid = self.m.groups[shangwan.ROOT]['aircraft']
        self.assertEqual(struct.unpack_from('>I', enter, 20), (20,))
        self.assertEqual(board, aircraft.board(rid, self.owner, vehicle=23, seat=1))
        self.assertIn('401755', self.e.state['buffs'][str(self.owner)])
        self.assertIn(0x17D, map(opcode, self.cast(20201342, 2)))
        self.assertEqual(list(map(opcode, self.cast(20201480, 3))), [0x15F])
        self.now += 0.11
        self.assertEqual(self.m.poll()[:2], [aircraft.getoff(rid, self.owner, vehicle=23), aircraft.leave(rid)])

    def test_mall_autumn_blind_boxes_fly_all_four_original_vines(self):
        from native_purchase_store import PurchaseStore
        from static.test_mall_voucher_exchange import request as role_request
        from static.test_native_gifts import error as gift_error, request as use_gift
        from static.test_native_mall import request as buy

        def send(mid, flow, body):
            return self.c.handle_request(mid, role_request(self.owner, mid, flow, body))

        def result(packets, mid):
            packet, = [p for p in packets if opcode(p)==mid]
            return struct.unpack_from('>i',packet,12)[0]

        before = dict(self.store.state.wallets)
        bill = buy([(11503,3,38400,0),(11504,1,12800,1)],tick=400,actor=self.owner)
        self.assertEqual(result(self.c.handle_request(0x3a6b,bill),0x3a6c),0)
        self.assertEqual(self.store.state.wallets['points'],before['points']-38400)
        self.assertEqual(self.store.state.wallets['bound_points'],before['bound_points']-12800)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id==2491620),4)
        saved = self.store.path.read_bytes()
        self.assertEqual(result(self.c.handle_request(0x3a6b,bill),0x3a6c),0)
        self.assertEqual(self.store.path.read_bytes(),saved)

        tick = 410
        self.c.gifts.clock = lambda: float(tick)
        for _ in range(4):
            tick += 1
            gift = next(i for i in self.store.state.items if i.template_id==2491620)
            packet = use_gift(tick,gift.position,self.owner)
            self.c.gifts.randbelow = lambda _: 0
            self.assertEqual(gift_error(self.c.handle_request(0x3e80,packet)),0)
            saved = self.store.path.read_bytes()
            self.assertEqual(gift_error(self.c.handle_request(0x3e80,packet)),0)
            self.assertEqual(self.store.path.read_bytes(),saved)
        self.assertFalse(any(i.template_id==2491620 for i in self.store.state.items))

        variants = ((8109576,6696,43,20201882,402367,20201883),
                    (8109577,6697,44,20201885,402369,20201886),
                    (8109578,6698,45,20201888,402371,20201889),
                    (8109579,6699,46,20201891,402373,20201892))
        for index, (template, fid, config, summon, buff, off) in enumerate(variants,1):
            card, = [i for i in self.store.state.items if i.template_id==template]
            self.assertEqual(card.flags&1,1)
            packets = send(0x48a,420+index,struct.pack('>BBHi',1,2,card.position,template))
            collected = next(p for p in packets if opcode(p)==0x48b)
            self.assertEqual(struct.unpack_from('>iBi',collected,12),(0,1,fid))
            self.assertFalse(any(i.template_id==template for i in self.store.state.items))

            outfit = [0]*35
            outfit[12] = fid
            self.assertEqual(result(send(0x48a,430+index,struct.pack('>BB',2,index)+build_set_wire(outfit)+
                                         struct.pack('>i',430+index)),0x48b),0)
            self.assertEqual(result(send(0x48a,440+index,struct.pack('>BBi',3,index,440+index)),0x48b),0)

            self.wait_shangwan_shared_cooldown()
            self.sample()
            ridden = self.cast(shangwan.ROOT,450+index)
            enter, = [p for p in ridden if opcode(p)==aircraft.AIR_ENTER]
            self.assertEqual(struct.unpack_from('>I',enter,20)[0],config)
            self.assertIn(summon,{struct.unpack_from('>I',p,12)[0] for p in ridden if opcode(p)==0x15f})
            rid = self.m.groups[shangwan.ROOT]['aircraft']
            self.assertIn(aircraft.board(rid,self.owner,vehicle=40,seat=1),ridden)
            self.assertIn(str(buff),self.e.state['buffs'][str(self.owner)])
            self.assertIn(build_skill_change(off,forget=False,source_type=1),ridden)

            movement = shangwan.MOTION.pack(10100,20000,1620,0,0,500.,0,0,0,0.5,0.,0.,0.,0.,123)
            flown = send(shangwan.DRIVE_REQUEST,460+index,movement+b'\0')
            self.assertIn(shangwan.DRIVE_SYNC,map(opcode,flown))

            self.assertIn(0x15f,map(opcode,self.cast(off,470+index)))
            self.now += 0.21
            self.assertEqual(self.m.poll()[:2],[aircraft.getoff(rid,self.owner,vehicle=40),aircraft.leave(rid)])
            self.assertNotIn(shangwan.ROOT,self.m.groups)

        reloaded = PurchaseStore(self.store.path,self.owner,self.store.policies)
        self.assertEqual({fid:reloaded.state.fashion_owned[fid] for _,fid,*_ in variants},dict.fromkeys(range(6696,6700),0))
        self.assertEqual(reloaded.state.fashion_active,4)
        self.assertEqual(reloaded.state.fashion_sets,self.store.state.fashion_sets)

    def test_flower_koi_purchase_wear_and_share_original_aircraft(self):
        from mall_protocol import decode_buy_request
        from native_purchase_store import PurchaseStore
        from role_fashion_projection import project_role_fashion
        from static.test_mall_voucher_exchange import request as role_request
        from static.test_native_mall import request as buy

        template, fashion_id = 7101071, shangwan.FLOWER_KOI_FASHION

        def result(packets, mid):
            packet, = [p for p in packets if opcode(p) == mid]
            return struct.unpack_from('>i', packet, 12)[0]

        def wardrobe(flow, body):
            return self.c.handle_request(0x48A, role_request(self.owner, 0x48A, flow, body))

        def send(coordinator, mid, body):
            return coordinator.handle_request(mid, role_request(coordinator.role['actor_id'], mid, 1, body))

        now = int(self.store.wall_clock())
        self.store.wall_clock = lambda: now
        bill = buy([(6532, 1, 98000, 0)], tick=500, actor=self.owner)
        points = self.store.state.wallets['points']
        self.assertEqual(result(self.c.handle_request(0x3A6B, bill), 0x3A6C), 0)
        self.assertEqual(self.store.state.wallets['points'], points - 98000)
        saved = self.store.path.read_bytes()
        self.assertEqual(result(self.c.handle_request(0x3A6B, bill), 0x3A6C), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        bound_bill = buy([(6533, 1, 98000, 1)], tick=501, actor=self.owner)
        row, = decode_buy_request(bound_bill, self.owner)['rows']
        (bound_offer, quantity), = self.mall.catalog.quote(row, now=now)
        self.assertEqual((bound_offer.template_id, bound_offer.currency, quantity), (template, 'bound_points', 1))

        card, = [i for i in self.store.state.items if i.template_id == template]
        outfit = [0] * 35
        outfit[12] = fashion_id
        self.assertEqual(result(wardrobe(510, struct.pack('>BBHi', 1, 2, card.position, template)), 0x48B), 0)
        self.assertEqual(result(wardrobe(511, bytes((2, 1)) + build_set_wire(outfit) + struct.pack('>i', 511)), 0x48B), 0)
        self.assertEqual(result(wardrobe(512, struct.pack('>BBi', 3, 1, 512)), 0x48B), 0)
        self.assertEqual(project_role_fashion(self.store.state)['equipment'][28], template)

        panda.PandaSummonTests.setUpClass()
        self.catalog, self.profiles = panda.PandaSummonTests.catalog, panda.PandaSummonTests.profiles
        registry = Registry(clock=lambda: self.now)
        role, npcs = self.c.role, self.c.npcs
        self.online(registry, self.c, self.owner, npcs.scene)
        self.c.role, self.c.npcs = role, npcs
        self.terrain.activate(npcs.scene, self.owner, 10001)
        self.sample()
        guest_id = self.owner + 1
        guest, _, _ = self.guest(registry, guest_id, 'e' * 32)
        for coordinator in (self.c, guest):
            snapshot = coordinator.team_member
            coordinator.team_member = lambda previous=snapshot: dict(previous(), x=10000, y=20000)
            coordinator.team._publish()

        replies = self.cast(shangwan.ROOT, 513)
        enter, = (p for p in replies if opcode(p) == aircraft.AIR_ENTER)
        rid = self.m.groups[shangwan.ROOT]['aircraft']
        self.assertEqual(struct.unpack_from('>QIQQI', enter, 12), (rid, 5, self.owner, 0, 1000))
        self.assertEqual([struct.unpack_from('>I', p, 12)[0] for p in replies if opcode(p) == 0x15F],
                         [shangwan.ROOT, 20182668])
        self.assertIn('400498', self.e.state['buffs'][str(self.owner)])
        owner_board = aircraft.board(rid, self.owner, vehicle=9)
        self.assertEqual(send(self.c, aircraft.GETON_REQUEST, struct.pack('>Q', rid)),
                         [owner_board, aircraft.geton_result(rid, 0)])
        self.assertEqual(send(self.c, aircraft.INVITE_REQUEST, struct.pack('>Q', guest_id)),
                         [aircraft.invite_result(guest_id, 0)])
        self.assertEqual(guest.fashion_summons.poll(), [enter, owner_board, aircraft.invite_ask(self.owner)])
        guest_board = aircraft.board(rid, guest_id, vehicle=9, seat=2)
        self.assertEqual(send(guest, aircraft.INVITE_ANSWER, struct.pack('>QI', self.owner, 1)), [guest_board])
        self.assertIn(guest_board, self.m.poll())
        movement = shangwan.MOTION.pack(10100, 20000, 1620, 0, 0, 500., 0, 0, 0, 0.5, 0., 0., 0., 0., 123)
        steering = struct.pack('>ii', 2, 1)
        self.assertEqual(send(self.c, aircraft.TAKE_SEAT_REQUEST, steering), [aircraft.seat_result(rid, 2, 1, 0)])
        self.assertEqual(send(guest, aircraft.TAKE_SEAT_REQUEST, steering),
                         [aircraft.seat_result(rid, 2, 1, SKILL_RESTRICTED)])
        seated, = guest.fashion_summons.poll()
        self.assertEqual(seated, aircraft.response(0x6F81, struct.pack('>BQQii', 0, rid, self.owner, 2, 1)))
        self.assertEqual(send(self.c, aircraft.TAKE_SEAT_REQUEST, steering), [aircraft.seat_result(rid, 2, 1, 0)])
        self.assertEqual(guest.fashion_summons.poll(), [])
        moved, = send(self.c, shangwan.DRIVE_REQUEST, movement + b'\0')
        self.assertEqual(opcode(moved), shangwan.DRIVE_SYNC)
        self.assertEqual(guest.fashion_summons.poll(), [moved])
        self.assertEqual(send(self.c, 0x6F7F, b'\0'), [aircraft.response(0x6F80, bytes(4))])
        self.assertEqual(guest.fashion_summons.poll(), [
            aircraft.response(0x6F81, struct.pack('>BQQ', 1, rid, self.owner))])
        self.assertTrue(self.m.groups[shangwan.ROOT]['boarded'])
        self.assertEqual(self.m.groups[shangwan.ROOT]['position'], (10100, 20000, 1620, 0))
        self.assertEqual(send(self.c, shangwan.DRIVE_REQUEST, movement + b'\0'), [])
        self.assertEqual(send(self.c, 0x6F7F, b'\0'), [
            aircraft.response(0x6F80, struct.pack('>I', SKILL_RESTRICTED))])
        late, _, _ = self.guest(registry, guest_id + 1, 'f' * 32)
        snapshot = late.team_member
        late.team_member = lambda: dict(snapshot(), x=10100, y=20000)
        late.team._publish()
        self.assertEqual(late.fashion_summons.poll(), [
            aircraft.enter(rid, self.owner, (10100, 20000, 1620, 0), 0.5, config=5, energy=1000),
            owner_board, guest_board])
        self.assertEqual(send(guest, aircraft.TAKE_SEAT_REQUEST, steering), [aircraft.seat_result(rid, 2, 1, 0)])
        self.assertEqual(send(self.c, aircraft.TAKE_SEAT_REQUEST, steering),
                         [aircraft.seat_result(rid, 2, 1, SKILL_RESTRICTED)])
        self.assertEqual(send(self.c, aircraft.LEAVE_SEAT_REQUEST, b'\0'),
                         [aircraft.leave_seat_result(SKILL_RESTRICTED)])
        self.assertEqual(send(self.c, shangwan.DRIVE_REQUEST, movement + b'\0'), [])
        self.assertNotIn(shangwan.DRIVE_SYNC, map(opcode, send(late, shangwan.DRIVE_REQUEST, movement + b'\0')))
        guest_seated = aircraft.ship_seat_notify(rid, guest_id, (2, 1))
        guest_movement = struct.pack('>i', 10200) + movement[4:] + b'\0'
        guest_moved, = send(guest, shangwan.DRIVE_REQUEST, guest_movement)
        self.assertEqual(opcode(guest_moved), shangwan.DRIVE_SYNC)
        self.assertEqual(self.m.poll(), [guest_seated, guest_moved])
        self.assertEqual(late.fashion_summons.poll(), [guest_seated, guest_moved])
        self.assertEqual(guest.fashion_summons.poll(), [])
        last_move, = send(guest, shangwan.DRIVE_REQUEST, struct.pack('>i', 10250) + guest_movement[4:])
        self.assertEqual(send(guest, aircraft.LEAVE_SEAT_REQUEST, b'\0'), [aircraft.leave_seat_result(0)])
        guest_floated = aircraft.ship_seat_notify(rid, guest_id, None)
        self.assertEqual(self.m.poll(), [last_move, guest_floated])
        self.assertEqual(late.fashion_summons.poll(), [last_move, guest_floated])
        self.assertEqual(send(guest, shangwan.DRIVE_REQUEST, guest_movement), [])
        self.assertEqual(send(guest, aircraft.TAKE_SEAT_REQUEST, steering), [aircraft.seat_result(rid, 2, 1, 0)])
        self.assertIn(guest_seated, self.m.poll())
        guest_off = aircraft.getoff(rid, guest_id, vehicle=9)
        leave = guest.handle_request(0x172, fixture.request(shangwan.VEHICLE_OFF, 1, actor=guest_id))
        self.assertIn(guest_off, leave)
        self.assertIn(0x15F, map(opcode, leave))
        self.assertIn(guest_floated, self.m.poll())
        self.assertNotIn(shangwan.DRIVE_SYNC, map(opcode, send(guest, shangwan.DRIVE_REQUEST, guest_movement)))
        self.assertEqual(send(self.c, aircraft.TAKE_SEAT_REQUEST, steering), [aircraft.seat_result(rid, 2, 1, 0)])
        self.assertEqual(send(self.c, shangwan.DRIVE_REQUEST, movement + b'\0'), [moved])
        self.assertEqual(guest.fashion_summons.poll(), [seated, moved])
        self.assertEqual(send(self.c, aircraft.INVITE_REQUEST, struct.pack('>Q', guest_id)),
                         [aircraft.invite_result(guest_id, 0)])
        self.assertEqual(guest.fashion_summons.poll(), [aircraft.invite_ask(self.owner)])
        self.assertEqual(send(guest, aircraft.INVITE_ANSWER, struct.pack('>QI', self.owner, 1)), [guest_board])
        self.assertEqual(send(self.c, aircraft.LEAVE_SEAT_REQUEST, b'\0'), [aircraft.leave_seat_result(0)])
        self.assertEqual(send(guest, aircraft.TAKE_SEAT_REQUEST, steering), [aircraft.seat_result(rid, 2, 1, 0)])
        owner_updates = self.m.poll()
        self.assertLess(owner_updates.index(guest_board), owner_updates.index(guest_seated))
        guest.team.detach()
        self.assertEqual(send(self.c, aircraft.TAKE_SEAT_REQUEST, steering), [aircraft.seat_result(rid, 2, 1, 0)])
        self.assertEqual(send(self.c, shangwan.DRIVE_REQUEST, movement + b'\0'), [moved])
        self.assertIn(guest_floated, self.m.poll())
        self.assertIn(aircraft.getoff(rid, self.owner, vehicle=9), send(self.c, aircraft.GETOFF_REQUEST, b'\0'))
        self.assertIn(aircraft.getoff(rid, self.owner, vehicle=9), late.fashion_summons.poll())
        self.assertEqual(send(self.c, aircraft.GETON_REQUEST, struct.pack('>Q', rid)),
                         [owner_board, aircraft.geton_result(rid, 0)])
        self.assertEqual(send(self.c, shangwan.DRIVE_REQUEST, movement + b'\0'), [])
        self.assertIn(aircraft.leave(rid), self.wear(0) + self.m.poll())
        self.assertNotIn(shangwan.ROOT, self.m.groups)
        self.assertNotIn('400498', self.e.state['buffs'][str(self.owner)])
        reloaded = PurchaseStore(self.store.path, self.owner, self.store.policies)
        self.assertEqual(reloaded.state.fashion_owned[fashion_id], 0)
        self.assertEqual(reloaded.state.fashion_sets[1], build_set_wire(outfit).hex())

    def test_auto_boarded_glider_can_float_and_return_to_its_original_cockpit(self):
        self.wear(4465)
        self.sample()
        self.assertIn(aircraft.AIR_ENTER, map(opcode, self.cast(shangwan.ROOT, 1)))
        group = self.m.groups[shangwan.ROOT]
        rid = group['aircraft']

        def send(mid, body):
            return self.c.handle_request(mid, struct.pack('>IIQQI', 28 + len(body), mid, 0, self.owner, mid) + body)

        disk = self.store.path.read_bytes()
        self.assertEqual(send(aircraft.LEAVE_SEAT_REQUEST, b'\x01'), [])
        self.assertEqual(send(aircraft.LEAVE_SEAT_REQUEST, b'\0'), [aircraft.leave_seat_result(0)])
        self.assertTrue(group['boarded'])
        self.assertIn('401519', self.e.state['buffs'][str(self.owner)])
        self.assertEqual(send(aircraft.TAKE_SEAT_REQUEST, struct.pack('>ii', 2, 1)),
                         [aircraft.seat_result(rid, 2, 1, SKILL_RESTRICTED)])
        self.assertIsNone(group['seat'])
        self.assertEqual(send(aircraft.TAKE_SEAT_REQUEST, struct.pack('>ii', 1, 1)),
                         [aircraft.seat_result(rid, 1, 1, 0)])
        self.assertEqual(group['seat'], (1, 1))
        self.assertEqual(self.store.path.read_bytes(), disk)

    def test_glider_fuel_ages_before_boarding_and_expires_for_the_passenger_pilot(self):
        self.wear(3661)
        panda.PandaSummonTests.setUpClass()
        self.catalog, self.profiles = panda.PandaSummonTests.catalog, panda.PandaSummonTests.profiles
        registry = Registry(clock=lambda: self.now)
        role, npcs = self.c.role, self.c.npcs
        self.online(registry, self.c, self.owner, npcs.scene)
        self.c.role, self.c.npcs = role, npcs
        self.terrain.activate(npcs.scene, self.owner, 10001)
        self.sample()
        start = self.now
        self.assertIn(aircraft.AIR_ENTER, map(opcode, self.cast(shangwan.ROOT, 1)))
        group = self.m.groups[shangwan.ROOT]
        rid = group['aircraft']

        def send(coordinator, mid, body):
            actor = coordinator.role['actor_id']
            return coordinator.handle_request(mid, struct.pack('>IIQQI', 28 + len(body), mid, 0, actor, mid) + body)

        self.now = start + 0.9
        self.sample()
        guest_id = self.owner + 1
        guest, _, _ = self.guest(registry, guest_id, 'e' * 32)
        viewer, _, _ = self.guest(registry, guest_id + 1, 'f' * 32)
        for coordinator in (self.c, guest, viewer):
            snapshot = coordinator.team_member
            coordinator.team_member = lambda previous=snapshot: dict(previous(), x=10000, y=20000)
            coordinator.team._publish()
        initial, = viewer.fashion_summons.poll()
        self.assertEqual(initial, aircraft.enter(rid, self.owner, group['position'], 0., config=6, energy=999))
        self.assertFalse(group['boarded'])
        self.assertIn(aircraft.geton_result(rid, 0), send(self.c, aircraft.GETON_REQUEST, struct.pack('>Q', rid)))
        self.assertEqual(send(self.c, aircraft.INVITE_REQUEST, struct.pack('>Q', guest_id)),
                         [aircraft.invite_result(guest_id, 0)])
        self.assertIn(aircraft.invite_ask(self.owner), guest.fashion_summons.poll())
        self.assertIn(aircraft.board(rid, guest_id, vehicle=10, seat=2),
                      send(guest, aircraft.INVITE_ANSWER, struct.pack('>QI', self.owner, 1)))
        steering = struct.pack('>ii', 2, 1)
        self.assertEqual(send(guest, aircraft.TAKE_SEAT_REQUEST, steering), [aircraft.seat_result(rid, 2, 1, 0)])
        seated = aircraft.ship_seat_notify(rid, guest_id, (2, 1))
        self.assertIn(seated, self.m.poll())
        self.assertIn(seated, viewer.fashion_summons.poll())

        self.now = start + 899.999
        position = (10100, 20000, 1620, 0)
        move = shangwan.MOTION.pack(*position, 0, 500., 0, 0, 0, 0.5, 0., 0., 0., 0., 123) + b'\0'
        moved, = send(guest, shangwan.DRIVE_REQUEST, move)
        self.assertEqual(opcode(moved), shangwan.DRIVE_SYNC)
        self.now = start + 900
        self.assertEqual(send(guest, shangwan.DRIVE_REQUEST, struct.pack('>i', 10300) + move[4:]), [])
        self.assertEqual(group['position'], position)
        self.assertTrue(group['boarded'])
        self.assertIsNone(group['guest_pilot'])
        empty = aircraft.response(0x7802, struct.pack('>Qi', rid, 0))
        floated = aircraft.ship_seat_notify(rid, guest_id, None)
        self.assertEqual(guest.fashion_summons.poll(), [empty])
        self.assertEqual(viewer.fashion_summons.poll(), [moved, floated, empty])
        self.assertCountEqual(self.m.poll(), [moved, floated, empty])
        for manager in (self.m, guest.fashion_summons, viewer.fashion_summons):
            self.assertEqual(manager.poll(), [])
        self.assertEqual(send(self.c, aircraft.TAKE_SEAT_REQUEST, steering),
                         [aircraft.seat_result(rid, 2, 1, SKILL_RESTRICTED)])
        self.assertEqual(send(guest, aircraft.TAKE_SEAT_REQUEST, steering),
                         [aircraft.seat_result(rid, 2, 1, SKILL_RESTRICTED)])

        snapshot = viewer.team_member
        viewer.team_member = lambda: dict(snapshot(), x=50000)
        viewer.team._publish()
        self.assertIn(aircraft.leave(rid), viewer.fashion_summons.poll())
        viewer.team_member = snapshot
        viewer.team._publish()
        observed = viewer.fashion_summons.poll()
        self.assertEqual(observed[0], aircraft.enter(rid, self.owner, position, 0.5, config=6, energy=0))
        self.assertNotIn(empty, observed)
        self.assertIn(aircraft.getoff(rid, self.owner, vehicle=10), self.cast(shangwan.VEHICLE_OFF, 2))
        self.sample()
        enter, = (p for p in self.cast(shangwan.ROOT, 3) if opcode(p) == aircraft.AIR_ENTER)
        self.assertEqual(struct.unpack_from('>QIQQI', enter, 12),
                         (self.m.groups[shangwan.ROOT]['aircraft'], 6, self.owner, 0, 1000))
        self.assertNotEqual(self.m.groups[shangwan.ROOT]['aircraft'], rid)

    def test_legacy_lantern_stops_at_empty_fuel_and_cloud_does_not_consume_it(self):
        def send(mid, body):
            return self.c.handle_request(mid, struct.pack('>IIQQI', 28 + len(body), mid, 0, self.owner, mid) + body)

        move = shangwan.MOTION.pack(10100, 20000, 1620, 0, 0, 500., 0, 0, 0, 0.5, 0., 0., 0., 0., 123) + b'\0'
        self.wear(2572)
        self.sample()
        start = self.now
        self.assertIn(aircraft.AIR_ENTER, map(opcode, self.cast(shangwan.ROOT, 1)))
        group = self.m.groups[shangwan.ROOT]
        rid = group['aircraft']
        self.assertIn(aircraft.geton_result(rid, 0), send(aircraft.GETON_REQUEST, struct.pack('>Q', rid)))
        self.now = start + 899.999
        self.assertIn(shangwan.DRIVE_SYNC, map(opcode, send(shangwan.DRIVE_REQUEST, move)))
        self.now = start + 900
        self.assertEqual(send(shangwan.DRIVE_REQUEST, move), [aircraft.energy_notify(rid, 0)])
        self.assertTrue(group['boarded'])
        self.assertEqual(send(shangwan.DRIVE_REQUEST, move), [])
        self.assertIn(aircraft.getoff(rid, self.owner, vehicle=6), self.cast(shangwan.VEHICLE_OFF, 2))

        self.wear(1015)
        self.sample()
        self.assertIn(aircraft.AIR_ENTER, map(opcode, self.cast(shangwan.ROOT, 3)))
        group = self.m.groups[shangwan.ROOT]
        rid = group['aircraft']
        self.assertIn(aircraft.geton_result(rid, 0), send(aircraft.GETON_REQUEST, struct.pack('>Q', rid)))
        self.now += 1801
        self.assertEqual(send(aircraft.TAKE_SEAT_REQUEST, struct.pack('>ii', 1, 1)), [aircraft.seat_result(rid, 1, 1, 0)])
        self.assertIn(shangwan.DRIVE_SYNC, map(opcode, send(shangwan.DRIVE_REQUEST, move)))
        self.assertEqual(send(aircraft.LEAVE_SEAT_REQUEST, b'\0'), [aircraft.leave_seat_result(0)])
        self.assertEqual(group['enter'], aircraft.enter(rid, self.owner, group['position'], 0.5,
                                                        config=14, energy=2000))

    def test_added_outfits_cast_their_own_native_variant(self):
        variants = (
            (4850, 19, 22, 20201439, 401688, 20201440, 1600),
            (5226, 21, 24, 20201494, 401782, 20201495, 1600),
            (5267, 22, 25, 20201501, 401801, 20201502, 1501),
            (5582, 23, 26, 20201529, 401831, 20201530, 1600),
            (5154, 26, 29, 20201589, 401965, 20201590, 1600),
            (6015, 22, 25, 20201638, 402025, 20201639, 1501),
            (6016, 22, 25, 20201641, 402027, 20201642, 1501),
            (6017, 22, 25, 20201644, 402029, 20201645, 1501),
            (6186, 42, 28, 20201769, 402157, 20201770, 1600),
            (6696, 43, 40, 20201882, 402367, 20201883, 1600),
            (6697, 44, 40, 20201885, 402369, 20201886, 1600),
            (6698, 45, 40, 20201888, 402371, 20201889, 1600),
            (6699, 46, 40, 20201891, 402373, 20201892, 1600),
            (6700, 47, 41, 20201894, 402375, 20201895, 1600),
            (6978, 53, 45, 20202002, 402562, 20202003, 1501),
            (8138, 54, 46, 20202025, 402622, 20202026, 1600),
        )
        extra_forget = None
        for flow, (fashion, config, vehicle, spell, buff, off, z) in enumerate(variants, 1):
            with self.subTest(fashion=fashion):
                self.wear(fashion)
                self.wait_shangwan_shared_cooldown()
                self.sample()
                out = self.cast(shangwan.ROOT, flow)
                if extra_forget is not None:
                    self.assertIn(extra_forget, out)
                if fashion in (4850, 5582, 6696, 6697, 6698, 6699, 6700, 8138):
                    self.assertIn(build_skill_change(off, forget=False, source_type=1), out)
                    extra_forget = build_skill_change(off, forget=True, source_type=1)
                else:
                    extra_forget = None
                enter, = (p for p in out if opcode(p) == aircraft.AIR_ENTER)
                self.assertEqual(struct.unpack_from('>I', enter, 20), (config,))
                self.assertEqual(struct.unpack_from('>i', enter, 60), (z,))
                rid = self.m.groups[shangwan.ROOT]['aircraft']
                self.assertIn(aircraft.board(rid, self.owner, vehicle=vehicle, seat=1), out)
                self.assertIn(spell, {struct.unpack_from('>I', packet, 12)[0]
                                      for packet in out if opcode(packet) == 0x15F})
                self.assertIn(str(buff), self.e.state['buffs'][str(self.owner)])
                self.assertEqual(list(map(opcode, self.cast(off, 50 + flow))), [0x15F])
                self.now += 0.21
                self.assertEqual(self.m.poll()[:2], [aircraft.getoff(rid, self.owner, vehicle=vehicle),
                                                    aircraft.leave(rid)])

    def test_physical_cloud_outfits_summon_their_own_craft(self):
        from native_purchase_store import Offer, PurchaseStore
        from role_fashion_projection import project_role_fashion

        def send(mid, body):
            packet = struct.pack('>IIQQI', 28 + len(body), mid, 0, self.owner, mid) + body
            return self.c.handle_request(mid, packet)

        def transfer(source, source_slot, destination, destination_slot):
            return send(0x3e80, struct.pack('>BBHBHHi', 1, source, source_slot, destination, destination_slot, 1, 1))

        variants = ((8108506, 401984, 20201608, 28, 31), (8108507, 401985, 20201613, 29, 32))
        draft = deepcopy(self.store.state)
        for item, *_ in variants:
            self.store._deliver(draft, Offer(f'fixture.cloud.{item}', item, 1, 'points', 0, 0), 1)
        self.store._commit(draft)
        self.mall._restore()
        self.sample()
        self.assertIn(0x17d, map(opcode, self.cast(shangwan.ROOT, 1)))

        for flow, (item, permit, child, config, vehicle) in enumerate(variants, 2):
            with self.subTest(item=item):
                bag_slot = next(i.position for i in self.store.state.items if i.template_id == item)
                transfer(2, bag_slot, 1, 28)
                worn, = (i for i in self.store.state.equipped if (i.container, i.position) == (1, 28))
                self.assertEqual((worn.template_id, worn.flags & 1, worn.expire_time), (item, 1, 0))
                reloaded = PurchaseStore(self.store.path, self.owner, self.store.policies,
                                         wall_clock=self.store.wall_clock, mono_clock=self.store.mono_clock)
                self.assertIn(worn, reloaded.state.equipped)
                self.assertEqual(project_role_fashion(self.store.state)['equipment'][28], item)
                self.wear(5191)
                self.assertEqual(shangwan.equipped(self.c), shangwan.GLIDERS[5191])
                self.wear(0)
                self.wait_shangwan_shared_cooldown()
                self.sample()
                self.assertIn(0x17d, map(opcode, self.cast(child, 10 + flow)))
                replies = self.cast(shangwan.ROOT, flow)
                craft, = (p for p in replies if opcode(p) == aircraft.AIR_ENTER)
                rid = self.m.groups[shangwan.ROOT]['aircraft']
                cpu = CPU(craft[8:])
                self.assertEqual(cpu.run(0x3BD91A0), (0, len(craft) - 8))
                self.assertEqual(struct.unpack('<IQIQQIiiiiiB', cpu.bytes(OUTPUT, 57)),
                                 (aircraft.AIR_ENTER, rid, config, self.owner, 0, 2000,
                                  0, 0, 10000, 20000, 1750, 0))
                self.assertIn(str(permit), self.e.state['buffs'][str(self.owner)])
                self.assertIn(aircraft.cast_result(self.owner, flow, spell=child, direction=0.), replies)
                self.assertNotIn(aircraft.SYNC_GETON, map(opcode, replies))
                board = aircraft.board(rid, self.owner, vehicle=vehicle)
                self.assertEqual(send(aircraft.GETON_REQUEST, struct.pack('>Q', rid)),
                                 [board, aircraft.geton_result(rid, 0)])
                self.assertEqual(send(aircraft.GETOFF_REQUEST, b'\x00'),
                                 [aircraft.getoff(rid, self.owner, vehicle=vehicle)])
                marked = self.e.state['buffs'][str(self.owner)][str(permit)]
                cleanup = transfer(1, 28, 2, bag_slot)
                cleanup.extend(self.m.poll())
                self.assertIn(aircraft.leave(rid), cleanup)
                self.assertIn(build_buff_remove(self.owner, permit, marked['serial']), cleanup)
                self.assertNotIn(shangwan.ROOT, self.m.groups)
                self.assertIn(0x17d, map(opcode, self.cast(shangwan.ROOT, 20 + flow)))

    def test_manual_craft_waits_for_geton_and_can_be_boarded_again(self):
        def send(mid, body):
            request = struct.pack('>IIQQI', 28 + len(body), mid, 0, self.owner, mid) + body
            return self.c.handle_request(mid, request)

        variants = ((1015, 12, 14, 18, 20201223, 2000), (2805, 12, 17, 20, 20201374, 2000),
                    (3121, 7, 5, 9, 20182668, 1000), (3661, 12, 6, 10, 20182935, 1000),
                    (5191, 12, 27, 30, 20201603, 2000), (2572, 12, 2, 6, 20164114, 1000),
                    (2683, 12, 3, 7, 20164164, 1000), (6055, 12, 37, 6, 20201658, 1000))
        for flow, (fid, slot, config, vehicle, spell, energy) in enumerate(variants, 1):
            with self.subTest(fid=fid):
                self.wear(fid, slot=slot)
                self.wait_shangwan_shared_cooldown()
                self.sample()
                self.assertIn(0x17D, map(opcode, self.cast(spell, 10 + flow)))
                out = self.cast(shangwan.ROOT, flow)
                enter, = (p for p in out if opcode(p) == aircraft.AIR_ENTER)
                self.assertNotIn(aircraft.SYNC_GETON, map(opcode, out))
                self.assertNotIn(build_skill_change(spell, forget=False, source_type=1), out)
                self.assertNotIn(str(shangwan.LANTERN_DRIVER), self.e.state['buffs'][str(self.owner)])
                rid = self.m.groups[shangwan.ROOT]['aircraft']
                self.assertEqual(struct.unpack_from('>QIQQI', enter, 12), (rid, config, self.owner, 0, energy))
                self.assertEqual(struct.unpack_from('>i', enter, 60), (1750,))
                self.assertEqual(self.m.poll(), [])
                self.assertIn(0x17D, map(opcode, self.cast(shangwan.ROOT, 20 + flow)))

                self.sample(x=13000)
                body = struct.pack('>Q', rid)
                self.assertEqual(send(aircraft.GETON_REQUEST, body), [aircraft.geton_result(rid, SKILL_RESTRICTED)])
                self.sample()
                boarded = send(aircraft.GETON_REQUEST, body)
                board = aircraft.board(rid, self.owner, vehicle=vehicle)
                result = aircraft.geton_result(rid, 0)
                driver = self.e.state['buffs'][str(self.owner)].get(str(shangwan.LANTERN_DRIVER))
                off = aircraft.getoff(rid, self.owner, vehicle=vehicle)
                if config in shangwan.LANTERN_CONFIGS:
                    add = build_buff_add(self.owner, shangwan.LANTERN_DRIVER, self.owner, driver['serial'],
                                         0, run_forever=True)
                    self.assertEqual(boarded, [board, add, result])
                    remove = build_buff_remove(self.owner, shangwan.LANTERN_DRIVER, driver['serial'])
                else:
                    self.assertIsNone(driver)
                    self.assertEqual(boarded, [board, result])
                self.assertEqual(send(aircraft.GETON_REQUEST, body), [aircraft.geton_result(rid, 0)])
                if driver is None:
                    self.assertEqual(send(aircraft.GETOFF_REQUEST, b'\x00'), [off])
                else:
                    leave = self.cast(aircraft.GETOFF_SKILL, 30 + flow)
                    self.assertEqual(leave[:2], [off, remove])
                    self.assertEqual(opcode(leave[2]), 0x15F)
                    self.assertNotIn(str(shangwan.LANTERN_DRIVER), self.e.state['buffs'][str(self.owner)])
                self.assertEqual(self.m.groups[shangwan.ROOT]['aircraft'], rid)
                reboarded = send(aircraft.GETON_REQUEST, body)
                self.assertEqual(reboarded[0], board)
                self.assertEqual(reboarded[-1], result)
                if driver is not None:
                    replacement = self.e.state['buffs'][str(self.owner)][str(shangwan.LANTERN_DRIVER)]
                    self.assertNotEqual(replacement['serial'], driver['serial'])
                    removed = build_buff_remove(self.owner, shangwan.LANTERN_DRIVER, replacement['serial'])
                    self.assertEqual(send(aircraft.GETOFF_REQUEST, b'\x00'), [off, removed])
                    self.assertEqual(send(aircraft.GETON_REQUEST, body)[0], board)
                self.assertEqual(self.m.clear()[:2], [off, aircraft.leave(rid)])
                self.assertNotIn(str(shangwan.LANTERN_DRIVER), self.e.state['buffs'][str(self.owner)])

    def test_lantern_driver_blocks_mount_status_and_combat_removes_ride(self):
        self.wear(2572)
        self.sample()
        self.cast(shangwan.ROOT, 1)
        group = self.m.groups[shangwan.ROOT]
        body = struct.pack('>Q', group['aircraft'])
        mid = aircraft.GETON_REQUEST
        self.c.handle_request(mid, struct.pack('>IIQQI', 28 + len(body), mid, 0, self.owner, mid) + body)
        owned = self.e.state['buffs'][str(self.owner)]
        driver = owned[str(shangwan.LANTERN_DRIVER)]
        packets = []
        self.e.add_buff(self.e.state, self.owner, 11017, 1000, packets)
        self.e.add_buff(self.e.state, self.owner, 1012, 1000, packets)
        self.assertEqual(packets, [])
        self.assertNotIn('11017', owned)
        self.assertNotIn('1012', owned)
        self.assertEqual(driver, owned[str(shangwan.LANTERN_DRIVER)])
        self.e.add_buff(self.e.state, self.owner, 3101, 1000, packets)
        self.assertNotIn(str(shangwan.LANTERN_DRIVER), owned)
        off_marker = owned['400257']
        self.assertIn(build_buff_remove(self.owner, shangwan.LANTERN_DRIVER, driver['serial']), packets)
        self.assertIn(build_buff_add(self.owner, 400257, self.owner, off_marker['serial'], 10), packets)
        self.assertIn(aircraft.leave(group['aircraft']), self.m.poll())
        self.assertNotIn(shangwan.ROOT, self.m.groups)

    def test_kite_direct_child_group67_alone_blocks_until_exact_expiry(self):
        from cooldown_protocol import CooldownRow, decode_cooldown
        from native_skill_cooldowns import binding

        actor, spell, flow = self.owner, 20200794, 1
        self.assertIn(shangwan.ROOT, self.c.profile['_literal_book_skills'])
        self.assertNotIn(spell, self.c.profile['_literal_book_skills'])
        self.wear(4356)
        self.sample()
        self.assertIn(build_skill_change(spell, forget=False, source_type=1), self.m.poll())
        self.assertIn('400869', self.e.state['buffs'][str(actor)])
        cd = binding(spell)
        self.assertEqual((cd['cd_id'], cd['native_cd_ms']), (spell, 1000))
        self.assertEqual([(g['id'], int(g['duration_ms'])) for g in cd['groups']],
                         [(0, 1000), (67, 1000)])
        self.assertEqual(self.m.cooldowns, {})
        self.m.cooldowns[(actor, 67)] = 101.
        self.now = 100.9375
        self.sample()
        disk = self.store.path.read_bytes()
        stored, before = deepcopy(self.store.state), deepcopy(self.e.state)
        entry_scope, entry_serial = self.e.scope, self.e.serial
        entry_pending = deepcopy(self.e.pending)
        serial, seen, sent = self.m.serial, deepcopy(self.m.seen), len(self.sent)

        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer, \
             patch.object(self.m, '_reject', wraps=self.m._reject) as reject:
            out = self.cast(spell, flow)
        writer.assert_not_called()
        reject.assert_called_once()
        self.assertIn('共享冷却', str(reject.call_args.args[2]))
        self.assertIn(0x17D, map(opcode, out))
        self.assertFalse({aircraft.AIR_ENTER, aircraft.SYNC_GETON, 0x15F, 0x4269}.intersection(map(opcode, out)))
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(self.store.state, stored)
        self.assertEqual(self.e.state, before)
        self.assertEqual((self.e.scope, self.e.serial), (entry_scope, entry_serial))
        self.assertEqual(self.e.pending, entry_pending)
        self.assertEqual(self.m.serial, serial)
        self.assertEqual(self.m.seen, seen)
        self.assertEqual(self.m.groups, {})
        self.assertIsNone(self.m.pending)
        self.assertEqual(self.m.cooldowns, {(actor, 67): 101.})
        self.assertEqual(self.m.shared_group_records, {})
        self.assertEqual(self.m.shared_group_sources, {})
        self.assertIsNone(self.m.performance_gcd)
        self.assertEqual(len(self.sent), sent)

        self.now = 101.
        self.sample()
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.cast(spell, flow)
            self.assertEqual(self.cast(spell, flow), [])
        writer.assert_called_once()
        self.assertNotIn(0x17D, map(opcode, out))
        self.assertIn(aircraft.AIR_ENTER, map(opcode, out))
        group = self.m.groups[shangwan.ROOT]
        self.assertEqual(group['glider'].summon, spell)
        self.assertEqual((group['glider'].config, group['vehicle'], group['boarded']), (10, 14, False))
        self.assertEqual(self.m.serial, serial + 1)
        self.assertEqual([r for p in out if opcode(p) == 0x4269 for r in decode_cooldown(p)[1]],
                         [CooldownRow(0, 0, 1000, 1000), CooldownRow(0, 67, 1000, 1000)])
        self.assertEqual(self.m.cooldowns, {(actor, spell): 102., (actor, 0): 102., (actor, 67): 102.})
        self.assertEqual(self.m.shared_group_records, {(actor, 67): (102., 1000)})
        self.assertEqual(self.m.shared_group_sources, {(actor, 67): (spell, 102., 1000)})
        self.assertEqual(self.m.performance_gcd, (actor, 102., 1000))
        self.assertEqual([r for p in self.m.sync_cooldown() for r in decode_cooldown(p)[1]],
                         [CooldownRow(0, 0, 1000, 1000), CooldownRow(0, 67, 1000, 1000)])
        self.now = 101.125
        self.assertEqual([r for p in self.m.sync_cooldown() for r in decode_cooldown(p)[1]],
                         [CooldownRow(0, 0, 875, 1000), CooldownRow(0, 67, 875, 1000)])
        self.now = 101.9375
        self.assertEqual([r for p in self.m.sync_cooldown() for r in decode_cooldown(p)[1]],
                         [CooldownRow(0, 0, 63, 1000), CooldownRow(0, 67, 63, 1000)])
        self.now = 102.
        self.assertEqual(self.m.sync_cooldown(), [])

    def test_warm_swallow_kite_uses_original_rope_and_clears_its_own_craft(self):
        def send(mid, body):
            return self.c.handle_request(mid, struct.pack('>IIQQI', 28 + len(body), mid, 0, self.owner, mid) + body)

        self.wear(4356)
        self.sample()
        self.assertIn(build_skill_change(20200794, forget=False, source_type=1), self.m.poll())
        out = self.cast(shangwan.ROOT, 1)
        group = self.m.groups[shangwan.ROOT]
        rid = group['aircraft']
        enter, = (p for p in out if opcode(p) == aircraft.AIR_ENTER)
        self.assertEqual(struct.unpack_from('>QIQQI', enter, 12), (rid, 10, self.owner, 0, 1000000))
        self.assertEqual(struct.unpack_from('>i', enter, 60), (1600,))
        self.assertNotIn(aircraft.SYNC_GETON, map(opcode, out))
        first = self.e.state['buffs'][str(self.owner)]['400874']
        self.assertIn(build_buff_add(self.owner, 400874, self.owner, first['serial'], 0, run_forever=True), out)
        self.assertEqual(self.m.poll(), [])
        self.assertNotIn(aircraft.AIR_LEAVE, map(opcode, self.cast(aircraft.GETOFF_SKILL, 2)))
        self.assertIn(0x17D, map(opcode, self.cast(20200794, 3)))

        self.now += 1
        self.sample()
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            failed = self.cast(20200794, 3)
        self.assertIn(0x17D, map(opcode, failed))
        self.assertEqual(self.m.groups[shangwan.ROOT]['aircraft'], rid)
        self.assertEqual(self.e.state['buffs'][str(self.owner)]['400874'], first)

        replaced = self.cast(20200794, 3)
        self.assertEqual(replaced.count(build_buff_remove(self.owner, 400874, first['serial'])), 1)
        self.assertIn(aircraft.leave(rid), replaced)
        rid = self.m.groups[shangwan.ROOT]['aircraft']
        rope = self.e.state['buffs'][str(self.owner)]['400874']
        self.assertNotEqual(rope['serial'], first['serial'])
        self.assertEqual(send(aircraft.GETON_REQUEST, struct.pack('>Q', rid)),
                         [aircraft.board(rid, self.owner, vehicle=14), aircraft.geton_result(rid, 0)])
        off = self.cast(aircraft.GETOFF_SKILL, 4)
        self.assertEqual(off[:3], [aircraft.getoff(rid, self.owner, vehicle=14), aircraft.leave(rid),
                                  build_buff_remove(self.owner, 400874, rope['serial'])])
        self.assertNotIn('400874', self.e.state['buffs'][str(self.owner)])
        self.assertNotIn(shangwan.ROOT, self.m.groups)

        self.now += 1
        self.sample()
        self.assertIn(aircraft.AIR_ENTER, map(opcode, self.cast(20200794, 5)))
        rid = self.m.groups[shangwan.ROOT]['aircraft']
        send(aircraft.GETON_REQUEST, struct.pack('>Q', rid))
        rope = self.e.state['buffs'][str(self.owner)]['400874']
        self.assertEqual(send(aircraft.GETOFF_REQUEST, b'\x00'),
                         [aircraft.getoff(rid, self.owner, vehicle=14), aircraft.leave(rid),
                          build_buff_remove(self.owner, 400874, rope['serial'])])

        self.now += 1
        self.sample()
        self.assertIn(aircraft.AIR_ENTER, map(opcode, self.cast(20200794, 6)))
        rid = self.m.groups[shangwan.ROOT]['aircraft']
        send(aircraft.GETON_REQUEST, struct.pack('>Q', rid))
        packets = []
        self.e.add_buff(self.e.state, self.owner, 3101, 1000, packets)
        self.assertNotIn('400874', self.e.state['buffs'][str(self.owner)])
        self.assertEqual(self.m.poll(), [aircraft.getoff(rid, self.owner, vehicle=14), aircraft.leave(rid)])

    def test_lantern_firework_uses_original_request_and_notifies_the_passenger(self):
        from static.mall.emulate_empty_actor import STREAM

        panda.PandaSummonTests.setUpClass()
        self.catalog, self.profiles = panda.PandaSummonTests.catalog, panda.PandaSummonTests.profiles
        self.wear(2572)
        registry = Registry(clock=lambda: self.now)
        role, npcs = self.c.role, self.c.npcs
        self.online(registry, self.c, self.owner, npcs.scene)
        self.c.role, self.c.npcs = role, npcs
        self.terrain.activate(npcs.scene, self.owner, npcs.map_id)
        guest_id = self.owner + 1
        guest, *_ = self.guest(registry, guest_id, '8' * 32)
        for coordinator in (self.c, guest):
            snapshot = coordinator.team_member
            coordinator.team_member = lambda previous=snapshot: dict(previous(), x=10000, y=20000)
            coordinator.team._publish()
        self.sample()
        self.cast(shangwan.ROOT, 1)
        group = self.m.groups[shangwan.ROOT]
        rid = group['aircraft']

        def send(coordinator, mid, body):
            actor = coordinator.role['actor_id']
            packet = struct.pack('>IIQQI', 28 + len(body), mid, 0, actor, mid) + body
            return coordinator.handle_request(mid, packet)

        body = struct.pack('>ii', 0, 2)
        restricted = aircraft.firework_result(0, 2, SKILL_RESTRICTED)
        self.assertEqual(send(self.c, aircraft.FIREWORK_REQUEST, body), [restricted])
        send(self.c, aircraft.GETON_REQUEST, struct.pack('>Q', rid))
        send(self.c, aircraft.INVITE_REQUEST, struct.pack('>Q', guest_id))
        self.assertIn(aircraft.invite_ask(self.owner), guest.fashion_summons.poll())
        send(guest, aircraft.INVITE_ANSWER, struct.pack('>QI', self.owner, 1))
        self.m.poll()
        self.assertIn(restricted, send(guest, aircraft.FIREWORK_REQUEST, body))
        before, serial = deepcopy(self.e.state), self.e.serial
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            self.assertEqual(send(self.c, aircraft.FIREWORK_REQUEST, body), [restricted])
        self.assertEqual((self.e.state, self.e.serial), (before, serial))
        self.assertEqual(guest.fashion_summons.poll(), [])

        out = send(self.c, aircraft.FIREWORK_REQUEST, body)
        sound = self.e.state['buffs'][str(self.owner)]['400255']
        self.assertEqual(sound['until'], self.now + 30)
        self.assertIn(build_buff_add(self.owner, 400255, self.owner, sound['serial'], 30000), out)
        result = aircraft.firework_result(0, 2, 0)
        notice = aircraft.firework_notify(rid, self.owner, 0, 2)
        self.assertEqual(out[-2:], [result, notice])
        for mid, raw, expected in (
                (aircraft.FIREWORK_REQUEST, body, (0, 2)),
                (aircraft.FIREWORK_RESULT, result[12:], (0, 2, 0)),
                (aircraft.FIREWORK_NOTIFY, notice[12:], (rid, self.owner, 0, 2))):
            cpu = CPU(raw)
            cpu.reg.update(rdx=mid, r8=STREAM)
            self.assertEqual(cpu.run(0x3BD80C0), (0, len(raw)))
            decoded = ((cpu.read(OUTPUT, 8), cpu.read(OUTPUT + 8, 8),
                        cpu.read(OUTPUT + 16, 4), cpu.read(OUTPUT + 20, 4))
                       if mid == aircraft.FIREWORK_NOTIFY else
                       tuple(cpu.read(OUTPUT + index * 4, 4) for index in range(len(expected))))
            self.assertEqual(decoded, expected)
        self.assertEqual(guest.fashion_summons.poll(), [notice])
        self.assertEqual(send(self.c, aircraft.FIREWORK_REQUEST, body), [restricted])
        self.assertEqual(guest.fashion_summons.poll(), [])

    def test_lantern_crane_uses_original_slot_and_cleans_driver_effect(self):
        from static.mall.emulate_empty_actor import STREAM

        self.wear(2683)
        panda.PandaSummonTests.setUpClass()
        self.catalog, self.profiles = panda.PandaSummonTests.catalog, panda.PandaSummonTests.profiles
        registry = Registry(clock=lambda: self.now)
        role, npcs = self.c.role, self.c.npcs
        self.online(registry, self.c, self.owner, npcs.scene)
        self.c.role, self.c.npcs = role, npcs
        self.terrain.activate(npcs.scene, self.owner, npcs.map_id)
        guest_id = self.owner + 1
        guest, *_ = self.guest(registry, guest_id, '8' * 32)
        for coordinator in (self.c, guest):
            snapshot = coordinator.team_member
            coordinator.team_member = lambda previous=snapshot: dict(previous(), x=10000, y=20000)
            coordinator.team._publish()
        self.sample()
        self.cast(shangwan.ROOT, 1)
        group = self.m.groups[shangwan.ROOT]
        rid = group['aircraft']

        def send(mid, body):
            packet = struct.pack('>IIQQI', 28 + len(body), mid, 0, self.owner, mid) + body
            return self.c.handle_request(mid, packet)

        def act(fields):
            return send(aircraft.ACTION_REQUEST, struct.pack('>iiiiQii', *fields))

        fields = (1, 0, 1, 2, 0, 0, 0)
        restricted = aircraft.action_result(fields, SKILL_RESTRICTED)
        self.assertEqual(act(fields), [restricted])
        send(aircraft.GETON_REQUEST, struct.pack('>Q', rid))
        send(aircraft.INVITE_REQUEST, struct.pack('>Q', guest_id))
        self.assertIn(aircraft.invite_ask(self.owner), guest.fashion_summons.poll())
        answer = struct.pack('>IIQQIQI', 40, aircraft.INVITE_ANSWER, 0, guest_id, aircraft.INVITE_ANSWER, self.owner, 1)
        guest.handle_request(aircraft.INVITE_ANSWER, answer)
        self.m.poll()
        for invalid in ((1, 0, 1, 4, 0, 0, 0), (1, 0, 0, 2, 0, 0, 0),
                        (1, 0, 1, 2, self.owner, 0, 0)):
            self.assertEqual(act(invalid), [aircraft.action_result(invalid, SKILL_RESTRICTED)])
        before, serial = deepcopy(self.e.state), self.e.serial
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            self.assertEqual(act(fields), [restricted])
        self.assertEqual((self.e.state, self.e.serial), (before, serial))
        self.assertNotIn('crane_at', group)
        self.assertEqual(guest.fashion_summons.poll(), [])

        result = aircraft.action_result(fields, 0)
        notice = aircraft.action_notify(rid, self.owner, fields)
        out = act(fields)
        audio = self.e.state['buffs'][str(self.owner)]['400300']
        self.assertEqual(audio['until'], self.now + 20)
        self.assertEqual(audio['literal_book_source'], 20164163)
        self.assertEqual(out, [build_buff_add(self.owner, 400300, self.owner, audio['serial'], 20000), result, notice])
        self.assertEqual(guest.fashion_summons.poll(), [notice])
        for mid, payload in ((aircraft.ACTION_REQUEST, struct.pack('>iiiiQii', *fields)),
                             (aircraft.ACTION_RESULT, result[12:]), (aircraft.SLOT_ACTION_NOTIFY, notice[12:])):
            cpu = CPU(payload)
            cpu.reg.update(rdx=mid, r8=STREAM)
            self.assertEqual(cpu.run(0x3BD80C0), (0, len(payload)))
        self.assertEqual(act(fields), [restricted])

        off = send(aircraft.GETOFF_REQUEST, b'\x00')
        self.assertIn(build_buff_remove(self.owner, 400300, audio['serial']), off)
        self.assertIn(aircraft.getoff(rid, self.owner, vehicle=7), off)
        self.now += 20
        self.sample()
        send(aircraft.GETON_REQUEST, struct.pack('>Q', rid))
        self.assertIn(notice, act(fields))
        audio = self.e.state['buffs'][str(self.owner)]['400300']
        self.wear(2572)
        out = self.m.poll()
        self.assertIn(build_buff_remove(self.owner, 400300, audio['serial']), out)
        self.assertIn(aircraft.leave(rid), out)
        self.assertEqual(act(fields), [restricted])

    def test_crane_passenger_notifies_other_riders_and_shares_vehicle_cooldown(self):
        from static.mall.emulate_empty_actor import STREAM

        self.wear(2683)
        panda.PandaSummonTests.setUpClass()
        self.catalog, self.profiles = panda.PandaSummonTests.catalog, panda.PandaSummonTests.profiles
        registry = Registry(clock=lambda: self.now)
        role, npcs = self.c.role, self.c.npcs
        self.online(registry, self.c, self.owner, npcs.scene)
        self.c.role, self.c.npcs = role, npcs
        self.terrain.activate(npcs.scene, self.owner, npcs.map_id)
        first_id, second_id = self.owner + 1, self.owner + 2
        first, *_ = self.guest(registry, first_id, '8' * 32)
        second, *_ = self.guest(registry, second_id, '9' * 32)
        for coordinator in (self.c, first, second):
            snapshot = coordinator.team_member
            coordinator.team_member = lambda previous=snapshot: dict(previous(), x=10000, y=20000)
            coordinator.team._publish()

        def send(coordinator, mid, body):
            actor = coordinator.role['actor_id']
            packet = struct.pack('>IIQQI', 28 + len(body), mid, 0, actor, mid) + body
            return coordinator.handle_request(mid, packet)

        fields = (1, 0, 1, 2, 0, 0, 0)
        body = struct.pack('>iiiiQii', *fields)
        fail = aircraft.action_result(fields, SKILL_RESTRICTED)
        self.assertEqual(send(first, aircraft.ACTION_REQUEST, body), [fail])
        self.sample()
        self.cast(shangwan.ROOT, 1)
        group = self.m.groups[shangwan.ROOT]
        rid = group['aircraft']
        self.assertIn(aircraft.geton_result(rid, 0), send(self.c, aircraft.GETON_REQUEST, struct.pack('>Q', rid)))
        for guest, actor in ((first, first_id), (second, second_id)):
            self.assertEqual(send(self.c, aircraft.INVITE_REQUEST, struct.pack('>Q', actor)),
                             [aircraft.invite_result(actor, 0)])
            self.assertIn(aircraft.invite_ask(self.owner), guest.fashion_summons.poll())
            self.assertIn(aircraft.board(rid, actor, vehicle=7),
                          send(guest, aircraft.INVITE_ANSWER, struct.pack('>QI', self.owner, 1)))
            self.assertIn(aircraft.board(rid, actor, vehicle=7), self.m.poll())

        wrong = (1, 0, 1, 4, 0, 0, 0)
        self.assertEqual(send(first, aircraft.ACTION_REQUEST, struct.pack('>iiiiQii', *wrong)),
                         [aircraft.action_result(wrong, SKILL_RESTRICTED)])
        self.assertNotIn('crane_at', group)
        result = aircraft.action_result(fields, 0)
        notice = aircraft.action_notify(rid, first_id, fields)
        parked = dict(group, aircraft=rid + 1, scope=first.fashion_summons._scope(), boarded=False, buff_serial=None)
        with patch.dict(first.fashion_summons.groups, {shangwan.ROOT: parked}):
            self.assertEqual(send(first, aircraft.ACTION_REQUEST, body), [result, notice])
        self.assertEqual(group['crane_at'], self.now + 20)
        for coordinator in (self.c, first, second):
            entry = coordinator.active[0].entry_skills
            self.assertNotIn('400300', entry.fresh_state(coordinator.fashion_summons._scope())['buffs']
                             .get(str(entry.actor), {}))
        self.assertIn(notice, self.m.poll())
        self.assertNotIn(notice, first.fashion_summons.poll())
        self.assertIn(notice, second.fashion_summons.poll())
        self.assertEqual(send(self.c, aircraft.ACTION_REQUEST, body), [fail])
        self.assertEqual(send(second, aircraft.ACTION_REQUEST, body), [fail])

        cpu = CPU(notice[12:])
        cpu.reg.update(rdx=aircraft.SLOT_ACTION_NOTIFY, r8=STREAM)
        self.assertEqual(cpu.run(0x3BD80C0), (0, len(notice) - 12))
        self.assertEqual((cpu.read(OUTPUT, 8), cpu.read(OUTPUT + 8, 8)), (rid, first_id))

        self.now += 20
        second_notice = aircraft.action_notify(rid, second_id, fields)
        self.assertEqual(send(second, aircraft.ACTION_REQUEST, body), [result, second_notice])
        self.assertIn(aircraft.getoff(rid, second_id, vehicle=7), send(second, aircraft.GETOFF_REQUEST, b'\x00'))
        self.assertNotIn(second_notice, self.m.poll())
        self.assertNotIn(second_notice, first.fashion_summons.poll())
        self.assertEqual(send(second, aircraft.ACTION_REQUEST, body), [fail])

    def test_model_dependent_direct_child_group67_alone_blocks_until_exact_expiry(self):
        from cooldown_protocol import CooldownRow, decode_cooldown
        from native_skill_cooldowns import binding

        fixture.SpatialTests.start(self, shangwan.ROOT, gender=1)
        self.m = self.c.fashion_summons
        self.m.clock = lambda: self.now
        actor, spell, flow = self.owner, 20201539, 1
        self.assertEqual(self.c.profile['_role_gender'], 1)
        self.assertIn(shangwan.ROOT, self.c.profile['_literal_book_skills'])
        self.assertNotIn(spell, self.c.profile['_literal_book_skills'])
        self.wear(5558)
        self.sample()
        self.assertIn(build_skill_change(spell, forget=False, source_type=1), self.m.poll())
        self.assertIn('401860', self.e.state['buffs'][str(actor)])
        glider = shangwan.equipped(self.c)
        self.assertEqual((glider.summon, glider.permit, glider.config, glider.vehicle),
                         (spell, 401860, 25, 28))
        cd = binding(spell)
        self.assertEqual((cd['id'], cd['cd_id'], cd['native_cd_ms']), (spell, spell, 0))
        self.assertEqual([(g['id'], int(g['duration_ms'])) for g in cd['groups']],
                         [(0, 1000), (67, 1000)])
        self.assertEqual(self.m.cooldowns, {})
        self.m.cooldowns[(actor, 67)] = 101.
        self.now = 100.9375
        self.sample()
        disk = self.store.path.read_bytes()
        stored, before = deepcopy(self.store.state), deepcopy(self.e.state)
        entry_scope, entry_serial = self.e.scope, self.e.serial
        entry_pending = deepcopy(self.e.pending)
        serial, seen, sent = self.m.serial, deepcopy(self.m.seen), len(self.sent)

        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer, \
             patch.object(self.m, '_reject', wraps=self.m._reject) as reject:
            out = self.cast(spell, flow)
        writer.assert_not_called()
        reject.assert_called_once()
        self.assertIn('共享冷却', str(reject.call_args.args[2]))
        self.assertIn(0x17D, map(opcode, out))
        self.assertFalse({aircraft.AIR_ENTER, aircraft.SYNC_GETON, 0x15F, 0x4269}.intersection(map(opcode, out)))
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(self.store.state, stored)
        self.assertEqual(self.e.state, before)
        self.assertEqual((self.e.scope, self.e.serial), (entry_scope, entry_serial))
        self.assertEqual(self.e.pending, entry_pending)
        self.assertEqual(self.m.serial, serial)
        self.assertEqual(self.m.seen, seen)
        self.assertEqual(self.m.groups, {})
        self.assertIsNone(self.m.pending)
        self.assertEqual(self.m.cooldowns, {(actor, 67): 101.})
        self.assertEqual(self.m.shared_group_records, {})
        self.assertEqual(self.m.shared_group_sources, {})
        self.assertIsNone(self.m.performance_gcd)
        self.assertEqual(len(self.sent), sent)

        self.now = 101.
        self.sample()
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.cast(spell, flow)
            self.assertEqual(self.cast(spell, flow), [])
        writer.assert_called_once()
        self.assertNotIn(0x17D, map(opcode, out))
        self.assertIn(0x15F, map(opcode, out))
        group = self.m.groups[shangwan.ROOT]
        self.assertEqual(group['glider'], glider)
        self.assertEqual(group['vehicle'], 28)
        enter, = (p for p in out if opcode(p) == aircraft.AIR_ENTER)
        self.assertEqual(struct.unpack_from('>I', enter, 20), (25,))
        self.assertIn(aircraft.board(group['aircraft'], actor, vehicle=28, seat=1), out)
        self.assertIn('401861', self.e.state['buffs'][str(actor)])
        self.assertEqual(self.m.serial, serial + 1)
        self.assertEqual([r for p in out if opcode(p) == 0x4269 for r in decode_cooldown(p)[1]],
                         [CooldownRow(0, 0, 1000, 1000), CooldownRow(0, 67, 1000, 1000)])
        self.assertEqual(self.m.cooldowns, {(actor, 0): 102., (actor, 67): 102.})
        self.assertEqual(self.m.shared_group_records, {(actor, 67): (102., 1000)})
        self.assertEqual(self.m.shared_group_sources, {(actor, 67): (spell, 102., 1000)})
        self.assertEqual(self.m.performance_gcd, (actor, 102., 1000))
        self.assertEqual([r for p in self.m.sync_cooldown() for r in decode_cooldown(p)[1]],
                         [CooldownRow(0, 0, 1000, 1000), CooldownRow(0, 67, 1000, 1000)])
        self.now = 101.125
        self.assertEqual([r for p in self.m.sync_cooldown() for r in decode_cooldown(p)[1]],
                         [CooldownRow(0, 0, 875, 1000), CooldownRow(0, 67, 875, 1000)])
        self.now = 101.9375
        self.assertEqual([r for p in self.m.sync_cooldown() for r in decode_cooldown(p)[1]],
                         [CooldownRow(0, 0, 63, 1000), CooldownRow(0, 67, 63, 1000)])
        self.now = 102.
        self.assertEqual(self.m.sync_cooldown(), [])

    def test_model_dependent_craft_uses_real_character_model(self):
        for gender in (0, 1, 2):
            if gender:
                fixture.SpatialTests.start(self, shangwan.ROOT, gender=gender)
                self.m = self.c.fashion_summons
                self.m.clock = lambda: self.now
            variants = ((5558, (24, 25, 25), (27, 28, 28), 20201539),
                        (5201, (30, 31, 32), (33, 33, 33), 20201618),
                        (6063, (38, 39, 40), (38, 38, 38), 20201663))
            for flow, (fid, configs, vehicles, skill) in enumerate(variants, 1):
                with self.subTest(gender=gender, fid=fid):
                    self.wear(fid)
                    self.wait_shangwan_shared_cooldown()
                    self.sample()
                    out = self.cast(shangwan.ROOT, flow)
                    enter, = (p for p in out if opcode(p) == aircraft.AIR_ENTER)
                    rid = self.m.groups[shangwan.ROOT]['aircraft']
                    self.assertEqual(struct.unpack_from('>I', enter, 20), (configs[gender],))
                    self.assertIn(aircraft.board(rid, self.owner, vehicle=vehicles[gender], seat=1), out)
                    self.assertIn(build_skill_change(skill, forget=False, source_type=1), out)
                    self.assertEqual(self.m.poll(), [])
                    self.assertIn(aircraft.leave(rid), self.m.clear())

    def test_movement_sync_uses_current_owned_craft_and_original_layout(self):
        self.wear(4482)
        self.assertIn(aircraft.AIR_ENTER, map(opcode, self.cast(shangwan.ROOT, 1)))
        group = self.m.groups[shangwan.ROOT]
        mid = shangwan.DRIVE_REQUEST
        position = (10100, 20000, 1640, 0)
        fields = (*position, 0, 550., 0, 0, 0, 0.5, 0., 0., 0., 0., 123)
        motion = shangwan.MOTION.pack(*fields)

        def request(actor, body):
            return struct.pack('>IIQQI', 28 + len(body), mid, 0, actor, mid) + body

        start = group['position']
        invalid = shangwan.MOTION.pack(*fields[:5], float('nan'), *fields[6:])
        for actor, body in ((self.owner + 1, motion + b'\x00'), (self.owner, invalid + b'\x00'),
                            (self.owner, motion)):
            self.assertEqual(self.c.handle_request(mid, request(actor, body)), [])
            self.assertEqual(group['position'], start)

        reply, = self.c.handle_request(mid, request(self.owner, motion + b'\x00'))
        self.assertEqual(group['position'], position)
        cpu = CPU(reply[8:])
        self.assertEqual(cpu.run(0x3BD91A0), (0, len(reply)-8))
        self.assertEqual(struct.unpack('<IQIiiiB', cpu.bytes(OUTPUT, 29)),
                         (shangwan.DRIVE_SYNC, group['aircraft'], 0, *position))
        self.assertEqual(self.cast(20201387, 2)[0][4:8], b'\x00\x00\x01\x5f')
        self.assertEqual(self.c.handle_request(mid, request(self.owner, motion + b'\x00')), [])

    def test_cloud_passenger_is_visible_to_a_third_connection(self):
        from native_purchase_store import Offer

        panda.PandaSummonTests.setUpClass()
        self.catalog, self.profiles = panda.PandaSummonTests.catalog, panda.PandaSummonTests.profiles
        draft = deepcopy(self.store.state)
        self.store._deliver(draft, Offer('fixture.gold.cloud', 8108506, 1, 'points', 0, 0), 1)
        self.store._commit(draft)
        self.mall._restore()

        def send(coordinator, mid, body):
            actor = coordinator.role['actor_id']
            packet = struct.pack('>IIQQI', 28 + len(body), mid, 0, actor, mid) + body
            return coordinator.handle_request(mid, packet)

        slot = next(item.position for item in self.store.state.items if item.template_id == 8108506)
        send(self.c, 0x3e80, struct.pack('>BBHBHHi', 1, 2, slot, 1, 28, 1, 1))
        self.assertEqual(shangwan.equipped(self.c), shangwan.PHYSICAL_CLOUDS[8108506])

        registry = Registry(clock=lambda: self.now)
        role, npcs = self.c.role, self.c.npcs
        self.online(registry, self.c, self.owner, npcs.scene)
        self.c.role, self.c.npcs = role, npcs
        self.terrain.activate(npcs.scene, self.owner, 10001)
        self.sample()
        guest_id, observer_id = self.owner + 1, self.owner + 2
        guest, _, _ = self.guest(registry, guest_id, 'e' * 32)
        observer, _, _ = self.guest(registry, observer_id, 'd' * 32)
        for coordinator in (self.c, guest):
            snapshot = coordinator.team_member
            coordinator.team_member = lambda previous=snapshot: dict(previous(), x=10000, y=20000)
            coordinator.team._publish()
        observer_x = 10000
        observer_snapshot = observer.team_member
        observer.team_member = lambda: dict(observer_snapshot(), x=observer_x, y=20000)
        observer.team._publish()
        watch = observer.fashion_summons
        ride = guest.fashion_summons

        summoned = self.cast(shangwan.ROOT, 1)
        enter, = (p for p in summoned if opcode(p) == aircraft.AIR_ENTER)
        rid = self.m.groups[shangwan.ROOT]['aircraft']
        owner_board = aircraft.board(rid, self.owner, vehicle=31)
        self.assertEqual(send(self.c, aircraft.GETON_REQUEST, struct.pack('>Q', rid)),
                         [owner_board, aircraft.geton_result(rid, 0)])
        self.assertEqual(watch.poll(), [enter, owner_board])

        self.assertEqual(send(self.c, aircraft.INVITE_REQUEST, struct.pack('>Q', guest_id)),
                         [aircraft.invite_result(guest_id, 0)])
        self.assertEqual(ride.poll(), [enter, owner_board, aircraft.invite_ask(self.owner)])
        guest_board = aircraft.board(rid, guest_id, vehicle=31, seat=1)
        self.assertEqual(send(guest, aircraft.INVITE_ANSWER, struct.pack('>QI', self.owner, 1)), [guest_board])
        self.assertEqual(watch.poll(), [guest_board])
        self.assertEqual(watch.poll(), [])

        guest_off = aircraft.getoff(rid, guest_id, vehicle=31)
        observer_x = 17000
        observer.team._publish()
        self.assertEqual(watch.poll(), [guest_off, aircraft.getoff(rid, self.owner, vehicle=31),
                                        aircraft.leave(rid)])
        observer_x = 10000
        observer.team._publish()
        self.assertEqual(watch.poll(), [enter, owner_board, guest_board])
        self.assertEqual(send(guest, aircraft.GETOFF_REQUEST, b'\0'), [guest_off])
        self.assertEqual(watch.poll(), [guest_off])
        self.assertEqual(watch.poll(), [])

    def test_guest_uses_second_seat_and_receives_motion_and_cleanup(self):
        panda.PandaSummonTests.setUpClass()
        self.catalog, self.profiles = panda.PandaSummonTests.catalog, panda.PandaSummonTests.profiles
        self.wear(4465)
        registry = Registry(clock=lambda: self.now)
        role, npcs = self.c.role, self.c.npcs
        self.online(registry, self.c, self.owner, self.c.npcs.scene)
        self.c.role, self.c.npcs = role, npcs
        self.terrain.activate(self.c.npcs.scene, self.owner, 10001)
        self.sample()
        guest_id = self.owner + 1
        guest, update_guest, _ = self.guest(registry, guest_id, 'e' * 32)
        for coordinator in (self.c, guest):
            snapshot = coordinator.team_member
            coordinator.team_member = lambda previous=snapshot: dict(previous(), x=10000, y=20000)
            coordinator.team._publish()

        def send(coordinator, mid, body):
            packet = struct.pack('>IIQQI', 28 + len(body), mid, 0, coordinator.role['actor_id'], mid) + body
            return coordinator.handle_request(mid, packet)

        self.assertIn(aircraft.AIR_ENTER, map(opcode, self.cast(shangwan.ROOT, 1)))
        rid = self.m.groups[shangwan.ROOT]['aircraft']
        other = guest.fashion_summons
        enter, board = other.poll()
        self.assertEqual(opcode(enter), aircraft.AIR_ENTER)
        self.assertEqual(board, aircraft.board(rid, self.owner, vehicle=19, seat=1))
        self.assertEqual(send(self.c, aircraft.INVITE_REQUEST, struct.pack('>Q', guest_id)),
                         [aircraft.invite_result(guest_id, 0)])
        self.assertEqual(other.poll(), [aircraft.invite_ask(self.owner)])
        self.assertEqual(send(guest, aircraft.INVITE_ANSWER, struct.pack('>QI', self.owner, 1)),
                         [aircraft.board(rid, guest_id, vehicle=19, seat=2)])
        self.assertEqual(self.m.poll(), [aircraft.invite_answer_result(guest_id, 1, 0),
                                        aircraft.board(rid, guest_id, vehicle=19, seat=2)])
        motion = shangwan.MOTION.pack(10100, 20000, 1620, 0, 0, 500., 0, 0, 0, 0.5, 0., 0., 0., 0., 123)
        reply, = send(self.c, shangwan.DRIVE_REQUEST, motion + b'\x00')
        self.assertEqual(other.poll(), [reply])
        self.assertEqual(send(self.c, aircraft.LEAVE_SEAT_REQUEST, b'\0'), [aircraft.leave_seat_result(0)])
        steering = struct.pack('>ii', 1, 1)
        self.assertEqual(send(guest, aircraft.TAKE_SEAT_REQUEST, steering),
                         [aircraft.seat_result(rid, 1, 1, SKILL_RESTRICTED)])
        self.assertEqual(send(guest, shangwan.DRIVE_REQUEST, motion + b'\0'), [])
        self.assertEqual(other.poll(), [aircraft.ship_seat_notify(rid, self.owner, None)])
        self.assertEqual(send(self.c, aircraft.TAKE_SEAT_REQUEST, steering), [aircraft.seat_result(rid, 1, 1, 0)])
        self.assertEqual(other.poll(), [aircraft.ship_seat_notify(rid, self.owner, (1, 1))])

        stop = fixture.request(20201342, 2, actor=guest_id)
        self.assertEqual(list(map(opcode, guest.handle_request(0x172, stop))), [0x15F])
        self.now += 0.21
        self.assertEqual(other.poll(), [aircraft.getoff(rid, guest_id, vehicle=19)])
        self.assertEqual(self.m.poll(), [aircraft.getoff(rid, guest_id, vehicle=19)])

        self.assertEqual(send(guest, aircraft.GETIN_REQUEST, struct.pack('>Q', rid)), [])
        self.assertEqual(self.m.poll(), [aircraft.getin_ask(guest_id)])
        self.assertEqual(send(self.c, aircraft.GETIN_ANSWER, struct.pack('>QI', guest_id, 1)), [])
        self.assertEqual(other.poll(), [aircraft.getin_answer_result(self.owner, 1, 0), aircraft.getin_result(rid, 0)])
        self.assertEqual(self.m.poll(), [aircraft.board(rid, guest_id, vehicle=19, seat=2)])
        self.assertEqual(send(self.c, aircraft.GETOFF_REQUEST, b'\x00')[:3],
                         [aircraft.getoff(rid, guest_id, vehicle=19), aircraft.getoff(rid, self.owner, vehicle=19),
                          aircraft.leave(rid)])
        self.assertEqual(other.poll(), [aircraft.getoff(rid, guest_id, vehicle=19),
                                        aircraft.getoff(rid, self.owner, vehicle=19), aircraft.leave(rid)])

        self.wear(5267)
        self.wait_shangwan_shared_cooldown()
        self.sample()
        self.assertIn(aircraft.AIR_ENTER, map(opcode, self.cast(shangwan.ROOT, 3)))
        single = self.m.groups[shangwan.ROOT]['aircraft']
        self.assertEqual(other.poll()[1], aircraft.board(single, self.owner, vehicle=25, seat=1))
        self.assertEqual(send(self.c, aircraft.INVITE_REQUEST, struct.pack('>Q', guest_id)),
                         [aircraft.invite_result(guest_id, SKILL_RESTRICTED)])
        self.assertEqual(send(guest, aircraft.GETIN_REQUEST, struct.pack('>Q', single)),
                         [aircraft.getin_result(single, SKILL_RESTRICTED)])
        self.assertEqual(registry.lotus_guests.offers, {})

        self.wear(2805)
        self.wait_shangwan_shared_cooldown()
        self.sample()
        self.assertTrue(update_guest(placement_sequence=self.sequence))
        self.assertIn(aircraft.AIR_ENTER, map(opcode, self.cast(shangwan.ROOT, 4)))
        manual = self.m.groups[shangwan.ROOT]['aircraft']
        self.assertIn(self.m.groups[shangwan.ROOT]['enter'], other.poll())
        self.assertEqual(send(self.c, aircraft.INVITE_REQUEST, struct.pack('>Q', guest_id)),
                         [aircraft.invite_result(guest_id, SKILL_RESTRICTED)])
        self.assertEqual(send(self.c, aircraft.GETON_REQUEST, struct.pack('>Q', manual)),
                         [aircraft.board(manual, self.owner, vehicle=20), aircraft.geton_result(manual, 0)])
        self.assertEqual(send(self.c, aircraft.INVITE_REQUEST, struct.pack('>Q', guest_id)),
                         [aircraft.invite_result(guest_id, 0)])
        self.assertEqual(other.poll(), [aircraft.board(manual, self.owner, vehicle=20),
                                       aircraft.invite_ask(self.owner)])
        self.assertEqual(send(guest, aircraft.INVITE_ANSWER, struct.pack('>QI', self.owner, 1)),
                         [aircraft.board(manual, guest_id, vehicle=20, seat=1)])
        self.assertEqual(self.m.poll(), [aircraft.invite_answer_result(guest_id, 1, 0),
                                        aircraft.board(manual, guest_id, vehicle=20, seat=1)])
        self.assertEqual(send(self.c, aircraft.GETOFF_REQUEST, b'\x00'),
                         [aircraft.getoff(manual, guest_id, vehicle=20), aircraft.getoff(manual, self.owner, vehicle=20)])
        self.assertEqual(other.poll(), [aircraft.getoff(manual, guest_id, vehicle=20),
                                       aircraft.getoff(manual, self.owner, vehicle=20)])
        self.assertEqual(self.m.groups[shangwan.ROOT]['aircraft'], manual)

    def test_carousel_wear_start_stop_guest_and_expiry_use_original_messages(self):
        panda.PandaSummonTests.setUpClass()
        self.catalog, self.profiles = panda.PandaSummonTests.catalog, panda.PandaSummonTests.profiles
        registry = Registry(clock=lambda: self.now)
        role, npcs = self.c.role, self.c.npcs
        self.online(registry, self.c, self.owner, npcs.scene)
        self.c.role, self.c.npcs = role, npcs
        self.terrain.activate(npcs.scene, self.owner, 10001)
        self.sample()
        guest_id = self.owner + 1
        guest, update_guest, _ = self.guest(registry, guest_id, 'd' * 32)
        guest_entry = guest.active[0].entry_skills
        buff_key = str(shangwan.CAROUSEL_GUEST)
        for coordinator in (self.c, guest):
            snapshot = coordinator.team_member
            coordinator.team_member = lambda previous=snapshot: dict(previous(), x=10000, y=20000)
            coordinator.team._publish()

        def send(coordinator, mid, body=b'\x00'):
            actor = coordinator.role['actor_id']
            return coordinator.handle_request(mid, struct.pack('>IIQQI', 28 + len(body), mid, 0, actor, mid) + body)

        def decode(packet, layout):
            cpu = CPU(packet[8:])
            self.assertEqual(cpu.run(0x3BD91A0), (0, len(packet) - 8))
            return struct.unpack(layout, cpu.bytes(OUTPUT, struct.calcsize(layout)))

        def select(coordinator, seat, action, result=0):
            reply, = send(coordinator, aircraft.TAKE_SEAT_REQUEST, struct.pack('>ii', seat, action))
            self.assertEqual(decode(reply, '<IQiiI'), (aircraft.TAKE_SEAT_RESULT, rid, seat, action, result))

        def seat_sync(actor, previous, current):
            return aircraft.seat_sync(rid, actor, previous, current, vehicle=8)

        self.assertEqual(decode(send(self.c, shangwan.CAROUSEL_START)[0], '<II'), (0x7807, SKILL_RESTRICTED))
        self.wear(4034)
        birth = self.cast(shangwan.ROOT, 1)
        self.assertIn(aircraft.AIR_ENTER, list(map(opcode, birth)), self.e.last_result)
        group = self.m.groups[shangwan.ROOT]
        rid = group['aircraft']
        self.assertEqual(decode(group['enter'], '<IQI'), (aircraft.AIR_ENTER, rid, 4))
        self.assertIn(aircraft.board(rid, self.owner, vehicle=8), birth)
        self.assertIn('400252', self.e.state['buffs'][str(self.owner)])
        other = guest.fashion_summons
        self.assertEqual(other.poll(), [group['enter'], aircraft.board(rid, self.owner, vehicle=8)])

        self.assertEqual(send(self.c, aircraft.INVITE_REQUEST, struct.pack('>Q', guest_id)),
                         [aircraft.invite_result(guest_id, 0)])
        self.assertEqual(other.poll(), [aircraft.invite_ask(self.owner)])
        grant, board = send(guest, aircraft.INVITE_ANSWER, struct.pack('>QI', self.owner, 1))
        guest_buff = guest_entry.state['buffs'][str(guest_id)][buff_key]
        self.assertEqual(grant, build_buff_add(guest_id, shangwan.CAROUSEL_GUEST, self.owner,
                                               guest_buff['serial'], 0, run_forever=True))
        self.assertEqual(board, aircraft.board(rid, guest_id, vehicle=8))
        select(self.c, 2, 1)
        self.assertEqual(other.poll(), [seat_sync(self.owner, None, (2, 1))])
        select(guest, 2, 1, SKILL_RESTRICTED)
        select(guest, 2, 2)
        self.assertEqual(self.m.poll(), [aircraft.invite_answer_result(guest_id, 1, 0),
                                        aircraft.board(rid, guest_id, vehicle=8),
                                        seat_sync(guest_id, None, (2, 2))])
        for seat, action in ((3, 1), (3, 2), (4, 1), (4, 2)):
            select(self.c, seat, action)
        release, bind = other.poll()
        self.assertEqual(release, seat_sync(self.owner, (2, 1), None))
        self.assertEqual(bind, seat_sync(self.owner, None, (4, 2)))
        cpu = CPU(bind[8:])
        self.assertEqual(cpu.run(0x3C01F60), (0, len(bind) - 8))
        self.assertEqual(struct.unpack('<IIQBQ', cpu.bytes(OUTPUT, 25)), (aircraft.SYNC_SEAT, 8, rid, 1, self.owner))
        self.assertEqual(tuple(struct.unpack('<i', cpu.bytes(OUTPUT + offset, 4))[0]
                               for offset in (0xD9, 0x13D, 0x1A1, 0x205)), (-1, 0, 4, 2))
        select(guest, 2, 1)
        self.assertEqual(self.m.poll(), [seat_sync(guest_id, (2, 2), None),
                                        seat_sync(guest_id, None, (2, 1))])
        select(guest, 1, 1, SKILL_RESTRICTED)
        select(guest, 2, 3, SKILL_RESTRICTED)

        self.assertEqual(decode(send(guest, shangwan.CAROUSEL_START)[0], '<II'), (0x7807, SKILL_RESTRICTED))
        self.assertEqual(send(self.c, shangwan.CAROUSEL_START, b'\x01'), [])
        ack, start = send(self.c, shangwan.CAROUSEL_START)
        self.assertEqual(decode(ack, '<Ii'), (0x7807, 0))
        self.assertEqual(decode(start, '<IQi'), (0x7808, rid, 0))
        self.assertEqual(other.poll(), [start])
        select(guest, aircraft.RELEASE_SEAT, 1, SKILL_RESTRICTED)
        self.assertEqual(decode(send(self.c, shangwan.CAROUSEL_START)[0], '<II'), (0x7807, SKILL_RESTRICTED))
        self.assertEqual(send(self.c, aircraft.GETOFF_REQUEST), [])
        leave = fixture.request(aircraft.GETOFF_SKILL, 2, actor=guest_id)
        self.assertEqual(guest.handle_request(0x172, leave), [])
        motion = shangwan.MOTION.pack(*group['position'], 0, 0., 0, 0, 0, 0., 0., 0., 0., 0., 0)
        self.assertEqual(send(self.c, shangwan.DRIVE_REQUEST, motion + b'\x00'), [])
        self.now += 0.5
        observer, _, _ = self.guest(registry, self.owner + 2, 'e' * 32)
        snapshot = observer.team_member
        observer.team_member = lambda: dict(snapshot(), x=10000, y=20000)
        observer.team._publish()
        enter, host_board, guest_board, *deltas, running = observer.fashion_summons.poll()
        self.assertEqual(enter, group['enter'])
        self.assertEqual(host_board, aircraft.board(rid, self.owner, vehicle=8))
        self.assertEqual(guest_board, aircraft.board(rid, guest_id, vehicle=8))
        self.assertCountEqual(deltas, [seat_sync(self.owner, None, (4, 2)), seat_sync(guest_id, None, (2, 1))])
        with patch.object(observer.npcs, 'handle_request', create=True, return_value=[]):
            self.assertEqual(send(observer, aircraft.TAKE_SEAT_REQUEST, struct.pack('>ii', 3, 1)), [])
        mid, active_rid, elapsed = decode(running, '<IQi')
        self.assertEqual((mid, active_rid), (0x7808, rid))
        self.assertGreater(elapsed, 0)

        ack, stop = send(self.c, shangwan.CAROUSEL_STOP)
        self.assertEqual(decode(ack, '<Ii'), (0x780A, 0))
        self.assertEqual(decode(stop, '<IQi'), (0x780B, rid, 0))
        self.assertEqual(other.poll(), [stop])
        select(guest, aircraft.RELEASE_SEAT, 1)
        self.assertEqual(guest_entry.state['buffs'][str(guest_id)][buff_key], guest_buff)
        select(self.c, 2, 1)
        self.assertEqual(self.m.poll(), [seat_sync(guest_id, (2, 1), None)])
        self.assertEqual(observer.fashion_summons.poll(),
                         [stop, seat_sync(self.owner, (4, 2), None), seat_sync(guest_id, (2, 1), None),
                          seat_sync(self.owner, None, (2, 1))])
        self.assertEqual(other.poll(), [seat_sync(self.owner, (4, 2), None),
                                       seat_sync(self.owner, None, (2, 1))])
        select(guest, 3, 2)
        self.assertEqual(self.m.poll(), [seat_sync(guest_id, None, (3, 2))])
        detached, revoke, visual = guest.handle_request(0x172, leave)
        self.assertEqual(detached, aircraft.getoff(rid, guest_id, vehicle=8))
        self.assertEqual(revoke, build_buff_remove(guest_id, shangwan.CAROUSEL_GUEST, guest_buff['serial']))
        self.assertNotIn(buff_key, guest_entry.state['buffs'][str(guest_id)])
        self.assertEqual(opcode(visual), 0x15F)
        self.assertEqual(self.m.poll(), [detached])
        self.assertEqual(group['carousel_seats'], {self.owner: (2, 1)})

        self.now += 1
        self.assertEqual(send(self.c, shangwan.CAROUSEL_START)[1], start)
        self.assertEqual(other.poll(), [start])
        self.now += shangwan.CAROUSEL_WORK_TIME
        self.assertEqual(self.m.poll(), [stop])
        self.assertEqual(other.poll(), [stop])
        self.assertIn(aircraft.leave(rid), self.cast(aircraft.GETOFF_SKILL, 3))
        self.assertNotIn('400252', self.e.state['buffs'][str(self.owner)])

        self.sample()
        self.assertIn(aircraft.AIR_ENTER, map(opcode, self.cast(shangwan.ROOT, 4)))
        next_rid = self.m.groups[shangwan.ROOT]['aircraft']
        self.assertTrue(update_guest(placement_sequence=self.sequence + 1))
        other.poll()
        target = struct.pack('>Q', next_rid)
        approve = struct.pack('>QI', guest_id, 1)
        self.assertEqual(send(guest, aircraft.GETIN_REQUEST, target), [])
        self.assertEqual(self.m.poll(), [aircraft.getin_ask(guest_id)])
        self.assertEqual(send(self.c, aircraft.GETIN_ANSWER, approve), [])
        with patch.object(guest_entry, 'add_buff', side_effect=ValueError('original_BuffIn_blocked')):
            self.assertEqual(other.poll(), [aircraft.getin_result(next_rid, SKILL_RESTRICTED)])
        self.assertNotIn(guest.team.lease.token, registry.lotus_guests.riders)
        self.assertNotIn(buff_key, guest_entry.state['buffs'][str(guest_id)])

        self.assertEqual(send(guest, aircraft.GETIN_REQUEST, target), [])
        self.assertEqual(self.m.poll(), [aircraft.getin_ask(guest_id)])
        self.assertEqual(send(self.c, aircraft.GETIN_ANSWER, approve), [])
        grant, answered, accepted = other.poll()
        next_buff = guest_entry.state['buffs'][str(guest_id)][buff_key]
        self.assertNotEqual(next_buff['serial'], guest_buff['serial'])
        self.assertEqual(grant, build_buff_add(guest_id, shangwan.CAROUSEL_GUEST, self.owner,
                                               next_buff['serial'], 0, run_forever=True))
        self.assertEqual(answered, aircraft.getin_answer_result(self.owner, 1, 0))
        self.assertEqual(accepted, aircraft.getin_result(next_rid, 0))
        self.now += shangwan.CAROUSEL_LIFETIME
        self.assertIn(aircraft.leave(next_rid), self.m.poll())
        self.assertFalse(self.m.groups)
        self.assertIn(build_buff_remove(guest_id, shangwan.CAROUSEL_GUEST, next_buff['serial']), other.poll())
        self.assertNotIn(buff_key, guest_entry.state['buffs'][str(guest_id)])

    def test_five_seat_aircraft_sync_four_guests_and_each_departure(self):
        for fid, vehicle, first_slot in ((3661, 10, 2), (2683, 7, -1)):
            with self.subTest(fid=fid):
                if fid == 2683:
                    self.setUp()
                self.check_five_seat_aircraft(fid, vehicle, first_slot)

    def check_five_seat_aircraft(self, fid, vehicle, first_slot):
        from static.mall.emulate_empty_actor import STREAM

        panda.PandaSummonTests.setUpClass()
        self.catalog, self.profiles = panda.PandaSummonTests.catalog, panda.PandaSummonTests.profiles
        self.wear(fid)
        registry = Registry(clock=lambda: self.now)
        role, npcs = self.c.role, self.c.npcs
        self.online(registry, self.c, self.owner, npcs.scene)
        self.c.role, self.c.npcs = role, npcs
        self.terrain.activate(npcs.scene, self.owner, npcs.map_id)
        self.sample()
        guests = [self.guest(registry, self.owner + i, f'{i:032x}')[0] for i in range(1, 6)]
        for coordinator in (self.c, *guests):
            snapshot = coordinator.team_member
            coordinator.team_member = lambda previous=snapshot: dict(previous(), x=10000, y=20000)
            coordinator.team._publish()

        def send(coordinator, mid, body):
            actor = coordinator.role['actor_id']
            packet = struct.pack('>IIQQI', 28 + len(body), mid, 0, actor, mid) + body
            return coordinator.handle_request(mid, packet)

        def check_board(packet, actor, slot):
            cpu = CPU(packet[12:])
            cpu.reg.update(rdx=aircraft.SYNC_GETON, r8=STREAM)
            self.assertEqual(cpu.run(0x3C010F0), (0, len(packet) - 12))
            self.assertEqual(cpu.read(OUTPUT, 4), vehicle)
            self.assertEqual(cpu.read(OUTPUT + 4, 8), rid)
            self.assertEqual(cpu.read(OUTPUT + 13, 8), actor)
            self.assertEqual(cpu.read(OUTPUT + 0xd5, 4), slot & 0xffffffff)

        self.assertIn(aircraft.AIR_ENTER, map(opcode, self.cast(shangwan.ROOT, 1)))
        rid = self.m.groups[shangwan.ROOT]['aircraft']
        self.assertIn(aircraft.geton_result(rid, 0), send(self.c, aircraft.GETON_REQUEST, struct.pack('>Q', rid)))
        for index, guest in enumerate(guests[:3]):
            actor = guest.role['actor_id']
            slot = first_slot if index == 0 else -1
            self.assertEqual(send(self.c, aircraft.INVITE_REQUEST, struct.pack('>Q', actor)),
                             [aircraft.invite_result(actor, 0)])
            self.assertIn(aircraft.invite_ask(self.owner), guest.fashion_summons.poll())
            boards = send(guest, aircraft.INVITE_ANSWER, struct.pack('>QI', self.owner, 1))
            board = aircraft.board(rid, actor, vehicle=vehicle, seat=slot)
            self.assertIn(board, boards)
            check_board(board, actor, slot)
            self.assertIn(board, self.m.poll())
            for observer in guests[:index]:
                self.assertIn(board, observer.fashion_summons.poll())

        fourth, fifth = guests[3:]
        fourth_id, fifth_id = (guest.role['actor_id'] for guest in (fourth, fifth))
        self.assertEqual(send(fourth, aircraft.GETIN_REQUEST, struct.pack('>Q', rid)), [])
        self.assertIn(aircraft.getin_ask(fourth_id), self.m.poll())
        self.assertEqual(send(self.c, aircraft.GETIN_ANSWER, struct.pack('>QI', fourth_id, 1)), [])
        self.assertIn(aircraft.getin_result(rid, 0), fourth.fashion_summons.poll())
        free_board = aircraft.board(rid, fourth_id, vehicle=vehicle)
        self.assertIn(free_board, self.m.poll())
        for guest in guests[:3]:
            self.assertIn(free_board, guest.fashion_summons.poll())

        self.assertEqual(send(self.c, aircraft.INVITE_REQUEST, struct.pack('>Q', fifth_id)),
                         [aircraft.invite_result(fifth_id, SKILL_RESTRICTED)])
        self.assertEqual(send(fifth, aircraft.GETIN_REQUEST, struct.pack('>Q', rid)),
                         [aircraft.getin_result(rid, SKILL_RESTRICTED)])

        first = guests[0]
        first_off = aircraft.getoff(rid, first.role['actor_id'], vehicle=vehicle)
        self.assertEqual(send(first, aircraft.GETOFF_REQUEST, b'\x00'), [first_off])
        self.assertIn(first_off, self.m.poll())
        for guest in guests[1:4]:
            self.assertIn(first_off, guest.fashion_summons.poll())
        self.assertEqual(send(self.c, aircraft.INVITE_REQUEST, struct.pack('>Q', fifth_id)),
                         [aircraft.invite_result(fifth_id, 0)])
        late_view = fifth.fashion_summons.poll()
        self.assertIn(aircraft.invite_ask(self.owner), late_view)
        for guest in guests[1:4]:
            self.assertIn(aircraft.board(rid, guest.role['actor_id'], vehicle=vehicle), late_view)
        fifth_board = aircraft.board(rid, fifth_id, vehicle=vehicle, seat=first_slot)
        self.assertIn(fifth_board, send(fifth, aircraft.INVITE_ANSWER, struct.pack('>QI', self.owner, 1)))
        self.assertIn(fifth_board, self.m.poll())
        for guest in guests[1:4]:
            self.assertIn(fifth_board, guest.fashion_summons.poll())

        cockpit = 2 if fid == 3661 else 3
        self.assertEqual(send(self.c, aircraft.TAKE_SEAT_REQUEST, struct.pack('>ii', cockpit, 1)),
                         [aircraft.seat_result(rid, cockpit, 1, 0)])
        for guest in guests[1:]:
            self.assertIn(aircraft.ship_seat_notify(rid, self.owner, (cockpit, 1)), guest.fashion_summons.poll())
        motion = shangwan.MOTION.pack(10100, 20000, 1620, 0, 0, 500., 0, 0, 0, 0.5, 0., 0., 0., 0., 123)
        reply, = send(self.c, shangwan.DRIVE_REQUEST, motion + b'\x00')
        for guest in guests[1:]:
            self.assertEqual(guest.fashion_summons.poll(), [reply])

        self.wear(0)
        occupants = [self.owner, *(guest.role['actor_id'] for guest in guests[1:])]
        released = {aircraft.getoff(rid, actor, vehicle=vehicle) for actor in occupants}
        self.assertTrue(released <= set(self.m.poll()))
        for guest in guests[1:]:
            replies = guest.fashion_summons.poll()
            self.assertTrue(released <= set(replies))
            self.assertEqual(replies[-1], aircraft.leave(rid))
        self.assertFalse(registry.lotus_guests.riders)
