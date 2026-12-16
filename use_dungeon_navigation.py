"""Use the same validated owned-loopback navigation API as its local webpage."""
import argparse,http.cookiejar,json,re,urllib.request,uuid
from urllib.parse import urlsplit
from open_dungeon_portal import read_owned_portal,NoRedirect

def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--state',action='store_true');g.add_argument('--enter',type=int);g.add_argument('--leave',action='store_true');g.add_argument('--defeat',help='explicit one-use grant UUID');g.add_argument('--preview',help='explicit one-use preview grant UUID (32 lowercase hex)');a=p.parse_args()
    if a.preview is not None and not re.fullmatch('[0-9a-f]{32}',a.preview):raise ValueError('Canonical one-use preview grant UUID required')
    url,info=read_owned_portal();origin='http://'+urlsplit(url).netloc
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),NoRedirect())
    with opener.open(url,timeout=3) as response:body=response.read(128001)
    m=re.search(rb'const csrf="([0-9a-f]{64})";',body)
    if not m or len(body)>128000:raise ValueError('Owned local navigation page required')
    headers={'Host':urlsplit(url).netloc,'Origin':origin,'Content-Type':'application/json','X-CSRF-Token':m[1].decode()}
    def post(path,data):
        request=urllib.request.Request(origin+path,data=json.dumps(data).encode(),method='POST',headers=headers)
        with opener.open(request,timeout=3) as response:return json.loads(response.read(512001))
    state=post('/api/state',{})
    if any(state.get(k)!=info[k] for k in ('owner_lease','nonce','actor')):raise ValueError('Current actor/owner changed')
    if a.state:
        print(json.dumps({k:state.get(k) for k in ('active','actor','level','map_id','loading','in_instance','progress','encounter','preview_encounter','last_result')},ensure_ascii=False));return
    command={k:state[k] for k in ('owner_lease','nonce','actor','scene','revision')}
    command.update(action='preview' if a.preview else 'defeat' if a.defeat else 'leave' if a.leave else 'enter',command_id=uuid.uuid4().hex)
    if a.enter is not None:command['map_id']=a.enter
    if a.defeat:
        boss=state.get('encounter')
        if not boss:raise ValueError('No current live Boss')
        command.update(instance=state['instance'],boss_actor=boss['actor'],boss_id=boss['boss_id'],grant_id=a.defeat)
    if a.preview:
        boss=state.get('preview_encounter')
        if not boss:raise ValueError('No current preview encounter')
        command.update(instance=state['instance'],boss_id=boss['boss_id'],grant_id=a.preview)
    print(json.dumps(post('/api/command',command),ensure_ascii=False))

if __name__=='__main__':main()
