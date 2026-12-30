"""Uninstalled exact HS directional aliases;no Newbie grant or production IO.

The three missing NeedNotLearn roots are qualified by the existing intrinsic
HS-forward anchor plus full original fields/callback parity,not invented as
Newbie skills. Motion reuses the explicitly offline300cm roll policy.
"""
from contextlib import contextmanager,ExitStack
from unittest.mock import patch
import copy,hashlib,math,struct
from skill_protocol import decode_cast_request

HS={1107001:(11060,math.pi,1107006),1107002:(11061,0.,1107005),
    1107003:(11062,math.pi/2,1107007),1107004:(11063,-math.pi/2,1107008)}
MISSING=frozenset((1107001,1107003,1107004))
POLICY='review-only-source-qualified-hs-direction-intrinsics-v1'


def _functions(row):
    return{k:[dict(conditions=[(op['operation_name'],[a['value']for a in op['arguments']])for op in frame['conditions']],
        operations=[(op['operation_name'],[a['value']for a in op['arguments']])for op in frame['operations']])
        for frame in v.get('frames',[])]for k,v in row['functions'].items()}


def originals(profile,common):
    if 1107002 not in profile.get('_offline_learning',{}).get('intrinsic_ids',()):
        raise ValueError('Original HS-forward intrinsic anchor missing')
    rows=common.material()['rows'];out={}
    for sid,(behavior,offset,peer)in HS.items():
        row=rows[sid];raw=bytes.fromhex(row['raw_hex']);selection=row['selection']
        if(len(raw)!=0x238 or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']
            or list(struct.unpack_from('<32I',raw))!=row['words']or row['words'][0]!=sid
            or row['group_at8']!=sid or row['byte_at28']!=1 or row['behaviorID']!=behavior
            or row['words'][15]!=256 or selection['identity']!=4 or selection['method']!=2
            or selection['range']!=0 or row['costMP']!=0 or row['cdLength']!=0
            or _functions(row)!=_functions(rows[peer])):raise ValueError('Original HS direction source changed')
        out[sid]=row
    return out


def augment(profile,base,common):
    out=copy.deepcopy(base)
    try:rows=originals(profile,common)
    except (ValueError,KeyError):return out
    for sid in MISSING:
        out['rows'][sid]=dict(copy.deepcopy(rows[sid]),common_source=True)
        out['entries'][sid]=dict(career=profile['id'],name=str(sid),mode='variant',xp=False,common=True,
            intrinsic=True,policy=POLICY,permission_source='original-NeedNotLearn-direction-family-anchor1107002')
    return out


def effective_request(request,inner,actor,profile,common):
    """Separate proposal only;HS union3 carries no RID while UI selection can."""
    out=dict(request);sid=out['spell_id']
    if sid not in HS:return out
    originals(profile,common)
    if(int.from_bytes(inner[16:24],'big')!=actor or out['sequence_id']!=0 or out['target_type']!=3
        or out['target_raw']or out['interact_positions']or not math.isfinite(out['caster_direction'])):
        raise ValueError('Unproved HS directional self request shape')
    out['observed_selected_target_id']=out['selected_target_id'];out['selected_target_id']=0
    return out


@contextmanager
def installed(actor,profile):
    import native_common_skills as common
    import native_entry_motion as motion
    original=common.common_entry_resources
    def decode(inner):
        request=decode_cast_request(inner)
        try:return effective_request(request,inner,actor,profile,common)
        except ValueError:return request
    with ExitStack()as stack:
        stack.enter_context(patch('native_common_skills.common_entry_resources',side_effect=lambda p:augment(p,original(p),common)))
        stack.enter_context(patch.dict(motion.ROLLS,{sid:HS[sid][:2]for sid in MISSING}))
        for module in('native_gameplay','native_dungeon_runtime','native_world_mob_runtime'):
            stack.enter_context(patch(module+'.decode_cast_request',side_effect=decode))
        yield
