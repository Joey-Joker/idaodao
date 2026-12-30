"""实际临时Coordinator、动作书、RaidTeam的召唤预检查和独立草稿。"""
from pathlib import Path
import copy,socket,sys,unittest
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning'),str(CORE/'static')]
import test_fashion_spatial_cast as fixture
from native_raid_team import Registry,RaidTeam
from native_fashion_summons import prepare_cast_state
from fashion_panda_resources import ROOT,material
from native_buff_protocol import build_buff_remove


class FashionCommonRecipientTests(unittest.TestCase):
    sample=fixture.SpatialTests.sample

    def test_ready_panda_raid_precheck_and_draft_preserve_actual_entry_until_commit(self):
        fixture.SpatialTests.start(self,ROOT)
        context=self.e.authority('snapshot',dict(spell=ROOT,flow=0,target=0,observe_only=True))
        server,client=socket.socketpair();self.addCleanup(client.close);self.addCleanup(server.close)
        self.c.connection=server
        team=RaidTeam(Registry(clock=lambda:self.now),self.c,lambda *a,**k:None)
        self.c.team=team;self.addCleanup(team.detach)
        self.e.state=self.e.fresh_state(context['scope']);self.e.scope=context['scope']
        self.e.add_buff(self.e.state,self.owner,1102,20000,[])
        before=copy.deepcopy(self.e.state);serial=self.e.serial;disk=self.store.path.read_bytes()
        point=dict(x=10000,y=20000,terrain_layer=0)
        sample=self.c.fashion_summons._check(context['scope'],point)
        state,allocator,packets=prepare_cast_state(self.e,material()['root'],context['scope'],sample,self.store)
        self.assertNotIn('1102',state['buffs'][str(self.owner)])
        self.assertIn(build_buff_remove(self.owner,1102,before['buffs'][str(self.owner)]['1102']['serial']),packets)
        self.assertEqual(self.e.state,before);self.assertEqual(self.e.serial,serial);self.assertEqual(allocator,serial)
        self.assertIs(self.c.active[0].entry_skills,self.e);self.assertEqual(self.store.path.read_bytes(),disk)


if __name__=='__main__':unittest.main()
