"""Real typed343/33F/Skills restart flows, isolated from all user saves."""
from pathlib import Path
import json,shutil,struct,sys,tempfile,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[1];sys.path.insert(0,str(CORE))
import native_gameplay as gameplay
from native_skillbar_store import SkillbarStore,SkillbarError
from skillbar_protocol import decode_config_payload,build_config_payload
from skill_protocol import response
from career_profiles import load_profiles

A=0x10000034fa033;B=A+1
TEMPLATE=(CORE/'skills_bar_candidate.343.bin').read_bytes()
CAPTURED=decode_config_payload(TEMPLATE[12:]);PROFILE=load_profiles(130)[5]

def request(mid,payload,actor=A):return struct.pack('>IIIIQI',28+len(payload),mid,0,1,actor,mid)+payload
def payload(bars=None):
    bars=bars if bars is not None else [(1,[(17121901,3),(17104001,3)]+[(0,0)]*28),(1,[(17110001,3),(2220250,2)]+[(0,0)]*28),(1,[(17107001,3)]+[(0,0)]*29)]
    keys=CAPTURED['global_keys'][:-1]+bytes([CAPTURED['global_keys'][-1]^1])
    return build_config_payload(keys,bars,CAPTURED['trailer'])

class ShortcutPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        for name in ('skills_bar_candidate.343.bin','skills_candidate.187.bin','static/feature_resources/runtime_20261029_103807/skills.json'):
            p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(CORE/name,p)
        self.events=[];self.patch=patch.object(gameplay,'HERE',self.root);self.patch.start()
        self.store=SkillbarStore(self.root,A,5)
    def tearDown(self):self.patch.stop();self.tmp.cleanup()
    def skills(self,actor=A):return gameplay.Skills(CORE/'player_speed_candidate.dat',lambda e,**kw:self.events.append((e,kw)),profile=PROFILE,actor=actor)
    def config(self,skills):return next(p for p in skills.decorate_replies(0x320,[TEMPLATE]) if int.from_bytes(p[4:8],'big')==0x343)
    def test_drag_save_and_real_handler_restart_preserves_all_bars_types_keys(self):
        user=payload();s=self.skills();self.assertEqual(s.handle_request(0x33f,request(0x33f,user)),[])
        self.assertEqual(SkillbarStore(self.root,A,5).load(),user)
        result=self.config(self.skills());self.assertEqual(result[12:],user)
        self.assertTrue(any(e=='skillbar_saved' for e,_ in self.events))
    def test_map_refresh_and_profile_upgrade_do_not_reset_user_slots(self):
        s=self.skills();user=payload();s.handle_request(0x33f,request(0x33f,user));s.update_profile(PROFILE)
        self.assertEqual(self.config(s)[12:],user);self.assertEqual(self.config(s)[12:],user)
    def test_native_settings_persist_separately_from_shortcuts(self):
        blob=b'\x02\0\0\0'+bytes(range(256))*14+b'\0'*12
        self.assertEqual(len(blob),3600)
        wire=struct.pack('>I',len(blob))+blob+b'oldlogin'
        template=response(0x349,bytes(4)+b'newlogin')
        s=self.skills();self.assertEqual(s.handle_request(0x355,request(0x355,wire)),[])
        self.assertEqual(s.handle_request(0x33f,request(0x33f,payload())),[])
        for handler in (s,self.skills()):
            replies=handler.decorate_replies(0x320,[TEMPLATE,template])
            self.assertIn(response(0x349,wire[:-8]+b'newlogin'),replies)
            self.assertIn(response(0x343,payload()),replies)
        self.assertIn(template,self.skills(B).decorate_replies(0x320,[template]))
        s.handle_request(0x355,request(0x355,wire[:-1]));s.handle_request(0x355,request(0x355,wire,B))
        self.assertEqual(self.store.settings_path.read_bytes(),blob)
    def test_clear_every_slot_is_saved_and_not_replaced_with_defaults(self):
        empty=payload([(1,[(0,0)]*30)]*3);self.skills().handle_request(0x33f,request(0x33f,empty))
        self.assertEqual(self.config(self.skills())[12:],empty)
    def test_real_client_trimmed_four_slot_bar_and_two_zero_count_bars(self):
        trimmed=payload([(1,[(17121901,3),(17104001,3),(17106001,3),(17107001,3)]),(1,[]),(1,[])])
        self.skills().handle_request(0x33f,request(0x33f,trimmed))
        restored=self.config(self.skills());self.assertEqual(restored[12:],trimmed)
        self.assertEqual([len(b) for _,b in decode_config_payload(restored[12:])['bars']],[4,0,0])
    def test_character_isolation_and_foreign_request_rejected(self):
        s=self.skills();s.handle_request(0x33f,request(0x33f,payload(),B));self.assertFalse(self.store.path.exists())
        s.handle_request(0x33f,request(0x33f,payload()));other=self.config(self.skills(B))
        self.assertEqual(decode_config_payload(other[12:])['bars'][0][1][:4],[(i,3) for i in PROFILE['main_slots']])
    def test_409_zero_report_does_not_erase_typed_remote_config(self):
        s=self.skills();s.handle_request(0x33f,request(0x33f,payload()));s.handle_request(0x409,request(0x409,bytes(120)))
        self.assertEqual(self.config(self.skills())[12:],payload())
    def test_legacy_role_array_restores_only_when_complete_config_absent(self):
        legacy=self.root/f'role_skill_slots_{A}.json';legacy.write_text(json.dumps(dict(actor=A,slots=[17104001]+[0]*29)),encoding='utf8')
        self.assertEqual(decode_config_payload(self.config(self.skills())[12:])['bars'][0][1][0],(17104001,3))
        self.store.save(payload());legacy.write_text(json.dumps(dict(actor=A,slots=[17110001]*30)),encoding='utf8')
        self.assertEqual(self.config(self.skills())[12:],payload())
    def test_saved_login_trailer_does_not_replace_current_template_trailer(self):
        self.store.save(payload());template=TEMPLATE[:-8]+b'newlogin'
        restored,origin=self.store.restore(template,PROFILE['main_slots'])
        self.assertEqual(restored[-8:],b'newlogin');self.assertEqual(restored[12:-8],payload()[:-8]);self.assertEqual(origin,'saved')
    def test_failed_atomic_replace_preserves_old_file_and_removes_temp(self):
        self.store.save(payload());before=self.store.path.read_bytes()
        with patch('native_skillbar_store.os.replace',side_effect=OSError('fixture I/O failure')):
            with self.assertRaises(OSError):self.store.save(payload([(1,[])]*3))
        self.assertEqual(self.store.path.read_bytes(),before);self.assertFalse(list(self.root.glob('role_skillbar_*.tmp')))
    def test_truncated_and_malformed_configs_cannot_overwrite_user_data(self):
        self.store.save(payload());before=self.store.path.read_bytes();s=self.skills()
        for bad in (payload()[:-1],bytes(20),payload()+b'x'):
            self.assertEqual(s.handle_request(0x33f,request(0x33f,bad)),[])
            self.assertEqual(self.store.path.read_bytes(),before)
    def test_corrupt_save_uses_correct_career_without_rewriting_bad_file(self):
        self.store.path.write_text('{broken',encoding='utf8');before=self.store.path.read_bytes()
        restored=decode_config_payload(self.config(self.skills())[12:])
        self.assertEqual(restored['bars'][0][1][:4],[(i,3) for i in PROFILE['main_slots']]);self.assertEqual(self.store.path.read_bytes(),before)
    def test_save_owner_career_and_size_validation(self):
        self.store.save(payload());data=json.loads(self.store.path.read_text(encoding='utf8'))
        for key,value in [('actor',B),('career',2),('version',True),('payload_hex','00'*6001)]:
            bad=dict(data);bad[key]=value;self.store.path.write_text(json.dumps(bad),encoding='utf8')
            with self.assertRaises(SkillbarError):self.store.load()

if __name__=='__main__':unittest.main()
