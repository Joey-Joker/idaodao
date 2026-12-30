"""Numbered original basic attacks, emitted one accepted input at a time.

The supplement joins retained original definitions/compiled callbacks. It does
not authorize child C2S casts, aggregate sibling damage, or play all segments
on one press. Continuation windows use the existing explicitly offline policy;
the original CastGroupParam is not assumed to be animation duration.
"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json,struct
from native_career_action_read import now as action_now

HERE=Path(__file__).resolve().parent
CATALOG=HERE/'static/combat/basic_attack_entry_resources.json'
INPUTS=HERE/'static/combat/basic_attack_input_groups.json'
ROOTS={0:18101001,1:16105001,2:15306001,3:13118001,5:17100001,
       6:11001001,7:12112001,8:19107001,9:20005001,10:11115001,
       11:11141018,12:11150001,13:11160001}
DIRECT_ONLY={4:14119001}

@lru_cache(maxsize=1)
def resources():
    data=json.loads(CATALOG.read_bytes())
    if data.get('schema')!='original-numbered-basic-attack-entry-resources-v1':raise ValueError('Original basic attack resource schema')
    grouping=json.loads(INPUTS.read_bytes())
    if grouping.get('schema')!='original-basic-numbered-autocast-input-groups-v1':raise ValueError('Original basic input group schema')
    refs=[*data.get('sources',()),*grouping.get('sources',())]
    if not isinstance(refs,list)or not refs:raise ValueError('Original basic attack source references')
    for ref in refs:
        path=(HERE/ref['path']).resolve()
        if not path.is_relative_to((HERE/'static').resolve()):raise ValueError('Basic attack source outside retained resources')
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=ref['sha256']:raise ValueError('Original basic attack source changed')
    entries={int(k):v for k,v in data['entries'].items()};rows={int(k):v for k,v in data['rows'].items()}
    if set(entries)!=set(ROOTS.values()):raise ValueError('Exact thirteen numbered basic roots required')
    for career,root in ROOTS.items():
        entry=entries[root];stages=entry.get('stages')
        if entry.get('career')!=career or entry.get('mode')!='combo'or not isinstance(stages,list)or not 2<=len(stages)<=5 or len(set(stages))!=len(stages):
            raise ValueError('Original numbered basic stage scope')
        for index,sid in enumerate(stages,1):
            row=rows[sid];raw=bytes.fromhex(row['raw_hex'])
            if len(raw)<0x1a4 or row['id']!=sid or struct.unpack_from('<I',raw)[0]!=sid:
                raise ValueError('Original basic stage row identity')
            kind=struct.unpack_from('<i',raw,0x78)[0];group,sn=struct.unpack_from('<ii',raw,0x98)
            if kind not in(2,7)or group!=root or sn!=index:raise ValueError('Original basic stage numbering')
            if set(row.get('functions',{}))!={'CostExtraFunc','NeedsCostExtraFunc','NeedsStatusFunc','SelectPositionFunc','OnLearnFunc','PreCastFunc','LogicFunc','ShowInDynamicFunc'}:
                raise ValueError('Complete original basic callback slots required')
        inputs=grouping['entries'][str(root)];groups=inputs.get('input_groups',())
        if inputs.get('career')!=career or [sid for group in groups for sid in group]!=stages:
            raise ValueError('Original basic input partition scope')
        for group in groups:
            if not group:raise ValueError('Empty basic input group')
            for index,sid in enumerate(group):
                raw=bytes.fromhex(rows[sid]['raw_hex']);guard=inputs['row_guards'][str(sid)]
                if raw[0x40]!=(0 if index==0 else 1)or guard['raw_sha256']!=hashlib.sha256(raw).hexdigest():
                    raise ValueError('Original manual/automatic basic phase changed')
        entry.update(input_groups=copy.deepcopy(groups),input_mapping_unproved=False,
                     input_mapping_basis=inputs['basis'],automatic_native_delay=None,
                     automatic_delay_policy=inputs['automatic_delay_policy'])
    return dict(entries=entries,rows=rows,sources=copy.deepcopy(refs))

def entry_resources(profile):
    career=profile['id']
    if career not in ROOTS:return dict(entries={},rows={})
    root=ROOTS[career];data=resources();meta=copy.deepcopy(data['entries'][root])
    meta.update(basic_attack=True,mode='combo')
    wanted={root,*meta['stages']}
    return dict(entries={root:meta},rows={sid:copy.deepcopy(data['rows'][sid])for sid in wanted})

def combo_input_index(state,slot,now):
    cursor=state['combos'].get(str(slot)) if state is not None else None
    return cursor['index'] if cursor and now<cursor['until'] else 0

def interrupt(state,keep=None):
    """Reset only basic cursors at an accepted interruption boundary.

    A proposed entry state is reset before commit, so rejected casts cannot
    alter the current combo. Other entry families keep their own cursors.
    """
    if state is None:return
    from native_zhenwu_shouzhong_swords import ROOT as SHOUZHONG_SWORDS
    for root in (*ROOTS.values(),SHOUZHONG_SWORDS):
        if root!=keep:state.get('combos',{}).pop(str(root),None)

def own_repeat(controller,spell):
    """同一编号普攻的重复输入只由本式持有决定，不再被自身公共调息拒绝一次。"""
    pending=controller.pending
    if not pending or pending['plan']['spell']!=spell:return False
    return bool(controller.data['entries'].get(spell,{}).get('basic_attack')
        or spell==DIRECT_ONLY.get(controller.profile['id']))


def completed_segment(controller,host):
    """An actual consumed DEFAULT ends this one-input segment's local hold.

    Never bypass holds for ordinary skills or unfinished/postponed phases.
    Scope/death/resources/CD/flow checks remain in the owning authority.
    """
    pending=controller.pending
    if not pending:return False
    plan=pending['plan'];root=plan['spell']
    if not controller.data['entries'].get(root,{}).get('basic_attack'):return False
    stages=plan.get('stages',())
    if not stages or pending.get('index')!=len(stages)or pending.get('mode')!='open':return False
    if plan.get('generation')!=controller.generation or plan.get('scope')!=controller.scope:return False
    for ordinal,stage in enumerate(stages,1):
        phases=[p for p in controller.issued.values()if p.get('generation')==controller.generation
                and p.get('root')==root and p.get('flow')==plan['flow']and p.get('skill')==stage['skill']
                and p.get('kind')=='default'and p.get('ordinal')==ordinal]
        if len(phases)!=1 or phases[0].get('valid')is not True or phases[0].get('done')is not True:return False
    return True

def may_advance(controller,pending):
    """Automatic siblings follow a consumed previous DEFAULT, never emission.

    Applies also to clearing the last pending stage. An expired unconsumed
    phase revokes the combo instead of allowing a later automatic hit.
    """
    plan=pending['plan'];root=plan['spell'];index=pending['index']
    if not controller.data['entries'].get(root,{}).get('basic_attack')or not index or pending['mode']!='open':return True
    skill=plan['stages'][index-1]['skill']
    phases=[p for p in controller.issued.values()if p.get('generation')==controller.generation
            and p.get('root')==root and p.get('flow')==plan['flow']and p.get('skill')==skill
            and p.get('kind')=='default'and p.get('ordinal')==index]
    if len(phases)!=1:return False
    phase=phases[0]
    if phase.get('valid')is not True or action_now(controller)>phase.get('expires',float('inf')):
        controller.cancel('basic_unconsumed_phase_expired');return False
    return phase.get('done')is True
