"""Read-only deployed GM check, prints no page authentication token."""
import json,re,urllib.request
u='http://127.0.0.1:19490/'
print(json.load(urllib.request.urlopen(u+'health',timeout=5)))
h=urllib.request.urlopen(u,timeout=5).read().decode('utf8')
token=re.search(r"const GM_TOKEN='([^']+)'",h).group(1)
req=urllib.request.Request(u+'api/state?actor=281475032260659',headers={'X-GM-Token':token})
d=json.load(urllib.request.urlopen(req,timeout=15))
print(json.dumps({k:d[k] for k in ['gm_version','live_gm_version','game_running','active_actor']},ensure_ascii=False))
s=d['selected'];print(json.dumps({k:s.get(k) for k in ['level','online','attributes','ratings','progression','preset_labels','vitality']},ensure_ascii=False))
print('pending', [x['command']for x in d['history']if x['state']=='pending'])
