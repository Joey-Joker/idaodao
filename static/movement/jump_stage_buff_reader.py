"""Fixed4 static Buff definitions, derived from the frozen exact-bucket reader.

Supplied rd only. Reuses unchanged original parser code in a separate globals
namespace; never patches the imported module or widens its existing request.
Reads no character, active Buff cache, current serial or native function.
"""
from pathlib import Path
import hashlib,json,struct,types
from static.movement import special_jump_resource_reader as original
CORE=Path(__file__).resolve().parents[2]
REQUEST=Path(__file__).with_name('jump_stage_buff_request.json')
REQUEST_SHA='c41edb9ff44ada74c30bcf0f420194a2b2b9c92fc4c5ec13a30598acd8d1e3ae'
BATCHES=('stage_buffs',);BUFF_IDS=(11010,11012,11013,19050)
FROZEN_BASE={
 'build_special_jump_request.py':'4472d253d5c78133211acee29e6af997272369837796b826d2bd9d7f31ecfe8a',
 'special_jump_resource_request.json':'882b5b828d09ecfc49d77c175f52b93b8ab783c4431ca11ff2efa3e10cba73a6',
 'special_jump_resource_reader.py':'45fbe4f238df2947e0cf9d108c0c316b5ff724a6b4253109801851892793cb75',
 'read_special_jump_resources.py':'6330e905babc51c061e7893937a8a38cabb0328b388587d4ee5cd2b9ed40e541',
 'test_special_jump_resource_reader.py':'57515278d1c54cb9b9817a71a5a4578bb1b4a1ba7a17ad741aa945d009da113e'}


def load_request():
    raw=REQUEST.read_bytes()
    if len(raw)>32768 or hashlib.sha256(raw).hexdigest()!=REQUEST_SHA:raise ValueError('Fixed4 stage Buff manifest SHA changed')
    d=json.loads(raw)
    if(d.get('schema')!='fixed-four-jump-stage-buff-request-v1'or d.get('read_only')is not True or
       d.get('batches')!=[dict(name='stage_buffs',skill_ids=[],buff_ids=list(BUFF_IDS))]):raise ValueError('Exact original four Buff request required')
    for ref in d['sources']:
        p=(CORE/ref['path']).resolve()
        if CORE.resolve()not in p.parents or hashlib.sha256(p.read_bytes()).hexdigest()!=ref['sha256']:raise ValueError('Original predicate source changed')
    for name,expected in FROZEN_BASE.items():
        if hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()!=expected:raise ValueError('Frozen base reader source changed:'+name)
    return d


def read_stage_buffs(rd,base,*,clock=original.time.monotonic):
    load_request()
    namespace=dict(original.read_special_jump_resources.__globals__)
    namespace.update(load_request=load_request,BATCHES=BATCHES,REQUEST_SHA=REQUEST_SHA)
    parser=types.FunctionType(original.read_special_jump_resources.__code__,namespace,'read_fixed4_static_stage_buffs',original.read_special_jump_resources.__defaults__)
    parser.__kwdefaults__=original.read_special_jump_resources.__kwdefaults__
    out=parser(rd,base,'stage_buffs',clock=clock)
    for row in out['buff_rows']:
        raw=bytes.fromhex(row['raw_hex']);row.update(level=struct.unpack_from('<i',raw,0x74)[0],param=struct.unpack_from('<i',raw,0xA8)[0],
            static_template=True,active_state_known=False,current_serial=None,current_expiry=None)
    out.update(schema='original-fixed4-jump-stage-buff-definitions-v1',static_definitions_only=True,
        active_buff_cache_read=False,role_or_mainplayer_read=False,serial_layout=None,
        lifecycle_recovered=False,lifecycle_note='Static template fields and9QS are not current161 instances or evidence of marker generation/cleanup.')
    return out
