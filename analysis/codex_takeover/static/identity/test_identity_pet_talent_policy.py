"""Inactive candidate math + exact original sources; no actual learning/save."""
import copy,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import identity_pet_talent_policy as p
import identity_activity_effects as gate
from identity_catalog import IdentityCatalog


class Candidates(unittest.TestCase):
    def test_exact_original_ranks_rows_values_and_c63_limits(self):
        for tid,vals in((27,(3,6,10)),(43,(90,80,70,60,50))):
            for lv,value in enumerate(vals,1):
                r=p.original(tid,lv);self.assertEqual(r['c63_value'],value)
                self.assertIn(r['attribute_type'],p.KINDS[tid]);self.assertEqual(r['original']['iPreTalentID1'],'26'if tid==27 else'42')
        self.assertEqual(p.original(27,0)['c63_value'],0);self.assertEqual(p.original(43,0)['c63_value'],0)

    def test_highest_rank_not_sum_of_previous_ranks(self):
        c=IdentityCatalog()
        for tid,rank in((27,3),(43,5)):
            records=[dict(identity_id=7,identity_state=2,talents=[dict(talent_id=tid,talent_level=rank)])]
            r=p.original(tid,rank);self.assertEqual(c.attributes(records)[r['c63_index']],r['c63_value'])

    def test_source_tampering_rejected_and_paid_gates_remain_closed(self):
        c=IdentityCatalog()
        for tid in(27,43):
            effect=next(e for e in c.effects(c.talent(7,tid,1))if e['type']==p.KINDS[tid][0])
            self.assertEqual(p.require_original_effect(effect)['talent_id'],tid)
            with self.assertRaises(ValueError):gate.require_supported(effect)
            bad=copy.deepcopy(effect);bad['original']['iAttrEffect1Param1']='99'
            with self.assertRaises(ValueError):p.require_original_effect(bad)

    def test_explicit_new_probability_alternatives_do_not_choose_policy(self):
        self.assertEqual(p.new_child_probability(20,3,policy=p.NEW_ADD_PP)['basis_points'],3000)
        self.assertEqual(p.new_child_probability(20,3,policy=p.NEW_RELATIVE)['basis_points'],2200)
        self.assertEqual(p.new_child_probability(10,3,policy=p.NEW_ADD_PP)['basis_points'],2000)
        self.assertEqual(p.new_child_probability(10,3,policy=p.NEW_RELATIVE)['basis_points'],1100)
        self.assertEqual(p.new_child_probability(20,1,policy=p.NEW_RELATIVE)['basis_points'],2060)
        with self.assertRaises(TypeError):p.new_child_probability(20,3)
        with self.assertRaises(ValueError):p.new_child_probability(20,3,policy=None)

    def test_new_child_bounds_roll_and_no_missing_species_creation(self):
        self.assertEqual(p.new_child_probability(99,3,policy=p.NEW_ADD_PP)['basis_points'],10000)
        q=p.new_child_probability(0,3,policy=p.NEW_ADD_PP,has_new_species=False);self.assertEqual(q['basis_points'],0)
        self.assertTrue(p.new_child_roll(20,3,2999,policy=p.NEW_ADD_PP)['is_new'])
        self.assertFalse(p.new_child_roll(20,3,3000,policy=p.NEW_ADD_PP)['is_new'])
        for n in(-1,10000,True):
            with self.assertRaises(ValueError):p.new_child_roll(20,3,n,policy=p.NEW_ADD_PP)

    def test_follow_original_probability_uses_whole_base_cost_and_frozen_tick(self):
        seen=set()
        for i in range(100):
            kw=dict(policy=p.FOLLOW_CHANCE,ticket=f'{i:064x}',tick_at=1060)
            q=p.follow_tick(5,**kw);self.assertEqual(q,p.follow_tick(5,**kw));seen.add(q['cost'])
            self.assertEqual(q['chance_percent'],50);self.assertEqual(q['source']['c63_value'],50)
            self.assertFalse(q['activated']);self.assertFalse(q['original_formula_recovered'])
        self.assertEqual(seen,{0,5})

    def test_unlearned_baseline_cost_is_not_zero_and_not_fake_c63(self):
        for i in range(20):
            q=p.follow_tick(0,policy=p.FOLLOW_CHANCE,ticket=f'{i:064x}',tick_at=1060)
            self.assertEqual((q['cost'],q['chance_percent'],q['source']['c63_value']),(5,100,0))

    def test_follow_requires_explicit_policy_frozen_ticket_and_bounded_values(self):
        kw=dict(policy=p.FOLLOW_CHANCE,ticket='a'*64,tick_at=1060)
        for changes in(dict(policy=None),dict(ticket='client-success'),dict(tick_at=-1),dict(base_cost=0),dict(base_cost=True)):
            with self.assertRaises(ValueError):p.follow_tick(1,**dict(kw,**changes))
        with self.assertRaises(TypeError):p.follow_tick(1,ticket='a'*64,tick_at=1060)
        for tid,lv in((27,4),(43,6),(43,-1),(26,1),(True,1)):
            with self.assertRaises(ValueError):p.original(tid,lv)


if __name__=='__main__':unittest.main()
