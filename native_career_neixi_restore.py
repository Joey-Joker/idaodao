"""Exact description-owned Neixi restores, composed into the existing Cast plan.

Original roll/Chuanfeng material binds Neixi to Mana, whose original MatchRes
cache is the same DA3 Power1 pair.240/120 are the current root descriptions;
the original server gain callback was not captured. No process/network IO,
native calls,timer or Store;the existing cached original material is checked.
"""
from dataclasses import replace
import json
from native_career_mechanic_state import MechanicPlan

POLICY='current-description-two-cast-neixi-original-Mana-power1-v1'
SOURCES={(1,16111001):240,(1,16130001):240,(1,16130002):240,(3,13106001):120}


def _original(profile,root):
    rows=[r for r in profile.get('resources',{}).get('rows',())if r.get('id')==root]
    if len(rows)!=1:raise ValueError('Unique canonical Neixi original row required')
    row=profile.get('_career_enhancement',{}).get('original_rows',{}).get(str(root),rows[0])
    for _ in range(3):
        old=row.get('_knack_semantics',{}).get('original_row')
        if old is None:break
        row=old
    if row.get('id')!=root or row.get('costMP')!=0 or row.get('functions'):
        raise ValueError('Neixi original canonical cost/callback source drift;local completion must be reviewed')
    # This source is already cached by the original Entry enhancement loader.
    # Newly captured original callbacks invalidate this local completion even
    # when the added callback would clamp its gain at the current maximum.
    # Selected decorators do not alter this original325 material registry.
    from native_career_enhancements import resources
    if str(root)in resources()['definitions']:
        raise ValueError('Neixi original callback newly captured;disable local restore before replaying it')
    return row


def apply(event,profile,state,context,plan):
    key=(profile.get('id'),context.get('root'))
    if (event!='cast'or key not in SOURCES or profile.get('_description_semantics_enabled')is not True
        or plan is None):return plan
    if type(plan)is not MechanicPlan:raise ValueError('Actual detached career MechanicPlan required')
    plan.validate(profile,state,context)
    root=key[1]
    if root not in profile.get('skills',())or plan.career!=key[0]:raise ValueError('Actual learned Neixi source Cast required')
    requests=[a for a in plan.actions if a.get('kind')=='resource_restore']
    if not requests:return plan
    wanted=dict(kind='resource_restore',resource='neixi',amount=SOURCES[key],native_mapping_required=True,source_root=root)
    if key[0]==1:wanted['maximum_clamp_required']=True
    if requests!=[wanted]or plan.duplicate:raise ValueError('Exact current source restore request/once required')
    _original(profile,root)
    if tuple(context.get('scope',()))!=plan.scope or len(plan.scope)!=4:
        raise ValueError('Current original Neixi scope required')
    hp=context['powers'].get(0);pair=context['powers'].get(1)
    if type(hp)not in(tuple,list)or len(hp)!=2 or hp[0]<=0:raise ValueError('Alive owned Cast required for Neixi restore')
    if(type(pair)not in(tuple,list)or len(pair)!=2 or any(type(v)is not int for v in pair)
        or not 0<=pair[0]<=pair[1]<2**31):raise ValueError('Exact original Mana/Neixi current+maximum required')
    original=context.get('_career_original_powers_before',{}).get(1)
    if(type(original)not in(tuple,list)or len(original)!=2 or any(type(v)is not int for v in original)
        or not 0<=original[0]<=original[1]<2**31 or original[1]!=pair[1]):
        raise ValueError('Actual pre-legacy Mana/Neixi snapshot required')
    if pair[0]>original[0]:raise ValueError('Original fee/callback already gained Mana;local restore cannot duplicate it')
    if 1 in plan.power_changes():raise ValueError('Another mechanic already owns this Cast Mana transition')
    changes=plan.power_changes();after=(min(pair[1],pair[0]+SOURCES[key]),pair[1])
    if after!=tuple(pair):changes[1]=after
    actions=[a for a in plan.actions if a is not None and a.get('kind')!='resource_restore']
    return replace(plan,changes=tuple((i,*p)for i,p in sorted(changes.items())),
        actions_blob=json.dumps(actions,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False),
        handled=tuple(sorted(set(plan.handled)|{'neixi.original_Mana_pair.restore_quote'})))
