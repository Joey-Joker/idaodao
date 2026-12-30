"""Exact reviewed25 current original NPC metadata joined to shipped XML.

Retains original values. Does not infer new NPC menus, positions or rewards.
"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json,struct,xml.etree.ElementTree as E
from identity_contract_npc_reader import NPC_IDS,PUBLISHER_IDS,LOW_TREASURE_IDS
BASE=Path(__file__).resolve().parent/'static/identity'
SOURCE='activity_resources_20261101_140026.json'
SOURCE_SHA='4e416162784e12f2533632e6dcea858b296d763fb47b6aa308e9810d64f3e696'
CATALOG_SHA='e6ff2755c699a79a622238faecfe4a4e8813b7d2d85ee17c120fe6d5f6d2ab57'
EXE_SHA='e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'

def _validate_row(row,native):
    tid=row['id'];n=row['native'];o=row['original'];blob=bytes.fromhex(n['raw_hex']);xml=bytes.fromhex(o['raw'])
    if n!=native or len(blob)!=0x288 or hashlib.sha256(blob).hexdigest()!=n['raw_sha256']:
        raise ValueError('identity NPC current native raw/source mismatch')
    fields=dict(id=struct.unpack_from('<I',blob)[0],level=struct.unpack_from('<i',blob,0x24)[0],
        attribute_template_id=struct.unpack_from('<i',blob,0x28)[0],type=struct.unpack_from('<i',blob,0x30)[0],
        avatar_id=struct.unpack_from('<i',blob,0xc4)[0],selectable=blob[0x27c])
    if fields['id']!=tid or any(n[k]!=v for k,v in fields.items()):raise ValueError('identity NPC exact native field offsets')
    if len(xml)!=o['bytes']or hashlib.sha256(xml).hexdigest()!=o['sha256']:raise ValueError('identity NPC original XML source SHA')
    a=dict(E.fromstring(xml if xml.endswith(b'/>')else xml[:-1]+b'/>').attrib)
    if a!=o['attributes']or int(a['dwNpcID'])!=tid:raise ValueError('identity NPC original decoded fields')
    expected=dict(symbol=a['dwNpcIDName'],name=a['szName'],level=int(a['nLevel']),attribute_template_id=int(a.get('nTmplID','0')),
        type={'ET_NPC':1,'ET_ELITE':3}[a['enumNpcType']],avatar_id=int(a['iAvatarID']))
    if row['differences']or any(n[k]!=v for k,v in expected.items())or n['selectable']!=1:
        raise ValueError('identity NPC original/current identity mismatch')
    return row

@lru_cache(maxsize=1)
def _catalog():
    raw=(BASE/'identity_npc_verified_catalog.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=CATALOG_SHA:raise ValueError('reviewed identity NPC catalog changed')
    doc=json.loads(raw);blob=(BASE/SOURCE).read_bytes()
    if hashlib.sha256(blob).hexdigest()!=SOURCE_SHA:raise ValueError('reviewed identity NPC native snapshot changed')
    capture=json.loads(blob);meta=capture['snapshot']['identity_npcs']
    if(capture.get('read_only')is not True or capture.get('method')!='ReadProcessMemory'or capture.get('exe_sha256')!=EXE_SHA
        or meta['missing']or meta['requested']!=list(NPC_IDS)or meta['stride']!=0x288 or meta['source_table']!=0x2f8):
        raise ValueError('reviewed identity NPC snapshot scope')
    if doc['source']!=dict(file=SOURCE,sha256=SOURCE_SHA,exe_sha256=EXE_SHA,npc_stride=0x288,source_table=0x2f8):
        raise ValueError('identity NPC catalog source join')
    native={r['id']:r for r in meta['rows']};rows={r['id']:r for r in doc['rows']}
    if len(native)!=25 or len(rows)!=25 or set(native)!=set(NPC_IDS)or set(rows)!=set(NPC_IDS):raise ValueError('identity NPC reviewed25 coverage')
    return {tid:_validate_row(row,native[tid])for tid,row in rows.items()}
def metadata(tid):
    if type(tid)is not int or tid not in _catalog():raise ValueError('NPC outside reviewed current25')
    return copy.deepcopy(_catalog()[tid]['native'])
def original(tid):
    metadata(tid);return copy.deepcopy(_catalog()[tid]['original'])
def evidence(tid):
    n=metadata(tid)
    return dict(method='ReadProcessMemory',snapshot='static/identity/'+SOURCE,snapshot_sha256=SOURCE_SHA,exe_sha256=EXE_SHA,
        raw_sha256=n['raw_sha256'],stride=0x288,source_table=0x2f8,source_index=n['source_index'])
def verify_definition(definition):
    out=copy.deepcopy(definition);tid=int(out['id']);n=metadata(tid)
    checks=dict(name=n['name'],level=n['level'],type=n['type'],avatar_id=n['avatar_id'],selectable=bool(n['selectable']))
    if any(out.get(k)!=v for k,v in checks.items()):raise ValueError('identity publisher manifest/current metadata mismatch')
    out['native_verified']=True;out['native_verification']=evidence(tid)
    return out
