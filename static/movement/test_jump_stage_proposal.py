"""Static original-predicate fixtures; no live/production changes or casts."""
from pathlib import Path
import copy,sys,unittest
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(Path(__file__).parent)]
from jump_stage_proposal import material,quote_original,quote_scoped_order,STAGES

PROFILE=dict(id=5,skills=[],_offline_learning=dict(intrinsic_ids=[1101000]))
SCOPE=(281475032260659,'a'*32,10001,None)


def facts(*,air=False,ids=(),groups=(),mana=100,water=False):
    return dict(native_air=air,water=water,buff_ids=set(ids),buff_groups=set(groups),mana=mana)


class StageProposalTests(unittest.TestCase):
    def test_three_original_rows_and_anchor_give_no187_or_synthetic_marker(self):
        for career in range(14):
            p=copy.deepcopy(PROFILE);p['id']=career;before=copy.deepcopy(p);rows=material(p)
            self.assertEqual([rows[s]['costMP']for s in STAGES],[10,12,15])
            self.assertEqual([rows[s]['behaviorID']for s in STAGES],[11023,11024,11025])
            for sid,f in((1101091,facts()),(1101291,facts(air=True,ids=[11010])),(1101391,facts(air=True,ids=[11012]))):
                q=quote_original(p,sid,f);self.assertTrue(q['source_gates_pass']);self.assertFalse(q['authorizes_cast']);self.assertFalse(q['adds_marker'])
            self.assertEqual(p,before);self.assertEqual(p['skills'],[])

    def test_stage2_exact_air11010_no11012_not_an_ack_or_history(self):
        for f,expected in((facts(air=True,ids=[11010]),True),(facts(air=False,ids=[11010]),False),
            (facts(air=True),False),(facts(air=True,ids=[11010,11012]),False)):
            self.assertEqual(quote_original(PROFILE,1101291,f)['source_gates_pass'],expected)
        receipt=dict(scope=SCOPE,skill=1101091,flow=1,phase='committed_default')
        q=quote_scoped_order(PROFILE,1101291,facts(air=True),SCOPE,2,receipt)
        self.assertTrue(q['offline_order_pass']);self.assertFalse(q['source_gates_pass']);self.assertFalse(q['would_pass_both'])

    def test_stage3_original_has_no_air_but_additional_offline_safety_is_explicit(self):
        self.assertTrue(quote_original(PROFILE,1101391,facts(air=False,ids=[11012]))['source_gates_pass'])
        for marker in(11013,20210030):
            self.assertFalse(quote_original(PROFILE,1101391,facts(air=True,ids=[11012,marker]))['source_gates_pass'])
        self.assertFalse(quote_original(PROFILE,1101391,facts(air=True,ids=[11010]))['source_gates_pass'])
        receipt=dict(scope=SCOPE,skill=1101291,flow=2,phase='committed_default')
        q=quote_scoped_order(PROFILE,1101391,facts(air=False,ids=[11012]),SCOPE,3,receipt)
        self.assertTrue(q['source_gates_pass']);self.assertFalse(q['offline_order_pass']);self.assertEqual(q['offline_reason'],'offline_fresh_air_required')

    def test_scope_order_receipt_and_flow_reject_forged_or_replayed_stage(self):
        f=facts(air=True,ids=[11010]);good=dict(scope=SCOPE,skill=1101091,flow=1,phase='committed_default')
        self.assertTrue(quote_scoped_order(PROFILE,1101291,f,SCOPE,2,good)['would_pass_both'])
        for receipt in(None,dict(good,phase='ack'),dict(good,phase='failed_default'),dict(good,scope=(SCOPE[0],'b'*32,10001,None)),dict(good,skill=1101291),dict(good,flow=2)):
            q=quote_scoped_order(PROFILE,1101291,f,SCOPE,2,receipt);self.assertTrue(q['source_gates_pass']);self.assertFalse(q['would_pass_both'])

    def test_exact_mana_status_water_mount_vehicle_and_running_parent_gates(self):
        for sid,cost,ids in((1101091,10,[]),(1101291,12,[11010]),(1101391,15,[11012])):
            for mana,expected in((cost-1,False),(cost,True)):
                f=facts(air=sid!=1101091,ids=ids,mana=mana)
                self.assertEqual(quote_original(PROFILE,sid,f)['source_gates_pass'],expected)
        for f in(facts(ids=[19050]),facts(ids=[11017]),facts(groups=[12080]),facts(groups=[11015]),facts(water=True)):
            self.assertFalse(quote_original(PROFILE,1101091,f)['source_gates_pass'])
        self.assertTrue(quote_original(PROFILE,1101091,facts(groups=[11015,20750]))['source_gates_pass'])
        self.assertTrue(quote_original(PROFILE,1101091,facts(groups=[11015,11050]))['source_gates_pass'])

    def test_unknown_facts_anchor_unknown_leaf_and_input_mutation_never_bypass(self):
        f=facts(air=True,ids=[11010]);before=copy.deepcopy(f);quote_original(PROFILE,1101291,f);self.assertEqual(f,before)
        for profile,sid,f in((dict(id=5,skills=[1101000]),1101291,facts(air=True,ids=[11010])),
             (PROFILE,1101092,facts()),(PROFILE,1101291,dict(facts(air=True,ids=[11010]),native_air=None)),
             (PROFILE,1101291,dict(facts(air=True,ids=[11010]),buff_ids=None))):
            with self.assertRaises(ValueError):quote_original(profile,sid,f)


if __name__=='__main__':unittest.main()
