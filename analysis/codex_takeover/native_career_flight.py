"""Original four-stage 我意凌云 branches, scoped to the learned career book."""
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,os,struct

INDEX='static/movement/career_flight_source_index_20261104.json'
INDEX_SHA='8126ff37024ada89f1bcfc95a48c3f5324c45532b2153d80c02694454b507871'
BOOK_CAPTURE='static/movement/0533abcae3f145b3a6918a1908ba74e2_special_jump_career_skills.json'
BOOK_CAPTURE_SHA='27b92b6c1827f58b08552383b8fdd320d8525ccd926b4952099ab2c9082de39c'
HOP_CAPTURE='static/movement/0533abcae3f145b3a6918a1908ba74e2_observed_air_control_source.json'
HOP_SHA='7f0a93811a8d3ec3a3df843fb80ad4011f9cc27a44099f2e9555cdc8dcb2421d'
HOP=1115101
HOP_BODY=1115102
HERE=Path(__file__).resolve().parent
POLICY='original-career-flight-four-stages-v1'


def _read(path,stamp):
    raw=(HERE/path).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=stamp:
        raise ValueError('Original career flight source changed: '+path)
    return json.loads(raw)


@lru_cache(maxsize=1)
def source_index():
    return _read(INDEX,INDEX_SHA)


@lru_cache(maxsize=14)
def resources(career):
    record=source_index()['careers'][str(career)]
    source=_read(record['source']['path'],record['source']['sha256'])
    active=source['active']
    if not active['capture_complete'] or not source['advanced']['capture_complete']:
        raise ValueError('Complete original flight capture required')
    rows={row['id']:row for row in active['rows']}
    for stage,root in enumerate(record['roots'],1):
        primary,glide=rows[root]['subSkills']['values']
        for skill in (root,primary,glide):
            row=rows[skill];raw=bytes.fromhex(row['raw_hex'])
            if len(raw)!=0x238 or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']:
                raise ValueError('Original career flight skill changed')
            row['logicFunction']=hex(struct.unpack_from('<Q',raw,0x190)[0])
            row['preCastFunction']=hex(struct.unpack_from('<Q',raw,0x188)[0])
            row.update(common_source=True,career_flight_stage=stage)
    return rows


def roots(career):
    return source_index()['careers'].get(str(career),{}).get('roots',())


@lru_cache(maxsize=1)
def wanxiang_book_row():
    captured=_read(BOOK_CAPTURE,BOOK_CAPTURE_SHA)
    row=next(r for r in captured['conditions']['rows'] if r['id']==1109530)
    if not captured['capture_complete'] or row['group_at8']!=1109530 or row['words'][15]!=65536:
        raise ValueError('Original Wanxiang flight book definition missing')
    return row


def hop_allowed(profile):
    return 1101000 in profile.get('_offline_learning',{}).get('intrinsic_ids',())


@lru_cache(maxsize=1)
def hop_rows():
    source=_read(HOP_CAPTURE,HOP_SHA)['active'];rows={r['id']:r for r in source['rows']}
    root,body=rows[HOP],rows[HOP_BODY]
    if (not source['capture_complete'] or root['subSkills']['values']!=[HOP_BODY,1115103]
        or root['words'][15]!=256 or root['costMP']!=0 or body['costMP']!=0):
        raise ValueError('Exact original short hop required')
    return {i:dict(rows[i],common_source=True) for i in (HOP,HOP_BODY)}


def learned_flight(profile):
    from native_special_jump import learned
    from skill_book_state import SPECIAL
    return learned(profile) or (profile.get('_story_flight',False) and SPECIAL[profile['id']] in profile['skills'])


def add_entries(profile,out):
    if hop_allowed(profile):
        out['entries'][HOP]=dict(career=profile['id'],name='原轻功短跃',mode='variant',xp=False,
                                 common=True,intrinsic=True,policy=POLICY,stages=[HOP_BODY])
        out['rows'].update(copy.deepcopy(hop_rows()))
    if not learned_flight(profile):
        return
    career=profile['id'];rows=resources(career)
    for root in roots(career):
        primary=rows[root]['subSkills']['values'][0]
        out['entries'][root]=dict(career=career,name='我意凌云',mode='variant',xp=False,
                                 common=True,intrinsic=True,policy=POLICY,stages=[primary])
    out['rows'].update(copy.deepcopy(rows))


def project(request,inner,actor,profile):
    from native_jump import validate_jump
    sid=request['spell_id']
    if sid==HOP and hop_allowed(profile):row=hop_rows()[HOP]
    elif learned_flight(profile) and sid in roots(profile['id']):row=resources(profile['id'])[sid]
    else:raise ValueError('Original learned career flight required')
    sel=row['selection']
    if (sel['identity'],sel['method'],sel['range'])!=(4,5,0):
        raise ValueError('Original career flight selection changed')
    effective=dict(request,selected_target_id=0,observed_selected_target_id=request['selected_target_id'],
                   effective_target_policy=POLICY)
    validate_jump(effective,inner,actor)
    return effective


def glide_descend_args(career,root,stage):
    """Extract original glide Slide parameters (start_time, gravity, speed_factor, velocity, velocity_max)."""
    default=(dict(gravity=600,speed_factor=1.2,velocity=0,velocity_max=100000,start_time=0)
             if stage==4 else dict(gravity=1000,speed_factor=1.0,velocity=0,velocity_max=10000,start_time=0))
    if career is None or root is None:
        return default
    try:
        rows=resources(career)
        glide_id=rows[root]['subSkills']['values'][1]
        glide_row=rows[glide_id]
        for frame in glide_row.get('functions',{}).get('LogicFunc',{}).get('frames',()):
            for op in frame.get('operations',()):
                if op.get('operation_name')=='Slide':
                    args=[a['value']for a in op.get('arguments',())]
                    if len(args)>=5:
                        return dict(
                            start_time=int(float(args[0])),
                            gravity=int(float(args[1])),
                            speed_factor=float(args[2]),
                            velocity=int(float(args[3])),
                            velocity_max=int(float(args[4])),
                        )
    except (KeyError,IndexError,TypeError,ValueError):
        pass
    return default


def geometry(operation,*,career=None,root=None):
    stage=operation['career_flight_stage']
    live_descend=dict(keep_altitude=True,descend_args=glide_descend_args(career,root,stage)) if os.environ.get('TD_FAST_MOVEMENT')=='1' else {}
    if operation['operation']=='ExportPath':
        path_id,flag=map(int,operation['arguments'])
        return dict(kind='career_export_path',stage=stage,path_id=path_id,flag=flag,
                    air_seconds=(7.,7.,8.6,5.)[stage-1],land_after=(7.,7.,8.6,5.)[stage-1],
                    policy='original-career-flight-native-export-path55-v1',**live_descend)
    else:
        distance,height=map(float,operation['arguments'][:2])
        policy='offline-career-flight-original-soar-offset-v1'
    hold=(7.,7.,8.6,5.)[stage-1]
    return dict(kind='career_flight',stage=stage,distance=distance,height=height,air_seconds=hold,
                land_after=hold,policy=policy,**live_descend)
