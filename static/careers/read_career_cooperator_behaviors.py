"""Read original behavior groups for all learned career cooperator closures.

Only the explicitly named running owned session may be attached. The injected
script reads fixed resource layouts; it contains no hooks or gameplay calls.
All artifacts stay beside this standalone diagnostic. Not REA Evidence.
"""
from pathlib import Path
import argparse
import datetime
import hashlib
import json
import re
import sys
import threading

HERE=Path(__file__).resolve().parent
APP=HERE.parents[1]
sys.path.insert(0,str(APP))


def targets():
    path=HERE/'career_runtime_profiles.json'
    raw=path.read_bytes();profiles=json.loads(raw)['profiles']
    found=[];coverage=[]
    for key,profile in sorted(profiles.items(),key=lambda pair:int(pair[0])):
        rows={r['id']:r for r in profile['resources']['rows']}
        seen=set();missing=set();queue=list(profile['skills'])
        while queue:
            sid=queue.pop()
            if sid in seen:continue
            seen.add(sid)
            if sid not in rows:missing.add(sid);continue
            queue.extend(rows[sid]['subSkills']['values'])
        selected=[dict(career=int(key),skill=sid,behavior=rows[sid]['behaviorID'],
                       cooperatorType=rows[sid]['selection']['cooperatorType'])
                  for sid in sorted(seen-missing)
                  if rows[sid]['behaviorID'] and rows[sid]['selection']['cooperatorType']]
        found.extend(selected)
        coverage.append(dict(career=int(key),name=profile['name'],learnedRoots=profile['skills'],
                             closureCount=len(seen),missing=sorted(missing),targetCount=len(selected)))
    return dict(schema='all-career-learned-subskill-cooperators-v1',read_only=True,
                source=str(path),source_sha256=hashlib.sha256(raw).hexdigest(),
                scope='saved learned roots and recursive subSkills; nonzero behavior and cooperatorType',
                careers=coverage,targets=found)


def summarize(rows,catalog):
    summary=[]
    for row in rows:
        if row.get('kind')!='career_cooperator_behavior':continue
        groups={}
        for ev in row['events']:
            if not ev['enabled']:continue
            key=(ev['group'],ev['usage'],ev['type'])
            groups[key]=groups.get(key,0)+1
        summary.append({**{k:row[k]for k in ('career','skill','behavior','cooperatorType')},
                        'enabledGroups':[dict(group=g,usage=u,type=t,count=n)for(g,u,t),n in sorted(groups.items())],
                        'enabledPuppetEvents':sum(n for(g,u,t),n in groups.items()if g=='puppet'),
                        'error':row.get('error')})
    done=[r for r in rows if r.get('kind')=='career_cooperator_scan_done']
    return dict(schema='all-career-cooperator-live-groups-v1',read_only=True,method='bounded Frida resource reads; NOT REA Evidence',
                source_sha256=catalog['source_sha256'],coverage=done[-1]if done else None,skills=summary)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session')
    parser.add_argument('--pid',type=int)
    parser.add_argument('--build-only',action='store_true')
    args=parser.parse_args()
    catalog=targets()
    target_file=HERE/'career_cooperator_targets.json'
    target_file.write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding='utf8')
    if args.build_only:
        print(json.dumps(dict(targets=len(catalog['targets']),careers=len(catalog['careers']),output=str(target_file))))
        return
    if not args.session or re.fullmatch('[0-9a-f]{32}',args.session)is None or not args.pid:
        parser.error('--session and --pid are required for live reads')
    import offline_prototype as owned
    import frida
    record_path=owned.RUNS/(args.session+'.json');record=owned.load_record(record_path)
    if(record.get('token')!=args.session or record.get('state')!='running' or record.get('root')!=str(APP.parents[1])
       or record.get('game_sha256')!=owned.EXPECTED_EXE or record.get('game',{}).get('pid')!=args.pid
       or Path(record['game']['exe']).resolve()!=owned.EXE.resolve() or owned.sha(owned.EXE)!=owned.EXPECTED_EXE):
        raise ValueError('Exact running owned session/PID/build required')
    for key in ('owner','game'):
        handle=owned.owned_handle(record[key])
        if not handle:raise ValueError('Owned process image/creation changed: '+key)
        owned.close(handle)
    template=HERE/'read_career_cooperator_behaviors.js'
    source=template.read_text(encoding='utf8').replace('__TARGETS__',json.dumps(catalog['targets']))
    if '__TARGETS__'in source:raise ValueError('Unexpanded diagnostic targets')
    stamp=datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    stem=HERE/(args.session+'_cooperator_groups_'+stamp)
    output=stem.with_suffix('.jsonl');summary_file=stem.with_suffix('.summary.json')
    done=threading.Event();rows=[];errors=[]
    metadata=dict(kind='career_cooperator_scan_identity',session=args.session,game=record['game'],owner=record['owner'],
                  read_only=True,script_sha256=hashlib.sha256(source.encode()).hexdigest(),
                  target_source_sha256=catalog['source_sha256'],native_calls=False,gameplay_actions=False,
                  method='bounded resource reads via Frida; NOT REA Evidence')
    with output.open('x',encoding='utf8')as stream:
        stream.write(json.dumps(metadata,ensure_ascii=False)+'\n');stream.flush()
        def message(msg,data):
            row=msg['payload']if msg['type']=='send'else dict(kind='frida_error',message=msg)
            rows.append(row);stream.write(json.dumps(row,ensure_ascii=False)+'\n');stream.flush()
            if msg['type']=='error':errors.append(msg);done.set()
            if row.get('kind')=='career_cooperator_scan_done':done.set()
        session=frida.get_local_device().attach(args.pid)
        try:
            script=session.create_script(source);script.on('message',message);script.load()
            if not done.wait(30):raise TimeoutError('Bounded one-shot resource capture incomplete')
        finally:session.detach()
    result=summarize(rows,catalog);result.update(session=args.session,game=record['game'],jsonl=str(output))
    summary_file.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    coverage=result['coverage']
    print(json.dumps(dict(output=str(output),summary=str(summary_file),coverage=coverage),ensure_ascii=False))
    if errors or not coverage or coverage.get('error')or coverage.get('failed')or coverage.get('missing'):
        raise RuntimeError('Resource capture incomplete; inspect retained JSONL and summary')


if __name__=='__main__':main()
