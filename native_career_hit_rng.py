"""Feature-specific local procs from the actual phase's staged original RNG.

Only a positive authenticated PrimaryHit can draw. One feature receipt per
logical phase is shared across its actual target set. State and RNG advance
only with the enclosing original Store transaction; retries clone the same
original stream. Native level-dependent absorption probability is missing.
"""
import hashlib,math
from native_career_state_patch import _freeze
from native_career_mechanic_state import profile_fingerprint

NS='career_hit_rng'
POLICY='LOCAL20percent one Mingyu layer;independent Huasha Qisha proc;actual positive primary only'


def _hash(value):return hashlib.sha256(repr(_freeze(value)).encode()).hexdigest()


def facts(p,primary):
    e=p.controller;c=p.facts
    if e.profile['id']!=9 or primary is None or primary['damage']<=0:return {}
    if (not any(row is p.issued for row in e.issued.values())or e.generation!=p.generation
        or tuple(primary['expected_hp'])!=tuple(c['target_powers'][0])):
        raise ValueError('Actual positive primary RNG source changed')
    features=[]
    if (c['root']==20002001 and 20009020 in e.profile.get('_knack_deco_groups',())
        and c.get('target_is_boss')is True):features.append('huasha.qisha')
    if c['root']==20007001:features.append('shuyu.longzhu')
    if 20010001 in e.profile.get('skills',()):features.append('mingyu.absorb')
    events={};ledger=p.builder.state.setdefault('status',{}).setdefault(NS,{})
    for feature in features:
        key=_hash((p.scope,c['root'],c['flow'],c['generation'],c['ordinal'],feature,profile_fingerprint(e.profile)))
        row=ledger.get(key)
        if row is None:
            before=_hash(p.rng.getstate());roll=p.rng.random()
            if type(roll)not in(int,float)or not math.isfinite(roll)or not 0<=roll<1:raise ValueError('Original staged RNG draw outside unit interval')
            row=dict(verified=True,roll=roll,token=key,policy=POLICY,feature=feature,
                original_rng_before=before,original_rng_after=_hash(p.rng.getstate()),
                primary_sha256=_hash(primary),target=c['target'],target_generation=c['target_generation'])
            ledger[key]=row
        if row.get('feature')!=feature or row.get('policy')!=POLICY or row.get('token')!=key:raise ValueError('Feature-specific primary RNG receipt corrupted')
        events[feature]=dict(row)
    while len(ledger)>256:ledger.pop(next(iter(ledger)))
    return dict(local_rng_events=events,absorption_policy='local20percent_one_layer',
        local_rng_policy=POLICY)
