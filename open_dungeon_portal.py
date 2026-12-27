"""Open only the current owned loopback portal. Never starts game/services."""
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
import argparse,http.cookiejar,json,re,time,urllib.request,webbrowser
from offline_game_path import resolve_game_root
HERE=Path(__file__).resolve().parent
INFO=HERE/'offline_dungeon_portal.json'

def _uuid(value):return type(value)is str and bool(re.fullmatch('[0-9a-f]{32}',value))
def _unique(pairs):
    out={}
    for key,value in pairs:
        if key in out:raise ValueError('导航信息含重复字段')
        out[key]=value
    return out

def validate_info(info,records,is_owned,*,now=None):
    """Pure validation except the supplied exact process-identity predicate."""
    now=time.time() if now is None else now
    if (not isinstance(info,dict) or info.get('schema')!='tianya-local-dungeon-portal' or type(info.get('version'))is not int or info.get('version')!=1 or
            info.get('loopback') is not True or not _uuid(info.get('owner_lease')) or not _uuid(info.get('nonce'))):
        raise ValueError('导航会话信息无效，请进入当前角色后重试')
    if type(info.get('actor'))is not str or not re.fullmatch('[1-9][0-9]{0,19}',info['actor']) or int(info['actor'])>=2**64:
        raise ValueError('导航角色信息无效')
    if type(info.get('pid'))is not int or not 0<info['pid']<=0xffffffff:raise ValueError('导航进程信息无效')
    if type(info.get('created'))is not int or not 0<info['created']<=now+5:raise ValueError('导航信息时间无效')
    url=info.get('url')
    if type(url)is not str:raise ValueError('导航网址无效')
    try:
        parsed=urlsplit(url);port=parsed.port;query=parse_qs(parsed.query)
    except (ValueError,TypeError):raise ValueError('导航网址无效') from None
    if (type(url)is not str or parsed.scheme!='http' or parsed.hostname!='127.0.0.1' or type(port)is not int or not 1<=port<=65535 or
            parsed.netloc!='127.0.0.1:'+str(port) or parsed.path!='/' or parsed.fragment or set(query)!={'token'} or
            len(query['token'])!=1 or not re.fullmatch('[0-9a-f]{64}',query['token'][0]) or
            url!='http://'+parsed.netloc+'/?token='+query['token'][0]):raise ValueError('只允许打开本机已验证的导航网址')
    matched=[]
    active_root=resolve_game_root().resolve()
    for record in records:
        owner=record.get('owner') or {};game=record.get('game') or {}
        if record.get('state')!='running' or owner.get('pid')!=info['pid']:continue
        raw_root=record.get('root','')
        if not raw_root:continue
        rec_root=Path(raw_root).resolve()
        if rec_root!=active_root:continue
        if Path(game.get('exe','')).resolve()!=(rec_root/'XVersion/WuXia_Client_dx12.exe').resolve():continue
        created=owner.get('created')
        if type(created)is not int or info['created']<(created/10000000-11644473600)-2:continue
        if is_owned(owner) and is_owned(game):matched.append(record)
    if len(matched)!=1:raise ValueError('导航所属游戏会话已结束或无法确认，请先进入当前角色')
    return url

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def check_portal_lease(url,info):
    """Read-only page/state handshake, with proxies and redirects disabled."""
    cookies=http.cookiejar.CookieJar()
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(cookies),NoRedirect())
    origin='http://'+urlsplit(url).netloc
    with opener.open(urllib.request.Request(url,headers={'Host':urlsplit(url).netloc}),timeout=3) as response:
        body=response.read(128001)
        if len(body)>128000:raise ValueError('导航页面长度异常')
    match=re.search(rb'const csrf="([0-9a-f]{64})";',body)
    if not match:raise ValueError('本机端口不是当前话本导航')
    req=urllib.request.Request(origin+'/api/state',data=b'{}',method='POST',headers={
        'Host':urlsplit(url).netloc,'Origin':origin,'Content-Type':'application/json','X-CSRF-Token':match[1].decode('ascii')})
    with opener.open(req,timeout=3) as response:
        raw=response.read(512001)
        if len(raw)>512000:raise ValueError('导航状态长度异常')
    snapshot=json.loads(raw.decode('utf-8'),object_pairs_hook=_unique)
    if any(snapshot.get(k)!=info[k] for k in ('owner_lease','nonce','actor')):raise ValueError('导航角色或所属会话已变化，请重新打开')
    if snapshot.get('active') is not True or not _uuid(snapshot.get('scene')):raise ValueError('请先进入游戏场景，等待角色就绪后再打开导航')
    return snapshot

def read_owned_portal():
    if not INFO.exists():raise ValueError('请先用“启动本地离线”进入角色场景，再打开话本导航')
    raw=INFO.read_bytes()
    if len(raw)>8192:raise ValueError('导航信息长度异常')
    info=json.loads(raw.decode('utf-8'),object_pairs_hook=_unique)
    # Existing read-only ownership helpers verify image AND creation time,
    # rejecting stale/reused PIDs; load_record also checks exact local artifacts.
    from offline_prototype import session_paths,load_record,owned_handle,close
    records=[]
    for path in session_paths():
        try:records.append(load_record(path))
        except (OSError,ValueError,RuntimeError,KeyError):continue
    def is_owned(record):
        handle=owned_handle(record)
        if not handle:return False
        close(handle);return True
    url=validate_info(info,records,is_owned)
    check_portal_lease(url,info)
    # A newer role can replace the canonical pointer during the handshake.
    if INFO.read_bytes()!=raw:raise ValueError('角色会话刚刚变化，请再打开一次')
    return url,info

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--open',action='store_true');args=parser.parse_args()
    try:
        url,info=read_owned_portal()
        if args.open and not webbrowser.open(url,new=2):raise ValueError('默认浏览器未能打开导航')
        print('本机离线话本导航已就绪，角色：'+info['actor']);return 0
    except Exception as error:
        print('无法打开离线话本导航：'+str(error));return 1

if __name__=='__main__':raise SystemExit(main())
