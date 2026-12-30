"""Bounded resource probes on the one identity-verified owned game session."""
from pathlib import Path
import datetime,hashlib,json,time
import frida
import offline_prototype as owned

HERE=Path(__file__).resolve().parent
def main():
    matches=[]
    # Diagnostic sidecars are not session records and cannot establish ownership.
    for path in owned.session_paths():
        record=owned.load_record(path)
        if record.get('state')!='running' or not record.get('game'):continue
        handle=owned.owned_handle(record['game'])
        if handle:owned.close(handle);matches.append((path,record))
    if len(matches)!=1:raise RuntimeError('Expected exactly one owned game')
    path,record=matches[0]
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise RuntimeError('Unsupported client build')
    root=HERE/'static/cultivation';plan=json.loads((root/'probe_plan.json').read_text(encoding='utf-8'))
    sources=[];identities=[]
    for name in plan['sources']:
        source=(HERE/name).resolve()
        if not source.is_relative_to((HERE/'static').resolve()) or source.suffix!='.js':raise ValueError('Unexpected probe source')
        raw=source.read_bytes();sources.append(raw.decode('utf-8'));identities.append(dict(path=name,sha256=hashlib.sha256(raw).hexdigest()))
    target=root/('runtime_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'));target.mkdir()
    (target/'identity.json').write_text(json.dumps(dict(session=path.name,game=record['game'],purpose=plan['purpose'],sources=identities),ensure_ascii=False,indent=2),encoding='utf-8')
    def message(data,binary):
        with (target/'events.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps(data,ensure_ascii=False)+'\n')
    session=frida.get_local_device().attach(record['game']['pid'])
    try:
        script=session.create_script('\n'.join(sources));script.on('message',message);script.load()
        print('Cultivation resource probe: '+str(target),flush=True)
        until=time.monotonic()+min(180,max(1,plan.get('seconds',2)))
        while time.monotonic()<until:time.sleep(.2)
    finally:session.detach()
    print(json.dumps(dict(output=str(target))),flush=True)
if __name__=='__main__':main()
