from pathlib import Path
from types import SimpleNamespace as NS
import copy,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
import audit_normal_skill_routes as audit
from native_mana_restore import ManaRestore
class ManaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
    def setup(self):
        c=audit.RouteCase(self.profiles[5]);self.addCleanup(c.close);s=copy.deepcopy(c.store.state)
        s.powers[1]=(100,s.powers[1][1]);c.store._commit(s);c.effect.powers.update(s.powers)
        control=NS(active=True,blocked=False,scene='a'*32)
        ticker=ManaRestore(c.store,c.effect,lambda:c.profile,
            lambda:dict(actor=c.store.actor,map_id=10352,scene=control.scene,instance=42)if control.active else None,
            lambda *_:control.blocked,c.emit,clock=c.clock)
        return c,ticker,control
    def advance(self,c,t,n):
        out=[]
        for _ in range(n):c.clock.advance(.5);out+=t.poll()
        return out
    def test_original_literal_interval_no_login_refill_preserves_other_resources(self):
        c,t,g=self.setup();hp=c.store.state.powers[0];xp=c.store.state.powers[4]
        self.assertEqual(t.poll(),[]);self.assertEqual(c.store.state.powers[1][0],100)
        self.assertEqual(len(self.advance(c,t,4)),1);self.assertEqual(c.store.state.powers[1][0],110)
        self.assertEqual(c.store.state.powers[0],hp);self.assertEqual(c.store.state.powers[4],xp)
    def test_stale_scope_blocked_dead_full_no_banked_restoration(self):
        for mode in('stale','scope','blocked','inactive','dead'):
            c,t,g=self.setup();t.poll();self.advance(c,t,3)
            if mode=='stale':c.clock.advance(20)
            elif mode=='scope':g.scene='b'*32
            elif mode=='blocked':g.blocked=True
            elif mode=='inactive':g.active=False
            else:
                s=copy.deepcopy(c.store.state);s.powers[0]=(0,s.powers[0][1]);c.store._commit(s)
            self.assertEqual(t.poll(),[]);self.assertEqual(c.store.state.powers[1][0],100)
    def test_io_failure_no_effect_leak_and_no_failed_time_credit(self):
        c,t,g=self.setup();t.poll();self.advance(c,t,3);disk=c.store.path.read_bytes()
        with patch.object(c.store,'_commit',side_effect=OSError('save locked')):self.advance(c,t,1)
        self.assertEqual(c.store.path.read_bytes(),disk);self.assertEqual(c.effect.powers[1][0],100)
        self.advance(c,t,4);self.assertEqual(c.store.state.powers[1][0],100)
        self.advance(c,t,4);self.assertEqual(c.store.state.powers[1][0],110)
if __name__=='__main__':unittest.main()
