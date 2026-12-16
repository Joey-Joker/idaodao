"""Source-bound physical wire closure;caller strings never establish readiness.

Knack INFO/page/selected group IDs remain unchanged. The gated actor1B8
projection requires exact retained source and actual replacement/collateral
execution. Unfinished physical rows remain original.
"""
from dataclasses import dataclass
import copy,hashlib,json
from native_career_mechanic_state import profile_fingerprint
from native_career_description_overrides import wire_decorator_filter,source_report

_SEAL=object();POLICY='description-wire-owner-closure-review-v1'
PUBLICATION_ENABLED=True
def _sha(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()

@dataclass(frozen=True)
class Review:
 seal:object;profile_sha256:str;original_ids:tuple;candidate_ids:tuple;required_owners:tuple
 physical_rules:tuple;signature:str

def prepare(profile):
 """Source-bound candidate only. No implemented_owners argument is accepted."""
 result=wire_decorator_filter(profile,implemented_owners=())
 rows=tuple((r['row_id'],r['group_id'],r['source_root'],tuple(r['required_owners']))for r in result['removed'])
 original=tuple(result['original_ids']);candidate=tuple(result['effective_ids']);required=tuple(result['required_owners'])
 stamp=profile_fingerprint(profile);signature=_sha((stamp,original,candidate,required,rows))
 return Review(_SEAL,stamp,original,candidate,required,rows,signature)

def validate(review,profile):
 if type(review)is not Review or review.seal is not _SEAL:raise ValueError('Actual source-bound decorator wire review required')
 expected=prepare(profile)
 if review!=expected:raise ValueError('Decorator wire profile/selection/source changed after review')
 return True

def report(profile):
 p=prepare(profile)
 if PUBLICATION_ENABLED:
  from native_career_wire_replacements import project
  actual=project(profile)
  pending=sorted({owner for row in p.physical_rules if row[0]in actual['held']for owner in row[3]})
  return dict(policy=POLICY,original_ids=list(p.original_ids),candidate_ids=list(p.candidate_ids),
   effective_wire_ids=actual['ids'],published_rows=actual['removed'],held_rows=actual['held'],
   required_owners=list(p.required_owners),publication_enabled=True,ready_to_publish=not actual['held'],
   missing_production_owner_closure=pending,selection_changed=False,native_client_verified=False,
   **({'reason':actual['reason']} if 'reason'in actual else {}))
 return dict(policy=POLICY,original_ids=list(p.original_ids),candidate_ids=list(p.candidate_ids),
   required_owners=list(p.required_owners),publication_enabled=False,ready_to_publish=False,
   missing_production_owner_closure=list(p.required_owners),selection_changed=False,
   reason='Accepted casts,pure callbacks and owner-name strings do not prove complete current replacement/collateral execution',
   physical_rules=[dict(row_id=r[0],group_id=r[1],source_root=r[2],required_owners=list(r[3]))for r in p.physical_rules])

def ids_for_sync(profile):
 """Actor1B8 only;never rewrite the committed profile or Knack INFO."""
 p=prepare(profile);validate(p,profile)
 if PUBLICATION_ENABLED:
  from native_career_wire_replacements import project
  return project(profile)['ids']
 return list(p.original_ids)

def publish_candidate(review,profile):
 validate(review,profile)
 if not PUBLICATION_ENABLED:raise ValueError('Physical decorator wire gate held pending source-qualified production owner closure')
 # The all-row review candidate is diagnostic. Publication may omit only
 # the narrower source-qualified subset whose actual consumers passed.
 from native_career_wire_replacements import project
 return project(profile)['ids']

def source_rules(profile):return copy.deepcopy(source_report(profile))
