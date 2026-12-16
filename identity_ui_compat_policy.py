"""Pure decisions only for proposed original-UI compatibility; no process access."""
import json
from pathlib import Path
from identity_performance_atlas import atlas
from identity_vitality_items import Catalog
HERE=Path(__file__).resolve().parent/'static/identity'
ATLAS_CALLER_RETURN=0x2f08488
CONDITION_CALLER_RETURN=0x1e167da
LOADBUFFER_EXECUTE_STRING_RETURN=0x21080cd
EXEMPT_CONDITION_TYPES=frozenset((14,54,56))


def medicine_source_replacement(item_id,source,*,compiler_return,verified_item_scope=False,catalog=None):
 """Exact original bytes only, scoped to an already verified Item UseCondition.

 Identifying the current item/source context at a stable native outer call is
 still a deployment prerequisite. A global loadbuffer source match alone is
 deliberately insufficient, even if the same text happens to be used elsewhere.
 """
 if verified_item_scope is not True or compiler_return!=LOADBUFFER_EXECUTE_STRING_RETURN or type(source)is not bytes:return None
 if type(item_id)is not int:return None
 try:row=(catalog or Catalog()).row(item_id)
 except ValueError:return None
 if source!=row['use_condition'].encode('utf-8'):return None
 return b'return ActorCanAddVitality()'


def atlas_condition_override(atlas_id,condition_id,condition_param,condition_type,*,atlas_caller_return,condition_caller_return,current_map_id,resource_pairs,condition_rows=None):
 """Return True only for allowed leaf conditions; None means native result.

 This never overrides1E16050's string return or aggregate bool output. A future
 owner hook must maintain a same-thread nested scope from the exact Atlas caller
 and apply this decision only to1F0BD50's AL result after native evaluation.
 """
 if atlas_caller_return!=ATLAS_CALLER_RETURN or condition_caller_return!=CONDITION_CALLER_RETURN:return None
 if any(type(v)is not int for v in(atlas_id,condition_id,condition_param,condition_type,current_map_id)):return None
 try:row=atlas(atlas_id)
 except ValueError:return None
 original=tuple((r['id'],r['param'])for r in row['conditions'])
 if type(resource_pairs)not in(list,tuple)or len(resource_pairs)!=4 or any(type(v)not in(list,tuple)or len(v)!=2 or any(type(x)is not int for x in v)for v in resource_pairs):return None
 if tuple(tuple(v)for v in resource_pairs)!=original or (condition_id,condition_param)not in original or current_map_id!=row['map_id']:return None
 if condition_type not in EXEMPT_CONDITION_TYPES:return None
 if condition_rows is None:
  capture=json.loads((HERE/'activity_resources_20261101_084232.json').read_text(encoding='utf-8'))
  condition_rows=capture['snapshot']['atlas_conditions']['rows']
 actual=next((r for r in condition_rows if r['id']==condition_id),None)
 if actual is None or actual['condition_type']!=condition_type:return None
 if condition_type in(54,56)and actual['parameters'][0]!=current_map_id:return None
 return True
