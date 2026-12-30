"""Idempotent bounded supplies for the user's current cultivation acceptance."""
import json,re,urllib.request
base='http://127.0.0.1:19490/'
with urllib.request.urlopen(base,timeout=5) as response:html=response.read().decode('utf-8')
token=re.search(r"const (?:GM_TOKEN|TOKEN)='([^']+)'",html).group(1)
headers={'X-GM-Token':token,'Content-Type':'application/json'}
actor='281475032260659'
with urllib.request.urlopen(urllib.request.Request(base+'api/state?actor='+actor,headers=headers),timeout=15) as response:state=json.load(response)
assert state['selected']['online'] and state['selected']['level']==130
assert 'xiuwei' in state['currencies']
commands=[('df38a750c5ed4626b745dc0f7a65b0b1',dict(action='wallet',currency='xiuwei',amount=100000)),
 ('ad45b9e6a81b4d64916c213273a1d520',dict(action='grant_batch',items=[dict(template_id=6304,count=1,bound=1),dict(template_id=45000101,count=1,bound=1)]))]
for request_id,command in commands:
    request=urllib.request.Request(base+'api/command',data=json.dumps(dict(actor_id=actor,request_id=request_id,command=command)).encode(),headers=headers)
    with urllib.request.urlopen(request,timeout=15) as response:assert json.load(response)['id']==request_id
print('Submitted two fixed, idempotent cultivation acceptance commands.')
