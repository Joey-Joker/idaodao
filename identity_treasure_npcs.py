"""Fifteen exact treasure NPC resources plus approved local rare inheritance.

Fixed NPCs retain original explicit combat properties. Rare33/27 use exact
Wanted actor-level base and ONLY HP/four attack multipliers. No arrest80 cap.
"""
from copy import deepcopy
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
import hashlib,json
from identity_contract_npcs import templates,SCALED_FIELDS

HERE=Path(__file__).resolve().parent/'static/identity'
POLICY='offline-treasure-wanted-actor-level-five-original-coefficients-v1'

@lru_cache(maxsize=1)
def resources():
    source=HERE/'activity_resources_20261101_080013.json';raw=source.read_bytes();capture=json.loads(raw)
    if capture.get('read_only')is not True or capture.get('method')!='ReadProcessMemory':raise ValueError('owned original treasure NPC capture required')
    native=capture['snapshot']['treasure']['npc_templates']
    if not native.get('loaded')or native.get('errors'):raise ValueError('original treasure NPC capture incomplete')
    original_bytes=(HERE/'treasure_npc_original.json').read_bytes();original=json.loads(original_bytes);out={}
    for row in original['rows']:
        tid=row['id'];meta=[n for n in native['rows']if n['id']==tid]
        if len(meta)!=1:raise ValueError('original treasure NPC metadata missing')
        meta=meta[0];blob=bytes.fromhex(meta['raw_hex'])
        if len(blob)!=0x288 or hashlib.sha256(blob).hexdigest()!=meta['raw_sha256']or int.from_bytes(blob[:4],'little')!=tid:
            raise ValueError('treasure NPC native raw mismatch')
        attrs=row['attributes']
        if meta['symbol']!=attrs['dwNpcIDName']or meta['name']!=attrs['szName']or meta['level']!=int(attrs['nLevel'])or meta['attribute_template_id']!=int(attrs.get('nTmplID','0')):
            raise ValueError('treasure original/current NPC identity mismatch')
        out[tid]=dict(original=deepcopy(row),native=deepcopy(meta),capture_sha256=hashlib.sha256(raw).hexdigest(),
            original_catalog_sha256=hashlib.sha256(original_bytes).hexdigest())
    # Original actor61..95 ordinary branches use ten distinct fixed NPCs.
    # Existing five higher/rare definitions and their sources are unchanged.
    from identity_native_npc_metadata import LOW_TREASURE_IDS,metadata,original as original_lower,SOURCE_SHA,CATALOG_SHA
    for tid in LOW_TREASURE_IDS:
        if tid in out:raise ValueError('overlapping current lower treasure NPC scope')
        meta=metadata(tid);source=original_lower(tid);a=source['attributes']
        if int(a.get('nTmplID','0'))!=0 or not 1<=int(a['nLevel'])<=95 or a.get('bFighting')not in('1','TRUE'):
            raise ValueError('lower treasure NPC must retain original fixed combat attributes')
        out[tid]=dict(original=dict(source,id=tid),native=meta,capture_sha256=SOURCE_SHA,original_catalog_sha256=CATALOG_SHA)
    return out

def definition(npc_id,actor_level):
    if type(npc_id)is not int or type(actor_level)is not int or not 61<=actor_level<=200:raise ValueError('treasure NPC original level bounds')
    if npc_id not in resources():raise ValueError('selected original treasure NPC not verified in retained capture')
    r=deepcopy(resources()[npc_id]);original=r['original']['attributes'];tid=int(original.get('nTmplID','0'))
    if r['native']['type']not in(2,3)or not r['native']['selectable']or original.get('bFighting')not in('1','TRUE'):
        raise ValueError('treasure NPC is not a verified selectable combat actor')
    policy=None;source=dict(npc_property_sha256=r['original']['sha256'],native_row_sha256=r['native']['raw_sha256'],capture_sha256=r['capture_sha256'])
    if tid:
        if tid not in(27,33)or original['nLevel']!='-1':raise ValueError('unsupported original treasure inheritance')
        base=templates().row(tid,actor_level);attrs=deepcopy(base['attributes']);policy=POLICY
        for key in SCALED_FIELDS:
            coefficient=Decimal(original.get(key,'-1'))
            if not coefficient.is_finite()or coefficient< -1:raise ValueError('treasure NPC coefficient')
            if coefficient>=0:attrs[key]=int(Decimal(str(attrs[key]))*coefficient)
            if not 0<=attrs[key]<2**31:raise ValueError('treasure NPC materialized bounds')
        attrs.update(nTmplID=0,nLevel=actor_level,dwNpcID=npc_id,nINIT_HP=attrs['nMAX_HP'])
        source.update(template_blob_sha256=templates().data['source']['sha256'],base_row_sha256=base['raw_sha256'])
    else:
        attrs=deepcopy(original);attrs['nTmplID']=0
    hp=int(attrs['nMAX_HP']);level=int(attrs['nLevel'])
    if hp<=0 or hp>=2**31 or not 1<=level<=255:raise ValueError('treasure NPC materialized pool bounds')
    return dict(npc_id=npc_id,name=original['szName'],level=level,hp=hp,attributes=attrs,
        camp=int(original.get('dwGang','0')),nature=int(original.get('dwAttitude','0')),resource_verified=True,
        original_definition=r['original'],native_definition=r['native'],source=source,
        composition_policy=policy,official_formula_recovered=False if policy else None,
        on_death_rewards='not-inferred-from-missing-NPC-DropList')

def source_files():
    """Additional exact sources for the shared paid-operation epoch fence."""
    from identity_native_npc_metadata import SOURCE,SOURCE_SHA,CATALOG_SHA
    resources() # Validate the complete old+new join before claiming sources.
    return {HERE/SOURCE:SOURCE_SHA,HERE/'identity_npc_verified_catalog.json':CATALOG_SHA}
