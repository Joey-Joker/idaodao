"""Common effects inside normal career transactions; isolated real Store."""
from pathlib import Path
import copy,json,sys,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path[:0]=[str(CORE),str(HERE)]
import audit_normal_skill_routes as audit
from native_offline_learning import decorate_profile
from native_skill_cooldowns import binding

class CommonTransactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
    def case(self,career):
        c=audit.RouteCase(decorate_profile(self.profiles[career]));self.addCleanup(c.close);return c
    def jump(self,c):
        raw=bytearray(bytes.fromhex(json.loads((CORE/'static/movement/jump_requests.json').read_bytes())['1105013']))
        raw[16:24]=c.skills.actor.to_bytes(8,'big');raw=bytes(raw)
        pre=c.r.preflight(0x172,raw)
        return pre if pre is not None else c.r.accepted(c.skills.handle_request(0x172,raw)or[])
    def test_gaibang_original_jump_resets_only_exact_tiger_cd_after_success_once(self):
        c=self.case(3);target=13121001;b=binding(target);key=c.r._cd_key(target);c.r.cooldowns[key]=c.clock()+99
        before=c.store.state.powers[1];out=self.jump(c)
        self.assertTrue(c.skills.entry_skills.last_result['accepted']);self.assertNotIn(key,c.r.cooldowns)
        self.assertEqual(c.store.state.powers[1],(before[0]-10,before[1]))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x4269 for p in out))
        self.assertEqual(self.jump(c),[]);self.assertEqual(c.store.state.powers[1],(before[0]-10,before[1]))
    def test_failed_jump_transaction_never_resets_cd_or_publishes_buff(self):
        c=self.case(3);key=c.r._cd_key(13121001);expiry=c.clock()+99;c.r.cooldowns[key]=expiry
        before=c.store.path.read_bytes()
        with patch.object(c.r,'_commit',side_effect=OSError('isolated cost write failure')):out=self.jump(c)
        self.assertFalse(c.skills.entry_skills.last_result['accepted']);self.assertEqual(c.r.cooldowns[key],expiry)
        self.assertEqual(c.store.path.read_bytes(),before);self.assertFalse(any(int.from_bytes(p[4:8],'big')in(0x161,0x4269)for p in out))
        self.jump(c);self.assertTrue(c.skills.entry_skills.last_result['accepted']);self.assertNotIn(key,c.r.cooldowns)
    def test_ordinary_career_zero_cost_acceptance_clears_original_meditation_once(self):
        c=self.case(0);e=c.skills.entry_skills;c.route(2104001,1);c.drain()
        self.assertTrue(e.members(e.state,e.actor,'ID',1102,c.clock()))
        out=c.route(18106001,2)
        self.assertFalse(e.members(e.state,e.actor,'ID',1102,c.clock()))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x162 for p in out))
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x162 for p in c.route(18106001,2)))

if __name__=='__main__':unittest.main()
