"""Exact original MatchRes aliases for the first two custom resource pairs.

Pure pair projection only. No gains,cost direction,initial values,timers or
wire packets are synthesized. See named_resource_wire_evidence.json.
"""
ALIASES={'Custom0':9,'Jianyi':9,'Rage':9,'LI':9,'Place':9,'Yin':9,'XiangQi':9,
         'Custom1':10,'JI':10,'Yang':10}

def power_index(atom):
    if type(atom)is not str or atom not in ALIASES:raise ValueError('Unproved named resource mapping')
    return ALIASES[atom]

def pair(atom,powers):
    index=power_index(atom);p=powers.get(index)
    if type(p)not in(tuple,list)or len(p)!=2 or any(type(v)is not int for v in p)or not 0<=p[0]<=p[1]<2**31:raise ValueError('Original native resource pair unavailable')
    return tuple(p)

def project_updates(named_updates,powers):
    """Same native slot aliases cannot secretly diverge in authority state."""
    if type(named_updates)is not dict:raise ValueError('Named resource update dictionary required')
    result={}
    for atom,current in named_updates.items():
        index=power_index(atom);_,maximum=pair(atom,powers)
        if type(current)is not int or not 0<=current<=maximum:raise ValueError('Named resource outside original maximum')
        p=(current,maximum)
        if index in result and result[index]!=p:raise ValueError('Conflicting aliases for the same native resource slot')
        result[index]=p
    return result
