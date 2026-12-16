"""Actual final-profile display projection of original Changsheng balance.

Original first-five coefficient columns are identical. Original growth already
converts their exact unsplit total once. Keep six source values and original
ratings basis;only integer primary display/cache fields are projected. No
second fight recomputation,Store writer,source mutation or permission grant.
"""
import copy,hashlib,json
from decimal import Decimal
from native_changsheng_mechanics import PASSIVE,balanced_primary

KEY='_changsheng_primary_balance';POLICY='LOCAL first-five exact mean;integer display truncation;original fight and rating basis unchanged'
def _json(value):
 if isinstance(value,Decimal):return {'original_decimal':str(value)}
 raise TypeError('Unsupported balanced source proof value')
def _digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),default=_json).encode()).hexdigest()
def columns():
 from native_shenbing_profile import resources,PRIMES
 _,_,_,table,_,careers=resources();career=careers[12]
 if career!='AC_CHANGSHENG':raise ValueError('Original Changsheng career coefficient identity changed')
 values=table['coefficients_by_career'][career];first=values[PRIMES[0]]
 if not first or any(values[name]!=first for name in PRIMES[:5]):raise ValueError('Original first-five Changsheng columns no longer identical')
 return dict(career=career,primary_names=list(PRIMES[:5]),coefficients=copy.deepcopy(first),sha256=_digest([values[n]for n in PRIMES[:5]]))
def enabled(profile):return(profile.get('id')==12 and profile.get('_description_semantics_enabled')is True and PASSIVE in profile.get('skills',()))
def project(profile):
 if not enabled(profile):return profile
 if profile.get('_growth_composed')is not True:raise ValueError('Final actual growth-composed source profile required')
 if KEY in profile:
  verify(profile);return profile
 source=copy.deepcopy(profile['primary']);cache=copy.deepcopy(profile['primary_cache'])
 if len(cache)!=8 or cache[:6]!=source:raise ValueError('Original six primary source/cache fields differ')
 mean=balanced_primary(source);out=copy.deepcopy(profile);display=[int(v)for v in mean]
 out['primary']=display;out['primary_cache']=[*display,*cache[6:]]
 out[KEY]=dict(source_primary=source,source_primary_cache=cache,exact_balanced=mean,display_primary=display,
  coefficient_sha256=columns()['sha256'],fight_sha256=_digest(profile['fight']),powers_sha256=_digest(profile['powers']),
  ratings_basis_sha256=_digest(profile.get('_rating_basis')),policy=POLICY,recompute_fight=False)
 return out

def verify(profile):
 if '_title_primary'in profile:
  from native_title_attributes import primary_base
  profile=dict(profile,**primary_base(profile))
 if not enabled(profile)or profile.get('_growth_composed')is not True:raise ValueError('Actual learned Changsheng balanced profile required')
 proof=profile.get(KEY)
 if type(proof)is not dict or proof.get('policy')!=POLICY:raise ValueError('Actual balanced profile composition receipt missing')
 source=proof['source_primary'];cache=proof['source_primary_cache'];mean=balanced_primary(source);display=[int(v)for v in mean]
 if(cache[:6]!=source or len(cache)!=8 or proof['exact_balanced']!=mean or proof['display_primary']!=display
  or profile['primary']!=display or profile['primary_cache']!=[*display,*cache[6:]]
  or proof['coefficient_sha256']!=columns()['sha256']or proof['fight_sha256']!=_digest(profile['fight'])
  or proof['powers_sha256']!=_digest(profile['powers'])or proof['ratings_basis_sha256']!=_digest(profile.get('_rating_basis'))
  or proof.get('recompute_fight')is not False):raise ValueError('Actual balanced source/display/combat/rating projection changed')
 return proof

def facts(e,context):
 if not enabled(e.profile)or KEY not in e.profile:return context
 proof=verify(e.profile);out=copy.deepcopy(context);out['primary_attributes']=copy.deepcopy(proof['source_primary'])
 out.setdefault('fact_origins',{})['primary_attributes']='actual final original growth composition unsplit six source fields;balanced display receipt verified'
 return out

def claim(e,action,context):
 if action.get('kind')!='primary_balance':return False
 if not enabled(e.profile)or KEY not in e.profile:return False
 proof=verify(e.profile)
 if(action.get('target')!=e.actor or action.get('source_root')not in(0,PASSIVE)
  or action.get('source_values')!=proof['source_primary']or action.get('values')!=proof['exact_balanced']
  or context.get('primary_attributes')!=proof['source_primary']or tuple(context['scope'])!=e.scope
  or action.get('recompute_fight')is not False or action.get('do_not_write_source_primary')is not True
  or action.get('original_equal_conversion_columns')is not True):raise ValueError('Actual self display-only balance action/source mismatch')
 # Already materialized by this actual composed profile;Tick may persist its
 # dedupe counter in its original Store but grants no second stat operation.
 return True
