"""Actual shared Service with synthetic membership, real temporary Store, no sockets."""
from pathlib import Path
from types import SimpleNamespace as NS
import copy, hashlib, importlib.util, json, sys, threading, unittest
import independent_tests as staged

MERGED = staged.STAGED.parent / 'staged_latest/native_entry_runtime.py'
spec = importlib.util.spec_from_file_location('native_entry_runtime', MERGED)
runtime = importlib.util.module_from_spec(spec)
sys.modules['native_entry_runtime'] = runtime
spec.loader.exec_module(runtime)
from native_longshou_party import SharedNpcTarget, _SEAL, MAP, PLANE
from native_longshou_party_combat import Service
from static.dungeons.test_dungeon_runtime import request


class SharedContractTests(unittest.TestCase):
    setUpClass = classmethod(staged.IndependentTests.setUpClass.__func__)
    start = staged.IndependentTests.start
    case = staged.IndependentTests.case
    mount = staged.IndependentTests.mount
    ready = staged.IndependentTests.ready
    speed_packets = staged.IndependentTests.speed_packets

    def shared_case(self):
        f, e, c = self.ready()
        encounter = NS(npc=f.r.boss, generation=1, members={}, threat={}, threat_receipts=set())
        member = NS(closed=False, runtime=f.r, lease=NS(token='synthetic-shared-owner'), encounter=encounter,
                    manager=NS(registry=NS(lock=threading.RLock())), combat=None, is_owner=True)
        member._own = lambda: None
        member.broadcast = lambda packets: list(packets)
        def target(registry, actor):
            if actor != f.r.boss['actor']:
                raise ValueError('synthetic delivered shared target mismatch')
            before = copy.deepcopy(f.r.boss)
            return SharedNpcTarget(_SEAL, member, registry, actor, 1, before, tuple(before['physical']), tuple(before['wire']))
        member.target = target
        encounter.members[member.lease.token] = member
        member.combat = Service(member)
        f.r.shared_npc = member
        e.bind_authority(lambda action, proposal: runtime.authority(f.r, action, proposal))
        return f, e, member

    def test_self_cancel_queued_shared_phase_commits_without_hp_aggro_or_threat(self):
        f, e, member = self.shared_case()
        boss = copy.deepcopy(f.r.boss)
        member.encounter.threat[member.lease.token] = 1700
        out = f.route(1108002, 30)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertFalse(e.handles(1108002))
        self.assertEqual(f.r.casts[(1108002, 30)]['entry_scope']['boss'], boss['actor'])
        phases = f.skills.poll_replies()
        self.assertTrue(phases)
        self.assertEqual(f.r.accepted(phases), [])
        self.assertTrue(member.combat.blocked)
        self.assertEqual(len(member.encounter.combat_queue), 1)
        phase = member.combat.pending['phase']
        out += member.combat.poll()
        self.assertFalse(member.combat.blocked)
        self.assertIsNone(member.encounter.combat_active)
        self.assertTrue(phase['done'])
        self.assertEqual(f.r.boss['hp'], boss['hp'])
        self.assertEqual(f.r.boss['dingli'], boss['dingli'])
        self.assertEqual(f.r.boss.get('aggro'), boss.get('aggro'))
        self.assertEqual(member.encounter.threat[member.lease.token], 1700)
        self.assertEqual(len(member.encounter.threat_receipts), 1)
        self.assertFalse([v for n, v in f.events if n == 'dungeon_player_hit'])
        self.assertTrue(any(p[4:8] == b'\x00\x00\x01\x5f' for p in out))

    def test_shared_preflight_checks_stale_selected_before_self_projection(self):
        f, e, member = self.shared_case()
        before = copy.deepcopy(e.state)
        disk = f.store.path.read_bytes()
        raw = request(1108002, 30, f.r.boss['actor'] + 1)
        rejected = f.r.preflight(0x172, raw)
        self.assertTrue(rejected)
        self.assertTrue(any(p[4:8] == b'\x00\x00\x01\x7d' for p in rejected))
        self.assertTrue(any(n == 'shared_xiejin_cast_rejected' for n, _ in f.events))
        self.assertEqual(e.state, before)
        self.assertEqual(f.store.path.read_bytes(), disk)
        self.assertIn('11017', e.state['buffs'][str(e.actor)])


if __name__ == '__main__':
    paths = [MERGED, staged.ROOT / 'native_entry_runtime.py', staged.ROOT / 'native_longshou_party.py',
             staged.ROOT / 'native_longshou_party_combat.py', staged.ROOT / 'native_dungeon_runtime.py']
    before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SharedContractTests))
    after = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    assert before == after
    (Path(__file__).parent / 'shared_contract_results.json').write_text(json.dumps(dict(tests=result.testsRun,
        failures=len(result.failures), errors=len(result.errors), sources_unchanged=True, hashes=before,
        admission_scope=dict(map_id=MAP, plane_id=PLANE), membership='synthetic; no real team admission or socket'),
        ensure_ascii=False, indent=2), encoding='utf-8')
    raise SystemExit(not result.wasSuccessful())
