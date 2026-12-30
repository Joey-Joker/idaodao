"""Send native display-only rating records and original self refresh once.

Uses exact owned RPM snapshot scores. No score calculation, save writes,
process mutation, start/stop, injection or native calls.
"""
import datetime,json,struct
from pathlib import Path
import offline_prototype as owned
from static.ratings.ratings_protocol import build_current_ratings,build_show_result

HERE=Path(__file__).resolve().parent
SOURCE=HERE/'static/panel_attributes/runtime_20261031_100316.json'

def main():
    source=json.loads(SOURCE.read_text(encoding='utf-8'))
    if source.get('read_only') is not True or source.get('method')!='ReadProcessMemory':raise RuntimeError('Wrong evidence source')
    live=[]
    for path in owned.RUNS.glob('*.json'):
        if len(path.stem)!=32 or any(c not in '0123456789abcdef' for c in path.stem):continue
        record=owned.load_record(path)
        if record.get('state')!='running' or not record.get('game'):continue
        handle=owned.owned_handle(record['game'])
        if handle:owned.close(handle);live.append((path,record))
    if len(live)!=1:raise RuntimeError('Expected exactly one owned live game')
    path,record=live[0]
    if source['session']!=path.stem or source['game']!=record['game']:raise RuntimeError('Snapshot process/session identity changed')
    lines=path.with_suffix('.server.jsonl').read_text(encoding='utf-8').splitlines(keepends=True)
    events=[json.loads(x) for x in lines if x.endswith('\n')]
    actor=next(e['actor'] for e in reversed(events) if e.get('kind')=='local_role_selected')
    if source['actor']!=actor:raise RuntimeError('Owned selected actor changed')
    scores={i:source['fight'][i] for i in (91,99)}
    for i,r in scores.items():
        if r['type']!=i or r['basic']!=r['merged'] or type(r['merged']) is not int or not 0<r['merged']<2**31:raise RuntimeError('Snapshot ratings not supported exact integer values')
    gongli,pve=scores[91]['merged'],scores[99]['merged']
    # 1BD native handler compares target with self, stores the same shown91
    # value and invokes1EA7360(force=true): an original self-panel refresh.
    packets=[build_current_ratings(gongli,pve),build_show_result(actor,gongli,91)]
    marker=path.with_suffix('.top-rating-display-sync.json')
    if marker.exists():raise RuntimeError('This session display sync already queued')
    if owned.load_record(path)['state']!='running':raise RuntimeError('Session changed')
    control=path.with_suffix('.server.control.jsonl')
    before=control.stat().st_size if control.exists() else 0
    payload=''.join(json.dumps({'action':'send_native','inner_hex':p.hex()})+'\n' for p in packets)
    with control.open('a',encoding='utf-8',newline='') as stream:stream.write(payload)
    result={'created_local':datetime.datetime.now().isoformat(),'session':path.stem,'actor':actor,'source':str(SOURCE),
            'scores_unchanged':{'gongli':gongli,'pve_rating':pve},'control_start_offset':before,
            'packets':[{'mid':hex(struct.unpack_from('>I',p,4)[0]),'size':len(p),'inner_hex':p.hex()} for p in packets],
            'refresh_evidence':'1BD self handler1D1D388..1D1D3D5 ->1EA7360(force=true)',
            'save_modified':False,'verification':'queued; pending control_response and fresh RPM'}
    marker.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='packets'},ensure_ascii=False))
    print('packet_mids',[p['mid'] for p in result['packets']],'marker',str(marker))

if __name__=='__main__':main()
