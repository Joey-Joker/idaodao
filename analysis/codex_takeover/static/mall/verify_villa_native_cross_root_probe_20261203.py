"""核对当前完整动作的旧根邻墙输出，使用原Delete作为独立对照。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

HERE=Path(__file__).resolve().parents[2]


def main(token):
    root=HERE/'offline_sessions'
    path=root/(token+'.native_cross_root.json')
    report=json.loads(path.read_bytes())
    if report['owned_sessions']!=[token] or report['error'] is not None or len(report['results'])!=1:
        raise ValueError('native full-dispatch session or result failed')
    session=json.loads((root/(token+'.json')).read_bytes())
    if (session['state']!='complete' or session['replay_cleanup']!='restored'
            or session['firewall_cleanup']!='complete' or session['cleanup_errors']):
        raise ValueError('native session cleanup not complete')
    result=report['results'][0]
    if (not result['completed'] or not result['live_sources_unchanged']
            or not result['original_branch_restored'] or not result['source_vector_destroyed']):
        raise ValueError('native full dispatcher or preservation failed')
    if result.get('execution_mode')!='native_trampoline_after_original_update':
        raise ValueError('direct nested-JS execution is not the native trampoline comparison')
    installed=report.get('installed_patch',False)
    names=(['installed_reparent','delete_endpoint_oracle'] if installed else
           ['baseline_reparent','candidate_reparent','delete_endpoint_oracle','restored_baseline_reparent'])
    cases=result['cases']
    if [c['name'] for c in cases]!=names:raise ValueError('native cases incomplete')
    moving=result['sources'][2]
    updates=[]
    for case in cases:
        if not case['trace'] or not any(row['name']=='root' and 'returned' in row for row in case['trace']):
            raise ValueError('native case lacks observed root calls')
        if not all(case[k] for k in ('original_branch_restored','controller_empty','root_cache_empty','vector_destroyed')):
            raise ValueError('native case cleanup failed')
        primary=[r for r in case['actions'] if r['rid']==moving and r['kind']==case['kind']]
        if len(primary)!=1:raise ValueError('missing or repeated native primary action')
        if case['kind']==1 and primary[0]['parent']!=result['new_parent']:
            raise ValueError('native reparent did not preserve its target root')
        if any(r['kind']!=4 for r in case['actions'] if r not in primary):
            raise ValueError('unexpected extra native action kind')
        updates.append({r['rid']:dict(template=r['merged'],quaternion=r['relative_quaternion'])
                        for r in case['actions'] if r['rid']!=moving and r['kind']==4})
    def same(left,right):
        if left.keys()!=right.keys():return False
        for rid,a in left.items():
            b=right[rid]
            if a['template']!=b['template']:return False
            if a['template'] and min(max(abs(x-y) for x,y in zip(a['quaternion'],b['quaternion'])),
                                      max(abs(x+y) for x,y in zip(a['quaternion'],b['quaternion'])))>.000006:
                return False
        return True
    target,oracle=(0,1) if installed else (1,2)
    if not updates[oracle]:raise ValueError('native Delete oracle had no old-neighbor updates')
    candidate_roots={row['root'] for row in cases[target]['trace'] if row['name']=='frame'
                     and int(row['returned'],16)&255}
    if not {hex(int(result['old_parent'])),hex(int(result['new_parent']))}<=candidate_roots:
        raise ValueError('candidate lacks successful original frames for both real roots')
    if not report['qa_inventory']['restored']:
        raise ValueError('QA stock was not restored')
    if not same(updates[target],updates[oracle]):
        raise ValueError('native candidate differs from independent Delete oracle')
    if not installed and (same(updates[0],updates[2]) or not same(updates[0],updates[3])):
        raise ValueError('full native comparison did not confirm proposed repair and restoration')
    if installed:
        events=report['patch_events']
        if (len(events)!=1 or events[0]['status']!='applied' or events[0]['already_applied']
                or events[0]['full_function_guards']!=6 or result['entry_branch_bytes']!='eb12'
                or any(case['candidate'] for case in cases)):
            raise ValueError('normal startup repair was not independently observed')
    frozen=[]
    for item in report['manifest']:
        if sha256(Path(item['frozen']).read_bytes()).hexdigest()!=item['sha256']:
            raise ValueError('frozen cross-root source changed')
        frozen.append(dict(path=item['path'],sha256=item['sha256'],
            current_source_equal=sha256(Path(item['path']).read_bytes()).hexdigest()==item['sha256']))
    lifecycle=json.loads((root/(token+'.villa_verification.json')).read_bytes())
    if not all(lifecycle[k] for k in ('native_scene_synced','native_player_grounded','native_return_loaded')):
        raise ValueError('native original scene lifecycle failed')
    audit=dict(schema='villa-native-cross-root-audit-v1',as_of='2026-12-03',goal_status='active',
        passed=True,session=token,input_report=dict(path=str(path),sha256=sha256(path.read_bytes()).hexdigest()),
        source_manifests=frozen,old_neighbor_updates=dict(zip(names,updates)),
        oracle_agrees_with_candidate=True,restored_baseline_agrees=None if installed else True,
        entry_branch_preserved=result.get('entry_branch_bytes','7412'),cleanup_verified=True,
        production_patch_applied=installed,permanent_executable_modified=False,
        boundaries=report['boundaries'],producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    output=root/(token+'.native_cross_root.audit.json')
    output.write_text(json.dumps(audit,ensure_ascii=False,indent=2)+chr(10),encoding='utf-8')
    if json.loads(output.read_bytes())!=audit:raise ValueError('cross-root audit readback differs')
    print(json.dumps(dict(path=str(output),passed=True,old_neighbor_updates=audit['old_neighbor_updates'],
        cleanup_verified=True),ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session',required=True)
    main(parser.parse_args().session)
