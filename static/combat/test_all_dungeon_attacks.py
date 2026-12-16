"""All235 selected encounters, original CPU15F/DA3 decoding; no game process."""
from pathlib import Path
from dataclasses import replace
import hashlib,json,math,sys,unittest
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path.insert(0,str(CORE));sys.path.insert(0,str(HERE.parent/'mall'))
from emulate_empty_actor import CPU,OUTPUT
import native_all_dungeon_attacks as attacks
from native_all_dungeon_content import content
from native_dungeon_damage import Combatant,POLICY,DamageRejected,npc_from_content
from native_dungeon_packets import build_npc_attack

NPC=0x2000000000001;PLAYER=0x1000000000001

class AllNpcAttacksTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=attacks.catalog();cls.rows={r['id']:r for r in cls.data['resources']['rows']}
        cls.members={(int(mid),b['boss_id']):b for mid in {r['map_id'] for r in cls.data['recommendations']} for b in content(mid)['bosses']}

    def pair(self,row):
        actor=npc_from_content(self.members[(row['map_id'],row['boss_id'])],NPC,position=(0,0,0,0))
        choice=attacks.choices(row['map_id'],row['boss_id'])[0]
        distance=(choice['minimum_range']+choice['maximum_range'])/2
        target=Combatant(PLAYER,'player',10000000,10000000,level=130,position=(distance,0,0,0))
        return actor,target,choice

    def test_raw_rows_retain_exact_hash_and_selected_missing_is_honest(self):
        self.assertGreaterEqual(len(self.rows),5473)
        for row in self.rows.values():
            self.assertEqual(len(bytes.fromhex(row['raw_hex'])),0x1a4)
            self.assertEqual(hashlib.sha256(bytes.fromhex(row['raw_hex'])).hexdigest(),row['raw_sha256'])
        self.assertEqual(self.data['selected_complete'],not self.data['missing'])
        self.assertEqual(set(self.data['selected_requested'])-set(self.rows),set(self.data['missing']))

    def test_all235_recommendations_exclude_unparsed_logic_and_tag_fallback(self):
        self.assertEqual(len(self.data['recommendations']),235)
        for rec in self.data['recommendations']:
            choices=attacks.choices(rec['map_id'],rec['boss_id']);self.assertTrue(choices)
            for choice in choices:
                row=self.rows[choice['skill_id']]
                self.assertEqual(row['logicFunction'],'0x0')
                self.assertGreater(choice['maximum_range'],0)
                self.assertGreaterEqual(choice['maximum_range'],choice['minimum_range'])
                if choice['source_kind']=='offline_cross_template_basic_fallback':
                    self.assertEqual((choice['skill_id'],choice['source_template_id']),(62105,10105649))
                    self.assertFalse(attacks.choices(rec['map_id'],rec['boss_id'],allow_fallback=False))
                else:self.assertIn(choice['skill_id'],rec['original_skill_literals'])

    def test_all235_extreme_distance_and_different_layer_rejected(self):
        for row in self.data['recommendations']:
            caster,target,choice=self.pair(row);sid=choice['skill_id'];kw=dict(policy=POLICY,rng=lambda:0.)
            with self.assertRaisesRegex(DamageRejected,'out_of_range'):
                attacks.quote_npc_attack(row['map_id'],row['boss_id'],sid,caster,replace(target,position=(choice['maximum_range']+1,0,0,0)),**kw)
            if choice['minimum_range']>0:
                with self.assertRaisesRegex(DamageRejected,'out_of_range'):
                    attacks.quote_npc_attack(row['map_id'],row['boss_id'],sid,caster,replace(target,position=(choice['minimum_range']-1,0,0,0)),**kw)
            with self.assertRaisesRegex(DamageRejected,'out_of_range'):
                attacks.quote_npc_attack(row['map_id'],row['boss_id'],sid,caster,replace(target,position=(*target.position[:3],1)),**kw)

    def test_all235_real_stats_damage_native15f_and_da3_cpu_decoders(self):
        for index,row in enumerate(self.data['recommendations']):
            with self.subTest(map=row['map_id'],boss=row['boss_id']):
                caster,target,choice=self.pair(row);sid=choice['skill_id']
                quote=attacks.quote_npc_attack(row['map_id'],row['boss_id'],sid,caster,target,policy=POLICY,rng=lambda:0.)
                self.assertGreater(quote['damage'],0);self.assertFalse(quote['original_server_formula'])
                self.assertEqual(quote['source_sha256'],attacks.damage_catalog()['source']['sha256'])
                p,hp=build_npc_attack(sid,NPC,index,routine=1,direction=.5,target=PLAYER,damage=quote['damage'],current_hp=quote['new_hp'][0],maximum_hp=target.max_hp)
                cpu=CPU(p[12:]);self.assertEqual(cpu.run(0x3befef0),(0,len(p)-12))
                self.assertEqual(cpu.read(OUTPUT,4),sid);self.assertEqual(cpu.read(OUTPUT+4,8),NPC);self.assertEqual(cpu.read(OUTPUT+0x15,8),PLAYER)
                cpu=CPU(hp[12:]);self.assertEqual(cpu.run(0x3ade570),(0,len(hp)-12))
                self.assertEqual(cpu.read(OUTPUT+16,4),quote['new_hp'][0]);self.assertEqual(cpu.read(OUTPUT+20,4),target.max_hp)

    def test_cooldown_and_unresolved_skill_do_not_gain_damage_authority(self):
        r=self.data['recommendations'][0];c,t,choice=self.pair(r)
        cooldowns={x['skill_id']:100 for x in attacks.choices(r['map_id'],r['boss_id'])}
        self.assertIsNone(attacks.choose_attack(r['map_id'],r['boss_id'],math.dist(c.position[:3],t.position[:3]),now=99,cooldowns=cooldowns))
        self.assertIsNotNone(attacks.choose_attack(r['map_id'],r['boss_id'],math.dist(c.position[:3],t.position[:3]),now=100,cooldowns=cooldowns))
        unknown=next(x['skill_id'] for x in r['rejected_original_skills'])
        with self.assertRaisesRegex(DamageRejected,'unresolved_or_disallowed'):attacks.quote_npc_attack(r['map_id'],r['boss_id'],unknown,c,t,policy=POLICY)

if __name__=='__main__':unittest.main()
