"""Original cage and trap-item scripts; exact trap-definition keys stay separate.

The approved offline association joins unique exact names and original level
limits. It retains the native table ID; it is not recovered server linkage.
"""
import copy,json,re,hashlib,struct
from pathlib import Path
from functools import lru_cache
import identity_hunting_catalog as animals
HERE=Path(__file__).resolve().parent
TRAP_BINDING_POLICY='offline-trap-item-unique-name-level-native-row-v1'

@lru_cache(maxsize=1)
def _catalog():
    path=HERE/'static/gifts/item_gift_rows.json';blob=path.read_bytes();doc=json.loads(blob);items=doc['items']
    actual=json.loads((HERE/'static/mall/item_catalog.json').read_text('utf8'))['items']
    current_path=HERE/'static/identity/activity_resources_20261101_095710.json';current_bytes=current_path.read_bytes();current=json.loads(current_bytes)
    if current.get('read_only')is not True or current.get('method')!='ReadProcessMemory':raise ValueError('owned current capture item provenance')
    current_rows={r['template_id']:r for r in current['snapshot']['hunting_items']['rows']}
    traps={}
    for tid in range(30102001,30102009):
        r=items[str(tid)];n=actual[str(tid)]
        if r['other_effect']!=f'ActorPutAnimalTrap({tid})'or f'ActorCanPutAnimalTrap({tid})'not in r['condition']or 'ActorHasIdentity(7)'not in r['condition']:raise ValueError('original trap item scripts changed')
        if r['skill']or r['use_num']!=1 or r['batch_max']!=1 or r['preprocess']or r['extra_type']or r['cost_item']:raise ValueError('original trap complex effect unsupported')
        if n['kind']!='normal'or n['ext_param_type']!=0:raise ValueError('original trap normal item changed')
        now=current_rows[tid];raw=bytes.fromhex(now['raw'])
        if len(raw)!=0x6e8 or hashlib.sha256(raw).hexdigest()!=now['raw_sha256']or struct.unpack_from('<I',raw)[0]!=tid:raise ValueError('current trap item raw identity/SHA')
        if now['name']!=n['name']or now['other_effect']!=r['other_effect']or now['use_condition']!=r['condition']or now['skill_effect']!=0:raise ValueError('current trap effect disagrees with original catalog')
        if struct.unpack_from('<i',raw,0x18)[0]!=r['min_level']:raise ValueError('current trap original level changed')
        traps[tid]=dict(template_id=tid,raw=copy.deepcopy(r),normal=copy.deepcopy(n),
            current_source_sha256=hashlib.sha256(current_bytes).hexdigest(),current_raw_sha256=now['raw_sha256'])
    cages={};eligible={};excluded=[]
    source=json.loads((HERE/'static/identity/hunting_source_join.json').read_text('utf8'))
    npcs={int(r['attributes']['dwNpcID']):r for r in source['npc_rows']}
    for aid,a in animals.catalog()['animals'].items():
        if a.get('bCanBeTrapped')!='1':continue
        cid=int(a['nPetCageId']);r=items.get(str(cid));n=actual.get(str(cid));npc=npcs.get(aid)
        match=re.fullmatch(r'ActorAddPet\((\d+),\s*(\d+)\)',r['other_effect'])if r else None
        if not match or not n or not npc or r['condition']!='return ActorCanAddPet()'or int(match[1])!=int(a['nPetId']):
            excluded.append(dict(animal_id=aid,cage_id=cid,reason='not_exact_original_pet_cage_script'));continue
        if r['skill']or r['preprocess']or r['extra_type']or r['use_num']!=1 or n['kind']!='normal'or n['ext_param_type']!=0:raise ValueError('original cage complex effect unsupported')
        attr=npc['attributes']
        if attr.get('enumNpcType')!='ET_ANIMAL'or int(attr.get('dwAnimalID',0))!=aid or int(attr.get('nTmplID',0)):continue
        cages[cid]=dict(template_id=cid,pet_id=int(match[1]),pet_parameter=int(match[2]),gender_rule=int(match[2]),raw=copy.deepcopy(r),normal=copy.deepcopy(n))
        eligible[aid]=dict(animal_id=aid,cage_id=cid,original=copy.deepcopy(a),original_definition=copy.deepcopy(npc))
    return dict(traps=traps,cages=cages,animals=eligible,excluded=excluded,
        source=dict(path=str(path),sha256=hashlib.sha256(blob).hexdigest(),original_snapshot=doc['source']))

def trap_item(template_id):
    try:return copy.deepcopy(_catalog()['traps'][template_id])
    except KeyError:raise ValueError('not exact original ordinary trap item')from None
def cage(template_id):
    try:return copy.deepcopy(_catalog()['cages'][template_id])
    except KeyError:raise ValueError('not exact original pet cage')from None
def capture_animal(animal_id):
    try:return copy.deepcopy(_catalog()['animals'][animal_id])
    except KeyError:raise ValueError('original ordinary cage yield unavailable')from None
def coverage():return dict(trap_items=len(_catalog()['traps']),cage_items=len(_catalog()['cages']),ordinary_capture_animals=len(_catalog()['animals']),excluded=copy.deepcopy(_catalog()['excluded']))

def verified_trap_definitions(snapshot,*,binding_policy=None):
    """Verify current64B rows; optional explicitly approved unique-name join."""
    if binding_policy not in(None,TRAP_BINDING_POLICY):raise ValueError('trap item binding policy')
    if(type(snapshot)is not dict or snapshot.get('schema')!='original-hunting-trap-table-rpm-v1'or snapshot.get('read_only')is not True
        or snapshot.get('source_table')!=0x318 or snapshot.get('stride')!=0x40 or type(snapshot.get('rows'))is not list):raise ValueError('original current trap snapshot provenance')
    out={};seen=set();names=('nEffectTimeSec','nEffectRange','nCaptureRate1','nCaptureRate2','nCaptureRatePreyer','nCaptureRateReptile','nCaptureRateRare','nCaptureLvLowerLimit','nCaptureLvUpperLimit')
    for row in snapshot['rows']:
        raw=bytes.fromhex(row['raw']);tid=row['dwAnimalTrapID']
        if len(raw)!=64 or struct.unpack_from('<I',raw)[0]!=tid or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']or tid in seen:raise ValueError('original current trap raw identity/hash')
        seen.add(tid)
        if any(row.get(name)!=value for name,value in zip(names,struct.unpack_from('<9i',raw,0x18))):raise ValueError('original current trap raw fields')
        item_id=tid if tid in _catalog()['traps'] else None
        if item_id is None and binding_policy==TRAP_BINDING_POLICY:
            matches=[iid for iid,item in _catalog()['traps'].items()
                if item['normal']['name']==row['szGeneralDesc'] and item['raw']['min_level']==row['nCaptureLvUpperLimit']]
            if len(matches)>1:raise ValueError('ambiguous original trap name/level association')
            if matches:item_id=matches[0]
        if item_id is None:continue
        if not 1<=row['nEffectTimeSec']<=86400 or not 1<=row['nEffectRange']<=100000 or not 0<=row['nCaptureLvLowerLimit']<=row['nCaptureLvUpperLimit']<=255:raise ValueError('original trap duration/range/level')
        if any(not 0<=row[k]<=100 for k in names[2:7]):raise ValueError('original trap probability bounds')
        if item_id in out:raise ValueError('duplicate original trap item association')
        out[item_id]=dict(copy.deepcopy(row),native_verified=True,item_id=item_id,source_trap_id=tid,
            mapping_policy='exact-current-item-ID-only' if item_id==tid else TRAP_BINDING_POLICY)
    return dict(definitions=out,missing=sorted(set(_catalog()['traps'])-set(out)),mapping_policy=binding_policy or'exact-current-item-ID-only')

@lru_cache(maxsize=1)
def current_trap_definitions():
    path=HERE/'static/identity/activity_resources_20261101_095857.json';blob=path.read_bytes();doc=json.loads(blob)
    if doc.get('read_only')is not True or doc.get('method')!='ReadProcessMemory':raise ValueError('owned current trap provenance')
    result=verified_trap_definitions(doc['snapshot']['trap_table'],binding_policy=TRAP_BINDING_POLICY)
    if result['missing']:raise ValueError('incomplete current trap item association')
    for row in result['definitions'].values():row['source_file_sha256']=hashlib.sha256(blob).hexdigest()
    return result
