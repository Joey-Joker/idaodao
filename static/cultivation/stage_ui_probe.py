"""Bounded original-UI probe setup: native empty ownership and five test supplies."""
from pathlib import Path
import json,re,sys,time,urllib.request
HERE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(HERE))
from native_jump import JUMP_IDS
import xinfa_protocol,jingmai_protocol,lingshi_protocol,jingwei_protocol
from native_local_server import wire

ACTOR='281475032260659';base='http://127.0.0.1:19490/'
with urllib.request.urlopen(base,timeout=10) as response:html=response.read().decode('utf-8')
token=re.search(r"const (?:GM_TOKEN|TOKEN)='([^']+)'",html).group(1)
headers={'X-GM-Token':token,'Content-Type':'application/json'}
def state():
    with urllib.request.urlopen(urllib.request.Request(base+'api/state?actor='+ACTOR,headers=headers),timeout=15) as response:return json.load(response)
initial=state();assert initial['selected']['online'] and initial['selected']['level']==130
save=json.loads((HERE/f'role_inventory_{ACTOR}.mall.json').read_text(encoding='utf-8'))
assert all(not value for value in save.get('cultivation',{}).values()),'Do not replace established cultivation data with empty fixtures'
request_id='c546c6ca3c8d4b5da780dbd142fbb92f'
command={'action':'grant_batch','items':[
    {'template_id':6304,'count':1,'bound':0},{'template_id':110101,'count':1,'bound':0},
    {'template_id':140101,'count':1,'bound':0},{'template_id':3333001,'count':3,'bound':1},
    {'template_id':45000101,'count':1,'bound':1}]}
request=urllib.request.Request(base+'api/command',data=json.dumps(dict(actor_id=ACTOR,command=command,request_id=request_id)).encode(),headers=headers)
with urllib.request.urlopen(request,timeout=15) as response:assert json.load(response)['id']==request_id
for _ in range(60):
    current=state();receipt=next(r for r in current['history'] if r['id']==request_id)
    if receipt['state']!='pending':break
    time.sleep(.25)
assert receipt['state']=='applied',receipt
records=[]
for path in (HERE/'offline_sessions').glob('*.json'):
    row=json.loads(path.read_text(encoding='utf-8'))
    if row.get('state')=='running':records.append(path)
assert len(records)==1
log=records[0].with_suffix('.server.jsonl');control=log.with_suffix('.control.jsonl')
packets=[xinfa_protocol.info({}),jingmai_protocol.build_info({}),lingshi_protocol.data({}),jingwei_protocol.data({}),jingwei_protocol.scheme_data({})]
for packet in packets:wire(packet)
with control.open('a',encoding='utf-8') as stream:
    for packet in packets:stream.write(json.dumps({'action':'send_native','inner_hex':packet.hex()})+'\n')
report=dict(session=records[0].stem,actor=ACTOR,gm_request_id=request_id,test_items=command['items'],initial_packet_ids=[hex(int.from_bytes(p[4:8],'big')) for p in packets])
(Path(__file__).parent/'ui_probe_setup.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
