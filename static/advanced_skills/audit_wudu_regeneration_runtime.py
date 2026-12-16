"""Audit the parent's detached002231 pure resource capture; never a process."""
from pathlib import Path
import collections, hashlib, json, struct

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = ROOT/'static/cultivation/runtime_20261101_002231/events.jsonl'


def compact(fn):
    return {**{k:v for k,v in fn.items() if k!='frames'},
        'frames':[{k:[{'operation_name':c['operation_name'],
                      'arguments':[a.get('value') for a in c.get('arguments',[])],
                      'argument_errors':[a for a in c.get('arguments',[]) if a.get('error')]}
                     for c in frame[k]] for k in ('conditions','operations')}
                  for frame in fn.get('frames',[])]}


def walk(value,path=()):
    if isinstance(value,dict):
        yield path,value
        for k,v in value.items():yield from walk(v,(*path,k))
    elif isinstance(value,list):
        for i,v in enumerate(value):yield from walk(v,(*path,i))


def main():
    snap=next(x['payload']['snapshot'] for line in SOURCE.read_text(encoding='utf-8-sig').splitlines()
              if (x:=json.loads(line)).get('payload',{}).get('kind')=='wudu_regeneration_resources')
    family=[r for r in snap['buffs'] if r.get('group')==171401]
    assert len(family)==10 and sorted(r['level'] for r in family)==list(range(1,11))
    assert len(snap['statements'])==6 and len(snap['buffs'])==16
    assert all(len(r['functions'])==9 and all(f.get('pointer')=='0x0' for f in r['functions'].values()) for r in family)
    assert all(struct.unpack_from('<i',bytes.fromhex(r['raw']),0xa8)[0]==0 for r in family)
    operation_cells=[{'path':list(path),'operation_name':row['operation_name'],
                     'arguments':[a.get('value') for a in row.get('arguments',[])]}
                    for path,row in walk(snap) if 'operation_name' in row]
    candidate_functions=[{'path':list(path),'expression':compact(row['expression'])}
                         for path,row in walk(snap) if isinstance(row.get('expression'),dict)]
    field_errors=[{'path':list(path),'error':row['error']} for path,row in walk(snap) if row.get('error')]
    assert not field_errors and not candidate_functions
    shield=next(r for r in snap['buffs'] if r['id']==171090)
    assert '蜃气不会随时间回复' in shield['description']
    result={
        'source':str(SOURCE),'sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        'read_only':True,'human_constraint':'No guessed20-percent gain is authorized. Original values required.',
        'scope':'All captured Skill/Buff QS members plus recursive operation/behavior-expression discovery; not only a whitelist of expected operation names.',
        'coverage':{'definitions':len(snap['definitions']['rows']),'skill_functions':sum(len(r['functions']) for r in snap['statements']),
            'buffs':len(snap['buffs']),'buff_callbacks':sum(len(r['functions']) for r in snap['buffs']),
            'behavior_count':len(snap['behaviors']),'behavior_events':sum(len(r['events']) for r in snap['behaviors']),
            'buff_missing':snap['buff_missing'],'behavior_missing':snap['behavior_missing'],'field_errors':field_errors},
        'actual_poison_group_index':snap['poison_group_index'],
        'skills':[{**{k:v for k,v in r.items() if k!='functions'},'functions':{n:compact(f) for n,f in r['functions'].items()}} for r in snap['statements']],
        'buffs':[{**{k:v for k,v in r.items() if k!='functions'},'functions':{n:compact(f) for n,f in r['functions'].items()}} for r in snap['buffs']],
        'all_operation_cells':operation_cells,
        'operation_counts':dict(collections.Counter(r['operation_name'] for r in operation_cells)),
        'all_behavior_events':snap['behaviors'],
        'behavior_classes':dict(collections.Counter(e.get('class_name','UNRESOLVED') for r in snap['behaviors'] for e in r['events'])),
        'candidate_expressions':candidate_functions,
        'findings':[
            'Every actual poison group member has9null callbacks andParam0; no gain amount is hidden in this client family snapshot.',
            '17112001PreCast checks three target Buff groups and highlights3000; no activation execution or resource amount.',
            '17103101all8captured functions are null;35percent remains textual conditional knack evidence only.',
            'No captured operation name is ChangeRes/AddRes/Restore/Recover; cost0/.5 and threshold50 are not gains.',
            'All41captured behavior RTTI/events are retained, including adjustDir76/hitUp35; no recovered compiled resource expression.',
            'Missing behaviors171010/171083/171100/171515/99132 stay explicit; no claim that they were decoded.',
            'Shield171090explicitly suppresses time-based regeneration. Base restore0 cannot prove complete absence of skill-controlled or derived time regeneration.',
        ],
        'still_unknown':['Ordinary vs boss/player poison gain; Feique no-hit refund; numeric periodic regeneration rate and activation conditions; rounding and tick interval; original detonation resolver.'],
    }
    (HERE/'wudu_regeneration_runtime_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'coverage':result['coverage'],'operations':result['operation_counts'],'classes':result['behavior_classes']},ensure_ascii=False))


if __name__=='__main__':main()
