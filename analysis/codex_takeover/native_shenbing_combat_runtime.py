"""Pure schema22 combat-runtime envelope; legacy21 flat QLS read migration.

Namespace replacement preserves the other system's ICD. No file I/O or Store
write lives here. The Store owner chooses when a validated proposal is durable.
"""
import copy,math
from native_shenbing_advanced_qls import validate_runtime as validate_qls

SCHEMA='offline-shenbing-combat-runtime'
ROSE_SCHEMA='offline-shenbing-rose-runtime-v1'
class RuntimeRejected(ValueError):pass

def _actor(actor):
    if type(actor)is not int or not 0<actor<2**64 or(actor>>48)&15!=1:raise RuntimeRejected('shenbing_runtime_actor')
    return actor

def validate_rose(data,*,actor):
    _actor(actor)
    if type(data)is not dict:raise RuntimeRejected('rose_runtime_object')
    if not data:return {}
    if set(data)!={'schema','actor','version','last_cast_serial','ready_at','events'}or data['schema']!=ROSE_SCHEMA:raise RuntimeRejected('rose_runtime_schema')
    if type(data['actor'])is not int or data['actor']!=actor:raise RuntimeRejected('rose_runtime_actor')
    for key in('version','last_cast_serial'):
        if type(data[key])is not int or not 0<=data[key]<2**63:raise RuntimeRejected('rose_runtime_'+key)
    ready=data['ready_at']
    if type(ready)not in(int,float)or not math.isfinite(ready)or not 0<=ready<=2**53:raise RuntimeRejected('rose_runtime_ready_at')
    events=data['events']
    if type(events)is not list or len(events)>128 or any(type(e)is not str or not 0<len(e)<=256 for e in events)or len(set(events))!=len(events):raise RuntimeRejected('rose_runtime_events')
    if data['version']==0 and(data['last_cast_serial']or ready or events):raise RuntimeRejected('rose_runtime_pristine')
    return copy.deepcopy(data)

def validate_runtime(data,*,actor=None):
    """Return a detached canonical envelope;old flat input is never mutated."""
    if type(data)is not dict:raise RuntimeRejected('shenbing_runtime_object')
    if actor is None:actor=data.get('actor')
    _actor(actor)
    if not data:
        return dict(schema=SCHEMA,version=1,actor=actor,qls={},rose={})
    if data.get('schema')==SCHEMA:
        if set(data)!={'schema','version','actor','qls','rose'}or type(data['version'])is not int or data['version']!=1:raise RuntimeRejected('shenbing_runtime_schema')
        if type(data['actor'])is not int or data['actor']!=actor:raise RuntimeRejected('shenbing_runtime_actor')
        out=copy.deepcopy(data)
    else:
        # The exact legacy validator rejects partial/foreign/unknown schemas.
        validate_qls(data,actor=actor)
        out=dict(schema=SCHEMA,version=1,actor=actor,qls=copy.deepcopy(data),rose={})
    if type(out['qls'])is not dict:raise RuntimeRejected('qls_runtime_object')
    if out['qls']:validate_qls(out['qls'],actor=actor)
    out['rose']=validate_rose(out['rose'],actor=actor)
    return out

def runtime_part(data,part,*,actor=None):
    if part not in('qls','rose'):raise RuntimeRejected('shenbing_runtime_namespace')
    return validate_runtime(data,actor=actor)[part]

def replace_part(data,part,proposal,*,actor=None,expected=None):
    """Pure namespace CAS clone;preserve the other part byte-for-value."""
    if part not in('qls','rose'):raise RuntimeRejected('shenbing_runtime_namespace')
    out=validate_runtime(data,actor=actor)
    if expected is not None and out[part]!=expected:raise RuntimeRejected('shenbing_runtime_part_changed')
    out[part]=copy.deepcopy(proposal)
    return validate_runtime(out,actor=out['actor'])
