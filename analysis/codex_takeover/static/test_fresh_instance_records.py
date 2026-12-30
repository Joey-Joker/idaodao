"""Original record codec and truthful empty inspection replies; no progression."""
import copy,struct,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT,STREAM
from static.dungeons import fresh_records_protocol as p
import test_career_session_integration as f
from career_session import create_career_handlers
ACTOR=281475032260659
def req(mid,body,actor=ACTOR):return struct.pack('>IIIIQI',28+len(body),mid,0,123,actor,mid)+body
def members(map_id,actor=ACTOR,count=1,source=0):
    return struct.pack('>iiQ',map_id,count,actor)+bytes(39*8)+struct.pack('>iQ',0,source)
class FreshRecordTests(unittest.TestCase):
    def test_original_full_and_fixed40_member_decoders(self):
        self.assertEqual(p.decode_full_query(req(0x507a,bytes(8)),ACTOR),dict(reserve=0,play_type=0))
        body=members(10352);decoded=p.decode_member_query(req(0x507d,body),ACTOR)
        self.assertEqual(decoded,dict(map_id=10352,members=(ACTOR,),team_server=0,source=0))
        native=CPU(body);self.assertEqual(native.run(0x3c5aeb0),(0,340))
        self.assertEqual(native.read(OUTPUT+8,8),ACTOR)
        for packet,decoder in ((p.empty_full_response(),0x3c5a5c0),(p.fresh_own_member_response(10352,ACTOR),0x3c5b2f0)):
            body=packet[12:];cpu=CPU(body);self.assertEqual(cpu.run(decoder),(0,len(body)))
            for n in range(len(body)):
                cpu=CPU(body[:n]);self.assertNotEqual(cpu.run(decoder)[0],0)
        # Original member encoder's exact packed memory offsets.
        cpu=CPU(b'');dest=OUTPUT+0x100000
        cpu.write(STREAM,dest,8);cpu.write(STREAM+8,0,8);cpu.write(STREAM+16,0x10000,8)
        for off,val,size in ((0,10352,4),(4,1,4),(8,ACTOR,8)):
            cpu.write(OUTPUT+off,val,size)
        code,size=cpu.run(0x3c5b260);self.assertEqual((code,size),(0,816))
        self.assertEqual(cpu.bytes(dest,size),p.fresh_own_member_response(10352,ACTOR)[12:])
    def test_wrong_owner_count_length_and_map_rejected(self):
        with self.assertRaises(ValueError):p.decode_full_query(req(0x507a,bytes(8),ACTOR+1),ACTOR)
        with self.assertRaises(ValueError):p.decode_member_query(req(0x507d,members(10352,count=41)),ACTOR)
        with self.assertRaises(ValueError):p.decode_member_query(req(0x507d,members(10352)[:-1]),ACTOR)
        with self.assertRaises(ValueError):p.fresh_own_member_response(10940,ACTOR)
        with self.assertRaises(ValueError):p.fresh_own_member_response(10352,ACTOR,ACTOR+1)
    def test_empty_queries_are_read_only_and_defer_nonzero_progress(self):
        c=f.CareerSessionTests();c.setUp()
        try:
            (c.root/'instance_entry_probe.flag').write_text('scene QA',encoding='utf-8')
            session=create_career_handlers(f.CANDIDATE,lambda *a,**kw:None)[0]
            c.login(session);role=session.roles.roles[0];c.select(session,role);actor=role['actor_id']
            def request(mid,body):return req(mid,body,actor)
            before=copy.deepcopy(session.active[2].store.state)
            replies=session.handle_request(0x507a,request(0x507a,bytes(8)))
            self.assertEqual([f.op(x) for x in replies],[0x507b])
            query=request(0x507d,members(10352,actor))
            self.assertEqual(session.handle_request(0x507d,query),[])
            session.handle_request(0x23bd,request(0x23bd,b'\x01'))
            session.handle_request(0x235f,request(0x235f,struct.pack('>i',2)))
            replies=session.handle_request(0x507d,query)
            self.assertEqual([f.op(x) for x in replies],[0x507e])
            self.assertEqual(session.active[2].store.state,before)
            self.assertEqual(session.handle_request(0x507d,request(0x507d,members(10352,actor+1))),[])
            self.assertEqual(session.handle_request(0x507a,request(0x507a,struct.pack('>ii',0,1))),[])
            session.active[2].store.state.travel.setdefault('entries',{})['test']=1
            self.assertEqual(session.handle_request(0x507a,request(0x507a,bytes(8))),[])
            self.assertEqual(session.handle_request(0x507d,query),[])
        finally:c.tearDown()
if __name__=='__main__':unittest.main()
