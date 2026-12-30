"""Pure source-backed action selection and an opt-in local raw-damage rule.

This is not an implementation of original-server mitigation or full boss AI.
Unknown/combined Logic and implicit phase schedulers fail closed.
"""
from pathlib import Path
from functools import lru_cache
from decimal import Decimal,localcontext
import json,copy

LOCAL_POLICY='offline-original-coeff-linear-outer-inner-v1'
class UnsupportedCombatSource(ValueError):pass

@lru_cache(maxsize=1)
def catalog():
    data=json.loads((Path(__file__).resolve().parent/'minimal_damage_action_plans.json').read_text(encoding='utf-8'))
    if data.get('schema')!='verified-offline-combat-source-plans' or data.get('version')!=1 or data['source'].get('read_only') is not True:
        raise UnsupportedCombatSource('Verified original combat plans required')
    return data

def resolve_damage_source(skill_id,*,data=None):
    """Resolve only direct damage or sole unconditional CastSkill delegation.

    Multi-child combo/area phases are intentionally not executed merely from
    their vector order. Caller can pass a specifically accepted native child.
    """
    data=catalog() if data is None else data;visited=set();path=[]
    while True:
        if type(skill_id) is not int or skill_id in visited:raise UnsupportedCombatSource('Invalid/cyclic damage dependency')
        visited.add(skill_id);path.append(skill_id)
        node=data['nodes'].get(str(skill_id))
        if node is None:raise UnsupportedCombatSource('Original skill dependency unavailable')
        logic=node['functions'].get('LogicFunc')
        direct=node['fields']['m_eLifeDamageType']!=0 and any(node['fields'][key] for key in (
            'm_nLifeDamageValue','m_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor'))
        if logic:
            frames=logic.get('frames',[])
            if direct or logic.get('errors') or len(frames)!=1 or frames[0]['conditions'] or len(frames[0]['operations'])!=1:
                raise UnsupportedCombatSource('Combined/conditional original combat Logic requires an interpreter')
            op=frames[0]['operations'][0];args={x['offset']:x.get('value') for x in op['operands']}
            child=args.get(40)
            if op['function']!='CastSkill' or args.get(8)!='EventSource' or args.get(24)!='EventTarget' or not isinstance(child,str) or not child.isdecimal():
                raise UnsupportedCombatSource('Unsupported original combat operation')
            skill_id=int(child);continue
        if not direct:raise UnsupportedCombatSource('No direct damage; original combo/phase selection required')
        return copy.deepcopy(dict(request_skill=path[0],damage_skill=skill_id,path=path,fields=dict(node['fields']),
          entrance_selection=data['nodes'][str(path[0])]['selection'],damage_selection=node['selection'],
          behavior_id=node['behavior_id'],status_predicates=data['nodes'][str(path[0])]['functions'].get('NeedsStatusFunc'),
          source_sha256=data['source']['sha256']))

def local_raw_damage(plan,*,external_attack,internal_attack,gongli=0,policy):
    """Opt-in unmitigated local rule using original per-skill coefficients.

    external/internal are mean attack values chosen by owning gameplay. This
    association is a declared reconstruction; no authoritative formula claim.
    Do NOT silently use this as official damage or apply it before cast/range/
    target/cooldown ownership and retransmission checks succeed.
    """
    if policy!=LOCAL_POLICY:raise UnsupportedCombatSource('Explicit supported local damage policy required')
    def number(value):
        if type(value) not in (int,str,Decimal):raise ValueError('Exact finite attack value required')
        value=Decimal(value)
        if not value.is_finite() or not 0<=value<=2**31-1:raise ValueError('Attack value bounds')
        return value
    outer,inner,score=map(number,(external_attack,internal_attack,gongli));f=plan['fields']
    with localcontext() as context:
        context.prec=40
        value=Decimal(str(f['m_nLifeDamageValue']))+Decimal(str(f['m_fLifeDamageFactor']))*outer+Decimal(str(f['m_fLifeDamageParam']))*inner+Decimal(str(f['m_fGongLiDamageFactor']))*score
        result=max(0,int(value))
    if result>=2**31:raise ValueError('Damage exceeds native signed integer')
    return result
