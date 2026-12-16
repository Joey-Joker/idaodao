"""Observe only one identity-checked owned game, up to 600s or probe stop file."""
import argparse,datetime,json,time,threading
from pathlib import Path
import frida
import offline_prototype as owned

parser=argparse.ArgumentParser();parser.add_argument('--detail',action='store_true');parser.add_argument('--resources',action='store_true');args=parser.parse_args()
HERE=Path(__file__).resolve().parent
matches=[]
for path in owned.RUNS.glob('*.json'):
    record=owned.load_record(path)
    if record.get('state')!='running' or not record.get('game'):continue
    handle=owned.owned_handle(record['game'])
    if handle:owned.close(handle);matches.append((path,record))
if len(matches)!=1:raise RuntimeError('Expected exactly one live owned game')
path,record=matches[0]
if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise RuntimeError('Client build mismatch')
target=HERE/'static/movement'/('jump_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'.jsonl')
def emit(data):
    with target.open('a',encoding='utf-8') as stream:stream.write(json.dumps(dict(time=time.time(),**data),ensure_ascii=False)+'\n')
emit(dict(kind='identity',session=path.name,game=record['game'],read_only=True))
session=frida.get_local_device().attach(record['game']['pid'])
try:
    done=threading.Event()
    source=(HERE/'static/movement/watch_jump.js').read_text(encoding='utf-8')
    if args.detail:source+='\n'+(HERE/'static/movement/watch_jump_detail.js').read_text(encoding='utf-8')
    if args.resources:
        source=(HERE/'static/careers/read_all_career_skills.js').read_text(encoding='utf-8')
        source+='\nsend({kind:"jump_skill_resources",snapshot:readAllCareerSkillSnapshot(Process.getModuleByName("WuXia_Client_dx12.exe").base,[1101091,1105013])});'
    script=session.create_script(source)
    def message(message,data):
        emit(dict(kind='trace',message=message))
        if args.resources:done.set()
    script.on('message',message)
    script.load()
    print(str(target),flush=True)
    for _ in range(601):
        if done.is_set() or owned.load_record(path).get('state')!='running' or target.with_suffix('.stop').exists():break
        time.sleep(1)
finally:session.detach();emit(dict(kind='detached'))
