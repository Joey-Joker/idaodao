"""Static proposal only: quote original jump predicates, never authorizes a cast.

No production import/writes, packets, buffs, native reads or input. Facts and
history in fixtures are synthetic. A real integration must supply fresh owned
native Air/complete Buff facts and atomically committed DEFAULT history.
"""
from pathlib import Path
import copy,hashlib,json,struct
CORE=Path(__file__).resolve().parents[2]
PARENT_SOURCE='static/learning/5aa04bf06ca9409c98864b9e1849ac20_joint_learning.json'
CLIENT_SOURCE='static/learning/5aa04bf06ca9409c98864b9e1849ac20_common_client_roots.json'
LEAF_SOURCE='static/movement/native_jump_full_rows.json'
STAGES=(1101091,1101291,1101391)
SOURCE_SHA={PARENT_SOURCE:'7c5d8992c822a22dcda3c7cd59b27b986b5921d4b03296d85590f5b42db54b15',
 CLIENT_SOURCE:'207398cd5259884d1e1c7c4a152c5265fb089838ae0902694a2855644d83dd8e',
 LEAF_SOURCE:'149d6263c3f94af38f43062a44676cc59dc6d784d8c32c5b61236ceba70f4af8'}


def material(profile):
    if 1101000 not in profile.get('_offline_learning',{}).get('intrinsic_ids',()):raise ValueError('Original intrinsic1101000 anchor absent')
    rows={}
    for path,expected in SOURCE_SHA.items():
        raw=(CORE/path).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('Preserved original source changed')
        doc=json.loads(raw);rows.update({r['id']:r for r in(doc['rows']if path==LEAF_SOURCE else doc['conditions']['rows'])})
    for sid in(1101000,1101011,*STAGES):
        row=rows[sid];raw=bytes.fromhex(row['raw_hex'])
        if len(raw)!=0x238 or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']or list(struct.unpack_from('<32I',raw))!=row['words']:
            raise ValueError('Original full jump raw integrity')
    if any(rows[s]['words'][15]&0xffff!=257 for s in(1101000,1101011)):raise ValueError('Original local producer flags')
    if any(rows[s]['words'][15]&0xffffff!=256 for s in STAGES):raise ValueError('Original intrinsic server leaf flags')
    return rows


def arguments(cell):return [a['value']for a in cell['arguments']]


def _predicate(cells,facts):
    stack=[]
    for cell in cells:
        name=cell['operation_name'];a=arguments(cell)
        if name in('And','Or'):
            b=stack.pop();x=stack.pop();stack.append(x and b if name=='And'else x or b);continue
        if name=='Not':stack[-1]=not stack[-1];continue
        if name=='IsAir':
            if a!=['EventSource']or type(facts.get('native_air'))is not bool:raise ValueError('Fresh native Air fact required')
            value=facts['native_air']
        elif name=='IsInStatus':
            if a!=['EventSource','StatusWater']or type(facts.get('water'))is not bool:raise ValueError('Fresh native water fact required')
            value=facts['water']
        elif name=='IsHaveBuff':
            if len(a)!=10 or a[0]!='EventSource'or a[1]not in('ID','Group')or a[3:]!=['Stack','1','Source','All','>=','0','True']:
                raise ValueError('Unquoted original Buff predicate')
            key='buff_ids'if a[1]=='ID'else'buff_groups'
            if type(facts.get(key))not in(set,frozenset):raise ValueError('Complete original Buff facts required')
            value=int(a[2])in facts[key]
        elif name=='MatchRes':
            if a[:3]!=['EventSource','Mana','<']or a[4]!='Number'or type(facts.get('mana'))is not int:raise ValueError('Original Mana fact required')
            value=facts['mana']<int(a[3])
        elif name=='None':value=True
        else:raise ValueError('Unaudited predicate '+name)
        stack.append(value)
    if not cells:return True
    if len(stack)!=1:raise ValueError('Original Boolean source stack')
    return stack[0]


def edge(row,target):
    matches=[f for f in row['functions']['LogicFunc']['frames']for op in f['operations']
        if op['operation_name']=='CastSkill'and arguments(op)==['EventSource','EventSource',str(target),'0','0']]
    if len(matches)!=1:raise ValueError('Original exact CastSkill edge absent')
    return matches[0]


def quote_original(profile,skill,facts):
    """Original source gate result only; no grant/state changes or publication."""
    if type(skill)is not int or skill not in STAGES:raise ValueError('Only original fixed three stages')
    rows=material(profile);parents=(rows[1101000],rows[1101011]);chain=(edge(parents[0],1101011),edge(parents[1],skill))
    gates=[]
    for row in(*parents,rows[skill]):
        for name in('NeedsCostExtraFunc','NeedsStatusFunc','PreCastFunc'):
            for frame in row['functions'][name]['frames']:
                if any(op['operation_name']=='BlockEvent'for op in frame['operations']):
                    gates.append(dict(source=row['id'],callback=name,pass_=not _predicate(frame['conditions'],facts)))
    gates.extend(dict(source=parent['id'],callback='LogicFunc CastSkill',pass_=_predicate(frame['conditions'],facts))
        for parent,frame in zip(parents,chain))
    row=rows[skill]
    return dict(source_gates_pass=all(g['pass_']for g in gates),gates=gates,skill=skill,
        proposed_permission='intrinsic1101000_source_chain_only_no187',authorizes_cast=False,
        behavior=row['behaviorID'],costMP=row['costMP'],original_source_sha=copy.deepcopy(SOURCE_SHA),
        source_operations={name:copy.deepcopy(row['functions'][name]['frames'])for name in('CostExtraFunc','PreCastFunc','LogicFunc')},
        adds_marker=False,executes_motion=False,physical_success_verified=False)


def quote_scoped_order(profile,skill,facts,scope,flow,history=None):
    """Additional OFFLINE anti-replay policy, not a recovered original gate.

    Caller supplies successful DEFAULT receipts. ACK/queued/failed/foreign
    receipts do not count. This never manufactures11010/12, and order cannot
    replace the original source predicates above. No receipt is consumed here.
    """
    original=quote_original(profile,skill,facts);reason=None
    if type(scope)is not tuple or len(scope)!=4 or type(flow)is not int or not 0<=flow<=65535:
        raise ValueError('Owned actor/scene/map/instance and exact flow required')
    if skill!=STAGES[0]:
        previous=STAGES[STAGES.index(skill)-1]
        if facts.get('native_air')is not True:reason='offline_fresh_air_required'
        elif (not isinstance(history,dict)or history.get('scope')!=scope or history.get('skill')!=previous
              or history.get('phase')!='committed_default'or history.get('flow')==flow):reason='offline_prior_committed_stage_required'
    return dict(original,offline_order_policy='proposal-fresh-air-same-scope-committed-order-v1',
        offline_order_pass=reason is None,offline_reason=reason,
        would_pass_both=original['source_gates_pass']and reason is None,history_consumed=False)
