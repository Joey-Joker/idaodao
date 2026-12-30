"""Local-template source/authority scope and real shared damage regressions."""
import copy,json,tempfile,unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from career_profiles import load_profiles
from native_entry_skills import EntrySkills
from native_dungeon_damage import Combatant,CombatStats,catalog_from_profile,quote_player_attack,POLICY
import native_basic_attack_damage as local
from static.combat.build_basic_attack_damage_policy import build

class LocalShaolinBasicDamageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles=load_profiles(200)
        cls.captured={int(k):v for k,v in json.loads((local.HERE/'static/combat/basic_attack_entry_resources.json').read_bytes())['rows'].items()}
    def row(self,sid):return copy.deepcopy(self.captured[sid])
    def projected_profile(self):
        p=copy.deepcopy(self.profiles[6]);rows=[self.row(local.ROOT)]
        rows.extend(local.project(p,local.ROOT,self.row(s))for s in local.PAIRS)
        p['resources']=dict(rows=rows);return p
    def quote(self,child=11001101,*,attack=500,typed=None,defense=0,crit=0,rng=lambda:.5):
        p=self.projected_profile();data=catalog_from_profile(p)
        a=Combatant((1<<48)|1,'player',10000,10000,level=130,position=(0,0,0,0),
            stats=CombatStats(external_attack=(attack,attack),typed_attack=typed or{},crit_rate=crit),learned_skills=(local.ROOT,))
        target=Combatant((2<<48)|1,'npc',1000000,1000000,level=130,position=(100,0,0,0),
            stats=CombatStats(typed_defense={12:defense}))
        return quote_player_attack(local.ROOT,a,target,policy=POLICY,catalog_data=data,
                                   resolved_spell=child,aggregate_combo=False,rng=rng)
    def test_source_bound_reproduction_and_exact_donor_slots(self):
        self.assertEqual(build(),json.loads(local.PATH.read_bytes()))
        self.assertTrue(local.source_check())
        for child,donor in local.PAIRS.items():
            out=local.project(self.profiles[6],local.ROOT,self.row(child))
            self.assertEqual(out['words'][24],12)
            self.assertEqual(out['words'][25:29],self.row(donor)['words'][25:29])
            self.assertNotEqual(out['words'][24],self.row(donor)['words'][24])
            self.assertFalse(out[local.MARKER]['original_server_coefficients_recovered'])
    def test_projection_changes_only_five_words_and_detached_policy_metadata(self):
        for sid in local.PAIRS:
            original=self.row(sid);before=copy.deepcopy(original)
            out=local.project(self.profiles[6],local.ROOT,original)
            self.assertEqual(original,before)
            restored=copy.deepcopy(out);restored.pop(local.MARKER);restored['words'][24:29]=[0]*5
            self.assertEqual(restored,original)
            self.assertEqual(out['raw_hex'],original['raw_hex']);self.assertEqual(out['raw_sha256'],original['raw_sha256'])
            self.assertEqual(out['functions'],original['functions'])
            again=local.project(self.profiles[6],local.ROOT,out)
            self.assertEqual(out,again);self.assertIsNot(out,again)
    def test_foreign_career_root_and_child_are_unchanged_detached(self):
        original=self.row(11001101)
        for profile,root,row in((self.profiles[5],local.ROOT,original),(self.profiles[6],17100001,original),
                                 (self.profiles[6],local.ROOT,self.row(17100101))):
            before=copy.deepcopy(row);out=local.project(profile,root,row)
            self.assertEqual(out,before);self.assertEqual(row,before);self.assertIsNot(out,row)
            self.assertNotIn(local.MARKER,out)
    def test_changed_raw_callbacks_or_nonzero_proposal_cannot_receive_template(self):
        base=self.row(11001101)
        altered=[]
        row=copy.deepcopy(base);row['words'][26]=1;altered.append(row)
        row=copy.deepcopy(base);row['raw_hex']=row['raw_hex'][:-2]+'ff';altered.append(row)
        row=copy.deepcopy(base);row['functions']['PreCastFunc']['null']=False;altered.append(row)
        row=local.project(self.profiles[6],local.ROOT,base);row['words'][26]+=1;altered.append(row)
        row=local.project(self.profiles[6],local.ROOT,base);row[local.MARKER]['skill_id']=11001201;altered.append(row)
        for row in altered:
            old=copy.deepcopy(row)
            with self.assertRaises(ValueError):local.project(self.profiles[6],local.ROOT,row)
            self.assertEqual(row,old)
        p=copy.deepcopy(self.profiles[6]);p['skills'].remove(local.ROOT)
        with self.assertRaisesRegex(ValueError,'Learned'):local.project(p,local.ROOT,base)
    def test_policy_wrong_hash_or_invented_donor_literals_reject(self):
        original=json.loads(local.PATH.read_bytes())
        for kind in('hash','literal','approval'):
            bad=copy.deepcopy(original)
            if kind=='hash':bad['sources'][0]['sha256']='0'*64
            elif kind=='literal':
                bad['rows']['11001101']['coefficient_source']['words'][0]=99
                bad['rows']['11001101']['projected_words24_29'][1]=99
            else:bad.pop('approval')
            with tempfile.TemporaryDirectory()as tmp:
                path=Path(tmp)/'local_policy.json';path.write_text(json.dumps(bad),encoding='utf8')
                local.resources.cache_clear()
                with patch.object(local,'PATH',path):
                    with self.assertRaises(ValueError):local.resources()
        local.resources.cache_clear()
    def test_actual_shared_quote_resolves_one_real_shaolin_leaf_and_feedback(self):
        for sid in local.PAIRS:
            q=self.quote(sid)
            self.assertGreater(q['damage'],0);self.assertEqual(len(q['hits']),1)
            hit=q['hits'][0]
            self.assertEqual(hit['skill_id'],sid);self.assertEqual(hit['life_damage_type'],12)
            self.assertEqual(hit['source_path'],[local.ROOT,sid])
            self.assertEqual(len(q['feedback']['event37']),1)
            self.assertEqual(q['feedback']['event37'][0][1],q['damage'])
            self.assertFalse(q['resources_consumed'])
    def test_actual_attack_beads_defense_critical_and_donor_fist_is_unused(self):
        low=self.quote(attack=500);high=self.quote(attack=1500)
        self.assertGreater(high['damage'],low['damage'])
        beads=self.quote(typed={12:1000});fist=self.quote(typed={4:1000000})
        self.assertGreater(beads['damage'],low['damage']);self.assertEqual(fist['damage'],low['damage'])
        guarded=self.quote(defense=20000)
        self.assertLess(guarded['damage'],low['damage'])
        crit=self.quote(crit=1,rng=iter((0.,.9,0.)).__next__)
        self.assertTrue(crit['hits'][0]['critical']);self.assertGreater(crit['damage'],low['damage'])
        self.assertGreater(self.quote(11001301)['damage'],self.quote(11001101)['damage'])
    def test_real_entry_stage_row_installs_template_before_normal_scalar_path(self):
        e=EntrySkills((1<<48)|1,copy.deepcopy(self.profiles[6]),clock=lambda:10.)
        for sid in local.PAIRS:
            stage=e.stage_row(local.ROOT,sid)
            self.assertEqual(stage['words'][24],12)
            self.assertEqual(stage['words'][25:29],self.row(local.PAIRS[sid])['words'][25:29])
            self.assertIn(local.MARKER,stage)
            self.assertEqual(e.rows[sid]['words'][24:29],[0]*5)

if __name__=='__main__':unittest.main()
