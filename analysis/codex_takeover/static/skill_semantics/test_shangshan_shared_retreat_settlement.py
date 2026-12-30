"""共享话本和帮派活动沿各自原保存入口校验金刚碎后撤。"""
import unittest
from unittest.mock import patch

from native_career_counter_motion import ATTR
from native_dungeon_packets import _cast_layout
from static.skill_semantics.test_longshou_party_entry import LongshouPartyCase, MAP, content, op, skill_request
from static.social.test_family_brewing import FamilyBrewingTests


class SharedRetreatSettlementTests(LongshouPartyCase):
    def test_remote_saved_counter_keeps_damage_without_stale_motion_on_either_connection(self):
        self.enter_pair()
        row = content(MAP)['bosses'][0]['position']
        runtime = self.a.c.dungeon
        actor, before = self.a.call(lambda: (runtime.boss['actor'], runtime.boss['hp'][0]))
        self.a.call(lambda: runtime.boss.update(super_armor_until=self.now + 2))
        hp = self.b.call(lambda: self.b.store.state.powers[0])
        raw = skill_request(18110001, 910, actor)
        self.record(self.b, self.b.request(0x172, raw[28:], flow=910))
        self.assertTrue(self.b.call(lambda: self.b.e.last_result['accepted']))
        commit = self.b.store._commit
        moved = []

        def drift(draft):
            result = commit(draft)
            job = getattr(self.b.e, ATTR, None)
            if job is not None:
                moved.append(job.ticket)
                self.b.x += 120
                self.b.sample()
            return result

        with patch.object(self.b.store, '_commit', side_effect=drift):
            self.record(self.b, self.b.at(row['x'] + 150, row['y'], row['layer']))
            self.flush(6)
        self.assertEqual(len(moved), 1)
        self.assertEqual(self.b.call(lambda: self.b.store.state.powers[0]), hp)
        after = self.a.call(lambda: runtime.boss['hp'][0])
        self.assertLess(after, before)
        for member in (self.a, self.b):
            self.assertNotIn('career_counter_motion_issued', member.call(lambda: member.e.state['status']))
            packets = [p for p in self.sent[member.e.actor]
                       if op(p) == 0x15f and int.from_bytes(p[12:16], 'big') == 18110001]
            self.assertTrue(any(37 in _cast_layout(p)[3] for p in packets))
            self.assertFalse(any(31 in _cast_layout(p)[3] for p in packets))
        self.flush(3)
        self.assertEqual(self.a.call(lambda: runtime.boss['hp'][0]), after)


class PublicRetreatSettlementTests(unittest.TestCase):
    setup_home = FamilyBrewingTests.setup_home
    _ready_zhenwu_drunk_counter = FamilyBrewingTests._ready_zhenwu_drunk_counter

    def test_public_counter_save_drift_keeps_score_and_damage_without_old_retreat(self):
        base, actor, store, clock, point = self._ready_zhenwu_drunk_counter()
        c = base.session
        world, service = c.world_mobs, c.family_drunk
        entry = c.active[0].entry_skills
        mob = world.state['mobs'][world.entries[str(point['point_id'])]['actor']]
        mob['super_armor_until'] = clock() + 2
        entry.poll()
        before_hp = mob['hp'][0]
        hp = store.state.powers[0]
        flow = service.counter_flow
        token = world.family_drunk.token
        score = store.state.social['drunk_challenge']['damage'][token][0]
        c.poll_replies()
        job = getattr(entry, ATTR)
        self.assertIsNotNone(job)
        base.terrain.results[job.ticket] = dict(scene=job.guard.scope[2], points=[
            dict(p, ok=True, physical_z=1000, wire_z=500) for p in job.points])
        commit = store._commit

        def drift(draft):
            result = commit(draft)
            x, y, z, layer = base.terrain.pos
            base.terrain.pos = (x + 120, y, z, layer)
            return result

        with patch.object(store, '_commit', side_effect=drift) as writes:
            packets = c.poll_replies()
        self.assertEqual(writes.call_count, 1)
        loss = before_hp - world.state['mobs'][mob['actor']]['hp'][0]
        self.assertGreater(loss, 0)
        self.assertEqual(store.state.powers[0], hp)
        self.assertEqual(service.counter_flow, flow + 1)
        self.assertEqual(store.state.social['drunk_challenge']['damage'][token][0], score + loss)
        self.assertNotIn('career_counter_motion_issued', entry.state['status'])
        visuals = [p for p in packets if op(p) == 0x15f]
        self.assertTrue(any(37 in _cast_layout(p)[3] for p in visuals))
        self.assertFalse(any(31 in _cast_layout(p)[3] for p in visuals))
        c.poll_replies()
        self.assertEqual(service.counter_flow, flow + 1)
        self.assertEqual(store.state.social['drunk_challenge']['damage'][token][0], score + loss)
