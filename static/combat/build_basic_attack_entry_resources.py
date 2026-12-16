"""Join fixed retained basic-attack observations; no live/process operations."""
from pathlib import Path
import copy,hashlib,json,struct

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[1]
ROOTS={0:18101001,1:16105001,2:15306001,3:13118001,5:17100001,
       6:11001001,7:12112001,8:19107001,9:20005001,10:11115001,
       11:11141018,12:11150001,13:11160001}
SLOTS={'CostExtraFunc','NeedsCostExtraFunc','NeedsStatusFunc','SelectPositionFunc',
       'OnLearnFunc','PreCastFunc','LogicFunc','ShowInDynamicFunc'}
LEGACY='static/combat/f885eed33a044a09b05394f800e79e86_basic_legacy_basics.json'
WUDU='static/combat/f885eed33a044a09b05394f800e79e86_basic_wudu_precast.json'
OLD='static/combat/basic_attack_wudu_retained_material.json'

def load(path):return json.loads((CORE/path).read_text(encoding='utf8'))
def reference(path):return dict(path=path,sha256=hashlib.sha256((CORE/path).read_bytes()).hexdigest())
def grouping(row):
    raw=bytes.fromhex(row['raw_hex'])
    kind=struct.unpack_from('<i',raw,0x78)[0]
    group,sn,param=struct.unpack_from('<iif',raw,0x98)
    return dict(type=kind,id=group,sequence_number=sn,parameter=param,parameter_unit=None,
                raw_hex=raw[0x98:0xa4].hex())

def build():
    rows={};row_sources={};used=set()
    def merge(path,selected=None):
        document=load(path)
        if 'conditions'in document:
            if not document['capture_complete']or not document['conditions'].get('stable',True):
                raise ValueError('Incomplete original capture')
            captured=document['conditions']['rows']
        else:captured=document['rows']
        for row in captured:
            sid=row['id']
            if selected is not None and sid not in selected:continue
            rows[sid]=copy.deepcopy(row);row_sources[sid]=path
    for index in range(1,7):
        merge(f'static/combat/65b19ffb1e734b85860f414ad20e25c2_entry_conditions_batch{index}.json')
    merge(OLD,{17100101,17100201,17100301})
    merge(LEGACY)
    merge(WUDU)
    careers=load('static/careers/career_skill_profiles.json')['careers']
    profiles=load('static/careers/career_runtime_profiles.json')['profiles']
    original={r['id']:r for r in profiles['5']['resources']['rows']}
    tips={r['id']:r for r in load('static/skills/description_lua_audit.json')['rows']}
    entries={};wanted={}
    for career,root in ROOTS.items():
        row=rows[root];declared=row['subSkills']['values']
        expected=original[root]['subSkills']['values']
        if declared!=expected:raise ValueError('Original declaration mismatch')
        stage_rows=[rows[s]for s in declared]
        stage_rows.sort(key=lambda r:grouping(r)['sequence_number'])
        stages=[r['id']for r in stage_rows]
        for index,child in enumerate(stage_rows,1):
            group=grouping(child)
            if group['type']not in(2,7)or group['id']!=root or group['sequence_number']!=index:
                raise ValueError('Noncanonical original numbered stages')
        for member in(row,*stage_rows):
            sid=member['id'];raw=bytes.fromhex(member['raw_hex'])
            if struct.unpack_from('<I',raw)[0]!=sid or set(member['functions'])!=SLOTS:
                raise ValueError('Original row identity or callback slot mismatch')
            if any(a.get('captured')is False for fn in member['functions'].values()
                   for frame in fn.get('frames',[])for section in('conditions','operations')
                   for cell in frame[section]for a in cell['arguments']):
                raise ValueError('Partial original QS arguments')
            member['cast_group']=grouping(member)
            member['source']=row_sources[sid]
            wanted[str(sid)]=member;used.add(row_sources[sid])
        principal=next(p for p in careers[career]['principal_skills']if p['skill_id']==root)
        entries[str(root)]=dict(career=career,name=tips.get(root,{}).get('name')or principal['name'],
            mode='combo',stages=stages,declared_stages=declared,
            root_cast_group=grouping(row),stage_cast_groups=[grouping(r)for r in stage_rows],
            input_mapping_unproved=root==13118001,
            continuation_window_policy='existing explicit offline combo window; raw CastGroupParam unit not proved',
            source=row_sources[root])
        if root==13118001:
            entries[str(root)]['input_mapping_note']=(
                'Original tooltip says three presses/three styles, but native rows contain five consecutive '
                'MULTI SN phases. SN2 and SN4 have zero damage coefficients. No QS callback schedules '
                'the later phase. Five numbered stages are preserved without claiming five native key presses.')
    used.update(('static/careers/career_runtime_profiles.json','static/careers/career_skill_profiles.json',
        'static/careers/SKILL_PROFILE_AUDIT.txt','static/skills/description_lua_audit.json',
        'static/dungeons/runtime_20261031_091121/events.jsonl'))
    return dict(schema='original-numbered-basic-attack-entry-resources-v1',
        evidence_type='retained native definitions and full typed compiled callback observations',
        entries=entries,rows=wanted,sources=[reference(p)for p in sorted(used)],
        caveats=['Original CastGroupParam units, native held-key repeats, move-cancel windows and automatic phase scheduling remain unproved.',
            'The local one-accepted-input-per-numbered-phase scheduler is offline policy; Gaibang three-press/five-phase mapping is not recovered.',
            'Tangmen direct strengthened root14119001 is intentionally excluded; no fabricated numbered stages.'])

def main():
    result=build();target=HERE/'basic_attack_entry_resources.json'
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(entries=len(result['entries']),rows=len(result['rows']),
        sha256=hashlib.sha256(target.read_bytes()).hexdigest(),sources=len(result['sources']))))

if __name__=='__main__':main()
