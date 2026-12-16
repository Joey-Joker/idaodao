"""原三段跳真实费用/DEFAULT提交事实；拒绝或IO失败不能获得成功标记。"""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.movement import test_first_jump_entry_candidate as fixture
from static.movement.test_jump_self_selection_candidate import selected_frame
from native_air_fact import POLICY,project
from native_first_jump import STAGES,CHAIN


class Native45CommitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.FirstJumpTests.setUpClass()

    def case(self):
        h=fixture.FirstJumpTests();self.addCleanup(h.doCleanups);x=h.private();e=x.skills.entry_skills
        p=copy.deepcopy(x.profile);p['_description_semantics_enabled']=True;x.r.c.profile=p;x.skills.update_profile(p)
        sample=x.f.terrain.player_sample;x.native_air=False
        def actual(scene,actor,map_id):
            s=sample(scene,actor,map_id)
            if s is None:return None
            return dict(s,scene=scene,actor=str(actor),map_id=map_id,native_air=dict(policy=POLICY,known=True,value=x.native_air,
                flags=0x40000 if x.native_air else 0,forced=0,extra=0))
        x.f.terrain.player_sample=actual
        return x,e

    def prepare(self,x,e,root,flow):
        raw=bytearray(selected_frame(STAGES[0],e.actor,flow));raw[32:36]=root.to_bytes(4,'big');raw=bytes(raw)
        self.assertIsNone(x.r.preflight(0x172,raw));packets=x.skills.handle_request(0x172,raw)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        packet=next(p for p in packets if(e.authorize(p)or{}).get('kind')=='default');phase=e.authorize(packet)
        self.assertNotIn('native45_committed_at',phase);self.assertFalse(phase.get('done'))
        return packets,packet,phase

    def first_two(self,x,e):
        for flow,root in enumerate(STAGES[:2],1):
            packets,packet,phase=self.prepare(x,e,root,flow);self.assertTrue(x.r.accepted(packets))
            self.assertEqual(phase['native45_committed_at'],x.clock());x.native_air=True;x.clock.advance(.15)
        return self.prepare(x,e,STAGES[2],3)

    def receipt(self,x,phase):
        cast=x.r.casts[(phase['root'],phase['flow'])]
        return f'entry:{cast["entry_prefix"]}:{phase["ordinal"]}:{phase["skill"]}'

    def test_three_real_paid_default_stages_mark_only_after_store_and_duplicate_never_refreshes(self):
        x,e=self.case();mp=x.store.state.powers[1][0]
        for flow,root in enumerate(STAGES,1):
            packets,packet,phase=self.prepare(x,e,root,flow);receipt=self.receipt(x,phase)
            self.assertNotIn(receipt,x.r.context['casts']);before=x.store.path.read_bytes()
            with patch.object(x.store,'_commit',wraps=x.store._commit)as saves:out=x.r.accepted(packets)
            self.assertEqual(saves.call_count,1);self.assertTrue(out);self.assertNotEqual(x.store.path.read_bytes(),before)
            self.assertTrue(phase['done']);self.assertEqual(phase['native45_committed_at'],x.clock())
            self.assertEqual(x.r.context['casts'].count(receipt),1)
            at=phase['native45_committed_at'];x.clock.advance(.15)
            with patch.object(x.store,'_commit',wraps=x.store._commit)as saves:self.assertEqual(x.r.accepted([packet]),[])
            self.assertEqual(saves.call_count,0);self.assertEqual(phase['native45_committed_at'],at);x.native_air=True
        self.assertEqual(x.store.state.powers[1][0],mp-37);self.assertNotIn(CHAIN,e.state['status'])
        self.assertTrue(project(dict(scope=e.scope),x.r.entry_sample(x.r.scene,e.actor,x.r.context['map_id']))['original_native_is_air'])
        x.native_air=False
        self.assertFalse(project(dict(scope=e.scope),x.r.entry_sample(x.r.scene,e.actor,x.r.context['map_id']))['original_native_is_air'])
        self.assertIn('native45_committed_at',phase) # Historical success cannot replace current native Air.

    def test_rejected_third_default_can_have_real_receipt_and_done_but_no_success_fact(self):
        x,e=self.case();packets,packet,phase=self.first_two(x,e);receipt=self.receipt(x,phase);paid=x.store.state.powers[1]
        with patch.object(e,'range_reason',return_value='explicit_rejected_jump_phase'):
            with patch.object(x.store,'_commit',wraps=x.store._commit)as saves:out=x.r.accepted(packets)
        self.assertEqual(saves.call_count,1);self.assertTrue(out);self.assertTrue(phase['done'])
        self.assertEqual(x.r.context['casts'].count(receipt),1);self.assertNotIn('native45_committed_at',phase)
        self.assertEqual(x.store.state.powers[1],paid)
        event=next(v for name,v in reversed(x.events)if name=='career_entry_phase_committed')
        self.assertEqual(event['reason'],'explicit_rejected_jump_phase')
        self.assertEqual(x.r.accepted([packet]),[]);self.assertNotIn('native45_committed_at',phase)

    def test_third_default_store_failure_then_original_retry_publishes_once_without_repaying(self):
        x,e=self.case();packets,packet,phase=self.first_two(x,e);receipt=self.receipt(x,phase)
        before=copy.deepcopy((x.store.state,e.state,x.effect.powers,x.r.rng.getstate()));disk=x.store.path.read_bytes()
        with patch.object(x.store,'_commit',side_effect=OSError('third native45 phase Store')):self.assertEqual(x.r.accepted([packet]),[])
        self.assertEqual((x.store.state,e.state,x.effect.powers,x.r.rng.getstate()),before);self.assertEqual(x.store.path.read_bytes(),disk)
        self.assertNotIn(receipt,x.r.context['casts']);self.assertNotIn('native45_committed_at',phase);self.assertFalse(phase.get('done'))
        x.clock.advance(.26);retry=x.skills.poll_replies();self.assertIn(packet,retry)
        with patch.object(x.store,'_commit',wraps=x.store._commit)as saves:self.assertTrue(x.r.accepted(retry))
        self.assertEqual(saves.call_count,1);self.assertEqual(phase['native45_committed_at'],x.clock())
        self.assertEqual(x.r.context['casts'].count(receipt),1);self.assertEqual(x.store.state.powers,before[0].powers)

    def test_cancelled_or_foreign_scene_third_never_gets_success_fact(self):
        for mode in('cancel','scene'):
            with self.subTest(mode=mode):
                x,e=self.case();packets,packet,phase=self.first_two(x,e);receipt=self.receipt(x,phase);disk=x.store.path.read_bytes()
                if mode=='cancel':e.cancel('test third cancelled')
                else:x.c.npcs.scene='b'*32
                with patch.object(x.store,'_commit',wraps=x.store._commit)as saves:x.r.accepted(packets)
                self.assertEqual(saves.call_count,0);self.assertEqual(x.store.path.read_bytes(),disk)
                self.assertNotIn(receipt,x.r.context['casts']);self.assertNotIn('native45_committed_at',phase)


if __name__=='__main__':unittest.main(verbosity=2)
