"""道生驱影保存延迟后，原浮空包只保留实际剩余期限。"""
import unittest
from unittest.mock import patch

from static.skill_semantics import test_career_driver_parent as drivers
from static.skill_semantics import test_career_counter_production as counters


class LocalControlPacketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        drivers.DriverParentTests.setUpClass()
        cls.profile = drivers.DriverParentTests.profile

    ready = drivers.DriverParentTests.ready
    prime = drivers.DriverParentTests.prime
    drain = drivers.DriverParentTests.drain

    def delayed_driver(self, delay):
        f, r, e = self.ready()
        self.prime(f, r, e, 18105001, 6710)
        hp = r.boss['hp'][0]
        f.effect.powers[10] = (0, 3)
        commit = f.store._commit
        accepted = r.accepted
        saved = []
        packets = []

        def slow(draft):
            if draft.travel['instance']['hp'][str(r.boss['actor'])][0] < hp and not saved:
                f.clock.advance(delay)
                saved.append(f.clock())
            commit(draft)

        def collect(raw):
            result = accepted(raw)
            packets.extend(result)
            return result

        with patch.object(f.store, '_commit', side_effect=slow), patch.object(r, 'accepted', side_effect=collect):
            f.route(18102001, 6711)
            self.drain(f, r, e)
        self.assertEqual(len(saved), 1)
        self.assertLess(r.boss['hp'][0], hp)
        self.assertEqual(f.effect.powers[10], (1, 3))
        buffs = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x161
                 and int.from_bytes(p[12:20], 'big') == r.boss['actor']
                 and int.from_bytes(p[24:28], 'big') == 1004]
        return f, r, e, saved[0], buffs

    def test_expired_driver_control_emits_no_new_airborne_buff(self):
        f, r, e, at, packets = self.delayed_driver(2.5)
        self.assertFalse(e.controlled(r.boss['actor']))
        self.assertEqual(packets, [])

    def test_live_driver_airborne_packet_uses_remaining_duration(self):
        f, r, e, at, packets = self.delayed_driver(.8)
        self.assertEqual(len(packets), 1)
        lease = e.state['buffs'][str(r.boss['actor'])]['1004']
        milliseconds = int.from_bytes(packets[0][41:45], 'big')
        self.assertAlmostEqual(milliseconds / 1000, lease['until'] - at, places=3)
        self.assertAlmostEqual(milliseconds / 1000, 1.2, places=3)


class LocalCounterPacketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        counters.CounterProductionTests.setUpClass()
        cls.profiles = counters.CounterProductionTests.profiles

    guard = counters.CounterProductionTests.guard

    def counter(self, delay):
        f, e, _ = self.guard(0)
        actor = f.r.boss['actor']
        hp = f.r.boss['hp'][0]
        commit = f.store._commit

        def slow(draft):
            f.clock.advance(delay)
            commit(draft)

        with patch.object(f.store, '_commit', side_effect=slow) as save:
            packets = f.r._attack(f.f.terrain.point)
        save.assert_called_once()
        self.assertLess(f.r.boss['hp'][0], hp)
        additions = {int.from_bytes(p[24:28], 'big'): int.from_bytes(p[41:45], 'big')
                     for p in packets if int.from_bytes(p[4:8], 'big') == 0x161
                     and int.from_bytes(p[12:20], 'big') == actor}
        return f, e, packets, additions

    def test_counter_filters_expired_buffs_and_keeps_each_live_deadline(self):
        f, e, packets, additions = self.counter(.8)
        self.assertEqual(additions, {1001: 700, 1049: 700, 1006: 1200})
        self.assertFalse(e._buff(e.state, f.r.boss['actor'], 1005, f.clock()))
        stops = [p for p in packets if int.from_bytes(p[4:8], 'big') == 7
                 and int.from_bytes(p[12:20], 'big') == f.r.boss['actor']]
        self.assertEqual(len(stops), 1)

    def test_counter_expired_during_store_keeps_damage_without_new_control_packets(self):
        f, e, packets, additions = self.counter(2.5)
        self.assertEqual(additions, {})
        self.assertFalse([p for p in packets if int.from_bytes(p[4:8], 'big') == 7
                          and int.from_bytes(p[12:20], 'big') == f.r.boss['actor']])


class LocalControlBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.skill_semantics import test_zhenwu_control_channel as controls
        controls.ControlChannelTests.setUpClass()
        cls.profiles = controls.ControlChannelTests.profiles

    def install(self, *, clear=False):
        import copy
        import native_career_effects as effects
        from native_entry_world import snapshot
        from native_career_target_registry import bind
        from static.skill_semantics import test_zhenwu_control_channel as controls

        f, w, e = controls.ControlChannelTests.ready(self)
        actor = min(w.state['mobs'])
        context = snapshot(w, dict(spell=18105001, flow=6731, target=0))
        context.update(root=18105001, now=e.clock(), flow=6731)
        actions = [dict(kind='control', source_root=18105001, target=actor,
                        control='knockup', seconds=2)]
        actions.append(dict(kind='clear_control', source_root=18105001, target=actor) if clear else
                       dict(kind='control', source_root=18105001, target=actor, control='knockup', seconds=3))
        proposal = effects.prepare(e, actions, e.fresh_state(context['scope']), context,
                                   registry=bind(w, e, context), cooldowns=w.cooldowns)
        effects.validate(proposal, cooldowns=w.cooldowns)
        w.store._commit(copy.deepcopy(w.store.state))
        packets = effects.install(proposal, cooldowns=w.cooldowns)
        return e, actor, packets

    def test_control_cleared_in_same_batch_has_no_addition_or_stop(self):
        e, actor, packets = self.install(clear=True)
        self.assertFalse(e.controlled(actor))
        self.assertFalse([p for p in packets if int.from_bytes(p[4:8], 'big') in (7, 0x161)])

    def test_replaced_control_emits_only_current_buff_and_one_stop(self):
        e, actor, packets = self.install()
        additions = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x161]
        self.assertEqual(len(additions), 1)
        self.assertEqual(int.from_bytes(additions[0][36:40], 'big'), e.state['buffs'][str(actor)]['1004']['serial'])
        self.assertEqual(int.from_bytes(additions[0][41:45], 'big'), 3000)
        self.assertEqual(sum(int.from_bytes(p[4:8], 'big') == 7 for p in packets), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
