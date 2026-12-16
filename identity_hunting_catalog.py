"""Read-only original hunter definitions; no invented capture/damage rewards."""
from pathlib import Path
from functools import lru_cache
from copy import deepcopy
import re,hashlib,xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parent/'static/identity/resource_tables'

def _read(filename,tag,id_field):
    path=ROOT/filename;raw=path.read_bytes()
    tree=ET.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw));rows={}
    for element in tree.iter(tag):
        if id_field not in element.attrib:continue
        key=int(element.attrib[id_field])
        if key in rows:raise ValueError('duplicate original hunter definition')
        rows[key]=dict(element.attrib)
    return rows,{'file':str(path),'sha256':hashlib.sha256(raw).hexdigest()}

@lru_cache(maxsize=1)
def catalog():
    animals,a=_read('Anonymous.AnimalTable_602744683.xml','mAnimalProperty','dwAnimalID')
    traps,b=_read('Anonymous.AnimalTrapTable_1162299198.xml','mAnimalTrapProperty','dwAnimalTrapID')
    damage,c=_read('Data.Table.AnimalTable.HuntingDamageEffectTable_1030794498.xml','m_Items','iID')
    return {'animals':animals,'traps':traps,'damage_effects':damage,'sources':[a,b,c],'runtime_equivalence_verified':False,
        'captured_entity_field':'nDropId is original captured Entity ID, not inventory template',
        'gaps':['animal world spawn/path/AI and mapping to actual live NPC',
                'trap inventory-template to trap-definition mapping and use transaction',
                'exact original capture RNG composition/attempt timing',
                'original shooting damage formula and server target validation',
                'PET48DB..48DD state/cage/withdraw codecs and owned state',
                'nPetCageId must resolve a real item resource before any grant']}

def animal(animal_id):
    if type(animal_id) is not int or animal_id not in catalog()['animals']:raise ValueError('unknown original animal ID')
    return deepcopy(catalog()['animals'][animal_id])

def trap(trap_id):
    if type(trap_id) is not int or trap_id not in catalog()['traps']:raise ValueError('unknown original trap ID')
    return deepcopy(catalog()['traps'][trap_id])

def target_resource_requirements(animal_id,actor_level,action):
    """Only explicit original resource predicates; not complete live eligibility."""
    if type(actor_level) is not int or actor_level<1:raise ValueError('hunter actor level')
    row=animal(animal_id)
    if action=='shoot':
        if row.get('bCanBeShot','0') not in ('1','TRUE','true'):raise ValueError('original animal is not shootable')
        if actor_level<int(row.get('nShootNeedLv',0)):raise ValueError('original shooting actor-level requirement')
    elif action=='capture':
        if row.get('bCanBeTrapped','0') not in ('1','TRUE','true'):raise ValueError('original animal is not trappable')
    else:raise ValueError('hunter target action')
    return {'animal_id':animal_id,'action':action,'original':row,
        'captured_entity_id':int(row.get('nDropId',0)),'pet_id':int(row.get('nPetId',0)),
        'cage_id_requires_item_validation':int(row.get('nPetCageId',0)),
        'live_validation_required':True,'grants':[]}
