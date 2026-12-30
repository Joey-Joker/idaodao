# Production before SHA256 877bb10810d76970e7051dcf24318a0d0e38b3f707829447c2258ce73d9a1514
"""Current guard32 actual half-second owner attacks on existing Sequence.

The saved50000-prefix table proves32 zero and33 positive,not a32->33 edge.
No33 child/animation permission is inferred. Numeric omission uses approved
LOCAL learned basic18's actual first-input19 coefficient only. Original32
behavior/selection/CD/gates/native physical GCD overlays remain unchanged.
"""
from functools import lru_cache
from pathlib import Path
from dataclasses import replace
import copy,hashlib,json,math
from native_career_mechanic_state import NAMESPACE,profile_fingerprint

ROOT=11141032;BASIC=11141018;LEAF=11141019;MARKER='_local_xueyi_guard_source'
SOURCE=Path(__file__).resolve().parent/'static/feature_resources/runtime_20261029_082307/skills.json'
SOURCE_SHA='a846fa8b1abc1e578dc83afb69212fad519e3ab218ccd640ba586a3fedeb4c2e'
POLICY='LOCAL learned original basic first-input coefficient at original current guard32;500cm missing surrounding radius/3s guard'
def enabled(e,root):return bool(e.profile.get('_description_semantics_enabled')is True and e.profile['id']==11 and root==ROOT and ROOT in e.profile.get('skills',()))
@lru_cache(maxsize=1)
def sources():
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise ValueError('Original50000 skill prefix source changed')
    rows={r['id']:r for r in json.loads(raw)['rows']if r['id']in(ROOT,ROOT+1,LEAF)}
    if len(rows)!=3 or rows[ROOT]['words'][24:29]!=[0]*5 or rows[ROOT+1]['words'][24:29]!=[14,10,1056964608,1069547520,0]:
        raise ValueError('Original guard/counter prefix material changed')
    from native_knack_semantics import resources
    d=resources();physical=d['catalog']['definitions']['11242038'];tail=d['tails']['11242038']
    if physical['level_group_ids']!=[str(ROOT)]or physical['fields']!=[65,66,67]or tail['gcd_lengths']!=[2000.0]:
        raise ValueError('Original physical guard GCD binding changed')
    return dict(rows=rows,physical=copy.deepcopy(physical),gcd=dict(groups=tail['gcd_groups'],lengths=tail['gcd_lengths'],factors=tail['gcd_factors']))

def adapt(e,plan,context):
    if not enabled(e,plan['spell']):return plan
    sources();status=plan['state'].get(NAMESPACE,{}).get('11',{}).get('statuses',{})
    key=f'{ROOT}:{plan["generation"]}:{plan["flow"]}'
    if 'guard_counter:'+key in status:
        # The current counter describes control,not another periodic channel.
        # Original counter33 linkage is uncaptured,so do not grant its damage.
        from native_career_sequence import _stage
        plan['stages']=[_stage(e,ROOT,ROOT,hold=0,delay=0)];return plan
    guard=status.get('guard')
    if(not guard or guard.get('cast_key')!=key or abs(guard['until']-(e.clock()+3))>1e-8):raise ValueError('Actual newly admitted current3s guard required')
    if BASIC not in e.profile['skills']or not e.handles(BASIC):raise ValueError('Learned original basic numeric fallback required')
    first=e.data['entries'][BASIC].get('input_groups',())
    if not first or list(first[0])!=[LEAF]:raise ValueError('Original learned basic first input19 required')
    basic=e.stage_row(BASIC,LEAF)
    from native_career_phase_sources import catalog
    _,leaves,_=catalog(e,basic)
    if leaves!=(LEAF,)or tuple(basic['words'][24:29])!=tuple(sources()['rows'][LEAF]['words'][24:29]):
        raise ValueError('Exact single positive original basic19 coefficient required')
    from native_career_sequence import _stage
    base=_stage(e,ROOT,ROOT,hold=.5,delay=0);row=base['row']
    if any(e.row(ROOT)['words'][24:29]):return plan # Future genuinely captured original positive source wins.
    row['words'][24:29]=list(basic['words'][24:29]);row['_local_career_damage_source']=dict(root=BASIC,skill=LEAF,policy=POLICY)
    row[MARKER]=dict(root=ROOT,scope=tuple(context['scope']),flow=plan['flow'],generation=plan['generation'],
        profile=profile_fingerprint(e.profile),source_sha256=SOURCE_SHA,actual_basic_leaf=LEAF,
        borrowed_words=list(basic['words'][24:29]),physical_gcd_binding=11242038,source_child33_not_proved=True,policy=POLICY)
    plan['stages']=[]
    for n in range(1,7):
        st=copy.deepcopy(base);st.update(semantic_ordinal=n,career_minimum_gap=0,career_actual_phase_precast_required=False,
            open_routine=0x101,default_routine=0x101);plan['stages'].append(st)
    return plan

def select_targets(owner,e,packet,context,data):
    phase,row,registry,cast,origin=data;meta=row.get(MARKER)
    if not meta:return None
    if(not enabled(e,phase['root'])or meta['profile']!=profile_fingerprint(e.profile)
       or meta['flow']!=phase['flow']or meta['generation']!=e.generation or tuple(meta['scope'])!=tuple(context['scope'])
       or meta['source_sha256']!=SOURCE_SHA or tuple(row['words'][24:29])!=tuple(meta['borrowed_words'])):
        raise ValueError('Actual source-qualified guard periodic phase changed')
    guard=e.state.get(NAMESPACE,{}).get('11',{}).get('statuses',{}).get('guard')
    if not guard or guard['cast_key']!=f'{ROOT}:{phase["generation"]}:{phase["flow"]}'or not e.clock()<guard['until']:
        raise ValueError('Actual original paid active guard posture required')
    from native_career_target_registry import within
    targets=within(registry,origin,500);excluded=[];kept=[]
    for t in targets:
        if not registry.private and cast['generation_map'].get(t.actor)!=t.generation:excluded.append((t.actor,'not_in_accepted_generation_lock'))
        else:kept.append(t)
    kept.sort(key=lambda t:t.actor);excluded.sort()
    import native_career_area_owner as area
    receipt='entry:'+cast['entry_prefix']+f':{phase["ordinal"]}:{phase["skill"]}'
    receipts=owner.context['casts']if registry.private else owner.state['receipts']
    if receipt in receipts:raise ValueError('Actual guard periodic phase already receipted')
    g=dict(shape='LOCAL current description surrounding500cm',source_root=ROOT,source_skill=ROOT,
        original_selection=copy.deepcopy(row['selection']),center=origin,scalar_max=500,
        damage_authority_granted=False,official_collision_formula=False,policy=POLICY)
    p=area.TargetSet(area._SEAL,owner,e,packet,phase,cast,copy.deepcopy(context),profile_fingerprint(e.profile),
        area._cast_stamp(cast),g,origin,tuple(kept),tuple(excluded),receipt,'')
    return replace(p,payload_sha256=area._payload(p))

def source_catalog(e,row):
    meta=row.get(MARKER)
    if meta is None:return None
    if(not enabled(e,row['id'])or meta['profile']!=profile_fingerprint(e.profile)
       or meta['source_sha256']!=SOURCE_SHA or tuple(row['words'][24:29])!=tuple(meta['borrowed_words'])):
        raise ValueError('Exact current guard source catalog required')
    from native_dungeon_damage import catalog_from_profile,_raw_node,_resolve
    data=catalog_from_profile(e.profile);node=_raw_node(row)
    # Only calculator reach changes;the authored row/selection/raw remain
    # intact. Exact Area owner applies the same current surrounding500 bound.
    node['selection']=dict(copy.deepcopy(row['selection']),range=500,distanceMax=500)
    node['source']='LOCAL current guard surrounding500 calculator envelope;original zero selection retained in row'
    data['nodes'][str(ROOT)]=node
    data['xueyi_guard_source_policy']=dict(original_selection=copy.deepcopy(row['selection']),radius_cm=500,
        root=ROOT,learned_coefficient_root=BASIC,coefficient_leaf=LEAF,policy=POLICY)
    leaves,notes=_resolve(ROOT,data,None,False)
    return data,tuple(leaf['skill_id']for leaf in leaves),tuple(notes)

def cancel_expired(e):
    p=e.pending
    if not p or p['plan']['spell']!=ROOT or not enabled(e,ROOT):return
    if not any(st['row'].get(MARKER)for st in p['plan']['stages']):return
    guard=(e.state or{}).get(NAMESPACE,{}).get('11',{}).get('statuses',{}).get('guard')
    key=f'{ROOT}:{p["plan"]["generation"]}:{p["plan"]["flow"]}'
    from native_career_action_read import now as action_now
    if not guard or guard.get('cast_key')!=key or not action_now(e)<guard['until']:
        e.cancel('actual_guard_channel_ended')
