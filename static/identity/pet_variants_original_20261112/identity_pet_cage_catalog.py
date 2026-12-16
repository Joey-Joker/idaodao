"""Read-only full PetTable125 -> original associated cage script join.

Independent from trappable AnimalTable coverage; it grants no capture ability.
Exact simple ActorAddPet effects only. Mismatched associated IDs and complex
scripts are recorded explicitly and never silently accepted.
"""
import copy
import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path
import identity_hunting_pet_catalog as pets

HERE = Path(__file__).resolve().parent
SOURCES = {
    'static/gifts/item_gift_rows.json': '3adb31ff46a573ebd31a2341408ae21130dd1ea571ea85e428a9730db9078499',
    'static/mall/item_catalog.json': '8946b743bca4f2c961280e6173aa76569cd978492da041b565a8a23fec6fc73b',
}


@lru_cache(maxsize=1)
def _catalog():
    documents = {}
    for path, expected in SOURCES.items():
        blob = (HERE/path).read_bytes()
        if hashlib.sha256(blob).hexdigest() != expected:
            raise ValueError('original cage source SHA changed: '+path)
        documents[path] = json.loads(blob)['items']
    scripts = documents['static/gifts/item_gift_rows.json']
    actual = documents['static/mall/item_catalog.json']
    rows = []
    accepted = {}
    for pid, resource in pets.catalog().items():
        source = resource['original']
        tid = int(source['iAssociatedItemID'])
        script = scripts.get(str(tid))
        normal = actual.get(str(tid))
        reason = None
        match = re.fullmatch(r'ActorAddPet\((\d+),\s*(\d+)\)', script['other_effect']) if script else None
        if not script or not normal:
            reason = 'original_associated_item_missing'
        elif not match:
            reason = 'not_exact_simple_ActorAddPet_script'
        elif int(match[1]) != pid:
            reason = 'associated_item_script_targets_different_pet'
        elif int(match[2]) not in (1, 2, 3):
            reason = 'unsupported_original_gender_mask'
        elif script['condition'] != 'return ActorCanAddPet()' or normal['kind'] != 'normal' or normal['ext_param_type'] != 0:
            reason = 'original_associated_cage_condition_or_kind'
        elif any(script[k] for k in ('skill','preprocess','extra_type','cost_item','quest','active_open','multi_select','choose_num','reward_id','gift_drop_ctrl')):
            reason = 'complex_original_cage_effect'
        elif script['use_num'] != 1 or script['batch_max'] != 1 or script['other_batch_effect'] or script['use_rewards']:
            reason = 'complex_original_cage_batch'
        row = dict(pet_id=pid,pet_name=source['szPetName'],template_id=tid,eligible=reason is None,
                   reason=reason,original_script=script['other_effect'] if script else None,
                   original_pet=copy.deepcopy(source),source_sha256=pets.SOURCE_SHA)
        if reason is None:
            if tid in accepted:
                raise ValueError('ambiguous original cage associated ID')
            entry = dict(template_id=tid,pet_id=pid,gender_rule=int(match[2]),
                         raw=copy.deepcopy(script),normal=copy.deepcopy(normal),source_sha256=dict(SOURCES))
            accepted[tid] = entry
        rows.append(row)
    if len(rows) != 125:
        raise ValueError('original full125 pet-associated coverage')
    return dict(schema='original-pet-associated-cage125-v1',rows=rows,cages=accepted,
                sources=dict(SOURCES),pet_table_sha256=pets.SOURCE_SHA)


def catalog():
    return copy.deepcopy(_catalog())


def cage(template_id):
    if type(template_id) is not int:
        raise ValueError('original cage template integer')
    try:
        return copy.deepcopy(_catalog()['cages'][template_id])
    except KeyError:
        raise ValueError('not exact simple original associated pet cage') from None


def for_pet(pet_id):
    if type(pet_id) is not int:
        raise ValueError('original pet template integer')
    source = pets.row(pet_id)['original']
    result = cage(int(source['iAssociatedItemID']))
    if result['pet_id'] != pet_id:
        raise ValueError('original associated cage does not target this pet')
    return result
