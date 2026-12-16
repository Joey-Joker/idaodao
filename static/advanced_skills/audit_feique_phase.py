"""Retain exact observed no-target Feique phase evidence; never execute client."""
import hashlib
import json
import mmap
from pathlib import Path
import struct

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
capture=ROOT/'static/cultivation/runtime_20261031_205835/events.jsonl'
stages=ROOT/'static/cultivation/runtime_20261031_214549/events.jsonl'
full=next(json.loads(s)['payload']['snapshot'] for s in capture.read_text(encoding='utf-8-sig').splitlines()
          if json.loads(s).get('payload',{}).get('kind')=='advanced_skill_full')
stage=next(json.loads(s)['payload']['snapshot'] for s in stages.read_text(encoding='utf-8-sig').splitlines()
           if json.loads(s).get('payload',{}).get('kind')=='feique_client_stages')
skill=next(r for r in full['definitions']['rows'] if r['id']==17104101)
behavior=next(r for r in full['behaviors'] if r['id']==171042)
raw=struct.pack('<32I',*skill['words'])
assert struct.unpack_from('<I',raw,0x54)[0]==0
assert struct.unpack_from('<f',raw,0x5c)[0]==0
assert all((e['group'],e['usage'],e['strikeType'],e['caseType'])==('attacker',1,0,0) for e in behavior['events'])
assert not any(e['type'] in (3,5,6) for e in behavior['events'])
animations=[e for e in behavior['events'] if e['type']==0]
assert len(animations)==1 and animations[0]['enabled']==1 and animations[0]['leftTime']==0 and animations[0]['duration']==1.5
assert all(r['client_lua_stage']==0 and r['client_lua']['value']=='' for r in stage['rows'])
source=ROOT.parents[0]/'server_build/out/tablebin_decomp.bin'
with source.open('rb') as file,mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ) as mm:
    begin=1069191000;sample=mm[begin:begin+520]
    original_help={'source':str(source),'sample_begin':begin,'name_offset':1069191071,
                   'raw_hex':sample.hex(),'text':sample.decode('utf-8','replace')}
output={'source':str(capture),'sha256':hashlib.sha256(capture.read_bytes()).hexdigest(),
        'stage_source':str(stages),'stage_sha256':hashlib.sha256(stages.read_bytes()).hexdigest(),
        'skill':skill,'behavior':behavior,'original_help':original_help,'client_stages':stage,
        'conclusion':{'cast_type':0,'cast_length_ms':0,'animation_usage':1,'postpone_phase':False,
                      'authored_animation_duration_seconds':1.5,'authored_movement_events':0,
                      'client_stage_lua_empty':True,
                      'not_proven':'Official server branch selection and fall/damage dispatch are not reconstructed.'}}
(HERE/'feique_phase_audit.json').write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('No-target17104101/behavior171042: direct DEFAULT,1.5s animation,no authored Move/Curve/Dash;7 client-stage strings empty')
