"""Unsent, non-authorizing original45 candidate for fixed three jump rows.

Static evidence and codec only. This does not make hidden leaves learned,
select a jump stage, send a packet, add a Buff or prove physical movement.
Only height is mapped to the proved consumer; other fields deliberately use
explicit candidate neutral values, not guessed original server formulas.
"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json,math,struct,sys
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from skill_protocol import build_cast_visual_probe
from common_motion_protocol import append_events,build_soar_event

SOURCE=CORE/'static/movement/97ee5dbdee424130bfc03c0e3d2b8a7d_buff_jumps.json'
FIXED={1101091:(11023,('200','250','0','1')),1101291:(11024,('300','450','0','1')),
       1101391:(11025,('240','560','0','1'))}
POLICY='unexecuted-native45-height-only-candidate-v1'


@lru_cache(maxsize=1)
def source():
    raw=SOURCE.read_bytes();doc=json.loads(raw);rows=doc['conditions']['jump_resources']['rows']
    if not doc.get('capture_complete')or not doc.get('read_only')or doc['process_writes']or {r['id']for r in rows}!=set(FIXED):
        raise ValueError('Exact immutable fixed3 source required')
    out={}
    for row in rows:
        data=bytes.fromhex(row['raw_hex']);sid=row['id'];expected_behavior,literal=FIXED[sid]
        if len(data)!=0x238 or hashlib.sha256(data).hexdigest()!=row['raw_sha256']or list(struct.unpack_from('<32I',data))!=row['words']:
            raise ValueError('Original jump raw integrity')
        if row['behaviorID']!=expected_behavior:raise ValueError('Original fixed jump behavior')
        ops=[op for f in row['functions']['LogicFunc']['frames']for op in f['operations']if op['operation_name']=='Soar']
        if len(ops)!=1 or tuple(a['value']for a in ops[0]['arguments'])!=literal:raise ValueError('Original fixed Soar literal')
        out[sid]=row
    return dict(rows=out,sha256=hashlib.sha256(raw).hexdigest())


def quote(skill_id,actor,flow,direction):
    if type(skill_id)is not int or skill_id not in FIXED:raise ValueError('Only fixed original three jump definitions')
    if type(actor)is not int or not 0<actor<2**64 or actor>>48&15!=1:raise ValueError('Player actor required')
    if type(flow)is not int or not 0<=flow<=65535:raise ValueError('Native flow required')
    if type(direction)not in(int,float)or not math.isfinite(direction):raise ValueError('Finite direction required')
    original=source();row=original['rows'][skill_id];literal=FIXED[skill_id][1]
    # 2CC4629..4636 adds iHeight directly to current physicalZ. This is B,
    # not horizontalA or a compressed 24bit position. Six remaining values
    # have no consumption in the audited45 switch/onSkillSoar path.
    values=dict(height=int(literal[1]),distance=0,soar_time=0,slide_velocity=0,
                slide_velocity_max=0,slide_gravity=0,slide_speed_factor=1.)
    event=build_soar_event(**values)
    packet=append_events(build_cast_visual_probe(skill_id,actor,flow,routine=0x101,caster_direction=direction),[event])
    return dict(packet=packet,event=event,wire=values,original_soar=list(literal),source_sha256=original['sha256'],
        source_row_sha256=row['raw_sha256'],policy=POLICY,authorizes_cast=False,
        physical_success_verified=False,Air_verified=False,marker_production_verified=False,
        differences=['Only original iHeight consumption is mapped. Other fields are explicit neutral candidate values.',
          'No31/54/46/161 is added;45 followed by31 skips server point construction at2CC5A96.',
          'Caller must independently own the exact original request and live actor/scene; no leaf permission is granted.'])
