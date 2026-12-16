"""Exact retained child PreCast callbacks for numbered basic attacks.

Only the caller's proposed plan state/packet list may change. No cost, damage,
phase dispatch, persistent state installation or new authority is introduced.
The original child callbacks remain source-bound in native_basic_attacks.
"""
import copy
from native_basic_attacks import ROOTS,resources
from native_common_skills import STRIKE

ALLOWED=frozenset(('ClearBuff','ChangeSkillBehavior','highlight'))

def prepare(controller,root,child,state,context,packets):
    """Prepare an authorized child callback; return stage visual annotations.

    ``child`` is the already selected/enhanced original stage row. Conditions
    observe one pre-callback snapshot; ClearBuff modifies only the supplied
    proposal after all active operation arguments have been checked. The
    owning EntrySkills transaction decides whether to commit that proposal.
    """
    career=controller.profile['id']
    if type(root)is not int or ROOTS.get(career)!=root:
        raise ValueError('Basic child PreCast career/root scope')
    sid=child.get('id')if type(child)is dict else None
    source=resources()
    entry=source['entries'][root]
    current=controller.data['entries'].get(root,{})
    if (type(sid)is not int or sid==root or sid not in entry['stages']
        or root not in controller.profile['skills']or root not in controller.entries
        or current.get('basic_attack')is not True or sid not in current.get('stages',())):
        raise ValueError('Basic child PreCast authorized stage scope')
    if state is controller.state:
        raise ValueError('Basic child PreCast requires proposed state')
    original=source['rows'][sid]
    callback=child.get('functions',{}).get('PreCastFunc')
    if callback!=original['functions']['PreCastFunc']:
        raise ValueError('Basic child PreCast original source changed')
    frames=callback.get('frames',[])
    # Validate all original operations, including inactive frames. This adapter
    # must never silently absorb a new cast, resource cost or unknown effect.
    for frame in frames:
        for operation in frame['operations']:
            name=operation['operation_name'];values=[a['value']for a in operation['arguments']]
            if name not in ALLOWED:
                raise ValueError('Unexpected basic child PreCast operation '+name)
            if name=='ChangeSkillBehavior':
                if len(values)!=2 or not values[0].isdigit()or not 0<int(values[0])<0x80000000 or values[1]not in STRIKE:
                    raise ValueError('Invalid original basic child behavior/strike')
            elif name=='ClearBuff':
                if values!=['1','All','EventSource','Category','23']:
                    raise ValueError('Unexpected basic child PreCast ClearBuff operands')
            elif name=='highlight':
                if len(values)!=1 or values!=['5000']:
                    raise ValueError('Unexpected basic child PreCast highlight operands')
    before=copy.deepcopy(state)
    active=[]
    for frame in frames:
        if controller.condition(frame['conditions'],before,context):
            active.extend(copy.deepcopy(frame['operations']))
    overrides=[]
    for operation in active:
        if operation['operation_name']=='ChangeSkillBehavior':
            values=[a['value']for a in operation['arguments']]
            overrides.append((int(values[0]),STRIKE[values[1]]))
    if len(set(overrides))>1:
        raise ValueError('Original mutually active basic child behavior overrides')
    selected=copy.deepcopy(child)
    selected['functions']['PreCastFunc']['frames']=[dict(conditions=[],operations=active)]
    casts,costs=controller.operations(selected,'PreCastFunc',state,context,packets)
    if casts or costs:
        raise ValueError('Basic child PreCast cannot cast or charge resources')
    result={}
    if overrides:result.update(override=overrides[0][0],strike_type=overrides[0][1])
    if active:
        result['basic_child_precast']=dict(skill_id=sid,callback='PreCastFunc',
            source_raw_sha256=original['raw_sha256'],
            operations=[dict(operation=op['operation_name'],arguments=[a['value']for a in op['arguments']],
                             original=copy.deepcopy(op))for op in active])
    return result
