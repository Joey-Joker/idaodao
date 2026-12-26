"""Immutable disjoint transient-state patches for one owner transaction.

Example: a Bianfu break removes its recovery Buff while a career counter
updates its own namespace. Both validate against the same pre-Store snapshot;
after the single write their disjoint changes merge without restoring that
removed Buff. Conflicting writes fail explicitly. No disk/native operations.
"""
from dataclasses import dataclass
import copy,hashlib,marshal,math

try:
    from td_native_rs import clone_plain as _rs_clone_plain
except ImportError:
    _rs_clone_plain = None

_MISSING=object()

def _serialized_hash(value):
    # Version 2 represents values independently of shared object references.
    return hashlib.sha256(marshal.dumps(value,2)).digest()


def _freeze(value):
    if value is _MISSING:return ('missing',)
    kind=type(value)
    if value is None or kind in(str,int,bool):return ('scalar',value)
    if kind is dict:
        if any(type(k)not in(str,int)for k in value):raise ValueError('State patch dictionary key unsupported')
        return ('dict',tuple((('scalar',k),_freeze(v))for k,v in sorted(value.items(),key=lambda x:(type(x[0]).__name__,repr(x[0])))))
    if kind is list:return ('list',tuple(_freeze(v)for v in value))
    if kind is tuple:return ('tuple',tuple(_freeze(v)for v in value))
    if kind is float and not math.isnan(value):return ('scalar',value)
    raise ValueError('State patch value unsupported or NaN')


def _thaw(value):
    kind=value[0]
    if kind=='missing':return _MISSING
    payload=value[1]
    if kind=='dict':return {_thaw(k):_thaw(v)for k,v in payload}
    if kind=='list':return [_thaw(v)for v in payload]
    if kind=='tuple':return tuple(_thaw(v)for v in payload)
    if kind=='scalar':return payload
    raise ValueError('Invalid frozen state patch')


@dataclass(frozen=True)
class Operation:
    path:tuple
    before:tuple
    after:tuple
    ensure_dictionary:bool=False


@dataclass(frozen=True)
class StatePatch:
    operations:tuple
    root_created:bool=False


def make(before,after):
    if type(after)is not dict or before is not None and type(before)is not dict:
        raise ValueError('Transient state patch requires dictionary states')
    ops=[]
    def walk(old,new,path):
        if old is _MISSING and type(new)is dict:
            ops.append(Operation(path,_freeze(_MISSING),_freeze({}),True))
            old={}
        if type(old)is dict and type(new)is dict:
            for key in sorted(set(old)|set(new),key=lambda k:(type(k).__name__,repr(k))):
                walk(old.get(key,_MISSING),new.get(key,_MISSING),(*path,key))
        else:
            frozen_old=_freeze(old);frozen_new=_freeze(new)
            if frozen_old!=frozen_new:ops.append(Operation(path,frozen_old,frozen_new))
    walk({}if before is None else before,after,())
    return StatePatch(tuple(ops),before is None)


def apply(current,patch):
    if type(patch)is not StatePatch:raise ValueError('Immutable transient state patch required')
    if current is None and patch.root_created:current={}
    if type(current)is not dict:raise ValueError('Current transient state must be dictionary')
    out=_rs_clone_plain(current) if _rs_clone_plain is not None else copy.deepcopy(current)
    for op in patch.operations:
        if type(op)is not Operation or not op.path:raise ValueError('Invalid state patch operation')
        parent=out
        for key in op.path[:-1]:
            if key not in parent:raise ValueError('State patch parent missing '+repr(op.path))
            parent=parent[key]
            if type(parent)is not dict:raise ValueError('State patch parent changed '+repr(op.path))
        key=op.path[-1];actual=parent.get(key,_MISSING)
        if op.ensure_dictionary:
            if actual is _MISSING:parent[key]={}
            elif type(actual)is not dict:raise ValueError('State patch mapping conflict '+repr(op.path))
            continue
        frozen=_freeze(actual)
        if frozen==op.after:continue
        if frozen!=op.before:raise ValueError('State patch write conflict '+repr(op.path))
        value=_thaw(op.after)
        if value is _MISSING:parent.pop(key,None)
        else:parent[key]=value
    return out


def compose(before,states):
    """Quote the exact post-Store state before allowing the durable write."""
    result=(_rs_clone_plain(before) if _rs_clone_plain is not None else copy.deepcopy(before))if before is not None else {}
    for state in states:result=apply(result,make(before,state))
    return result


def validate_native_instances(state,source_actor):
    """Independent clone allocators cannot silently reuse native instances."""
    seen={}
    for actor,rows in state.get('buffs',{}).items():
        for buff,row in rows.items():
            if row.get('native')is not True or row.get('source')!=source_actor:continue
            serial=row.get('serial')
            if type(serial)is not int or not 0<serial<2**32:raise ValueError('Invalid composed native Buff instance')
            key=(source_actor,serial);identity=(str(actor),str(buff))
            if key in seen and seen[key]!=identity:raise ValueError('Independent native Buff allocators collided')
            seen[key]=identity
    return True
