"""Actual music main/terminal identities, explicit rank selection and gaps.

Pure inspection/plans only. This does not enable any live Music gain.
"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json,struct
ROOT=Path(__file__).resolve().parent
PATH=ROOT/'static/identity/music_leaf_catalog.json'

@lru_cache(maxsize=1)
def _load():
 raw=PATH.read_bytes();data=json.loads(raw)
 if data.get('schema')!='original-music-leaf29-catalog-v1':raise ValueError('actual music leaf catalog required')
 for source in data['sources']:
  if hashlib.sha256((ROOT/source['file']).read_bytes()).hexdigest()!=source['sha256']:raise ValueError('actual music leaf source changed')
 source=json.loads((ROOT/data['sources'][0]['file']).read_bytes())
 actual={str(r['id']):r for r in source['snapshot']['music_leaves']['skills']['rows']}
 if len(data['rows'])!=29 or set(data['rows'])!=set(actual):raise ValueError('actual29 music row domain')
 for key,row in data['rows'].items():
  blob=bytes.fromhex(row['raw'])
  if row['raw']!=actual[key]['raw']or hashlib.sha256(blob).hexdigest()!=row['raw_sha256']:raise ValueError('actual music leaf raw identity')
  if(struct.unpack_from('<I',blob)[0],struct.unpack_from('<I',blob,8)[0],struct.unpack_from('<I',blob,0x28)[0])!=(row['id'],row['group'],row['rank']):raise ValueError('actual music leaf ID/group/rank')
  fields={name:struct.unpack_from('<i',blob,offset)[0]for name,offset in
   {'m_nCategory1':0x2c,'m_eLifeDamageType':0x60,'m_nLifeDamageValue':0x64,'m_nSelectHeight':0xe8}.items()}
  fields.update({name:struct.unpack_from('<f',blob,offset)[0]for name,offset in
   {'m_fCastLength':0x5c,'m_fLifeDamageFactor':0x68,'m_fLifeDamageParam':0x6c,'m_fGongLiDamageFactor':0x70,
    'm_fSelectRange':0xd0,'m_fCDLength':0x12c}.items()})
  if row['fields']!=fields:raise ValueError('actual music reflected fields disagree with raw')
  for name,offset in(('Add',0x180),('PreCast',0x188),('Logic',0x190)):
   if row['functions'][name]!='0x0'or struct.unpack_from('<Q',blob,offset)[0]!=0:raise ValueError('music leaf original execution changed')
  if row['buff_ttl_ms']is not None or row['effect_add_buff_ids']or row['healing_formula_recovered']is not False:raise ValueError('unrecovered music gain cannot be claimed')
 indexed=[]
 for group,ids in data['groups'].items():
  if not ids or len(ids)!=len(set(ids)):raise ValueError('actual music group index duplicate')
  for sid in ids:
   if str(sid)not in data['rows']or data['rows'][str(sid)]['group']!=int(group):raise ValueError('actual music group index mismatch')
  indexed.extend(ids)
 if len(indexed)!=29 or len(set(indexed))!=29:raise ValueError('actual music group index incomplete')
 if(any(data['status'][key]is not False for key in('original_gain_activation_recovered','original_gain_ttl_recovered','healing_formula_recovered'))or
    data['status']['onehop_addbuff_ids']):raise ValueError('unrecovered original music execution status')
 return data,hashlib.sha256(raw).hexdigest()

def source_sha():
 data,sha=_load()
 if hashlib.sha256(PATH.read_bytes()).hexdigest()!=sha:raise ValueError('actual music leaf catalog changed')
 for source in data['sources']:
  if hashlib.sha256((ROOT/source['file']).read_bytes()).hexdigest()!=source['sha256']:raise ValueError('actual music leaf source changed')
 return sha

def catalog():source_sha();return copy.deepcopy(_load()[0])
def actual_skill(skill_id):
 if type(skill_id)is not int:raise ValueError('actual music skill ID required')
 source_sha();row=_load()[0]['rows'].get(str(skill_id))
 if row is None:raise ValueError('music group/guessed adjacent ID is not a captured actual skill')
 return copy.deepcopy(row)
def group_rank(group_id,rank):
 """Caller explicitly chooses a rank; never synthesize ID or choose highest."""
 if type(group_id)is not int or type(rank)is not int or rank<=0:raise ValueError('explicit original group/rank required')
 data=catalog();rows=[data['rows'][str(sid)]for sid in data['groups'].get(str(group_id),[])if data['rows'][str(sid)]['rank']==rank]
 if len(rows)!=1:raise ValueError('original music group/rank not captured or ambiguous')
 return copy.deepcopy(rows[0])

def gain_plan(core,song_id):
 """A strict honest plan: original score permission is not effect issuance."""
 from identity_performance import capabilities,original_song
 if song_id not in capabilities(core)['music_ids']:raise ValueError('original music score not actually learned')
 original_song(song_id);data=catalog()
 candidate={1:(3000023,340016),7:(3000043,340022),9:(3000049,340023)}.get(song_id)
 return dict(song_id=song_id,committable=False,sources=[],grants=[],power_delta={},
  candidate_main_group=candidate[0]if candidate else None,candidate_buff_group=candidate[1]if candidate else None,
  candidate_basis='original talent reinforcement decorator targets and real Buff metadata; not an execution edge'if candidate else None,
  actual_main_ranks=[dict(actual_id=sid,rank=data['rows'][str(sid)]['rank'])for sid in data['groups'].get(str(candidate[0]),[])]if candidate else[],
  original_activation_edge_recovered=False,original_buff_ttl_ms=None,healing_formula_recovered=False,
  reason='original_song_effect_activation_and_lifetime_not_recovered',source_sha256=source_sha())
