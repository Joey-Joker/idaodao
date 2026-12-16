"""Independent staged-code review with real Entry/Runtime and temporary Store only."""
from pathlib import Path
import copy, hashlib, importlib, json, sys, unittest
from unittest.mock import patch

ROOT = Path(r'D:\天涯明月刀\analysis\codex_takeover')
STAGED = Path(r'C:\Users\ADMIN\Documents\Codex\2026-11-16\new-chat\dismount1108002_review\staged')
OUT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(STAGED), str(ROOT)]
NAMES = ('native_common_skills', 'native_mount_flight', 'native_jump_request',
         'native_entry_skills', 'native_entry_runtime', 'native_entry_world', 'native_gameplay')
MODULES = {}
for name in NAMES:
    module = importlib.import_module(name)
    assert Path(module.__file__).resolve() == (STAGED / (name + '.py')).resolve(), module.__file__
    # Existing captured inputs stay read-only in ROOT; only the new capture is staged.
    if hasattr(module, 'HERE'):
        module.HERE = ROOT
    MODULES[name] = module
MODULES['native_common_skills'].MOUNT_CANCEL_SOURCE = STAGED / 'static/movement/1108002_resources_20261116.json'
from static.movement.test_mount_flight import MountFlightTests
from static.movement.test_mount_speed import fixture
from native_buff_protocol import build_buff_remove
import native_career_speed_owner as speed


class IndependentTests(unittest.TestCase):
    setUpClass = classmethod(MountFlightTests.setUpClass.__func__)
    start = MountFlightTests.start
    case = MountFlightTests.case
    mount = MountFlightTests.mount
    launch = MountFlightTests.launch
    events = MountFlightTests.events
    speed_packets = MountFlightTests.speed_packets

    def ready(self, flying=False):
        if flying:
            f, e, c, _, _ = self.launch(4017509)
        else:
            f, e, c = self.case(4017509)
            self.mount(f, e)
        f.drain()
        f.clock.advance(3)
        return f, e, c

    def set_air(self, f, air):
        old = f.f.terrain.player_sample
        def sample(scene, actor, map_id):
            return dict(old(scene, actor, map_id), actor=str(actor), map_id=map_id, scene=scene,
                        native_air=dict(policy='original-owned-air-fields-read-only', known=True,
                                        flags=0x40000 if air else 0, forced=0, extra=0, value=air))
        f.f.terrain.player_sample = sample

    def assert_rejected_unchanged(self, f, e, flow=30):
        before = copy.deepcopy((e.state, f.store.state, f.r.cooldowns))
        disk = f.store.path.read_bytes()
        out = f.route(1108002, flow)
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x17d for p in out), e.last_result)
        self.assertEqual((e.state, f.store.state, f.r.cooldowns), before)
        self.assertEqual(f.store.path.read_bytes(), disk)
        self.assertFalse(self.events(out))
        return out

    def test_original_source_needs_learn_and_self(self):
        common = MODULES['native_common_skills']
        row = common.mount_cancel_material()['row']
        self.assertEqual(row['learning_fields']['need_not_learn'], 0)
        self.assertEqual((row['selection']['identity'], row['selection']['method'], row['selection']['range']), (4, 5, 0))
        self.assertEqual(hashlib.sha256(bytes.fromhex(row['raw_hex'])).hexdigest(), row['raw_sha256'])

    def test_selected_boss_stays_self_and_paid_phase_survives_consumed_lease(self):
        f, e, c = self.ready()
        hp, aggro = tuple(f.r.boss['hp']), f.r.boss.get('aggro')
        learned = copy.deepcopy(e.profile['skills'])
        out = f.route(1108002, 30)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertNotIn('11017', e.state['buffs'].get(str(e.actor), {}))
        self.assertFalse(e.handles(1108002))
        self.assertIsNotNone(e.pending, 'root ACK canceled paid continuation')
        out += f.r.accepted(f.skills.poll_replies())
        phase_events = [v for n, v in f.events if n == 'career_entry_phase_committed' and v['root'] == 1108002]
        self.assertEqual(len(phase_events), 1)
        self.assertEqual(tuple(f.r.boss['hp']), hp)
        self.assertEqual(f.r.boss.get('aggro'), aggro)
        self.assertFalse([v for n, v in f.events if n == 'dungeon_player_hit'])
        request = next(v for n, v in reversed(f.events) if n == 'skill_cast_request' and v['spell_id'] == 1108002)
        self.assertEqual(request['selected_target_id'], 0)
        self.assertEqual(request['observed_selected_target_id'], f.r.boss['actor'])
        self.assertEqual(e.profile['skills'], learned)
        self.assertNotIn(1108002, learned)
        self.assertEqual([(speed.decode(p)['walk'], speed.decode(p)['back']) for p in self.speed_packets(out)], [(500, 300)])
        f.drain()
        self.assert_rejected_unchanged(f, e, 31)

    def test_airhorse_cancel_orders_end_then_flight_then_ride(self):
        f, e, c = self.ready(flying=True)
        self.set_air(f, True)
        hp = tuple(f.r.boss['hp'])
        out = f.route(1108002, 30)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        out += f.r.accepted(f.skills.poll_replies())
        self.assertEqual(self.events(out), [(1, 48)])
        tagged = []
        for p in out:
            if self.events([p]): tagged.append('end')
            if int.from_bytes(p[4:8], 'big') == 0x162: tagged.append(int.from_bytes(p[-4:], 'big'))
        self.assertLess(tagged.index('end'), tagged.index(402045))
        self.assertLess(tagged.index(402045), tagged.index(11017))
        self.assertEqual(tagged.count(402045), 1)
        self.assertEqual(tagged.count(11017), 1)
        self.assertNotIn('mount_flight', e.state['status'])
        self.assertNotIn('402045', e.state['buffs'].get(str(e.actor), {}))
        self.assertEqual(tuple(f.r.boss['hp']), hp)

    def test_ordinary_mounted_air_is_original_condition_rejected(self):
        f, e, c = self.ready()
        self.set_air(f, True)
        self.assert_rejected_unchanged(f, e)
        self.assertEqual(e.last_result['reason'], 'original_NeedsStatusFunc_blocked')

    def test_root_writer_failure_keeps_flight_store_and_speed(self):
        f, e, c = self.ready(flying=True)
        before = copy.deepcopy((e.state, f.store.state, f.r.cooldowns, e.scope, e.generation))
        disk = f.store.path.read_bytes()
        with patch.object(f.store, '_commit', side_effect=OSError('independent staged writer failure')) as writer:
            out = f.route(1108002, 30)
        self.assertTrue(writer.called)
        self.assertFalse(e.last_result['accepted'])
        self.assertEqual((e.state, f.store.state, f.r.cooldowns, e.scope, e.generation), before)
        self.assertEqual(f.store.path.read_bytes(), disk)
        self.assertFalse(self.events(out))
        self.assertFalse(self.speed_packets(out))
        self.assertNotIn((1108002, 30), f.r.casts)
        out = f.route(1108002, 31)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertEqual(self.events(out), [(1, 48)])

    def test_each_invalid_current_lease_rejects_without_store_change(self):
        for mode in ('missing', 'expired', 'foreign', 'not_native', 'uncaptured', 'not_learned'):
            with self.subTest(mode=mode):
                f, e, c = self.ready()
                lease = e.state['buffs'][str(e.actor)]['11017']
                if mode == 'missing': del e.state['buffs'][str(e.actor)]['11017']
                elif mode == 'expired': lease['until'] = f.clock()
                elif mode == 'foreign': lease['source'] += 1
                elif mode == 'not_native': lease['native'] = False
                elif mode == 'uncaptured': lease['definition_captured'] = False
                else: e.profile['skills'] = [sid for sid in e.profile['skills'] if sid != 1108001]
                self.assertFalse(e.handles(1108002))
                self.assert_rejected_unchanged(f, e)

    def test_commit_rechecks_lease_serial_and_current_air_condition(self):
        for mode in ('serial', 'air'):
            with self.subTest(mode=mode):
                f, e, c = self.ready()
                authority = e.authority
                def wrapped(action, proposal):
                    if action == 'commit':
                        if mode == 'serial': e.state['buffs'][str(e.actor)]['11017']['serial'] += 1
                        else: self.set_air(f, True)
                    return authority(action, proposal)
                e.bind_authority(wrapped)
                disk = f.store.path.read_bytes()
                with patch.object(f.store, '_commit', wraps=f.store._commit) as writer:
                    out = f.route(1108002, 30)
                self.assertFalse(e.last_result['accepted'], e.last_result)
                self.assertFalse(writer.called)
                self.assertEqual(f.store.path.read_bytes(), disk)
                self.assertIn('11017', e.state['buffs'][str(e.actor)])
                self.assertFalse(self.events(out))

    def test_wrong_union_never_clears_mount(self):
        f, e, c = self.ready()
        raw = bytearray(fixture.audit.fixture.request(1108002, 30, f.r.boss['actor']))
        raw[38] = 6
        before = copy.deepcopy((e.state, f.store.state))
        disk = f.store.path.read_bytes()
        pre = f.r.preflight(0x172, bytes(raw))
        out = pre if pre is not None else f.r.accepted(f.skills.handle_request(0x172, bytes(raw)) or [])
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x17d for p in out))
        self.assertEqual((e.state, f.store.state), before)
        self.assertEqual(f.store.path.read_bytes(), disk)

    def test_observed_type0_raw33_with_selected_boss_is_self(self):
        f, e, c = self.ready(flying=True)
        hp, aggro = tuple(f.r.boss['hp']), f.r.boss.get('aggro')
        raw = bytearray(fixture.audit.fixture.request(1108002, 30, f.r.boss['actor']))
        raw[38] = 0
        raw[39:39] = b'\x33'
        raw[:4] = len(raw).to_bytes(4, 'big')
        pre = f.r.preflight(0x172, bytes(raw))
        out = pre if pre is not None else f.r.accepted(f.skills.handle_request(0x172, bytes(raw)) or [])
        self.assertTrue(e.last_result['accepted'], e.last_result)
        out += f.r.accepted(f.skills.poll_replies())
        self.assertEqual(self.events(out), [(1, 48)])
        self.assertEqual(tuple(f.r.boss['hp']), hp)
        self.assertEqual(f.r.boss.get('aggro'), aggro)
        request = next(v for n, v in reversed(f.events) if n == 'skill_cast_request' and v['spell_id'] == 1108002)
        self.assertEqual((request['target_type'], request['target_raw'], request['selected_target_id']), (0, '33', 0))
        self.assertEqual(request['observed_selected_target_id'], f.r.boss['actor'])


if __name__ == '__main__':
    before = {name: hashlib.sha256((ROOT / (name + '.py')).read_bytes()).hexdigest() for name in NAMES}
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(IndependentTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    after = {name: hashlib.sha256((ROOT / (name + '.py')).read_bytes()).hexdigest() for name in NAMES}
    report = dict(tests=result.testsRun, failures=len(result.failures), errors=len(result.errors),
                  production_sources_unchanged=before == after, production_hashes=before,
                  candidate_hashes={name: hashlib.sha256((STAGED / (name + '.py')).read_bytes()).hexdigest() for name in NAMES})
    (OUT / 'independent_results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    assert before == after
    sys.exit(not result.wasSuccessful())
