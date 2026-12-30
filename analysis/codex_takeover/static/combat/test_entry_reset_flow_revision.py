"""Focused replay-cache revision checks; no process or real save access."""
from pathlib import Path
from types import SimpleNamespace as NS
import copy,sys,unittest
HERE=Path(__file__).resolve().parent;sys.path[:0]=[str(HERE.parents[1]),str(HERE)]
import audit_normal_skill_routes as audit
from native_dungeon_debug_cast import fresh_flow

class EntryResetFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
    def test_cancel_retains_replay_cache_but_scene_reset_discards_it_and_revokes_token(self):
        c=audit.RouteCase(self.profiles[0]);self.addCleanup(c.close);e=c.skills.entry_skills
        c.route(18103001,42);self.assertTrue(e.last_result['accepted']);raw=c.skills.poll_replies()
        packet=next(p for p in raw if int.from_bytes(p[4:8],'big')==0x15f)
        self.assertIsNotNone(e.authorize(packet));disk=c.store.path.read_bytes();seen=copy.deepcopy(e.seen)
        e.cancel('new_cast');self.assertEqual(e.seen,seen);self.assertIsNone(e.authorize(packet))
        e.reset();self.assertEqual(e.seen,{});self.assertIsNone(e.scope);self.assertIsNone(e.state);self.assertIsNone(e.pending)
        self.assertIsNone(e.authorize(packet));self.assertEqual(c.store.path.read_bytes(),disk)
    def test_fresh_flow_avoids_entry_cache_in_addition_to_all_existing_sources_without_mutation(self):
        runtime=NS(casts={(1,65534):{}})
        skills=NS(seen={(2,65533):[]},entry_skills=NS(seen={(3,65535):True}),
            wudu_advanced=NS(_seen={(4,65532):True}),pending=[(1,[],5,65531,0)])
        before=copy.deepcopy((runtime.casts,skills.seen,skills.entry_skills.seen,skills.wudu_advanced._seen,skills.pending))
        self.assertEqual(fresh_flow(runtime,skills),65530)
        self.assertEqual((runtime.casts,skills.seen,skills.entry_skills.seen,skills.wudu_advanced._seen,skills.pending),before)

if __name__=='__main__':unittest.main()
