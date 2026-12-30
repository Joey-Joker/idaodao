"""Normalize actual Buff Persist and exact original aftersound branches only."""
from pathlib import Path
import sys,json,hashlib,struct
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path.insert(0,str(CORE));sys.path.insert(0,str(HERE))
from music_build_runtime_resources import compact
SOURCE=HERE/'activity_resources_20261101_142136.json'
PRIOR=HERE/'skill_effects.json'

def main():
 source_raw=SOURCE.read_bytes();doc=json.loads(source_raw);snapshot=doc['snapshot']['life_skill_effects']
 if not doc['read_only']or doc['method']!='ReadProcessMemory'or snapshot['missing_buff_groups']or snapshot['missing_buff_ids']or snapshot['expression_errors']or snapshot['skills']['expression_errors']:raise ValueError('original music effect capture incomplete')
 rows={};groups={}
 for row in snapshot['buff_rows']:
  if row['id']==100015:continue # Hunter-owned scope, never interpreted here.
  raw=bytes.fromhex(row['raw']);bid=row['id'];group,level=struct.unpack_from('<ii',raw,0x70)
  if len(raw)!=0xc0 or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']or struct.unpack_from('<I',raw)[0]!=bid or(group,level)!=(row['group'],row['level']):raise ValueError('original music Buff key/hash/group mismatch')
  functions={key:compact(fn)for key,fn in row['functions'].items()}
  rows[str(bid)]=dict(id=bid,group=group,level=level,name=row['name'],description=row['description'],
    raw=row['raw'],raw_sha256=row['raw_sha256'],functions=functions)
  groups.setdefault(str(group),[]).append(bid)
 for key in groups:groups[key].sort()
 prior=json.loads(PRIOR.read_bytes());old_path=Path(prior['source']['path']);old_raw=old_path.read_bytes()
 if hashlib.sha256(old_raw).hexdigest()!=prior['source']['sha256']:raise ValueError('original2140000 parent source changed')
 parent=prior['skills']['2140000']['active_functions']['Logic'];routes=[]
 child_rows={r['id']:r for r in snapshot['skills']['rows']}
 for index,frame in enumerate(compact(parent)):
  conditions=frame['conditions'];operations=frame['operations']
  if len(conditions)!=1 or conditions[0]['name']!='IsHaveBuff'or len(operations)!=1 or operations[0]['name']!='CastSkill':raise ValueError('unhandled original aftersound parent')
  args=conditions[0]['arguments'];call=operations[0]['arguments']
  if args[:2]!=['EventSource','Group']or args[3:]!=['Stack','1','Source','Self','>=','0','True']or call[:2]!=['EventSource','EventSource']or call[3:]!=['0','0']:raise ValueError('unhandled original aftersound scope')
  group=int(args[2]);child=int(call[2]);raw_child=bytes.fromhex(child_rows[child]['raw'])
  if len(raw_child)!=0x1a4 or hashlib.sha256(raw_child).hexdigest()!=child_rows[child]['raw_sha256']or struct.unpack_from('<I',raw_child)[0]!=child:raise ValueError('original music child raw changed')
  bindings=[]
  for ci,cf in enumerate(compact(child_rows[child]['functions']['Logic'])):
   cond,ops=cf['conditions'],cf['operations']
   if len(cond)!=1 or cond[0]['name']!='IsHaveBuff'or len(ops)!=1 or ops[0]['name']!='CastSkill':raise ValueError('unhandled original aftersound child')
   ca=cond[0]['arguments'];oa=ops[0]['arguments']
   if ca[:2]!=['EventSource','ID']or ca[3:]!=['Stack','1','Source','All','>=','0','True']or oa[:2]!=['EventSource','EventSource']or oa[3:]!=['0','0']:raise ValueError('unhandled original leaf scope')
   buff_id=int(ca[2]);leaf=int(oa[2])
   if rows[str(buff_id)]['group']!=group:raise ValueError('original child branch not in parent group')
   bindings.append(dict(actual_buff_id=buff_id,leaf_skill_literal=leaf,child_frame=ci,call_arguments=oa))
  routes.append(dict(group=group,parent_skill=2140000,parent_frame=index,child_skill_literal=child,bindings=bindings))
 skills={}
 for sid,row in child_rows.items():
  raw=bytes.fromhex(row['raw'])
  if hashlib.sha256(raw).hexdigest()!=row['raw_sha256']:raise ValueError('original music skill raw changed')
  skills[str(sid)]=dict(id=sid,group=row['group_at8'],rank=row['rank'],raw=row['raw'],raw_sha256=row['raw_sha256'],functions={k:compact(v)for k,v in row.get('functions',{}).items()})
 out=dict(schema='original-music-benefit-persist-and-aftersound-v1',
  sources=[dict(file=str(SOURCE.relative_to(CORE)),sha256=hashlib.sha256(source_raw).hexdigest()),
           dict(file=str(PRIOR.relative_to(CORE)),sha256=hashlib.sha256(PRIOR.read_bytes()).hexdigest()),
           dict(file=str(old_path.relative_to(CORE)),sha256=prior['source']['sha256']),
           dict(file='static/shenbing/fight_property_map.json',sha256=hashlib.sha256((HERE.parent/'shenbing/fight_property_map.json').read_bytes()).hexdigest())],
  capture=dict(session=doc['session'],actor=doc['actor'],map_id=doc['request']['map_id'],exe_sha256=doc['exe_sha256']),
  buffs=rows,groups=groups,skills=skills,aftersound_routes=routes,
  missing_leaf_skill_literals=sorted({r['leaf_skill_literal']for route in routes for r in route['bindings']}),
  scope='Only actual Buff Persist flats and exact existing conditional routes. No guessed tick/target/lifetime/song/rank activation.',
  posture_2149101=dict(genders=['SEX_FEMALE','SEX_LOLI'],buff_id=340088,lifetime_ms=10000,
   proof=skills['2149101']['functions']['PreCast'],automatic_song_start_authorized=False),
  gaps=['song main effect cast/activation','server effect durations','stronger Buff choice through native decorators',
        'range/party target policy outside solo','HP/inner-breath tick logic','aftersound terminal effects'])
 (HERE/'music_effect_resources.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
 print('music Buff rows',len(rows),'groups',len(groups),'routes',len(routes),'unresolved leaves',out['missing_leaf_skill_literals'])
if __name__=='__main__':main()
