"""复核当前游戏根缓存证据、候选对照、计时及隔离会话清理。"""
import argparse
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parents[2]


def main(token):
    path = HERE/'offline_sessions'/(token+'.native_root_cache.json')
    raw = path.read_bytes()
    report = json.loads(raw)
    if report['owned_sessions'] != [token] or report['error'] is not None:
        raise ValueError('native root-cache session failed or identity differs')
    session = json.loads(path.with_name(token+'.json').read_bytes())
    if (session['state'] != 'complete' or session['backend'] != 'native_local_server'
            or session['replay_cleanup'] != 'restored' or session['firewall_cleanup'] != 'complete'
            or session['cleanup_errors']):
        raise ValueError('native local session did not finish with complete cleanup')
    manifests = []
    for item in report['manifest']:
        frozen, source = Path(item['frozen']), Path(item['path'])
        if sha256(frozen.read_bytes()).hexdigest() != item['sha256']:
            raise ValueError('frozen native probe source changed')
        manifests.append(dict(path=str(source), sha256=item['sha256'],
            current_source_equal=sha256(source.read_bytes()).hexdigest() == item['sha256']))
    if len(report['results']) != 1:
        raise ValueError('expected one completed native probe')
    result = report['results'][0]
    if (not result['completed'] or not result['live_source_unchanged']
            or not result['original_function_unchanged'] or result['original_code_changed']
            or result['scene_or_network_submitted']):
        raise ValueError('native probe completion or preservation failed')
    cases = result['cases']
    if [row['name'] for row in cases] != ['original', 'relocated_original', 'recompute_candidate']:
        raise ValueError('expected original, relocation control and candidate')
    parents = report['config']['parents']
    for index, case in enumerate(cases):
        if not case['cache_cleaned'] or len(case['queries']) != len(parents):
            raise ValueError('native case query count or cleanup differs')
        expected = parents if index == 2 else [parents[0]]*len(parents)
        if [q['returned'] for q in case['queries']] != expected:
            raise ValueError('native root result differs from declared comparison')
        if [q['parent'] for q in case['queries']] != parents or any(q['count'] != 1 for q in case['queries']):
            raise ValueError('native input or cache cardinality differs')
    timings = {}
    expected_checksum = str((int(parents[0])*report['config']['repeats']) % (1 << 64))
    for name in [case['name'] for case in cases]:
        rows = [b for b in result['benchmarks'] if b['name'] == name]
        if len(rows) != 3 or [b['trial'] for b in rows] != [0, 1, 2]:
            raise ValueError('native timing trials incomplete')
        if any(not isfinite(b['seconds']) or b['seconds'] <= 0 or b['checksum'] != expected_checksum
               or b['repeats'] != report['config']['repeats'] or b['cache_count'] != 1 for b in rows):
            raise ValueError('native timing checksum, count or clock failed')
        timings[name] = dict(median_seconds=median(b['seconds'] for b in rows),
            median_ns_per_query=median(b['seconds'] for b in rows)*1e9/report['config']['repeats'])
    lifecycle_path = path.with_name(token+'.villa_verification.json')
    lifecycle = json.loads(lifecycle_path.read_bytes())
    for key in ('native_scene_synced', 'native_player_grounded', 'native_return_loaded'):
        if not lifecycle[key]:
            raise ValueError('original scene lifecycle did not complete: '+key)
    outcome = dict(schema='villa-native-root-cache-audit-v1', as_of='2026-12-03', goal_status='active',
        session=token, passed=True, input_report=dict(path=str(path), sha256=sha256(raw).hexdigest()),
        source_manifests=manifests, baseline_wrong_roots=sum(not q['matches_input'] for q in cases[0]['queries']),
        candidate_wrong_roots=sum(not q['matches_input'] for q in cases[2]['queries']),
        relocation_control_equal=cases[0]['queries']==cases[1]['queries'], timings=timings,
        scene_lifecycle_verified=True, cleanup_verified=True, production_patch_applied=False,
        boundaries=report['boundaries'], producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    output = path.with_name(token+'.native_root_cache.audit.json')
    output.write_text(json.dumps(outcome, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    if json.loads(output.read_bytes()) != outcome:
        raise ValueError('native root-cache audit readback differs')
    print(json.dumps(dict(path=str(output), **{k:v for k,v in outcome.items() if k in
        ('passed','baseline_wrong_roots','candidate_wrong_roots','timings','cleanup_verified')}), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True)
    main(parser.parse_args().session)
