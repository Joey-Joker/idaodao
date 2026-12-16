"""Read-only deployed GM v2 smoke check; never submits GM commands."""
import json,re,urllib.request
from pathlib import Path

base='http://127.0.0.1:19490/'
def get(path,token=None):
    headers={'X-GM-Token':token} if token else {}
    with urllib.request.urlopen(urllib.request.Request(base+path,headers=headers),timeout=20) as response:
        data=response.read().decode('utf-8')
    return data

health=json.loads(get('health'));assert health=={'app':'tianya-local-gm','version':2},health
html=get('');token=re.search(r"const GM_TOKEN='([^']+)'",html).group(1)
assert 'grant_batch' in get('gm_ui.js')
summary=json.loads(get('api/state',token))
actor=summary['active_actor'] or next(r['actor_id'] for r in summary['roles'] if r['name']=='yuan1')
data=json.loads(get('api/state?actor='+actor,token));selected=data['selected']
assert data['gm_version']==2
if selected['online']:assert data['live_gm_version']==2 and selected['gm_version']==2
assert selected['level']==110 if selected['name']=='yuan1' else True
catalog=json.loads(get('api/catalog?kind=&support=gift&q=2220165&page=0',token))
assert catalog['items'][0]['gift_mode']=='offline_equal_choice'
report=dict(health=health,active_actor=data['active_actor'],game_running=data['game_running'],
    live_gm_version=data['live_gm_version'],selected={k:selected[k] for k in ('actor_id','name','career','level','online','powers','wallets')},
    item_stacks=len(selected['items']),equipment_count=len(selected['equipment']),
    pending_commands=sum(r['state']=='pending' for r in data['history']),worker_error=data['worker_error'],
    gift_filter_verified=True)
assert report['worker_error'] is None
(Path(__file__).parent/'gm_v2_live_check.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
