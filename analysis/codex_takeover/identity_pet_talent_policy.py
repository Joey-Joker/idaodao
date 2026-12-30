"""INACTIVE local-rule candidates for exact original pet talents31/59.

No paid gate, host import, state mutation or rewards. Every quote requires an
explicit candidate policy. Original server probability composition and follow
RNG are not recovered; source values/labels are preserved separately.
"""
import copy,hashlib,re
from pathlib import Path
from identity_catalog import IdentityCatalog

NEW_ADD_PP='candidate-local-new-child-add-percentage-points-v1'
NEW_RELATIVE='candidate-local-new-child-relative-percent-v1'
FOLLOW_CHANCE='candidate-local-follow-cost-probability-per-original-tick-v1'
SOURCES={
 'resource_tables/Anonymous.IdentityTalentTable_1575789174.xml':'645baebf6ec23f5bbb3aaea7a23232abaaffae67b3defa87e57be736ce1a16ee',
 'resource_tables/Anonymous.IdentityAttrTable_1671528709.xml':'dd705d4d3bd7861fae8ec9d23a89f5baf07545054226f1fefd709429504c5b15',
 'resource_tables/compiler_1227730.xml':'0794348e3696e100abe2ccc01925848c8c1220a9cbc5335d4bdcba6df64ef9fc',
 'attr_effect_enum.json':'f46ba7b3a73008ee06d6085639ac3207e34467c465b1f8b7efc714e9f638948b',
}
KINDS={27:('ITAE_PROPATATION_NEW_RATE',31,(3,6,10),(6087,6088,6089)),
       43:('ITAE_FOLLOW_COST_RATE',59,(90,80,70,60,50),(6139,6140,6141,6142,6143))}


def _int(value,lo,hi,label):
    if type(value)is not int or not lo<=value<=hi:raise ValueError(label)
    return value


def verify_sources():
    base=Path(__file__).resolve().parent/'static/identity'
    for path,expected in SOURCES.items():
        if hashlib.sha256((base/path).read_bytes()).hexdigest()!=expected:raise ValueError('original pet talent source changed: '+path)
    return copy.deepcopy(SOURCES)


def original(talent_id,level,*,catalog=None):
    """Read exact original rank; level0 has C63 zero, never a fake100."""
    verify_sources();_int(talent_id,1,255,'talent ID');c=catalog or IdentityCatalog()
    if talent_id not in KINDS:raise ValueError('only original pet27/43 in this candidate')
    kind,index,values,ids=KINDS[talent_id];_int(level,0,len(values),'original talent rank')
    rule=c.attribute_rules[kind]
    if c.attribute_indices[kind]!=index or rule.get('enCalType','IACT_ADD')!='IACT_ADD' or (int(rule['iLowerBound']),int(rule['iUpperBound']))!=(0,100):raise ValueError('original C63 index/rule changed')
    info=dict(talent_id=talent_id,level=level,attribute_type=kind,c63_index=index,c63_value=0,
              original_row_id=None,original=None,source_sha256=SOURCES['resource_tables/Anonymous.IdentityTalentTable_1575789174.xml'])
    if level:
        row=c.talent(7,talent_id,level)
        if row.get('m_bIsValid')not in('1','TRUE')or int(row['iID'])!=ids[level-1]or row.get('enAttrEffect1')!=kind or int(row.get('iAttrEffect1Param1',0))!=values[level-1]:raise ValueError('exact original pet talent row changed')
        info.update(c63_value=values[level-1],original_row_id=ids[level-1],original=copy.deepcopy(row))
    return info


def require_original_effect(effect,*,catalog=None):
    if type(effect)is not dict or type(effect.get('original'))is not dict:raise ValueError('original pet talent effect required')
    row=effect['original']
    try:tid=int(row['iTalentID']);lv=int(row['iTalentLevel'])
    except(KeyError,TypeError,ValueError)as exc:raise ValueError('pet talent source key')from exc
    info=original(tid,lv,catalog=catalog)
    if row!=info['original']or effect.get('type')!=info['attribute_type']:raise ValueError('effect differs from original pet talent')
    return info


def new_child_probability(base_percent,level,*,policy,has_new_species=True):
    """Integer basis points keep relative20*1.03=20.6% without rounding away."""
    _int(base_percent,0,100,'original new-child percentage');info=original(27,level)
    if type(has_new_species)is not bool:raise ValueError('original new-species presence required')
    if policy==NEW_ADD_PP:basis_points=min(10000,(base_percent+info['c63_value'])*100)
    elif policy==NEW_RELATIVE:basis_points=min(10000,base_percent*(100+info['c63_value']))
    else:raise ValueError('explicit reviewed new-child candidate policy required')
    if not has_new_species:basis_points=0
    return dict(policy=policy,basis_points=basis_points,denominator=10000,source=info,
                original_formula_recovered=False,activated=False)


def new_child_roll(base_percent,level,roll,*,policy,has_new_species=True):
    _int(roll,0,9999,'server basis-point roll')
    q=new_child_probability(base_percent,level,policy=policy,has_new_species=has_new_species)
    return dict(q,roll=roll,is_new=roll<q['basis_points'])


def follow_tick(level,*,policy,ticket,tick_at,base_cost=5):
    """One original tick, deterministic Bernoulli candidate; not5*rate floor.

    Caller MUST persist/reuse the decision's ticket/rank for a pending tick and
    transact its cost with follow state. This pure candidate does not do that.
    """
    if policy!=FOLLOW_CHANCE:raise ValueError('explicit reviewed follow candidate policy required')
    _int(tick_at,0,2**31-1,'original tick epoch');_int(base_cost,1,2**31-1,'original pet vitality cost')
    if type(ticket)is not str or re.fullmatch(r'(?:id_)?[0-9a-f]{32,64}',ticket)is None:raise ValueError('frozen server follow ticket required')
    info=original(43,level)
    # Original unlearned C63[59] is zero. The LOCAL no-talent neutral policy
    # preserves existing full cost; it does not transmit a fabricated C63=100.
    chance=info['c63_value']if level else 100
    seed=ticket+':follow-cost:'+str(tick_at)
    roll=int.from_bytes(hashlib.sha256(seed.encode('ascii')).digest(),'big')%100
    cost=base_cost if roll<chance else 0
    return dict(policy=policy,ticket=ticket,tick_at=tick_at,source=info,roll=roll,chance_percent=chance,
                base_cost=base_cost,cost=cost,original_formula_recovered=False,activated=False)
