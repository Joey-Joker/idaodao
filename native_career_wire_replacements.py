"""Source-bound physical rows whose server replacement and collateral passed.

This is independent of selection: INFO/page/group IDs and the committed
profile remain original. Only the actor's physical decorator SYNC may omit
an exact reviewed row. Unknown/unfinished rows remain present.
"""
from pathlib import Path
from functools import lru_cache
import hashlib,json
from native_career_description_overrides import source_report,_sha

ROOT=Path(__file__).resolve().parent
CONTRACT=ROOT/'static/skill_semantics/description_wire_replacement_contract.json'
SCHEMA='production-verified-physical-replacements-v1'

class ReviewedSourceChanged(ValueError):
 """当前实现已变化，旧回归结果不能授权移除客户端的原始诀要。"""

@lru_cache(maxsize=1)
def contract():
 data=json.loads(CONTRACT.read_bytes())
 if(data.get('schema')!=SCHEMA or data.get('native_client_verified')is not False
  or data.get('execution',{}).get('success')is not True
  or data.get('execution',{}).get('source_stable')is not True
  or data['execution'].get('tests_run',0)<=0):
  raise ValueError('Stable actual replacement/collateral test execution required')
 for name,stamp in data['source_sha256'].items():
  path=(ROOT/name).resolve()
  if not path.is_relative_to(ROOT)or not path.is_file():
   raise ValueError('Physical replacement reviewed source changed: '+name)
  if hashlib.sha256(path.read_bytes()).hexdigest()!=stamp:
   raise ReviewedSourceChanged('Physical replacement reviewed source changed: '+name)
 if len(data['rows'])!=len({r['row_id']for r in data['rows']}):
  raise ValueError('Unique source-qualified physical replacement rows required')
 return data

def project(profile):
 original=list(profile.get('deco_ids',()))
 rules=source_report(profile)
 if not rules:return dict(ids=original,removed=[],held=[])
 try:
  publication=contract()
 except ReviewedSourceChanged as error:
  # 仍同步已经核验的原始选择。没有当前替换证明时，不移除任何原始条目。
  return dict(ids=original,removed=[],held=[r['row_id']for r in rules],reason=str(error))
 published={r['row_id']:r for r in publication['rows']}
 removed=[];held=[]
 for rule in rules:
  proof=published.get(rule['row_id'])
  if proof is None:
   held.append(rule['row_id']);continue
  if(proof['rule_sha256']!=_sha(rule)
   or proof['required_owners']!=rule['required_owners']
   or proof['group_id']!=rule['group_id']or proof['career']!=profile['id']):
   raise ValueError('Physical replacement original source/selection changed')
  removed.append(rule['row_id'])
 return dict(ids=[i for i in original if i not in set(removed)],
  removed=removed,held=held)
