"""Pure, inactive hunting candidate; original talent rows and no real saves."""
import copy,math,sys,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import identity_hunting_talent_policy as p
from identity_core import initial_core,quote

class Candidate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        role=dict(level=130,gender='SEX_MALE');core=initial_core(130,'SEX_MALE',1000)
        core=quote(role,core,dict(action='change',identity_id=7,identity_index=1),1000)['progress']
        core['talent_exp']['exp']=1000000
        cls.blank=copy.deepcopy(core);cls.snapshots={}
        for tid in(120,10,12,14,101,13,15,16):
            core=quote(role,core,dict(action='learn',identity_id=7,talent_id=tid,talent_level=1),1000)['progress'];cls.snapshots[tid]=copy.deepcopy(core)
        cls.rank1=copy.deepcopy(core)
        for tid in(101,15,16):
            for lv in range(2,6):core=quote(role,core,dict(action='learn',identity_id=7,talent_id=tid,talent_level=lv),1000)['progress']
        cls.rank5=core
        cls.args=dict(actor=281475032260659,shot_id='server-shot-1',target=999,generation=1,animal_id=30104001,gongli=20000,
            max_hp=1000,current_hp=1000,draw_ms=2000,full_draw_ms=2000,critical_base_percent=150,policy_id=p.POLICY)
    def run_damage(self,core=None,**changes):
        return p.calculate(self.rank1 if core is None else core,**dict(self.args,**changes))
    def token(self,roll):
        for i in range(10000):
            token='server-shot-'+str(i)
            if p.frozen_roll(actor=self.args['actor'],shot_id=token,target=999,generation=1)['value']==roll:return token
        self.fail('expected SHA ticket unavailable')
    def test_exact_original_rank_values_and_full_partial_flat_points(self):
        x=p.talent_values(self.rank1);self.assertEqual({k:v['value']for k,v in x.items()},dict(ITAE_ARCHER_ATK=50,ITAE_ARCHER_CRIT=4,ITAE_ARCHER_CRIT_ATK=6))
        self.assertEqual({k:v['value']for k,v in p.talent_values(self.rank5).items()},dict(ITAE_ARCHER_ATK=600,ITAE_ARCHER_CRIT=20,ITAE_ARCHER_CRIT_ATK=30))
        before=self.run_damage(self.blank,shot_id=self.token(99));self.assertEqual(before['normal_damage'],700)
        after=self.run_damage(shot_id=self.token(99));self.assertEqual(after['normal_damage'],750)
        half=self.run_damage(shot_id=self.token(99),draw_ms=1000);self.assertEqual(half['normal_damage'],375)
        self.assertEqual(after['c63_values'],{'14':50,'25':4,'26':6});self.assertFalse(after['crit'])
    def test_precision_boundaries_explicit_two_bases_and_additive_bonus(self):
        self.assertFalse(p.precision_hit(0,0));self.assertTrue(p.precision_hit(100,99))
        for chance,roll in((-1,0),(101,0),(4,-1),(4,100),(True,0)):
            with self.assertRaises(ValueError):p.precision_hit(chance,roll)
        for roll,expected in((0,True),(3,True),(4,False),(99,False)):
            token=self.token(roll);a=self.run_damage(shot_id=token,current_hp=2000,max_hp=2000)
            b=self.run_damage(shot_id=token,current_hp=2000,max_hp=2000,critical_base_percent=200)
            self.assertEqual((a['crit'],b['crit']),(expected,expected));self.assertEqual(a['roll'],b['roll'])
            self.assertEqual(a['nominal_damage'],1450*156//100 if expected else 1450)
            self.assertEqual(b['nominal_damage'],1450*206//100 if expected else 1450)
        self.assertTrue(self.run_damage(self.rank5,shot_id=self.token(19))['crit'])
        self.assertFalse(self.run_damage(self.rank5,shot_id=self.token(20))['crit'])
        self.assertFalse(self.run_damage(self.blank,shot_id=self.token(0))['crit'])
    def test_no_talent_noncrit_matches_existing_charge_band_and_hp_cap(self):
        for hp in(100,1000,12345):
            for draw in(100,1000,2000,4000):
                x=self.run_damage(self.blank,max_hp=hp,current_hp=hp,draw_ms=draw)
                self.assertEqual(x['nominal_damage'],max(1,math.floor(hp*70/100*min(1,draw/2000))))
        x=self.run_damage(shot_id=self.token(99),current_hp=7)
        self.assertEqual((x['damage'],x['nominal_damage']),(7,750))
    def test_frozen_server_roll_replay_range_metadata_and_input_immutable(self):
        saved=copy.deepcopy(self.rank1);first=self.run_damage(shot_id='persistent-server-shot')
        for _ in range(3):self.assertEqual(self.run_damage(shot_id='persistent-server-shot'),first)
        self.assertEqual(self.rank1,saved)
        rolls=[p.frozen_roll(actor=self.args['actor'],shot_id='range-'+str(i),target=999,generation=1)['value']for i in range(500)]
        self.assertEqual((min(rolls),max(rolls)),(0,99))
        self.assertEqual(len({p.frozen_roll(actor=self.args['actor'],shot_id='persistent-server-shot',target=999,generation=g)['sha256']for g in(1,2)}),2)
        self.assertTrue(first['policy']['candidate_only']);self.assertFalse(first['policy']['activated']);self.assertFalse(first['policy']['official_formula_recovered'])
    def test_explicit_parameters_source_validity_and_overflow_fail_closed(self):
        missing=dict(self.args);missing.pop('critical_base_percent')
        with self.assertRaises(TypeError):p.calculate(self.rank1,**missing)
        for invalid in(None,0,100,151,199,201,150.,True):
            with self.assertRaises(ValueError):self.run_damage(critical_base_percent=invalid)
        for changes in(dict(policy_id='official'),dict(max_hp=2**31),dict(current_hp=0),dict(draw_ms=0),dict(full_draw_ms=0),dict(gongli=-1),dict(animal_id=30101001),dict(actor=True),dict(generation=0),dict(shot_id='')):
            with self.assertRaises(ValueError):self.run_damage(**changes)
        with self.assertRaises(ValueError):self.run_damage(shot_id=self.token(0),max_hp=2**31-1,current_hp=2**31-1,critical_base_percent=200)
        bad=copy.deepcopy(self.rank1);bad['identities'][0]['talents'].append(dict(talent_id=101,talent_level=1))
        with self.assertRaises(ValueError):self.run_damage(bad)
        bad=copy.deepcopy(self.rank1);bad['identities'][0]['talents'][0]['talent_level']=99
        with self.assertRaises(ValueError):self.run_damage(bad)
        with patch.object(p,'SOURCE_HASHES',dict(p.SOURCE_HASHES,**{'static/identity/attr_effect_enum.json':'0'*64})):
            p._sources.cache_clear()
            with self.assertRaisesRegex(ValueError,'SHA'):self.run_damage()
        p._sources.cache_clear()
    def test_approved_user_choice_fixed150_and_original_effect_source(self):
        args=dict(self.args);args.pop('critical_base_percent');args.pop('policy_id')
        out=p.calculate_approved(self.rank1,**args)
        self.assertEqual(out['policy']['critical_base_percent'],150);self.assertTrue(out['policy']['activated']);self.assertFalse(out['policy']['candidate_only'])
        with self.assertRaises(ValueError):p.calculate_approved(self.rank1,critical_base_percent=200,**args)
        c,_=p._sources();effect=c.effects(c.talent(7,101,1))[0]
        self.assertEqual(p.require_original_effect(effect)['policy'],p.APPROVED_POLICY)
        effect['original']=dict(effect['original'],iAttrEffect1Param1='51')
        with self.assertRaises(ValueError):p.require_original_effect(effect)

if __name__=='__main__':unittest.main()
