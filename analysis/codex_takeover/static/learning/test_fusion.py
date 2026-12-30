"""Static sources, original codec CPU and isolated normal route fixtures."""
import copy,hashlib,json,struct,sys,tempfile,unittest
from pathlib import Path
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/mall'),str(CORE/'static/combat'),str(CORE/'static/jingmai')]
import native_fusion as f
import fusion_protocol as p
from career_profiles import load_profiles
from skillbar_protocol import build_config_payload,decode_config_payload
from native_skillbar_store import SkillbarStore
from emulate_empty_actor import CPU,OUTPUT
from select_codec import select

ACTOR=0x10000034fa033
def request(mid,body,actor=ACTOR):return struct.pack('>IIQQI',28+len(body),mid,1,actor,mid)+body
def payload(source):
    globalkeys=bytes(6)+struct.pack('>ii',1,0)
    return build_config_payload(globalkeys,[(1,[(source[0],3),(source[1],3),(999,1),(0,0)])]+[(1,[(0,0)]*4)]*2,b'12345678')

class FusionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profiles=load_profiles(200)
    def choose(self,row,payload_=None):
        profile=self.profiles[row['career']];role=dict(actor_id=ACTOR,career=row['career'],level=200)
        return f.quote(role,profile,{},dict(action='merge',serial=row['serial'],op=0),hotbar_payload=payload_)
    def test_original_sources28pairs_and_only_one_variant(self):
        d=f.catalog();self.assertEqual(len(d['rows']),28)
        for path,stamp in d['sources'].items():
            raw=(CORE/path).read_bytes();self.assertEqual(len(raw),stamp['bytes']);self.assertEqual(hashlib.sha256(raw).hexdigest(),stamp['sha256'])
        for row in d['rows']:
            profile=self.profiles[row['career']];q=self.choose(row);out=q['prepared_profile']
            self.assertIn(row['target'],out['skills']);self.assertTrue(set(row['source_skills']).isdisjoint(out['skills']))
            self.assertEqual(set(out['skills'])&{r['target']for r in d['rows']},{row['target']})
            self.assertEqual(out['fight'],profile['fight']);self.assertFalse(q['original_quest_completed_claimed'])
            self.assertEqual(q['costs'],{});self.assertEqual(f.compose_profile(out,q['progress']),out)
    def test_original155gate_and_two_learned_inputs_and_career(self):
        row=f.options(0)[0];profile=copy.deepcopy(self.profiles[0]);role=dict(actor_id=ACTOR,career=0,level=154);profile['level']=154
        with self.assertRaisesRegex(ValueError,'155'):f.quote(role,profile,{},dict(action='merge',serial=row['serial']))
        profile['level']=200;role['level']=200;profile['skills'].remove(row['source_skills'][0])
        with self.assertRaisesRegex(ValueError,'两个'):f.quote(role,profile,{},dict(action='merge',serial=row['serial']))
        with self.assertRaises(ValueError):f.normalize(dict(version=1,selected_serial=f.options(1)[0]['serial'],backup=[]),0)
    def test_select_then_separate_restores_base_not_all_fusions(self):
        for row in f.catalog()['rows']:
            q=self.choose(row);profile=q['prepared_profile'];role=dict(actor_id=ACTOR,career=row['career'],level=200)
            split=f.quote(role,profile,q['progress'],dict(action='separate',serial=row['serial'],op=1))
            self.assertEqual(split['prepared_profile']['skills'],self.profiles[row['career']]['skills'])
            self.assertEqual(split['prepared_profile'].get('script_casts'),self.profiles[row['career']].get('script_casts'))
            other=next(x for x in f.options(row['career'])if x['serial']!=row['serial'])
            with self.assertRaisesRegex(ValueError,'先分离'):f.quote(role,profile,q['progress'],dict(action='merge',serial=other['serial']))
    def test_hotbar_merge_split_and_saved_payload_reload_without_double_write(self):
        row=f.options(5)[0];old=payload(row['source_skills']);q=self.choose(row,old);merged=q['projected_hotbar']
        self.assertEqual(decode_config_payload(merged)['bars'][0][1][:2],[(row['target'],3),(0,0)])
        split=f.quote(dict(actor_id=ACTOR,career=5,level=200),q['prepared_profile'],q['progress'],dict(action='separate',serial=row['serial'],op=1))
        with tempfile.TemporaryDirectory()as temp:
            saved=SkillbarStore(temp,ACTOR,5);saved.save(merged)
            # Progress and shortcut file are independent; pure projection fixes
            # the old native saved payload after role reload without rewriting it.
            again=SkillbarStore(temp,ACTOR,5);before=again.path.read_bytes()
            restored=f.project_hotbar(again.load(),split['progress'],career=5,level=200)
            self.assertEqual(restored,old);self.assertEqual(again.path.read_bytes(),before)
        self.assertEqual(decode_config_payload(restored)['global_keys'],decode_config_payload(old)['global_keys'])
        self.assertEqual(decode_config_payload(restored)['trailer'],b'12345678')
    def test_user_edits_and_deliberate_empty_hotbar_preserved(self):
        row=f.options(0)[0];old=payload(row['source_skills']);q=self.choose(row,old)
        state=dict(q['progress'],selected_serial=0)
        d=decode_config_payload(q['projected_hotbar']);bars=copy.deepcopy(d['bars']);bars[0][1][1]=(12345,3)
        changed=build_config_payload(d['global_keys'],bars,d['trailer'])
        out=decode_config_payload(f.project_hotbar(changed,state,career=0,level=200))
        self.assertEqual(out['bars'][0][1][1],(12345,3))
        empty=build_config_payload(d['global_keys'],[(1,[(0,0)]*4)]*3,d['trailer'])
        self.assertEqual(f.project_hotbar(empty,state,career=0,level=200),empty)
        self.assertEqual(f.project_hotbar(old,state,career=0,level=200),old)
    def test_wudu_old_stealth_script_grant_removed_and_restore(self):
        row=f.options(5)[0];q=self.choose(row);self.assertTrue({17111101,17111201,17111301,17111401}.isdisjoint(q['prepared_profile']['script_casts']))
        self.assertIn(17104101,q['prepared_profile']['script_casts'])
    def test_replayed_merge_does_not_overwrite_backup(self):
        row=f.options(0)[0];old=payload(row['source_skills']);q=self.choose(row,old)
        replay=f.quote(dict(actor_id=ACTOR,career=0,level=200),q['prepared_profile'],q['progress'],dict(action='merge',serial=row['serial'],op=0),hotbar_payload=q['projected_hotbar'])
        self.assertEqual(replay['progress'],q['progress'])
    def test_only_selected7_entry_resources_never28_or_hidden_c2s(self):
        zero=[]
        for row in f.catalog()['rows']:
            q=self.choose(row);r=f.fusion_entry_resources(q['prepared_profile'])
            for original in r['rows'].values():
                self.assertEqual(original['functions_unknown'],'functions'not in original)
                if not original['functions_unknown']:
                    self.assertEqual(8,len(original['functions']));self.assertIn('function_source',original)
            if not row['original_behavior']:
                zero.append(row['target']);self.assertEqual(set(r['entries']),{row['target']})
                self.assertTrue(r['entries'][row['target']]['stages'])
            else:self.assertFalse(r['entries'])
            self.assertEqual(set(q['prepared_profile']['skills'])&set(r['rows']),{row['target']})
        self.assertEqual(len(zero),7)
    def test_conglong_basic_proxy_uses_own_original_sources_and_real_conditions(self):
        first=f.binding(11);second=f.binding(24)
        self.assertEqual(first['cast_plan']['stages'],[11132002,11112100])
        self.assertEqual(second['cast_plan']['stages'],[11132006,11132007])
        self.assertNotIn(11132008,second['cast_plan']['stages'])
        self.assertNotIn(11132007,first['cast_plan']['stages'])
        self.assertIn(11112000,first['source_skills'])
        profile=self.profiles[10];source=next(r for r in profile['resources']['rows']if r['id']==11112000)
        self.assertEqual(source['subSkills']['values'][0],11112100)
        for row in(f.binding(6),f.binding(19),f.binding(18)):
            selected=self.choose(row)['prepared_profile'];original=f.fusion_entry_resources(selected)['rows'][row['target']]
            self.assertFalse(original['functions_unknown']);self.assertTrue(original['functions']['NeedsStatusFunc']['frames'])
    def test_adapter_and_native_request_validation(self):
        row=f.options(0)[0];profile=self.profiles[0];role=dict(actor_id=ACTOR,career=0,level=200)
        adapter=f.adapter(role,profile_provider=lambda:profile,hotbar_provider=lambda:payload(row['source_skills']))
        cmd=adapter.decode_request(request(0x1b3b,struct.pack('>ii',row['serial'],0)),ACTOR)
        self.assertEqual(cmd,dict(action='merge',serial=row['serial'],op=0))
        self.assertEqual(adapter.quote(role,{},cmd,0)['progress']['selected_serial'],row['serial'])
        with self.assertRaises(ValueError):adapter.decode_request(request(0x1b3b,struct.pack('>ii',row['serial'],0),ACTOR+1),ACTOR)
        for body in(bytes(7),bytes(9),struct.pack('>ii',1,2)):
            with self.assertRaises(ValueError):p.decode_request(0x1b3b,request(0x1b3b,body),ACTOR)
    def test_global_saved_validation_infers_one_original_career(self):
        self.assertEqual(f.validate_saved({}),{})
        for row in f.catalog()['rows']:
            q=self.choose(row,payload(row['source_skills']))
            self.assertEqual(f.validate_saved(q['progress']),q['progress'])
            inactive=dict(q['progress'],selected_serial=0)
            self.assertEqual(f.validate_saved(inactive),inactive)
        a=self.choose(f.options(0)[0],payload(f.options(0)[0]['source_skills']))['progress']
        b=self.choose(f.options(1)[0],payload(f.options(1)[0]['source_skills']))['progress']
        with self.assertRaises(ValueError):f.validate_saved(dict(version=1,selected_serial=0,backup=a['backup']+b['backup']))
        with self.assertRaises(ValueError):f.validate_saved(dict(a,selected_serial=b['selected_serial']))

class NativeCodecTests(unittest.TestCase):
    def test_original_dispatch_and_full_selector_decoders(self):
        self.assertEqual(select(0x1b3b,start=0x3cbd4c0)[1],0x38f3320)
        self.assertEqual(select(0x1b3c,start=0x3cbd4c0)[1],0x38ff400)
        bodies=[(0x1b31,b'\0'),(0x1b3b,struct.pack('>ii',6,0)),(0x1b3b,struct.pack('>ii',6,1)),
            (0x1b3c,p.result(6,0)[12:]),(0x1b3c,p.result(6,1,-123)[12:]),
            (0x1b32,p.snapshot()[12:]),(0x1b32,p.snapshot(6,[17111001,17110001])[12:])]
        for mid,body in bodies:
            wire=struct.pack('>I',mid)+body;cpu=CPU(wire);self.assertEqual(cpu.run(0x3cbddd0),(0,len(wire)))
            if mid==0x1b3c:
                self.assertEqual(cpu.read(OUTPUT+4,4),6);self.assertEqual(cpu.read(OUTPUT+8,4),int.from_bytes(body[4:8],'big'))
                self.assertEqual(cpu.read(OUTPUT+12,4),int.from_bytes(body[8:12],'big'))
            if mid==0x1b32:self.assertEqual(cpu.read(OUTPUT+4+0x1454,4),int(len(body)==63))
            for length in range(len(wire)):
                error,_=CPU(wire[:length]).run(0x3cbddd0);self.assertNotEqual(error,0)

class NormalFusionRouteTests(unittest.TestCase):
    def test_source_proxy_does_not_grant_hidden_or_replaced_c2s_skills(self):
        import audit_normal_skill_routes as route
        route.fixture.RuntimeTests.setUpClass();p=load_profiles(200)[10]
        profile=f.compose_profile(p,dict(version=1,selected_serial=11,backup=[]))
        for sid in(11112000,11112100,11132003,11132004):
            result=route.scenario(profile,sid)
            self.assertEqual(result['classification'],'unsupported_spell',(sid,result));self.assertEqual(result['damage'],0)
    def test_28_selected_fusions_use_real_normal_typed_route_and_scheduled_entry(self):
        import audit_normal_skill_routes as route
        route.fixture.RuntimeTests.setUpClass();profiles=load_profiles(200);count=0
        for row in f.catalog()['rows']:
            profile=f.compose_profile(profiles[row['career']],dict(version=1,selected_serial=row['serial'],backup=[]))
            result=route.scenario(profile,row['target'])
            if row['target']in(17150011,14405009):
                # Original PvP-only and source Category9 gates are real gates,
                # not evidence that these fusions may damage an unprepared NPC.
                self.assertEqual(result['classification'],'normal_condition_rejected',(row['target'],result))
                self.assertEqual(result['damage'],0);self.assertEqual(result['hit_events'],[])
                self.assertEqual(result['mp_after'],result['mp_before']);self.assertEqual(result['visual_skills'],[])
                count+=1;continue
            self.assertTrue(result['classification'].startswith('accepted_'),(row['target'],result))
            self.assertTrue(result['original_parameters_unchanged']);count+=1
            self.assertTrue(result['saved_hp_matches_runtime'])
            if not row['original_behavior']:
                self.assertTrue(set(row['cast_plan']['stages'])<=set(result['visual_skills']),(row['target'],result))
                self.assertEqual(result['classification'],'accepted_damage_committed')
                self.assertGreater(result['damage'],0);self.assertLess(result['hp_after'][0],result['hp_before'][0])
                expected={17150001:{17150002,17150003},11132001:{11112100},11132005:{11132007},
                    11150405:{11150403,11150404},11150411:{11150403,11150404}}[row['target']]
                self.assertEqual(expected,{h['resolved']for h in result['hit_events']})
        self.assertEqual(count,28)

if __name__=='__main__':unittest.main()
