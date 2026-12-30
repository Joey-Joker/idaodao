"""Freeze only existing original references, without deriving numeric IDs."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path.insert(0,str(CORE))

def main():
 effects_path=HERE/'music_effect_resources.json';deco_path=HERE/'deco_resources.json'
 effects=json.loads(effects_path.read_bytes());decos=json.loads(deco_path.read_bytes());origins={}
 def add(literal,origin):origins.setdefault(str(literal),[]).append(origin)
 for route in effects['aftersound_routes']:
  for binding in route['bindings']:
   add(binding['leaf_skill_literal'],dict(kind='exact_CastSkill_operand',source=effects['sources'][0],
    parent_skill_id=route['child_skill_literal'],parent_frame=binding['child_frame'],
    actual_buff_id_condition=binding['actual_buff_id'],arguments=binding['call_arguments']))
 for key,row in decos['definitions'].items():
  if not key.startswith(('2510101','2510107','2510109')):continue
  for target in row['level_group_ids']:
   if not target.isdecimal():raise ValueError('nonliteral original music decorator target')
   add(int(target),dict(kind='original_SkillDeco_level_group_literal',
    source=dict(file=str(deco_path.relative_to(CORE)),sha256=hashlib.sha256(deco_path.read_bytes()).hexdigest()),
    physical_deco_id=row['id'],deco_group_id=row['group_id'],target_text=target,
    fields=row['field_names'],records=[r for r in decos['records']if r['id']==row['id']],
    actual_skill_id_or_rank_proven=False))
 literals=sorted(map(int,origins))
 if literals!=[3000011,3000018,3000023,3000043,3000049,3000073,3000074,3000083,3000084,3000085,3000086,3000095,3000096,3001030,3001031]:raise ValueError('new music literal requires separate scope review')
 # Reuse all four complete rows from142136; do not request them again.
 reuse=[dict(id=int(key),group=row['group'],rank=row['rank'],raw_sha256=row['raw_sha256'],
    source=effects['sources'][0])for key,row in effects['skills'].items()]
 output=dict(schema='original-music-frozen-leaf-request-v1',requested_literals=literals,
   provenance=origins,reuse_complete_rows=reuse,
   missing_in_checked_captures=['skill_resources_20261101_074707.json','activity_resources_20261101_140026.json','activity_resources_20261101_142136.json'],
   meaning='Request exact original literals; preserve literal_match/group_match and every actual row/rank. Never infer actual IDs or choose highest rank.',
   sources=[dict(file=str(effects_path.relative_to(CORE)),sha256=hashlib.sha256(effects_path.read_bytes()).hexdigest()),
            dict(file=str(deco_path.relative_to(CORE)),sha256=hashlib.sha256(deco_path.read_bytes()).hexdigest())])
 (HERE/'music_leaf_request.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf8')
 print('frozen',tuple(literals),'reuse',sorted(int(k)for k in effects['skills']))
if __name__=='__main__':main()
