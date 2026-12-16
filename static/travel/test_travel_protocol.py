from pathlib import Path
import json,struct,sys,unittest
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE));sys.path.insert(0,str(HERE.parent/'mall'))
from travel_protocol import *
from emulate_empty_actor import CPU,OUTPUT,STREAM

ACTOR=281475032260659

def request(mid,body):return struct.pack('>IIIIQI',28+len(body),mid,0,0x12a5a,ACTOR,mid)+body

class TravelProtocolTests(unittest.TestCase):
    def test_actual_ui_request_and_identity_checks(self):
        raw=bytes.fromhex('0000002400004e250000000000012a5a00010000034fa03300004e250000000100000000')
        self.assertEqual(decode_teleport(raw,ACTOR),dict(teleport_id=1,skip_cd=0))
        self.assertEqual(decode_teleport(request(0x4e25,struct.pack('>Ii',39,0)),ACTOR)['teleport_id'],39)
        for n in range(len(raw)):
            with self.assertRaises(ValueError):decode_teleport(raw[:n],ACTOR)
        with self.assertRaises(ValueError):decode_teleport(raw+b'\0',ACTOR)
        with self.assertRaises(ValueError):decode_teleport(raw,ACTOR+1)
        altered=bytearray(raw);altered[27]^=1
        with self.assertRaises(ValueError):decode_teleport(bytes(altered),ACTOR)
    def test_original_native_decoders_accept_exact_body_and_reject_all_shorter(self):
        cases=[('teleport_req',0x3961f50,struct.pack('>Ii',39,1),[(0,4,39),(4,4,1)]),
          ('teleport_rsp',0x3c08380,teleport_response(39,-123,1,130)[12:],[(0,4,39),(4,4,2**32-123),(8,4,1),(12,4,130)]),
          ('instance_req',0x38e8430,struct.pack('>Q',0x6000000010001),[(0,8,0x6000000010001)]),
          ('instance_rsp',0x38f24d0,instance_transport_response(-1)[12:],[(0,4,2**32-1)]),
          ('return_rsp',0x38f24d0,return_response(0)[12:],[(0,4,0)]),
          ('enter_instance',0x3c4f240,enter_instance_response(12,10001,-123,456,0,1.5,0x6000000001234)[12:],
            [(0,4,12),(4,4,10001),(8,4,2**32-123),(12,4,456),(16,4,0),(20,4,0x3fc00000),(24,8,0x6000000001234)])]
        evidence=[]
        for label,decoder,body,fields in cases:
            cpu=CPU(body)
            if decoder==0x38e8430:cpu.reg.update(rcx=STREAM,rdx=OUTPUT)
            self.assertEqual(cpu.run(decoder),(0,len(body)),label)
            for offset,size,value in fields:self.assertEqual(cpu.read(OUTPUT+offset,size),value,label)
            for n in range(len(body)):
                bad=CPU(body[:n])
                if decoder==0x38e8430:bad.reg.update(rcx=STREAM,rdx=OUTPUT)
                error,_=bad.run(decoder)
                self.assertNotEqual(error,0,(label,n))
            evidence.append(dict(label=label,decoder=hex(decoder),bytes=len(body),truncated_rejected=len(body),fields=fields))
        (HERE/'codec_validation.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    def test_island_button_wire_and_bounds(self):
        raw=request(ISLAND_TELEPORT_REQ,struct.pack('>QB',ACTOR,0))
        self.assertEqual(decode_island_teleport(raw,ACTOR),(ACTOR,0))
        self.assertEqual(island_teleport_response(ACTOR,-1),
                         struct.pack('>IIIQi',24,ISLAND_TELEPORT_RSP,ISLAND_TELEPORT_RSP,ACTOR,-1))
        for n in range(len(raw)):
            with self.assertRaises(ValueError):
                decode_island_teleport(raw[:n],ACTOR)
        with self.assertRaises(ValueError):
            decode_island_teleport(raw+b'\x00',ACTOR)
        with self.assertRaises(ValueError):
            decode_island_teleport(raw,ACTOR+1)

    def test_instance_return_and_bounds(self):
        self.assertEqual(decode_instance_transport(request(0x4e21,struct.pack('>Q',17)),ACTOR),dict(instance=17))
        self.assertEqual(decode_return(request(0x4e2f,struct.pack('>i',0)),ACTOR),dict(value=0))
        for value in (True,-1,2**32):
            with self.assertRaises(ValueError):teleport_response(value)

if __name__=='__main__':unittest.main()
