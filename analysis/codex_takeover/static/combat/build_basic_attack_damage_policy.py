"""Reproduce the explicitly approved local Shaolin basic-damage template.

Reads retained source files only. It never edits an original row, game save,
common damage formula, client process or shared production module.
"""
from pathlib import Path
import hashlib,json,struct

HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
POLICY='approved-offline-shaolin-basic-damage-template-v1'
PROFILE='static/careers/career_runtime_profiles.json'
DONORS='static/combat/f885eed33a044a09b05394f800e79e86_basic_legacy_basics.json'
DESTINATIONS='static/combat/65b19ffb1e734b85860f414ad20e25c2_entry_conditions_batch4.json'
PAIRS=((11001101,13118101),(11001201,13118401),(11001301,13118501))

def read(path):return json.loads((CORE/path).read_text(encoding='utf8'))
def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def reference(path):return dict(path=path,sha256=hashlib.sha256((CORE/path).read_bytes()).hexdigest())
def captured(path):
    data=read(path)
    if not data['capture_complete']or not data['conditions'].get('stable',True):
        raise ValueError('Original basic damage source incomplete')
    return {r['id']:r for r in data['conditions']['rows']}

def build():
    profile=read(PROFILE)['profiles']['6'];original={r['id']:r for r in profile['resources']['rows']}
    own=original[11003101];own_type=own['words'][24]
    if own_type!=12:raise ValueError('Original Shaolin own BEADS damage type changed')
    donors=captured(DONORS);destinations=captured(DESTINATIONS);rows={}
    for child,donor in PAIRS:
        dst=destinations[child];src=donors[donor]
        raw=bytes.fromhex(dst['raw_hex']);srcraw=bytes.fromhex(src['raw_hex'])
        if struct.unpack_from('<5I',raw,0x60)!=(0,0,0,0,0)or original[child]['words'][24:29]!=[0]*5:
            raise ValueError('Original zero-coefficient Shaolin child scope changed')
        if src['words'][25:29]!=list(struct.unpack_from('<4I',srcraw,0x64))or src['words'][25:29]!=original[donor]['words'][25:29]:
            raise ValueError('Original donor coefficients differ across retained sources')
        derived=[own_type,*src['words'][25:29]]
        rows[str(child)]=dict(id=child,root=11001001,career=6,
            original_words24_29=dst['words'][24:29],projected_words24_29=derived,
            original_raw_sha256=hashlib.sha256(raw).hexdigest(),original_raw_size=len(raw),
            original_functions_sha256=digest(dst['functions']),destination_source=DESTINATIONS,
            coefficient_source=dict(skill_id=donor,word_indexes=[25,26,27,28],
                words=src['words'][25:29],raw_sha256=hashlib.sha256(srcraw).hexdigest(),source=DONORS),
            damage_type_source=dict(career=6,skill_id=11003101,word_index=24,value=own_type,source=PROFILE))
    return dict(schema='approved-local-basic-attack-damage-policy-v1',policy=POLICY,
        approval=dict(source='Human selection in the current conversation, confirmed by the parent agent',
            choice='采用少林本地伤害模板恢复可玩',
            meaning='Use an explicit local peer-basic template with actual player attack/defense/critical calculations; do not claim recovered original Shaolin server coefficients.'),
        sources=[reference(p)for p in(PROFILE,DONORS,DESTINATIONS)],rows=rows,
        restrictions=['Only career6 learned root11001001 and its exact three original zero-coefficient children.',
            'Take only donor words25:29; keep Shaolin own BEADS damage type12 instead of donor FIST4.',
            'Project before the existing authorized enhancement leaf scalar pass; no new damage formula or independent damage settlement.',
            'Preserve original raw_hex,raw_sha256,functions and all other words. Repeated identical projection is idempotent.',
            'This is an approved local playability template, not recovered original server damage.'])

def main():
    target=HERE/'basic_attack_damage_policy.json';result=build()
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(path=str(target),sha256=hashlib.sha256(target.read_bytes()).hexdigest(),rows=len(result['rows']))))

if __name__=='__main__':main()
