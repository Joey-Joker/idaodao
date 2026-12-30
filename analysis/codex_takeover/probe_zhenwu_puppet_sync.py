"""One bounded owned-session native puppet probe; no process memory writes."""
import json,sys,time
from pathlib import Path
from native_puppet_protocol import PuppetState,build_puppet_sync
from native_movement_state import MovementState
from native_zhenwu_shadow import CareerPuppet
from run_skill_autotest import verify

HERE=Path(__file__).resolve().parent
token=sys.argv[1]
if len(token)!=32 or any(c not in '0123456789abcdef' for c in token):raise ValueError('session token')
path=HERE/'offline_sessions'/(token+'.json')
record=json.loads(path.read_text(encoding='utf-8'))
if record.get('state')!='running' or record.get('backend')!='native_local_server':raise ValueError('owned session not running')
verify(token)
log=path.with_suffix('.server.jsonl')
events=[]
for line in log.read_text(encoding='utf-8').splitlines(keepends=True):
    if line.endswith('\n'):events.append(json.loads(line))
role=next(e for e in reversed(events) if e.get('kind')=='local_role_selected')
if role['career']!=0:raise ValueError('select Zhenwu first')
owner=role['actor'];roles=json.loads((HERE/'offline_roles.json').read_text(encoding='utf-8'))['roles']
stored=next(r for r in roles if r['actor_id']==owner)
gender=int.from_bytes(bytes.fromhex(stored['model'])[:4],'big')
if gender not in (0,1,2):raise ValueError('unverified puppet gender')
movement=MovementState(owner,(0,0,0,0))
for e in events:
    if e.get('kind')=='request' and e.get('mid') in (4,12):
        p=bytes.fromhex(e['hex'])
        if int.from_bytes(p[16:24],'big')==owner:movement.observe(e['mid'],p)
appearance_only='--appearance-only' in sys.argv[2:]
if not appearance_only and not movement.sampled:raise ValueError('walk to sample ground first')
remove=len(sys.argv)>2 and sys.argv[2]=='--remove'
shadow=CareerPuppet(stored,lambda *args,**fields:None)
states=[PuppetState(actor,owner,config,0 if remove else 2,0,index,*movement.position)
        for index,actor,config in shadow.bindings]
packet=build_puppet_sync(owner,states)
if appearance_only:
    initialized=next(e for e in reversed(events)if e.get('kind')=='zhenwu_shadow_initialized')
    if initialized['owner']!=owner:raise ValueError('initialized shadow owner changed')
    from native_buff_protocol import build_buff_add
    packets=[build_buff_add(s.actor,180001,owner,0x53560000+s.index,120000)for s in states]
else:packets=[packet]
audit=dict(time=time.time(),session=token,owner=owner,bindings=[dict(index=s.index,actor=s.actor,config=s.config,state=s.state)for s in states],position=movement.position,appearance_only=appearance_only,packets=[p.hex()for p in packets])
with log.with_suffix('.control.jsonl').open('a',encoding='utf-8') as f:
    for p in packets:f.write(json.dumps(dict(action='send_native',inner_hex=p.hex()))+'\n')
(HERE/'static/careers'/('puppet_'+('appearance'if appearance_only else'probe')+'_'+token+'.json')).write_text(json.dumps(audit,indent=2),encoding='utf-8')
print(json.dumps(audit))
