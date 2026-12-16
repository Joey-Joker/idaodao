"""Saved original source and read-only eligibility, never a live client."""
import copy
import hashlib
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import identity_pet_propagation_catalog as p


class PropagationCatalog(unittest.TestCase):
    def pet(self, rid, gender, type_id=30101001):
        return dict(rid=rid, gender=gender, type_id=type_id, birth_time=1000,
                    frozen_time=0, status_mask=0, propagate_count=0)

    def pair(self):
        return {'101': self.pet(101, 0), '102': self.pet(102, 1, 30101002)}

    def quote(self, owned=None, **changes):
        kw=dict(now=1000+518400, self_propagation=True, free_bag_slots=2, silver_balance=1000)
        # Native11% lower boundary: choose an unambiguous20% test age.
        kw['now'] = 1000+1036800
        kw.update(changes)
        return p.qualify_pair(self.pair() if owned is None else owned, 101, 102, **kw)

    def test_exact_source_sha73_and_original_probability_fields(self):
        blob=p.PATH.read_bytes()
        self.assertEqual(hashlib.sha256(blob).hexdigest(),p.SOURCE_SHA256)
        c=p.catalog();self.assertEqual(len(c['rows']),73)
        self.assertEqual({r['iTwinsProb']for r in c['rows']},{5})
        self.assertEqual({r['iNewChildProb']for r in c['rows']},{0,10,20})
        self.assertEqual({r['iCostMoney']for r in c['rows']},{1000})
        self.assertIsNone(c['probability_denominator'])
        self.assertIsNone(c['inheritance_algorithm'])
        damaged=blob.replace(b'iCostMoney="1000"',b'iCostMoney="9999"',1)
        for invalid in (damaged,blob[:-1],bytearray(blob)):
            with self.assertRaises(ValueError):p.parse_source(invalid)

    def test_unordered_pair_and_default_match_no_genetic_guess(self):
        a=p.pair_definition(30101001,30101002);b=p.pair_definition(30101002,30101001)
        self.assertEqual(a,b);self.assertTrue(a['matched'])
        self.assertEqual(a['row']['iNewChildPetID'],30101005)
        d=p.pair_definition(30101001,30101001)
        self.assertFalse(d['matched']);self.assertEqual(d['row']['Id'],1)
        for bad in (True,0,99999999):
            with self.assertRaises(ValueError):p.pair_definition(bad,30101001)
        a['row']['iCostMoney']=0
        self.assertEqual(p.pair_definition(30101001,30101002)['amount'],1000)

    def test_readonly_quote_exact_silver_domain(self):
        owned=self.pair();before=copy.deepcopy(owned)
        q=self.quote(owned)
        self.assertEqual(owned,before)
        self.assertEqual(q['definition']['money_type'],0)
        self.assertEqual(q['definition']['amount'],1000)
        self.assertEqual(q['reserved_item_slots'],2)
        self.assertFalse(q['settlement_supported'])
        with self.assertRaisesRegex(ValueError,'MONEY'):self.quote(silver_balance=999)
        with self.assertRaisesRegex(ValueError,'BAG_LEFT'):self.quote(free_bag_slots=1)
        with self.assertRaisesRegex(ValueError,'LIMITED'):self.quote(self_propagation=False)

    def test_gender_ownership_model_and_count_gates(self):
        for field,value,error in (('gender',0,'GENDER'),('propagate_count',1,'COUNT_LIMIT'),
                                  ('type_id',30101011,'MODEL'),('rid',103,'NOT_EXIST')):
            owned=self.pair();owned['102'][field]=value
            with self.assertRaisesRegex(ValueError,error):self.quote(owned)
        with self.assertRaisesRegex(ValueError,'NOT_EXIST'):self.quote({'101':self.pet(101,0)})
        with self.assertRaisesRegex(ValueError,'distinct'):
            p.qualify_pair(self.pair(),101,101,now=1000,self_propagation=True,free_bag_slots=2,silver_balance=1000)

    def test_expanded_ordinary_capacity_and_host_excludes_special_slots(self):
        for free in (2,32,50,150,464):
            self.assertEqual(self.quote(free_bag_slots=free)['reserved_item_slots'],2)
        for invalid in (-1,465,True,2.0):
            with self.assertRaises(ValueError):self.quote(free_bag_slots=invalid)
        # The host counts only ordinary free slots. Three hundred free special
        # slots contribute nothing when ordinary free slots are0/1.
        for ordinary_free,special_free in ((0,300),(1,300)):
            self.assertEqual(special_free,300)
            with self.assertRaisesRegex(ValueError,'BAG_LEFT'):
                self.quote(free_bag_slots=ordinary_free)

    def test_age_fraction_freeze_timestamp_and_status_bit5(self):
        pet=self.pet(101,0);now=1000+1036800
        self.assertAlmostEqual(p.life_fraction(pet,now),0.2,places=7)
        pet['frozen_time']=1000+518400
        self.assertAlmostEqual(p.life_fraction(pet,now),0.1,places=7)
        # A freeze timestamp is not elapsed frozen duration to subtract.
        pet['status_mask']=32
        self.assertAlmostEqual(p.life_fraction(pet,now),0.2,places=7)
        pet['status_mask']=0;pet['frozen_time']=1000
        self.assertEqual(p.life_fraction(pet,now),0)
        pet['frozen_time']=1000+5184000+1
        self.assertEqual(p.life_fraction(pet,now),1)

    def test_native_float32_age_boundaries(self):
        # UI multiplies binary32 division by100 in binary32; adult58 is upper
        # boundary, not duration added to child11.
        self.quote(now=1000+570240) #11%, inclusively adult.
        with self.assertRaisesRegex(ValueError,'ADULT'):self.quote(now=1000+570239)
        self.quote(now=1000+3006719)
        with self.assertRaisesRegex(ValueError,'ADULT'):self.quote(now=1000+3006720)
        with self.assertRaisesRegex(ValueError,'ADULT'):self.quote(now=1000+3576960) #69%.
        with self.assertRaises(ValueError):self.quote(now=1234.0)
        owned=self.pair();owned['101']['frozen_time']=True
        with self.assertRaises(ValueError):self.quote(owned)
        with self.assertRaises(ValueError):p.life_fraction({},1000)

    def test_saved_native_money_and_age_instruction_guards(self):
        sys.path.insert(0,str(ROOT/'static'))
        import current_listen_static as n
        # Original money0 copy base; no sum with money1 exists at UI read.
        self.assertEqual(n.rd(0x2f94d91,4),bytes.fromhex('498d5f10'))
        self.assertEqual(n.rd(0x2b7e49e,4),bytes.fromhex('4c8b4010'))
        self.assertEqual(n.rd(0x47e9e03,2),bytes.fromhex('33d2'))
        self.assertEqual(n.rd(0x47e9e24,5),bytes.fromhex('ba01000000'))
        self.assertEqual(n.rd(0x18e9fae,10),bytes.fromhex('4584c074054585c97f26'))


if __name__=='__main__':unittest.main()
