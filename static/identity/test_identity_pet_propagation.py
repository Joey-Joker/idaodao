"""Approved local breeding quote; caller owns atomic payment/persistence."""
import copy
import sys
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import identity_pet_propagation as p
import identity_pet_cage_extension as x


class BreedQuote(unittest.TestCase):
    def owned(self):
        return {'101':dict(rid=101,type_id=30101001,gender=0,birth_time=1000,frozen_time=0,status_mask=0,propagate_count=0,purity_value=201),
                '102':dict(rid=102,type_id=30101002,gender=1,birth_time=1000,frozen_time=0,status_mask=0,propagate_count=0,purity_value=300)}
    def quote(self,owned=None,**changes):
        kw=dict(now=1037800,self_propagation=True,free_bag_slots=50,silver_balance=1000,token='id_'+'1'*64,actor=281475032260659)
        kw.update(changes)
        return p.quote_breed(self.owned()if owned is None else owned,101,102,**kw)

    def test_readonly_deterministic_quote_and_only_parent_counts_change(self):
        owned=self.owned();before=copy.deepcopy(owned);q=self.quote(owned)
        self.assertEqual(owned,before);self.assertEqual(q,self.quote(owned))
        self.assertEqual(q['expected_owned'],before)
        for row in owned.values():row['propagate_count']+=1
        self.assertEqual(q['owned_after'],owned)
        self.assertEqual(q['costs'],{'silver':1000})
        for grant,output in zip(q['cage_grants'],q['outputs']):
            self.assertEqual((grant['amount'],grant['flags']),(1,1))
            self.assertEqual(grant['pet_pro']['purity_value'],output['purity_value'])
            self.assertEqual(grant['template_id'],output['item_id'])
            self.assertEqual(grant['pet_pro']['invitor_actor'],grant['pet_pro']['acceptor_actor'])
            x.validate_item(grant['template_id'],grant['pet_pro'])

    def test_policy_draw_order_twins_new_independent_parent_fallback(self):
        seen=set()
        for index in range(300):
            token=f'{index:064x}';q=self.quote(token=token)
            twins=p._draw(token,'twins')<5
            self.assertEqual(len(q['outputs']),2 if twins else 1)
            for i,child in enumerate(q['provenance']['children']):
                new=p._draw(token,f'child{i}:new')<20
                expected=30101005 if new else (30101001,30101002)[p._draw(token,f'child{i}:parent',2)]
                self.assertEqual(child['pet_id'],expected);seen.add(expected)
                self.assertEqual(q['outputs'][i]['purity_value'],300 if new else 250)
                self.assertIsNone(child['max_purity'])
        self.assertEqual(seen,{30101001,30101002,30101005})

    def test_actual_qualification_failure_no_outputs_no_mutation(self):
        owned=self.owned();before=copy.deepcopy(owned)
        for kw in ({'silver_balance':999},{'self_propagation':False},{'free_bag_slots':1},{'now':1000}):
            with self.assertRaises(ValueError):self.quote(owned,**kw)
        self.assertEqual(owned,before)
        owned['101']['propagate_count']=1
        with self.assertRaises(ValueError):self.quote(owned)

    def test_tokens_frozen_and_parent_purity_bounds(self):
        for token in ('a'*32,'b'*64,'id_'+'c'*64):self.quote(token=token)
        for token in ('','id_'+'1'*32,'1'*33,'1'*64+'x',True):
            with self.assertRaises(ValueError):self.quote(token=token)
        for purity in (-1,2**31,True,200.0):
            owned=self.owned();owned['101']['purity_value']=purity
            with self.assertRaises(ValueError):self.quote(owned)
        owned=self.owned()
        for row in owned.values():row['purity_value']=2**31-1
        self.assertEqual(self.quote(owned)['outputs'][0]['purity_value'],2**31-1)

    def test_original48dc_tag6_requires_one_null_byte_after_error_and_tag(self):
        import struct
        sys.path.insert(0,str(ROOT/'static/mall'))
        from emulate_empty_actor import CPU,STREAM,OUTPUT
        for error in (0,-135030,-135029,-135028,-135027,-135026,-135025,-135036):
            body=struct.pack('>iBB',error,6,0)
            cpu=CPU(body);cpu.reg.update(rdx=0x48dc,r8=STREAM)
            self.assertEqual(cpu.run(0x39a39b0),(0,6))
            self.assertEqual(cpu.read(OUTPUT,4),error&0xffffffff)
            self.assertEqual(cpu.read(OUTPUT+4,1),6)
            self.assertEqual(cpu.read(OUTPUT+5,1),0)
        cpu=CPU(struct.pack('>iB',0,6));cpu.reg.update(rdx=0x48dc,r8=STREAM)
        self.assertEqual(cpu.run(0x39a39b0),(0xfffffffe,5))

if __name__=='__main__':unittest.main()
