"""Original resources + native CPU187/15F, real Skills and temp shortcut saves.

No live game, real saves or hand-fed accepted cast replies.
"""
from pathlib import Path
import copy,struct,sys,tempfile,unittest
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/mall')]
from native_offline_learning import catalog,decorate_profile,POLICY
from native_offline_learning import resource_pool
from career_profiles import load_profiles
from native_gameplay import Skills
from native_skillbar_store import SkillbarStore
from native_movement_state import MovementState
from skill_protocol import decode_learn_all,build_learn_all,SkillEntry
from skillbar_protocol import decode_config_payload,build_config_payload
from emulate_empty_actor import CPU,OUTPUT

ACTOR=0x10000034fa033
ROLLS={1107005,1107006,1107007,1107008}
INTRINSIC={1101000,1105001,1107002,2102001,2105001,2106001,2107001,2120001}
TEMPLATE=(CORE/'skills_bar_candidate.343.bin').read_bytes()
CONFIG=decode_config_payload(TEMPLATE[12:])


def request(mid,payload,actor=ACTOR):return struct.pack('>IIIIQI',28+len(payload),mid,0,1,actor,mid)+payload
def cast(spell,flow=1):
    return request(0x172,struct.pack('>IIHB',spell,spell,flow,3)+struct.pack('>ffQB',0.,0.,0,0))


class LearningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profiles=load_profiles(130);cls.data=catalog()

    def test_all14_add_source_bound_roots_including_four_rolls_not_hidden_children_or_intrinsics(self):
        for career,profile in self.profiles.items():
            with self.subTest(career=career):
                before=copy.deepcopy(profile);out=decorate_profile(profile);meta=out['_offline_learning']
                self.assertEqual(profile,before);self.assertTrue(ROLLS<=set(meta['added_ids']))
                self.assertTrue(INTRINSIC<=set(meta['intrinsic_ids']))
                for sid in set(out['skills'])-set(profile['skills']):
                    row=self.data['rows'][sid]
                    self.assertTrue(row['rank_one_root']);self.assertFalse(row['intrinsic']);self.assertFalse(row['passive'])
                    self.assertTrue(career in row['starter_careers']or row['offline_compensation']or row['level_practice'])
                self.assertFalse(INTRINSIC&set(out['skills']));self.assertNotIn(1101010,out['skills'])
                self.assertEqual(out['branches'],before['branches']);self.assertEqual(out.get('script_casts'),before.get('script_casts'))
                self.assertEqual(out['main_slots'],before['main_slots']);self.assertFalse(meta['quest_state_changed'])
                self.assertEqual(decorate_profile(out),out)
                for sid in ROLLS:
                    row=self.data['resources'][sid];self.assertEqual((row['group_at8'],row['byte_at28']),(sid,1));self.assertTrue(row['behaviorID'])

    def test_all64_supplementary_have_exact_machine_classification_and_fusion_prerequisites(self):
        rows=self.data['rows'];fusion=[r for r in rows.values()if r['family']=='career_fusion'];idle=[r for r in rows.values()if r['family']=='career_idle']
        self.assertEqual((len(fusion),len(idle)),(28,36))
        for career in range(14):
            self.assertEqual(len([r for r in fusion if r['career_id']==career]),2)
        for row in fusion:
            self.assertEqual(row['original_min_level'],155);self.assertEqual(len(row['original_prerequisites']),2)
            self.assertIn(row['original_fusion_variant'],(1,2));self.assertTrue(row['rank_one_root']);self.assertTrue(row['external_unlock'])
        out=decorate_profile(self.profiles[5]);self.assertFalse({r['skill_id']for r in fusion+idle}&set(out['skills']))
        reasons={r['skill_id']:r['reason']for r in out['_offline_learning']['blocked']}
        self.assertEqual(reasons[17150001],'original_fusion_selection_required');self.assertEqual(reasons[17131121],'original_idle_not_combat_learning')

    def test_original_explicit_career_level_gate_is_character_level_not_rank(self):
        profile=copy.deepcopy(self.profiles[5]);profile['level']=1;out=decorate_profile(profile)
        gated=[r for r in self.data['rows'].values()if r['family']=='career'and r['career_id']==5 and r['original_min_level']and r['original_min_level']>1]
        self.assertTrue(gated)
        self.assertFalse({r['skill_id']for r in gated}&set(out['skills']))
        self.assertFalse(set(out['main_slots'])-set(out['skills']))
        self.assertTrue(ROLLS<=set(out['skills']))

    def test_books_identity_unknown_and_foreign_career_not_unconditionally_learned(self):
        out=decorate_profile(self.profiles[5]);learned=set(out['skills'])
        for row in self.data['rows'].values():
            if row['family']in('qinggong','general')and(row['external_unlock']or row['career_id']not in(None,5)):
                self.assertNotIn(row['skill_id'],learned)
        self.assertNotIn(1109450,learned);self.assertNotIn(1200000,learned);self.assertNotIn(1119010,learned)
        with self.assertRaises(ValueError):decorate_profile(self.profiles[5],known_unlocks=[True])

    def test_real_canonical61_integrity_all_mainquest_roots_and_nonlearnable_highjump_alias(self):
        data=self.data;self.assertTrue(all(data['rows'][sid]['resource_present']for sid in(1101700,1102001,1103200,1113000,1108001,2101001,2104001,2110001)))
        expected={1101700,1103200,1113000,1108001,2101001,2104001,2110001}
        for p in self.profiles.values():
            out=decorate_profile(p);self.assertTrue(expected<=set(out['skills']))
            self.assertTrue(expected<=set(out['_offline_learning']['mainquest_compensation_ids']))
            self.assertNotIn(1102001,out['skills'])
            self.assertEqual(next(r['reason']for r in out['_offline_learning']['blocked']if r['skill_id']==1102001),'not_original_rank_one_root')
        import json
        original=json.loads((CORE/'static/learning/learning_resources.json').read_text());bad=copy.deepcopy(original);bad['rows'][0]['words'][15]^=1
        with self.assertRaisesRegex(ValueError,'raw definition'):resource_pool(bad)
        bad=copy.deepcopy(original);bad['stable']=False
        with self.assertRaises(ValueError):resource_pool(bad)

    def test_original20_30_35_40_practice_thresholds_and_legitimate50_book_marker(self):
        thresholds={1106001:20,1113100:30,1114001:35,1119000:40}
        for sid,level in thresholds.items():
            for current in(level-1,level):
                p=copy.deepcopy(self.profiles[5]);p['level']=current;out=decorate_profile(p)
                self.assertEqual(sid in out['skills'],current>=level)
        p=copy.deepcopy(self.profiles[5]);p['level']=49
        self.assertNotIn(1109460,decorate_profile(p,known_unlocks=[1109460])['skills'])
        p['level']=50;out=decorate_profile(p,known_unlocks=[1109460]);self.assertIn(1109460,out['skills']);self.assertIn(1200000,out['skills'])
        self.assertNotIn(1109400,decorate_profile(p,known_unlocks=[1109400])['skills'])
        self.assertNotIn(1109460,decorate_profile(p)['skills'])
        self.assertTrue(self.data['rows'][1109460]['passive'])

    def test_enhanced_existing_rows_and_learned_growth_metadata_are_never_overwritten(self):
        p=copy.deepcopy(self.profiles[5]);row=p['resources']['rows'][0];row['words'][25]=123456
        p['_knack_deco_groups']=[19001200];p['deco_ids']=[123]
        out=decorate_profile(p)
        self.assertEqual(out['resources']['rows'][:len(p['resources']['rows'])],p['resources']['rows'])
        self.assertEqual(out['_knack_deco_groups'],p['_knack_deco_groups']);self.assertEqual(out['deco_ids'],[123])

    def test_actual187_all14_original_decoder_and_added_roll_entries(self):
        for career,profile in self.profiles.items():
            out=decorate_profile(profile);entries=[SkillEntry(**r)for r in out['skill_entries']];packet=build_learn_all(ACTOR,entries)
            cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3be8d60),(0,len(packet)-12))
            self.assertEqual(cpu.read(OUTPUT,8),ACTOR);self.assertEqual(cpu.read(OUTPUT+8,4),len(entries))
            native=[]
            for i,e in enumerate(entries):
                native.append(cpu.read(OUTPUT+12+i*16+8,4))
                self.assertEqual([cpu.read(OUTPUT+12+i*16+j*4,4)for j in range(4)],[e.group_id,e.level,e.skill_id,e.type])
            self.assertTrue(ROLLS<=set(native));self.assertFalse(INTRINSIC&set(native))

    def test_real_normal172_rolls_have_single_native15f_no_automatic_cast(self):
        sys.path.insert(0,str(CORE/'static/combat'));import audit_normal_skill_routes as audit
        audit.fixture.RuntimeTests.setUpClass()
        for flow,sid in enumerate(sorted(ROLLS),1):
            case=audit.RouteCase(decorate_profile(self.profiles[5]));self.addCleanup(case.close)
            self.assertFalse(case.skills.entry_skills.seen)
            packets=case.route(sid,flow);visual=[p for p in packets if int.from_bytes(p[4:8],'big')==0x15f]
            self.assertEqual(len(visual),1);self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x17d for p in packets))
            cpu=CPU(visual[0][12:]);self.assertEqual(cpu.run(0x3befef0),(0,len(visual[0])-12))
            self.assertEqual(cpu.read(OUTPUT,4),sid);self.assertEqual(cpu.read(OUTPUT+4,8),ACTOR)
        self.assertEqual(case.skills.handle_request(0x172,request(0x172,cast(1107005,99)[28:],ACTOR+1)),[])

    def test_real33f_save_all_bars_and_restart343_persist_rolls_and_empty_choices(self):
        profile=decorate_profile(self.profiles[5]);bars=[(1,[(sid,3)for sid in sorted(ROLLS)]),(1,[]),(1,[])]
        user=build_config_payload(CONFIG['global_keys'],bars,CONFIG['trailer'])
        with tempfile.TemporaryDirectory()as folder:
            root=Path(folder)
            def make():
                s=Skills(CORE/'player_speed_candidate.dat',lambda *a,**k:None,profile=profile,actor=ACTOR)
                s.skillbar=SkillbarStore(root,ACTOR,5);return s
            first=make();self.assertEqual(first.handle_request(0x33f,request(0x33f,user)),[])
            self.assertEqual(SkillbarStore(root,ACTOR,5).load(),user)
            second=make();restored=next(p for p in second.decorate_replies(0x320,[TEMPLATE])if int.from_bytes(p[4:8],'big')==0x343)
            self.assertEqual(restored[12:],user);self.assertEqual(decode_learn_all(second.learn_packet)[1],first.entries)
            empty=build_config_payload(CONFIG['global_keys'],[(1,[])]*3,CONFIG['trailer'])
            second.handle_request(0x33f,request(0x33f,empty));third=make()
            restored=next(p for p in third.decorate_replies(0x320,[TEMPLATE])if int.from_bytes(p[4:8],'big')==0x343)
            self.assertEqual(restored[12:],empty)


if __name__=='__main__':unittest.main()
