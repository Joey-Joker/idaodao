"""One bounded no-target original visual after a new accepted owned cast.

Diagnostic local packet queue only: no client hooks/calls/writes, no invented
target, movement, damage, extra resource cost or permanent handler change.
"""
from pathlib import Path
import datetime,json,math,os,sys,time
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import offline_prototype as owned
from skill_protocol import build_cast_visual_probe
from skill_cast_routines import START,DEFAULT

def main():
    matches=[]
    for path in owned.session_paths():
        record=owned.load_record(path)
        if record.get('state')!='running'or not record.get('game'):continue
        handle=owned.owned_handle(record['game'])
        if handle:owned.close(handle);matches.append((path,record))
    if len(matches)!=1:raise ValueError('Expected one live owned game')
    path,record=matches[0]
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Client changed')
    actor=281475032260659;log=path.with_suffix('.server.jsonl')
    definitions=json.loads((Path(__file__).with_name('runtime_skills.json')).read_text(encoding='utf-8'))
    row=next(r for r in definitions['rows']if r['id']==17104101)
    if row['behaviorID']!=171042 or row['selection']['modelType']!=0 or row['selection']['range']!=0:raise ValueError('Original no-target definition changed')
    print('Armed one real no-target Feique cast for180seconds; session='+path.stem,flush=True)
    until=time.monotonic()+180;requests={}
    with log.open(encoding='utf-8')as stream:
        stream.seek(0,2)
        while time.monotonic()<until:
            if owned.load_record(path).get('state')!='running':raise ValueError('Owned session ended')
            offset=stream.tell();line=stream.readline()
            if not line or not line.endswith('\n'):
                stream.seek(offset);time.sleep(.02);continue
            event=json.loads(line)
            if event.get('kind')=='skill_cast_request'and event.get('spell_id')==17104001:
                requests[event['request_flow']]=event
            if event.get('kind')!='wudu_advanced_entry'or event.get('spell')!=17104001 or not event.get('accepted')or event.get('actor')!=actor:continue
            request=requests.get(event['flow'])
            if not request or request['selected_target_id']!=0 or time.time()-event['time']>.7:continue
            direction=request['caster_direction']
            if not math.isfinite(direction):raise ValueError('Nonfinite cast direction')
            packet=build_cast_visual_probe(17104101,actor,event['flow'],routine=START|DEFAULT,caster_direction=direction)
            control=log.with_suffix('.control.jsonl')
            command=dict(action='send_native',inner_hex=packet.hex())
            with control.open('a',encoding='utf-8')as out:
                out.write(json.dumps(command)+'\n');out.flush();os.fsync(out.fileno())
            result=dict(session=path.stem,actor=actor,request=request,accepted=event,packet=packet.hex(),
                purpose='Original no-target17104101 behavior171042 visual after this actual accepted cast; no automatic target or damage')
            target=Path(__file__).with_name('feique_visual_probe_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'.json')
            target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
            print('Sent original no-target visual; evidence='+str(target),flush=True);return
    print('No eligible new real cast in bounded window; no packet sent',flush=True)

if __name__=='__main__':main()
