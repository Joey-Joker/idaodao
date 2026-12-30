"""Merge original captured FullSkill rows; record20Boss coverage and missing IDs."""
from pathlib import Path
import argparse,copy,hashlib,json,struct

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
MECHANIC_SKILLS=(233531,233532,233533,233534,233535,233536,233537,233538)


def requested_bosses():
    path=BASE/'static/dungeons/offline_content.json'
    data=json.loads(path.read_text(encoding='utf8'))
    bosses=[]
    for mid,area in data['maps'].items():
        for boss in area['bosses']:
            bosses.append({'map_id':int(mid),'boss_id':boss['boss_id'],
                'template_id':boss['template_id'],'name':boss['name'],
                'skills':boss['skills'],'basic_attack_skill':boss.get('basic_attack_skill')})
    if len(bosses)!=20:raise ValueError('expected current20Boss source catalog')
    ids=sorted({skill for b in bosses for skill in b['skills']+
        ([b['basic_attack_skill']] if b['basic_attack_skill'] else [])}|set(MECHANIC_SKILLS))
    return bosses,ids


def candidates(data):
    if isinstance(data,dict):
        if type(data.get('id')) is int and len(data.get('words',[]))>=32 and 'behaviorID' in data:
            yield data
        else:
            for value in data.values():yield from candidates(value)
    elif isinstance(data,list):
        for value in data:yield from candidates(value)


def build(paths):
    bosses,wanted=requested_bosses()
    rows={};origins={};sources=[]
    for path in paths:
        path=Path(path).resolve()
        raw=path.read_bytes();data=json.loads(raw.decode('utf-8-sig'))
        if (data.get('truncated') or data.get('snapshot',{}).get('skills',{}).get('truncated')
            or data.get('snapshot_meta',{}).get('truncated')):
            raise ValueError('truncated source '+str(path))
        source=str(path.relative_to(BASE))
        sources.append({'path':source,'sha256':hashlib.sha256(raw).hexdigest(),'length':len(raw)})
        for row in candidates(data):
            if row.get('error') or row['words'][0]!=row['id']:continue
            # Later read is allowed to replace pointer addresses; original
            # scalar fields are recorded exactly, never averaged/reconstructed.
            rows[row['id']]=copy.deepcopy(row);origins[row['id']]=source
    selected={};todo=list(wanted);missing=set()
    while todo:
        skill=todo.pop()
        if skill in selected or skill in missing:continue
        if skill not in rows:missing.add(skill);continue
        selected[skill]=rows[skill]
        todo+=rows[skill].get('subSkills',{}).get('values',[])
    def direct(skill):
        r=selected.get(skill)
        if not r:return False
        w=r['words'];f=lambda i:struct.unpack('<f',struct.pack('<I',w[i]))[0]
        signed=lambda i:struct.unpack('<i',struct.pack('<I',w[i]))[0]
        return bool(r.get('behaviorID') and 1<=signed(24)<=15 and
                    (signed(25)>0 or f(26)>0 or f(28)>0))
    for b in bosses:
        b['available_skills']=[s for s in b['skills'] if s in selected]
        b['missing_skills']=[s for s in b['skills'] if s not in selected]
        b['direct_damage_candidates']=[s for s in b['skills'] if direct(s)]
        b['ranged_direct_candidates']=[s for s in b['direct_damage_candidates']
            if max(selected[s].get('selection',{}).get('distanceMax',0),
                   selected[s].get('selection',{}).get('range',0))>0]
        b['candidate_note']='original fields only; validity does not prove original AI choice, schedule, targeting or conditional Logic'
        if b['template_id']==20110003:
            b['offline_cross_boss_basic_proposal']={'skill_id':62105,
                'available':62105 in selected,'source_template_id':10105649,
                'difference':'offline reconstruction: Xiaosiwu has no recovered original AI skill list; reuse original Xiejin basic skill parameters, not original Xiaosiwu behavior'}
    return {'schema':'original-dungeon-npc-skill-capture','version':1,'requested':wanted,
        'resources':{'rows':[selected[k] for k in sorted(selected)]},'missing':sorted(missing),
        'complete_requested':not(set(wanted)&missing),'sources':sources,
        'row_sources':{str(k):origins[k] for k in sorted(selected)},'bosses':bosses,
        'policy':'Original captured FullSkill rows, no invented parameters. Missing compiled Logic/AI stays unknown; declared child dependencies retained.'}


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--capture',action='append',default=[])
    ap.add_argument('--output',default=str(HERE/'dungeon_npc_skills.json'));args=ap.parse_args()
    paths=[HERE/'current_combat_capture.json',BASE/'static/careers/career_runtime_profiles.json',
           HERE/'all_dungeon_npc_skills.json']
    paths += [Path(p) for p in args.capture]
    result=build(paths)
    Path(args.output).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'path':args.output,'bosses':len(result['bosses']),
        'rows':len(result['resources']['rows']),'requested':len(result['requested']),
        'missing':result['missing'],'complete_requested':result['complete_requested']},ensure_ascii=False))


if __name__=='__main__':main()
