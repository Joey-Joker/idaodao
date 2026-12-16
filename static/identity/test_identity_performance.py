import sys,struct,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_performance_protocol as p

class PerformanceProtocolTests(unittest.TestCase):
    actor=0x10000034fa033
    def request(self,mid,body):
        return struct.pack('>IIIIQI',28+len(body),mid,0,1,self.actor,mid)+body
    def native(self,packet,decoder):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
        from emulate_empty_actor import CPU,OUTPUT
        cpu=CPU(packet[12:]);self.assertEqual(cpu.run(decoder),(0,len(packet)-12));return cpu,OUTPUT
    def test_mode_original_one_byte_and_response_i32_u8(self):
        for pattern in (0,1,2):
            self.assertEqual(p.decode_request(0x4fa7,self.request(0x4fa7,bytes((pattern,))),self.actor)['pattern'],pattern)
            packet=p.mode_result(pattern,-100)
            cpu,out=self.native(packet,0x38f4dd0)
            self.assertEqual(cpu.read(out,4),2**32-100);self.assertEqual(cpu.read(out+4,1),pattern)
        for invalid in (3,True,-1):
            with self.assertRaises(ValueError):p.mode_result(invalid)
    def test_native_all_music_original_four_i32_and_empty_learn_none(self):
        rows=[dict(id=i,proficiency=i*100,last_played_time=1000+i,next_play_time=2000+i) for i in (1,7,17)]
        cpu,out=self.native(p.all_music(rows),0x3938e40)
        self.assertEqual(cpu.read(out,1),3);self.assertEqual(cpu.read(out+1+2*16,4),17)
        self.assertEqual(p.decode_snapshot(p.all_music(rows)),{'rows':rows})
        self.assertEqual(p.decode_snapshot(p.all_music([])),{'rows':[]})
        with self.assertRaises(ValueError):p.all_music(rows*11)
    def test_native_play_result_requires_music_and_group_even_for_error(self):
        packet=p.play_result(self.actor,7,1234,-20);cpu,out=self.native(packet,0x3bfd000)
        self.assertEqual(len(packet)-12,24)
        self.assertEqual(cpu.read(out,8),self.actor);self.assertEqual(cpu.read(out+8,4),2**32-20)
        self.assertEqual(cpu.read(out+12,4),7);self.assertEqual(cpu.read(out+16,8),1234)
        self.assertEqual(p.decode_snapshot(packet)['music_id'],7)
    def test_original_play_union_has_prelude_fixed16_not_music_id(self):
        notes=bytes((1,2,3))+bytes(13)
        q=p.decode_request(0x4fa9,self.request(0x4fa9,bytes((0,3))+notes),self.actor)
        self.assertEqual(q['inputs'],notes);self.assertEqual(q['action'],'music_prelude')
        q=p.decode_request(0x4fa9,self.request(0x4fa9,b'\1'+struct.pack('>i',7)),self.actor)
        self.assertEqual(q['music_id'],7)
        for body in (b'\1',b'\2'+bytes(17),bytes((0,17))+bytes(16)):
            with self.assertRaises(ValueError):p.decode_request(0x4fa9,self.request(0x4fa9,body),self.actor)
    def test_native_free_frame_counts_and_fixed_listener_slots(self):
        frame={'actor':self.actor,'down':[(1,10),(7,50)],'up':[(1,80)]}
        packet=p.free_sync(frame);cpu,out=self.native(packet,0x3bfc9a0)
        self.assertEqual(cpu.read(out,8),self.actor);self.assertEqual(cpu.read(out+8,1),2)
        self.assertEqual(cpu.read(out+9+8,4),7);self.assertEqual(cpu.read(out+49,1),1)
        self.assertEqual(p.decode_snapshot(packet),frame)
        body=packet[12:]+b'\1'+struct.pack('>8Q',456,0,0,0,0,0,0,0)
        q=p.decode_request(0x4fad,self.request(0x4fad,body),self.actor)
        self.assertEqual(q['listener_slots'],[456,0,0,0,0,0,0,0])
        self.native(p.response(0x4fad,body),0x3bfd2e0)
        for broken in (body[:-8],packet[12:]+b'\11'+bytes(64)):
            with self.assertRaises(ValueError):p.decode_request(0x4fad,self.request(0x4fad,broken),self.actor)
    def test_actor_trailing_edges_and_known_non_request(self):
        packet=self.request(0x4fa7,b'\1')
        with self.assertRaises(ValueError):p.decode_request(0x4fa7,packet,self.actor+1)
        with self.assertRaises(ValueError):p.decode_snapshot(p.free_sync({'actor':self.actor,'down':[(0,0)]*6,'up':[]}))
        frame={'actor':self.actor+1,'down':[],'up':[]}
        body=p.free_sync(frame)[12:]+b'\0'+bytes(64)
        with self.assertRaises(ValueError):p.decode_request(0x4fad,self.request(0x4fad,body),self.actor)
        self.assertIsNone(p.decode_request(0x4fab,b'',self.actor))

class PerformanceOriginalResourcesTests(unittest.TestCase):
    def test_actual_seventeen_song_resource_not_test_config(self):
        import identity_performance as original
        c=original.catalog();self.assertEqual(len(c['songs']),17)
        self.assertEqual(c['songs'][7]['Name'],'水云游')
        self.assertEqual(c['songs'][17]['Name'],'西江月')
        self.assertEqual(c['songs'][7]['Rhythm_buff'],'340007')
        self.assertEqual(len(c['keys']['mFreeKeyConfig']),21)
        self.assertTrue(c['songs'][7]['prelude'])
        self.assertIn('Anonymous.MusicTable_',c['source']['file'])
        self.assertNotIn('CMusicConfigTable',c['source']['file'])
    def test_exact_native_empty_add_special_skill_not_broad_exception(self):
        import identity_performance as original
        self.assertEqual(set(original.SPECIAL_SKILL_ENTRIES),{2123001})
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        import current_listen_static as n
        self.assertEqual(n.rd(0x1a78c3a,6),bytes.fromhex('81fef9642000'))
        self.assertEqual(original.SPECIAL_SKILL_ENTRIES[2123001]['requires_native_tool'],{'container':7,'position':3,'native_slot':890})
    def test_only_original_selected_talents_project_music_no_free_learning(self):
        import identity_performance as original
        from identity_core import initial_core,quote
        core=initial_core(130,'SEX_FEMALE',100)
        self.assertEqual(original.capabilities(core)['music_ids'],[])
        core=quote({'level':130,'gender':'SEX_FEMALE'},core,{'action':'change','identity_id':1,'identity_index':1},100)['progress']
        core['identities'][0]['talents']=[{'talent_id':1,'talent_level':1},{'talent_id':3,'talent_level':1},{'talent_id':5,'talent_level':1}]
        info=original.capabilities(core)
        self.assertEqual(info['music_ids'],[6])
        self.assertEqual(info['instruments_from_talents'],[4023001])
        self.assertEqual([r['skill_id'] for r in info['native_special_skill_entries']],[2123001])
        self.assertEqual(len(info['free_play_effects']),1)
        self.assertEqual(core['talent_exp']['exp'],0)

if __name__=='__main__':unittest.main()
