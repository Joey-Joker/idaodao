"""Explicit deployed smoke action: resend skills only, never grant/level/sort."""
import json,re,time,urllib.request,uuid
from pathlib import Path

base='http://127.0.0.1:19490/'
with urllib.request.urlopen(base,timeout=10) as response:html=response.read().decode('utf-8')
token=re.search(r"const GM_TOKEN='([^']+)'",html).group(1)
headers={'Content-Type':'application/json','X-GM-Token':token}
def read():
    with urllib.request.urlopen(urllib.request.Request(base+'api/state?actor=281475032260659',headers=headers),timeout=10) as response:return json.load(response)

initial=read();assert initial['live_gm_version']==2 and initial['selected']['online']
root=Path(__file__).resolve().parents[1];save=root/'role_inventory_281475032260659.mall.json'
before=json.loads(save.read_text(encoding='utf-8'));roles_before=(root/'offline_roles.json').read_bytes()
request_id=uuid.uuid4().hex
payload={'actor_id':'281475032260659','command':{'action':'resync_skills'},'request_id':request_id}
with urllib.request.urlopen(urllib.request.Request(base+'api/command',data=json.dumps(payload).encode(),headers=headers),timeout=10) as response:assert json.load(response)['id']==request_id
for _ in range(40):
    time.sleep(.25);state=read();row=next(r for r in state['history'] if r['id']==request_id)
    if row['state']!='pending':break
assert row['state']=='applied' and row['result']['delivery']=='online',row
after=json.loads(save.read_text(encoding='utf-8'))
for key in ('gm_history','saved_at'):
    before.pop(key,None);after.pop(key,None)
assert before==after,'Non-GM saved state changed during smoke check'
assert roles_before==(root/'offline_roles.json').read_bytes()
assert state['selected']['online'] and state['live_gm_version']==2
report={'request_id':request_id,'command':payload['command'],'state':row['state'],'result':row['result'],
        'non_gm_save_data_unchanged':True,'role_file_unchanged':True,'bridge_version':2}
(Path(__file__).parent/'gm_v2_online_smoke.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
