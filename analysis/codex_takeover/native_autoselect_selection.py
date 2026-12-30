"""Explicit short-lived QA choice for original client AutoSelectCharacter0.

No UI input, fake320, new role or role-save reorder. The native client chooses
the first wire role and emits its own320/341 after setting its local context.
Normal starts retain manual selection when the fixed optional grant is absent.
"""
from pathlib import Path
import hashlib,json,math,time
from native_inventory_store import no_duplicate_keys
from native_role_store import load_roles
SCHEMA='offline-native-role-autoselect-v1'
FILENAME='skill_autotest_selection.json'

def read_selection(root,*,clock=time.time):
    root=Path(root);path=root/FILENAME
    if not path.exists():return None
    with path.open('rb')as stream:raw=stream.read(4097)
    if len(raw)>4096:raise ValueError('Native selection grant size bound')
    d=json.loads(raw,object_pairs_hook=no_duplicate_keys);now=clock()
    if(type(d)is not dict or set(d)!={'schema','actor','expires'}or d['schema']!=SCHEMA
       or type(d['actor'])is not int or not 0<d['actor']<2**64 or(d['actor']>>48)&15!=1
       or type(d['expires'])not in(int,float)or not math.isfinite(d['expires'])
       or d['expires']>now+900):raise ValueError('Exact bounded native role-selection grant required')
    if d['expires']<now:return None
    roles=load_roles(root/'offline_roles.json')or[];rows=[r for r in roles if r['actor_id']==d['actor']]
    if len(rows)!=1:raise ValueError('Native auto-selection must name one existing role')
    row=rows[0]
    if not 0<=row['career']<14:raise ValueError('Unsupported automatic career')
    return dict(actor=row['actor_id'],career=row['career'],level=row['level'],expires=d['expires'],
                source_sha256=hashlib.sha256(raw).hexdigest(),policy='original-client-autoselect0-first-authorized-wire-role')

def wire_order(roles,actor):
    result=list(roles)
    if actor is None:return result
    if type(actor)is not int:raise ValueError('Exact owned automatic role RID required')
    rows=[r for r in result if r['actor_id']==actor]
    if len(rows)!=1:raise ValueError('Automatic role changed before native login')
    return[rows[0],*[r for r in result if r['actor_id']!=actor]]

def launch_flag(actor):
    if actor is None:return'-AutoSelectCharacter_1'
    if type(actor)is not int or not 0<actor<2**64 or(actor>>48)&15!=1:raise ValueError('Validated owned native actor required')
    return'-AutoSelectCharacter0'
