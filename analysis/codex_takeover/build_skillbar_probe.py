from pathlib import Path
import json,struct,hashlib
from skillbar_protocol import build_config_response,decode_config_payload
from skill_protocol import request_body
from build_create_role_probe import records_from_file,grouping
HERE=Path(__file__).resolve().parent
LOG=HERE/'offline_sessions/1d51b049ddb64e729fa8139411347f88.server.jsonl'
source=HERE/'skills_candidate.dat';records=records_from_file(source)
req=next(bytes.fromhex(j['hex']) for line in LOG.read_text().splitlines() if (j:=json.loads(line)).get('kind')=='request' and j.get('mid')==0x33f)
parsed=decode_config_payload(request_body(0x33f,req))
assert parsed['key_count']==134
skill_ids=[15301001,15303001,15304001,15306001]
slots=[(sid,3) for sid in skill_ids]+[(0,0)]*26
rsp=build_config_response(req,slots)
# Native login schema has common8Btrailer, retained byteexact from real33f.
assert build_config_response(req)[12:]==req[28:]
index=next(i for i,(mid,d,b) in enumerate(records) if mid==0x349 and d==0)
out=records[:index]+[(0x343,0,rsp)]+records[index:]
encoded=b''.join(struct.pack('<hiB',m,len(b),d)+b for m,d,b in out)
dest=HERE/'skills_bar_candidate.dat';dest.write_bytes(encoded)
assert records_from_file(dest)==out
assert [m for m,d,b in grouping(out+[(0,0,b'')])[0x320][0]]==[0x32b,0x3fd,0x515,0x343,0x349,0xda3,0x187]
dest.with_suffix('.343.bin').write_bytes(rsp)
manifest=dict(candidate_sha256=hashlib.sha256(encoded).hexdigest(),candidate_bytes=len(encoded),
 source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),captured33f_source=str(LOG),
 global_key_count=parsed['key_count'],main_slots=slots,slot_type=3,
 evidence=['33f and343 debugunion396a6a2/396a742 bothcall3961810',
 'globalkey6u8,i32version,i32count<=500,8Brecords:39611f0',
 '3bars u8init,i32count<=100,{i32id,u8type}:3961640,3961410',
 '343handler1d47710 copiesworld+70 then1903b80 unpacks3bars',
 'CONT_SLOT_SKILL enum1dbcd54 reads582ee30=double3.0',
 '1adc22b/233 slotid/type passedto191edc0 at1adc33f',
 '349activatesrestoredconfigvia1904000;187comesafterward'],
 checks=['captured33f strictdecoder consumesallbytes','unchanged343echo payload equalsreal33f payload',
 '134globalkeybytespreserved','exactlyone343insertedbefore349','SavedPacket roundtrip/grouping'],
 boundary='Main4skillslot mapping is explicit offline convenience layout, not claimed officialnewchar default; live UI acceptance pending')
dest.with_suffix('.manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(manifest,ensure_ascii=False))
