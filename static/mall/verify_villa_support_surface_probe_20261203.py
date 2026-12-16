"""核对两张真实方桌的命中根、直接附着帧和隔离会话清理。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct

HERE=Path(__file__).resolve().parents[2]


def main(token):
    root=HERE/'offline_sessions';path=root/(token+'.support_surface.json')
    report=json.loads(path.read_bytes());session=json.loads((root/(token+'.json')).read_bytes())
    if report['error'] is not None or report['owned_sessions']!=[token] or len(report['results'])!=1:
        raise ValueError('support surface session or result is incomplete')
    if (session['state']!='complete' or session['replay_cleanup']!='restored'
            or session['firewall_cleanup']!='complete' or session['cleanup_errors']):
        raise ValueError('support surface session cleanup is incomplete')
    result=report['results'][0]
    if (not result['completed'] or result['error'] is not None or not result['live_sources_unchanged']
            or not result['source_vector_destroyed'] or result['actions_submitted']
            or result['execution_mode']!='native_trampoline_after_original_update'):
        raise ValueError('support surface execution or source preservation failed')
    sources=result['sources']
    if len(sources)!=2 or len(set(sources))!=2 or len(result['source_info'])!=2:
        raise ValueError('two distinct registered supports are required')
    for s in result['source_info']:
        raw=bytes.fromhex(s['bytes'])
        if len(raw)!=0x70 or struct.unpack_from('<Q',raw)[0]!=int(s['rid']) or struct.unpack_from('<i',raw,8)[0]!=report['config']['template']:
            raise ValueError('support BasicInfo identity differs')
    if len(result['rays'])!=50 or len(result['frames'])!=2:
        raise ValueError('support ray grid or frame query count differs')
    frames=[]
    for rid in sources:
        hits=[r for r in result['rays'] if r['root']==rid and r['success'] and r['hit']['root']==rid]
        frame,=[r for r in result['frames'] if r['root']==rid]
        if not hits or not frame['success'] or len(frame['physics'])!=1:
            raise ValueError('real support surface not hit or original frame query failed')
        ray=frame['physics'][0]
        if not ray['success'] or ray['query_flag']!=1 or ray['hit']['root']!=rid:
            raise ValueError('frame ray did not directly hit its requested support')
        if (ray['ray'][:2]!=frame['position'][:2] or abs(ray['ray'][2]-frame['position'][2]-.5)>.01
                or ray['ray'][3:]!=[0,0,-1] or frame['frame']!={k:ray['hit'][k] for k in ['plane','position','quaternion']}):
            raise ValueError('original frame did not directly consume its matching physics output')
        frames.append(dict(root=rid,matching_grid_hits=len(hits),surface_point=frame['position'],frame=frame['frame'],
            actual_frame_ray_hit=ray['hit']))
    if not report['inventory']['restored']:raise ValueError('support QA inventory or layout not restored')
    lifecycle=json.loads((root/(token+'.villa_verification.json')).read_bytes())
    if not all(lifecycle[k] for k in ['native_scene_synced','native_player_grounded','native_return_loaded']):
        raise ValueError('support original scene lifecycle failed')
    sources_frozen=[]
    for row in report['manifest']:
        if sha256(Path(row['frozen']).read_bytes()).hexdigest()!=row['sha256']:
            raise ValueError('frozen support source changed')
        sources_frozen.append(dict(path=row['path'],sha256=row['sha256'],
            current_source_equal=sha256(Path(row['path']).read_bytes()).hexdigest()==row['sha256']))
    audit=dict(schema='villa-support-surface-audit-v1',passed=True,session=token,goal_status='active',
        report_sha256=sha256(path.read_bytes()).hexdigest(),supports=frames,
        cleanup_verified=True,sources=sources_frozen,boundaries=report['boundaries'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    output=root/(token+'.support_surface.audit.json')
    output.write_text(json.dumps(audit,ensure_ascii=False,indent=2)+chr(10),encoding='utf-8')
    if json.loads(output.read_bytes())!=audit:raise ValueError('support audit readback differs')
    print(json.dumps(dict(path=str(output),passed=True,supports=frames),ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True)
    main(parser.parse_args().session)
