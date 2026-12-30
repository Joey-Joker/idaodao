"""Review-only decoded-request projection; never imported by production.

The original172 union(stTargetParam) and ullSelectedTargetID are separate.
Only three source-audited SI_SELF(4),method5,range0 native-predicted requests
may ignore current UI selection for effective targeting. Existing ownership,
shape, producer, scene, resource and receipt checks still apply downstream.
"""
from native_jump import JUMP_IDS,jump_rows,validate_jump
from native_jump_cleanup import STOP,producer_qualified

SELF_IDS=JUMP_IDS|{STOP}


def normalized_request(request,inner,actor,profile):
    result=dict(request)
    sid=result['spell_id']
    if sid not in SELF_IDS:return result
    if sid in JUMP_IDS:row=next(row for row in jump_rows()if row['id']==sid)
    else:
        from native_common_skills import material
        if not producer_qualified(profile):raise ValueError('unqualified original jump cleanup producer')
        row=material()['rows'][STOP]
    selection=row.get('selection',{})
    if(selection.get('identity')!=4 or selection.get('method')!=5 or selection.get('range')!=0):
        raise ValueError('native jump self selection source changed')
    observed=result['selected_target_id']
    if type(observed)is not int or not 0<=observed<2**64:raise ValueError('invalid selected metadata')
    result['selected_target_id']=0
    # This invokes every old shape/actor/direction guard after separating the
    # selected UI metadata. It does not admit RID/position target unions.
    validate_jump(result,inner,actor)
    result['observed_selected_target_id']=observed
    result['effective_target_policy']='source-audited-native-jump-self-only'
    return result
