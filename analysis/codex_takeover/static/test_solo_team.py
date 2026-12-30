"""Original codecs and honest one-member team lifecycle, no real save access."""
import sys,struct,unittest,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT
from native_solo_team import SoloTeam
from static.dungeons import team_protocol as p
ACTOR=281475032260659
MEMBER=dict(actor=ACTOR,name='yuan1',map_id=10004,x=123503,y=101988,hp=48002,max_hp=48002,mp=808,max_mp=808,
    career=5,level=130,gongli=36277,zhanli=34292)
def req(mid,body,actor=ACTOR):return struct.pack('>IIIIQI',28+len(body),mid,0,123,actor,mid)+body
def mid(packet):return int.from_bytes(packet[4:8],'big')

class SoloTeamTests(unittest.TestCase):
    def test_queued_preselection_query_zero_rid_does_not_authorize_mutation(self):
        actual=bytes.fromhex('0000001d000023ab00000000000000f00000000000000000000023ab20')
        self.assertEqual(p.decode_request(0x23ab,actual,ACTOR),0x20)
        team=SoloTeam(dict(actor_id=ACTOR),'n',lambda:MEMBER,lambda *a,**k:None)
        self.assertEqual(team.handle_request(0x23ab,actual),[])
        self.assertEqual(team.team_id,0)
        for op,body in((0x23bd,b'\1'),(0x235f,struct.pack('>i',2)),(0x2329,struct.pack('>Q',1))):
            with self.assertRaises(ValueError):p.decode_request(op,req(op,body,0),ACTOR)
        with self.assertRaises(ValueError):p.decode_request(0x23ab,req(0x23ab,b'\0',ACTOR+1),ACTOR)
        with self.assertRaises(ValueError):p.decode_request(0x23ab,actual+b'\0',ACTOR)
    def test_observed_reserved_rid_query_keeps_own_team_and_mutation_identity(self):
        # bb9c1cd3a8dd422a9d9c4cfa297ba6b2.server.jsonl: original startup query.
        actual=bytes.fromhex('0000001d000023ab000000000000014ffffffffffffffffe000023abc0')
        self.assertEqual(p.decode_request(0x23ab,actual,ACTOR),0xc0)
        team=SoloTeam(dict(actor_id=ACTOR),'n',lambda:MEMBER,lambda *a,**k:None)
        team.handle_request(0x23bd,req(0x23bd,b'\1'))
        identity=team.team_id
        self.assertEqual(team.handle_request(0x23ab,actual),team.initial())
        self.assertEqual(team.team_id,identity)
        for actor in(0xfffffffffffffffe,ACTOR+1):
            for op,body in((0x23bd,b'\1'),(0x235f,struct.pack('>i',2)),
                (0x2329,struct.pack('>Q',identity)),(0x2338,struct.pack('>Q',identity))):
                with self.subTest(actor=actor,op=op),self.assertRaises(ValueError):
                    p.decode_request(op,req(op,body,actor),ACTOR)
        for actor in(ACTOR+1,0xffffffffffffffff):
            with self.assertRaises(ValueError):p.decode_request(0x23ab,req(0x23ab,b'\xc0',actor),ACTOR)
        with self.assertRaises(ValueError):p.decode_request(0x23ab,actual+b'\0',ACTOR)
    def test_role_switch_dissolves_previous_party_without_store_changes(self):
        import test_career_session_integration as fixtures
        c=fixtures.CareerSessionTests();c.setUp()
        try:
            role=c.session.roles.roles[0];c.select(c.session,role)
            c.session.handle_request(0x23bd,req(0x23bd,b'\x01',role['actor_id']))
            old_id=c.session.team.team_id;old_actor=c.session.team.actor
            other=c.create(2);packets=c.select(c.session,other)
            self.assertNotEqual(c.session.team.actor,old_actor)
            self.assertEqual(c.session.team.team_id,0)
            self.assertEqual(mid(packets[0]),0x232b)
            self.assertEqual(int.from_bytes(packets[0][12:],'big'),old_id)
        finally:c.tearDown()
    def test_matches_original_encoder_and_decodes_exactly_one_real_member(self):
        packet=p.info(0x3000000000000001,1,MEMBER)
        original=(ROOT/'static/dungeons/team_protocol/one_member_fixture.bin').read_bytes()
        self.assertEqual(packet[12:],original)
        for n in range(len(original)+1):
            cpu=CPU(original[:n]);code,consumed=cpu.run(0x39716a0)
            if n<len(original):self.assertNotEqual(code,0)
            else:
                self.assertEqual((code,consumed),(0,n))
                for offset,size,value in ((0,8,0x3000000000000001),(8,4,1),(12,8,ACTOR),
                    (0xb10,4,1),(0xb14,8,ACTOR),(0xb14+0x56,4,5),(0xb14+0x7e,4,130),(0x216c,4,0)):
                    self.assertEqual(cpu.read(OUTPUT+offset,size),value)
    def test_original_reply_codecs_and_utf8_name(self):
        for packet,decoder in ((p.create_result(0,1),0x38f4dd0),(p.change_result(2),0x38f3320),
                (p.dismiss_result(),0x38f24d0),(p.leave_result(123),0x38f5fd0)):
            cpu=CPU(packet[12:]);self.assertEqual(cpu.run(decoder),(0,len(packet)-12))
        member=dict(MEMBER,name='测试五毒')
        packet=p.info(123,2,member);cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x39716a0),(0,len(packet)-12))
        self.assertEqual(cpu.bytes(OUTPUT+0xb14+0x5a,len(member['name'].encode())),member['name'].encode())
    def test_create_deduplicates_convert_and_leave_only_own_team(self):
        before=copy.deepcopy(MEMBER);events=[]
        team=SoloTeam(dict(actor_id=ACTOR),'connection',lambda:MEMBER,lambda *a,**k:events.append((a,k)),clock=lambda:123)
        self.assertEqual(team.initial(),[])
        packets=team.handle_request(0x23bd,req(0x23bd,b'\x01'));identity=team.team_id
        self.assertEqual([mid(x) for x in packets],[0x233b,0x23be]);self.assertTrue(identity)
        team.handle_request(0x23bd,req(0x23bd,b'\x01'));self.assertEqual(team.team_id,identity)
        self.assertEqual(sum(a[0]=='solo_team_created' for a,k in events),1)
        converted=team.handle_request(0x235f,req(0x235f,struct.pack('>i',2)))
        self.assertEqual([mid(x) for x in converted],[0x2360,0x233b]);self.assertEqual(team.team_type,2)
        team.handle_request(0x2338,req(0x2338,struct.pack('>Q',identity+1)))
        self.assertEqual(team.team_id,identity)
        left=team.handle_request(0x2338,req(0x2338,struct.pack('>Q',identity)))
        self.assertEqual([mid(x) for x in left],[0x2339,0x232b]);self.assertEqual(team.initial(),[])
        self.assertEqual(MEMBER,before)
    def test_wrong_actor_lengths_and_type_rejected(self):
        with self.assertRaises(ValueError):p.decode_request(0x23bd,req(0x23bd,b'\x01',ACTOR+1),ACTOR)
        with self.assertRaises(ValueError):p.decode_request(0x23bd,req(0x23bd,b'\x01\x00'),ACTOR)
        team=SoloTeam(dict(actor_id=ACTOR),'n',lambda:MEMBER,lambda *a,**k:None)
        team.handle_request(0x23bd,req(0x23bd,b'\x01'))
        result=team.handle_request(0x235f,req(0x235f,struct.pack('>i',99)))
        self.assertEqual(struct.unpack_from('>ii',result[0],12),(99,-1));self.assertEqual(team.team_type,1)
        self.assertIsNone(team.handle_request(0x232f,b''))

if __name__=='__main__':unittest.main()
