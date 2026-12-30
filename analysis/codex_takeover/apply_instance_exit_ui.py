"""Apply the reviewed public-control repair to one verified live instance."""
import json,time,sys,traceback
from pathlib import Path
import frida
import offline_prototype as owned

HERE=Path(__file__).resolve().parent
def report_error(kind,value,tb):
    (HERE/'static/dungeons/instance_exit_ui_apply_error.txt').write_text(''.join(traceback.format_exception(kind,value,tb)),encoding='utf-8')
sys.excepthook=report_error
live=[]
for path in owned.session_paths():
    record=owned.load_record(path)
    if record.get('state')!='running' or not record.get('game'):continue
    handle=owned.owned_handle(record['game'])
    if handle:owned.close(handle);live.append((path,record))
if len(live)!=1:raise RuntimeError('Expected one owned game')
path,record=live[0]
events=[json.loads(line) for line in path.with_suffix('.server.jsonl').open(encoding='utf-8')]
ready=next(e for e in reversed(events) if e['kind']=='instance_scene_ready')
actor=ready['actor'];save=HERE/f'role_inventory_{actor}.mall.json'
def current():return json.loads(save.read_text(encoding='utf-8'))['travel']['instance']
instance=current()
if (not ready['inspection'] or instance is None or instance['phase']!='active'
    or instance['id']!=ready['instance'] or instance['map_id']!=10940):raise RuntimeError('Active inspection mismatch')
scene=None
for line in path.with_suffix('.hook.jsonl').open(encoding='utf-8'):
    p=json.loads(line).get('payload',{})
    if p.get('kind')=='npc_scene_context_active' and p.get('actor')==str(actor) and p.get('map_id')==10940:scene=p['scene']
if scene is None:raise RuntimeError('No ready native scene')
context=dict(active=True,scene=scene,actor=str(actor),map_id=10940,logic_id=13200,instance=str(instance['id']))
output=path.with_suffix('.exit-ui-repair.jsonl')
output.write_text(json.dumps(dict(session=path.stem,game=record['game'],context=context))+'\n',encoding='utf-8')
def message(data,binary):
    with output.open('a',encoding='utf-8') as stream:stream.write(json.dumps(data,ensure_ascii=False)+'\n')
session=frida.get_local_device().attach(record['game']['pid'])
try:
    script=session.create_script((HERE/'static/dungeons/repair_instance_exit_ui.js').read_text(encoding='utf-8'))
    script.on('message',message);script.load()
    if current()['id']!=instance['id']:raise RuntimeError('Instance changed')
    script.post(dict(type='instance_ui_context',payload=context))
    deadline=time.monotonic()+300
    while time.monotonic()<deadline:
        time.sleep(.25)
        state=current()
        if state is None or state['id']!=instance['id'] or state['phase']!='active':break
        if owned.load_record(path)['state']!='running':break
    script.post(dict(type='instance_ui_context',payload=None));time.sleep(2)
finally:session.detach()
