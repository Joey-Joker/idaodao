"""Exercise BF5 through actual replay dispatch, including malformed owner rejection."""
from pathlib import Path
import struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_gameplay import Skills
from native_local_server import ReplaySession
from battle_state_protocol import build_battle_state_sync
ROOT=Path(__file__).resolve().parents[1]
class BattleHandlerTests(unittest.TestCase):
    def setUp(self):
        self.skills=Skills(ROOT/'player_speed_candidate.dat',lambda *a,**k:None)
        self.session=ReplaySession(ROOT/'player_speed_candidate.dat',[self.skills])
    def request(self,state,owner=None):
        actor=self.skills.actor
        return struct.pack('>IIIIQI',44,0xbf5,0,1,actor,0xbf5)+struct.pack('>IQi',1,actor if owner is None else owner,state)
    def test_draw_and_sheathe_dispatch(self):
        for state in (1,0,1):
            self.assertEqual(self.session.respond(self.request(state)),[build_battle_state_sync(self.skills.actor,state)])
    def test_other_actor_cannot_be_changed(self):
        with self.assertRaises(ValueError):self.session.respond(self.request(1,self.skills.actor+1))
    def test_invalid_state_rejected(self):
        with self.assertRaises(ValueError):self.session.respond(self.request(2))
if __name__=='__main__':unittest.main()
