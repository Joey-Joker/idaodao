"""Two real world-adapter regressions, staged code and temporary Store only."""
from pathlib import Path
import copy, hashlib, json, unittest
from unittest.mock import patch
import independent_tests as staged
from static.combat import test_entry_world as public
from native_offline_learning import decorate_profile
from native_roles import Roles
from fashion_protocol import build_set_wire
import native_career_speed_owner as speed

OUT = Path(__file__).resolve().parent


class WorldMountCancelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        public.WorldEntryTests.setUpClass()

    def setup_mounted_world(self):
        profile = decorate_profile(copy.deepcopy(public.fixture.RuntimeTests.profile))
        profile['_description_semantics_enabled'] = True
        with patch.object(public.fixture.RuntimeTests, 'profile', profile):
            f = public.WorldEntryTests()
            f.setUp()
        self.addCleanup(f.doCleanups)
        f.c.npcs.scene = 'b' * 32
        f.f.spawn()
        e = f.skills.entry_skills
        f.c.role = dict(actor_id=e.actor, career=e.profile['id'])
        f.c.roles = Roles(staged.ROOT / 'player_speed_candidate.dat', Path(f.f.tmp.name) / 'roles.json',
                          e.emit, lambda *a: None, lambda *a: True, lambda *a: [])
        old_sample = f.f.terrain.player_sample
        def sample(*args):
            return dict(old_sample(*args), native_status=dict(water=dict(known=True, value=False, status_enum=24),
                                                             battle=dict(known=True, value=False, actor_state=0)))
        f.f.terrain.player_sample = sample
        definitions = json.loads((staged.ROOT / 'static/mall/fashion_resources/fashion_catalog.json').read_bytes())['fashions']
        row = next(r for r in definitions.values() if r['item_id'] == 4017509 and 13 in r['allowed_set_slots'])
        ids = [0] * 35
        ids[13] = row['fashion_id']
        draft = copy.deepcopy(f.f.store.state)
        draft.fashion_sets = {1: build_set_wire(ids).hex()}
        draft.fashion_active = 1
        draft.fashion_owned = {row['fashion_id']: 0}
        f.f.store._commit(draft)
        self.route(f, 1108001, 2)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        f.w.accepted(f.skills.poll_replies())
        f.f.clock.now += 1.21
        f.w.accepted(f.skills.poll_replies())
        self.assertIn('11017', e.state['buffs'][str(e.actor)])
        f.drain(1)
        f.f.clock.now += 3
        return f, e

    def route(self, f, sid, flow, *, selected=0, raw33=False):
        raw = public.fixture.request(sid, flow, selected, target_type=0 if raw33 else 3,
                                     target_raw=b'\x33' if raw33 else b'')
        pre = f.w.preflight(0x172, raw)
        return pre if pre is not None else f.w.accepted(f.skills.handle_request(0x172, raw) or [])

    def flight_events(self, packets):
        return staged.MountFlightTests.events(self, packets)

    def assert_completed_and_new_request_denied(self, f, e, out):
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertNotIn('11017', e.state['buffs'].get(str(e.actor), {}))
        self.assertFalse(e.handles(1108002))
        self.assertIsNotNone(e.pending, 'world root ACK discarded the paid phase')
        issued = f.skills.poll_replies()
        self.assertTrue(issued)
        phase = next(e.authorize(p) for p in issued if e.authorize(p) is not None)
        self.assertEqual((phase['kind'], phase['root']), ('default', 1108002))
        self.assertTrue(phase['mount_replacement_serial'])
        out += f.w.accepted(issued)
        self.assertTrue(phase.get('done'), 'world adapter did not finish its authorized default')
        completed = [v for n, v in f.events if n == 'career_world_entry_phase_committed' and v['root'] == 1108002]
        self.assertEqual(len(completed), 1)
        self.assertIsNone(completed[0]['reason'])
        before = copy.deepcopy((e.state, f.f.store.state, f.w.cooldowns))
        disk = f.f.store.path.read_bytes()
        rejected = self.route(f, 1108002, 31, selected=f.f.target(), raw33=True)
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x17d for p in rejected))
        self.assertEqual((e.state, f.f.store.state, f.w.cooldowns), before)
        self.assertEqual(f.f.store.path.read_bytes(), disk)
        return out

    def test_world_ground_cancel_finishes_paid_default_then_denies_new_request(self):
        f, e = self.setup_mounted_world()
        mobs = copy.deepcopy(f.w.state['mobs'])
        disk = f.f.store.path.read_bytes()
        with patch.object(f.f.store, '_commit', wraps=f.f.store._commit) as writer:
            out = self.route(f, 1108002, 30, selected=f.f.target(), raw33=True)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        # This zero-cost public transition changes scene leases only.
        self.assertFalse(writer.called)
        self.assertEqual(f.f.store.path.read_bytes(), disk)
        out = self.assert_completed_and_new_request_denied(f, e, out)
        self.assertEqual(f.w.state['mobs'], mobs)
        self.assertFalse([v for n, v in f.events if n == 'world_mob_hit'])
        self.assertEqual([(speed.decode(p)['walk'], speed.decode(p)['back']) for p in out if len(p) == 32 and p[4:8] == b'\x00\x00\x0d\xa3'], [(500, 300)])
        request = next(v for n, v in f.events if n == 'skill_cast_request' and v['spell_id'] == 1108002 and v['request_flow'] == 30)
        self.assertEqual(request['selected_target_id'], 0)
        self.assertEqual(request['observed_selected_target_id'], f.f.target())

    def test_world_airhorse_cancel_orders_end_flight_ride_and_finishes_default(self):
        f, e = self.setup_mounted_world()
        self.route(f, 20201907, 10)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        flight = f.w.accepted(f.skills.poll_replies())
        self.assertEqual(self.flight_events(flight), [(0, 48)])
        self.assertIn('mount_flight', e.state['status'])
        self.assertIn('402045', e.state['buffs'][str(e.actor)])
        f.drain(1)
        f.f.clock.now += 3
        out = self.route(f, 1108002, 30, selected=f.f.target(), raw33=True)
        out = self.assert_completed_and_new_request_denied(f, e, out)
        self.assertEqual(self.flight_events(out), [(1, 48)])
        tags = []
        for p in out:
            if self.flight_events([p]): tags.append('end')
            if int.from_bytes(p[4:8], 'big') == 0x162: tags.append(int.from_bytes(p[-4:], 'big'))
        self.assertLess(tags.index('end'), tags.index(402045))
        self.assertLess(tags.index(402045), tags.index(11017))
        self.assertEqual(tags.count(402045), 1)
        self.assertEqual(tags.count(11017), 1)
        self.assertNotIn('mount_flight', e.state['status'])
        self.assertNotIn('402045', e.state['buffs'].get(str(e.actor), {}))


if __name__ == '__main__':
    production_before = {n: hashlib.sha256((staged.ROOT / (n + '.py')).read_bytes()).hexdigest() for n in staged.NAMES}
    candidate_before = {n: hashlib.sha256((staged.STAGED / (n + '.py')).read_bytes()).hexdigest() for n in staged.NAMES}
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(WorldMountCancelTests))
    production_after = {n: hashlib.sha256((staged.ROOT / (n + '.py')).read_bytes()).hexdigest() for n in staged.NAMES}
    candidate_after = {n: hashlib.sha256((staged.STAGED / (n + '.py')).read_bytes()).hexdigest() for n in staged.NAMES}
    (OUT / 'world_results.json').write_text(json.dumps(dict(tests=result.testsRun, failures=len(result.failures), errors=len(result.errors),
        production_sources_unchanged=production_before == production_after, candidate_sources_unchanged=candidate_before == candidate_after,
        production_hashes=production_before, candidate_hashes=candidate_before), ensure_ascii=False, indent=2), encoding='utf-8')
    assert production_before == production_after and candidate_before == candidate_after
    raise SystemExit(not result.wasSuccessful())
