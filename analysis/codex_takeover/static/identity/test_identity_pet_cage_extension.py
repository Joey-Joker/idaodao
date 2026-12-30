"""Original subtype17 decoder emulation and full associated-cage coverage."""
import copy
import struct
import sys
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT
import identity_pet_cage_extension as x
import identity_pet_cage_catalog as c
import identity_pet_propagation_catalog as p
import identity_hunting_pet_catalog as pets


class CageExtension(unittest.TestCase):
    def ext(self):
        return dict(invitor_actor=281475032260659,acceptor_actor=281475032260660,purity_value=375)

    def test_payload20_and_original_decoder(self):
        ext=self.ext();blob=x.encode(ext)
        self.assertEqual(len(blob),20);self.assertEqual(x.decode(blob),ext)
        cpu=CPU(blob);self.assertEqual(cpu.run(0x38ee8b0),(0,20))
        self.assertEqual(cpu.read(OUTPUT,8),ext['invitor_actor'])
        self.assertEqual(cpu.read(OUTPUT+8,8),ext['acceptor_actor'])
        self.assertEqual(cpu.read(OUTPUT+16,4),ext['purity_value'])

    def test_normal24_common_prefix_then20_extension_original_decoder(self):
        ext=self.ext()
        prefix=struct.pack('>HBQiBii',1,17,1111,2222,3,4444,5555)
        self.assertEqual(len(prefix),24)
        cpu=CPU(prefix+x.encode(ext));self.assertEqual(cpu.run(0x392b0e0),(0,44))
        self.assertEqual(cpu.read(OUTPUT,2),1);self.assertEqual(cpu.read(OUTPUT+2,1),17)
        self.assertEqual(cpu.read(OUTPUT+3,8),1111)
        self.assertEqual(cpu.read(OUTPUT+20,4),5555) # Common tail remains separate.
        self.assertEqual(cpu.read(OUTPUT+24,8),ext['invitor_actor'])
        self.assertEqual(cpu.read(OUTPUT+32,8),ext['acceptor_actor'])
        self.assertEqual(cpu.read(OUTPUT+40,4),375)
        bad=prefix[:3]+x.encode(ext)+prefix[3:]
        cpu=CPU(bad);self.assertEqual(cpu.run(0x392b0e0),(0,44))
        self.assertNotEqual(cpu.read(OUTPUT+24,8),ext['invitor_actor'])

    def test_strict_wire_types_and_lengths(self):
        for field,bad in (('invitor_actor',True),('invitor_actor',-1),('acceptor_actor',2**64),('purity_value',2**31),('purity_value',1.0)):
            ext=self.ext();ext[field]=bad
            with self.assertRaises(ValueError):x.encode(ext)
        for bad in (b'',x.encode(self.ext())[:-1],x.encode(self.ext())+b'\0',bytearray(20)):
            with self.assertRaises(ValueError):x.decode(bad)
        # Raw original signed32 codec does not impose business min; item
        # validation below is the explicit, separate original-minimum gate.
        ext=self.ext();ext['purity_value']=-2**31
        self.assertEqual(x.decode(x.encode(ext)),ext)
        with self.assertRaises(ValueError):x.validate_item(30101001,ext)

    def test_full125_canonical110_plus14_exact_variant_sources(self):
        catalog=c.catalog();self.assertEqual(len(catalog['rows']),125)
        self.assertEqual(len(catalog['cages']),124)
        self.assertEqual(sum(r.get('join')=='explicit_variant_script'for r in catalog['cages'].values()),14)
        bad=[r for r in catalog['rows']if not r['eligible']]
        self.assertEqual(len(bad),15)
        self.assertEqual(sum(r['reason']=='associated_item_script_targets_different_pet'for r in bad),14)
        self.assertEqual(sum(r['reason']=='not_exact_simple_ActorAddPet_script'for r in bad),1)
        for r in catalog['rows']:
            if r['eligible']:
                self.assertEqual(c.for_pet(r['pet_id'])['pet_id'],r['pet_id'])
            else:
                with self.assertRaises(ValueError):c.for_pet(r['pet_id'])

    def test_all_original_propagation_candidates_and_new_flying_cages(self):
        ids={r[k]for r in p.catalog()['rows'][1:]for k in ('iPet1ID','iPet2ID','iNewChildPetID')}
        self.assertEqual(len(ids),96)
        for pid in ids:self.assertEqual(c.for_pet(pid)['pet_id'],pid)
        for pid in (30108001,30108002,30108003,30108011,30108012,30108013,30108021,30108022,30108023):
            self.assertEqual(c.for_pet(pid)['gender_rule'],3)
        before=c.catalog();value=c.cage(30101001);value['raw']['other_effect']='bad'
        self.assertEqual(c.catalog(),before)

    def test_validate_item_original_minimum_and_no_fake_maximum(self):
        ext=self.ext()
        self.assertEqual(x.cage(30101001)['pet_id'],30101001)
        self.assertEqual(x.validate_item(30101001,ext),ext)
        ext['purity_value']=199
        with self.assertRaises(ValueError):x.validate_item(30101001,ext)
        ext['purity_value']=2**31-1
        self.assertEqual(x.validate_item(30101001,ext),ext)
        with self.assertRaises(ValueError):x.validate_item(12345,ext)

if __name__=='__main__':unittest.main()
