"""原地形运动桥的每入口完整校验；只合并相邻重复，不缓存来源。"""
import copy,unittest
from dataclasses import replace
from unittest.mock import patch
from static.skill_semantics import test_career_motion_bridge as fixtures
import native_career_motion_bridge as bridge
import native_career_motion_owner as motion


class MotionValidationCostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.MotionBridgeTests.setUpClass();cls.profiles=fixtures.MotionBridgeTests.profiles
    start=fixtures.MotionBridgeTests.start
    answer=fixtures.MotionBridgeTests.answer
    prepared=fixtures.MotionBridgeTests.prepared

    def test_each_store_entry_runs_one_complete_current_service_validation(self):
        f,e,raw,phase,ctx,p=self.prepared();service=p.bridge.service
        before=copy.deepcopy((e.state,f.store.state,f.effect.powers,f.r.rng.getstate()))
        with patch.object(service,'validate',wraps=service.validate)as valid,patch.object(service,'_validate_job',wraps=service._validate_job)as job:
            joined=bridge.merge_store_draft(p,f.store.state)
            self.assertEqual((valid.call_count,job.call_count),(1,1))
            self.assertTrue(bridge.validate_store_draft(p,joined))
            self.assertEqual((valid.call_count,job.call_count),(2,2))
            self.assertTrue(bridge.validate(p))
            self.assertEqual((valid.call_count,job.call_count),(3,3))
            bridge.merge_state(p,e.state)
            self.assertEqual((valid.call_count,job.call_count),(4,4))
        self.assertEqual((e.state,f.store.state,f.effect.powers,f.r.rng.getstate()),before)
        self.assertEqual(joined.travel['instance']['casts'][-1],p.proposal.receipt)

    def test_store_entries_keep_seal_registration_original_bytes_and_phase_identity(self):
        f,e,raw,phase,ctx,p=self.prepared();service=p.bridge.service;row=p.bridge.rows[p.key]
        cases=((object(),False),(replace(p,seal=object()),False),(replace(p),False),
               (replace(p,raw=p.raw[:-1]+bytes([p.raw[-1]^1])),True),
               (replace(p,phase=dict(p.phase)),True))
        for entry in(bridge.merge_store_draft,bridge.validate_store_draft):
            for bad,registered in cases:
                with self.subTest(entry=entry.__name__,case=type(bad).__name__,registered=registered):
                    row['prepared']=bad if registered else p
                    with patch.object(service,'validate',side_effect=AssertionError('桥身份应先拒绝')):
                        with self.assertRaises(motion.MotionRejected):entry(bad,p.proposal.after_store_state)
                    row['prepared']=p
            row['prepared']=None
            with self.assertRaises(motion.MotionRejected):entry(p,p.proposal.after_store_state)
            row['prepared']=p

    def test_two_store_calls_recheck_profile_row_phase_state_and_store(self):
        for kind in('profile','row','phase','state','store'):
            with self.subTest(kind=kind):
                f,e,raw,phase,ctx,p=self.prepared();joined=bridge.merge_store_draft(p,f.store.state)
                if kind=='profile':e.profile['level']+=1
                elif kind=='row':next(r for r in e.profile['resources']['rows']if r['id']==phase['skill'])['behaviorID']+=1
                elif kind=='phase':phase['valid']=False
                elif kind=='state':e.state['changed_after_merge']=True
                else:f.store.state.wallets['coin']=123
                with self.assertRaises(ValueError):bridge.validate_store_draft(p,joined)

    def test_target_lifetime_rechecked_after_merge(self):
        f,e,raw,phase,ctx=self.start();boss=f.r.boss
        boss['physical']=(f.f.terrain.point[0]+700,f.f.terrain.point[1],1000,0)
        pending=bridge.begin_or_ready(f.r,e,raw,phase,ctx,[dict(kind='rush_target',target=boss['actor'],stop_distance_cm=150)])
        self.answer(f,pending);self.assertEqual(bridge.poll(e),[raw])
        p=bridge.begin_or_ready(f.r,e,raw,phase,ctx,[]);joined=bridge.merge_store_draft(p,f.store.state)
        boss['hp']=(boss['hp'][0]-1,boss['hp'][1])
        with self.assertRaises(ValueError):bridge.validate_store_draft(p,joined)

    def test_ground_reply_callback_change_cannot_reach_store(self):
        f,e,raw,phase,ctx=self.start()
        pending=bridge.begin_or_ready(f.r,e,raw,phase,ctx,[dict(kind='retreat',distance_cm=300)])
        self.answer(f,pending);take=f.f.terrain.take;disk=f.store.path.read_bytes()
        def changed(ticket):
            result=take(ticket);e.profile['level']+=1;return result
        with patch.object(f.f.terrain,'take',side_effect=changed):
            self.assertEqual(bridge.poll(e),[])
        self.assertTrue(bridge.errors(e));self.assertFalse(pending.bridge.rows)
        self.assertEqual(f.store.path.read_bytes(),disk);self.assertFalse(phase.get('done'))


if __name__=='__main__':unittest.main()
