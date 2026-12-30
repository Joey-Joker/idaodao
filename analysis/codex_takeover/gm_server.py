"""Offline GM web desktop: standard library only, loopback + same-origin token."""
import argparse
import json
import os
from pathlib import Path
os.environ.setdefault('TD_FAST_MOVEMENT', '1')
import secrets
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
import urllib.request
import webbrowser

from career_profiles import load_profiles
from native_role_store import load_roles
from native_mall_catalog import MallCatalog
from gm_core import CommandBus,validate_command,resolve_mentor,snapshot,WALLETS,WALLET_LIMITS,GM_VERSION
from gm_catalog import EFFECT_FILTERS,effect_presentation
from gm_features import PRESENTATION_VERSION, item_catalog
from native_gifts import runtime_catalog
from gift_inventory_rules import ZONGXIANG
from key_box_catalog import load_catalog as key_box_catalog
from offline_owner_lock import offline_lock

HERE=Path(__file__).resolve().parent
PORT=19490

def gift_presentation(gift):
    """Catalog labels describe the active rule, independently of acquisition."""
    if gift is None:return dict(gift_mode=None,gift_label=None,gift_note=None)
    mode=gift.get('mode','native_fixed')
    if 'gift_label' in gift:
        return dict(gift_mode=mode, gift_label=gift['gift_label'], gift_note=gift['policy'])
    labels={'native_fixed':'固定礼包可开','offline_equal_choice':'离线等概率',
            'native_select':'自选礼包可开','offline_guaranteed_only':'离线固定规则','native_weighted_normal':'随机礼包可开',
            'native_key_box':'钥匙宝箱可开','native_cached_random':'随机礼包可开','native_nonrepeat_fashion':'不重复外观礼包可开',
            'native_simple_rewards':'消耗品可使用','native_reusable_wallet_rewards':'消耗品可使用'}
    notes={'native_select':'使用后在原奖励列表中自选一项。',
           'offline_equal_choice':'按已确认的离线等概率规则开奖。',
           'offline_guaranteed_only':'每次固定获得4个绑定的见合/引征自选；不含额外稀有掉落。',
           'native_weighted_normal':'离线按原表普通奖励的权重占比抽取，同时发放原固定奖励。',
           'native_key_box':'每箱消耗一把所选钥匙。九种专属琅纹宝箱每角色每周合计可开启四十次。',
           'native_cached_random':'按已核实的原资源分组概率和权重抽取，保留固定奖励、额外奖励与抽取次数。',
           'native_nonrepeat_fashion':'从尚未获得的面饰中抽取；已有收藏及开箱记录不会重复，集齐后保留礼包。',
           'native_simple_rewards':'在背包使用，按原数量发放物品或货币，保留批量上限与余额额度。',
           'native_reusable_wallet_rewards':'在背包使用，按原次数和批量规则增加货币，保留余额额度。'}
    return dict(gift_mode=mode,gift_label=labels.get(mode,'礼包可开'),gift_note=notes.get(mode,''))

class GMApp:
    def __init__(self):
        self.bus=CommandBus();self.catalog=MallCatalog();self.profiles=load_profiles()
        self.level_profiles={1:self.profiles}
        self.fixed_gifts=runtime_catalog()['items'] | key_box_catalog()['items']
        self.item_names={key:row['name'] for key,row in item_catalog(self.catalog).items()}
        self.token=secrets.token_urlsafe(32);self.stopping=threading.Event()
        self.worker_error=None
    def roles(self):return load_roles(HERE/'offline_roles.json') or []
    def profile_for(self,role):
        if role['level']==1:return self.profiles[role['career']]
        if role['level'] not in self.level_profiles:self.level_profiles[role['level']]=load_profiles(role['level'])
        return self.level_profiles[role['level']][role['career']]
    def role(self,actor):
        return next((r for r in self.roles() if str(r['actor_id'])==str(actor)),None)
    def mall_for(self,role):
        from native_gameplay import Items
        from native_mall import Mall
        items=Items(role['actor_id'],lambda *a,**k:None,profile=self.profile_for(role))
        return Mall(items,'gm-offline',lambda *a,**k:None,catalog=self.catalog)
    def composed_profile_for(self,role,mall):
        from native_growth_profile import compose_profile
        return compose_profile(self.profile_for(role),mall.store.state)
    def role_state(self,actor):
        role=self.role(actor)
        if role is None:raise ValueError('角色不存在')
        live=self.bus.read_snapshot(actor)
        if live and time.time()-live['updated_at']<6 and live['level']==role['level']:
            if live.get('presentation_version',0)<PRESENTATION_VERSION:
                from gm_features import supplement
                mall=self.mall_for(role);extra=supplement(mall,role,self.composed_profile_for(role,mall))
                live.setdefault('presets',{}).update(extra.pop('presets'));live.update(extra)
                if 4 in mall.store.state.powers:
                    live.setdefault('powers',{})['4']=list(mall.store.state.powers[4])
                    live.setdefault('power_labels',{})['4']='杀意'
            return live
        mall=self.mall_for(role)
        result=snapshot(mall,role,self.composed_profile_for(role,mall),False)
        result['bridge_seen']=live is not None
        return result
    def state(self,actor=None):
        with offline_lock(HERE) as free:game_running=not free
        active=self.bus.active_actor();bridge=self.bus.read_snapshot(active) if active else None
        roles=[dict(actor_id=str(r['actor_id']),name=r['name'],career=self.profiles[r['career']]['name'],level=r['level']) for r in self.roles()]
        history=self.bus.history()
        for record in history:
            command=record['command']
            if command['action'] in ('grant','grant_batch'):
                grants=command['items'] if command['action']=='grant_batch' else [command]
                record['item_names']=[self.item_names.get(str(g['template_id']),'原目录未收录道具') for g in grants]
        return dict(roles=roles,game_running=game_running,
            selected=self.role_state(actor) if actor else None,history=history,
            catalog_count=len(self.catalog.policies),worker_error=self.worker_error,
            gm_version=GM_VERSION,currencies=WALLETS,wallet_limits=WALLET_LIMITS,
            effect_filters=EFFECT_FILTERS,level_range=[1,200],active_actor=active,
            live_gm_version=bridge.get('gm_version',0) if bridge else 0)
    def find_items(self,query,kind,page,support=''):
        from gm_features import category,PRESETS
        query=query.strip().casefold();rows=[]
        for key,row in item_catalog(self.catalog).items():
            if int(key) not in self.catalog.policies:continue
            if kind and row['kind']!=kind:continue
            if query and query not in key and query not in row['name'].casefold():continue
            gift=self.fixed_gifts.get(key)
            if int(key)==ZONGXIANG and gift is not None:
                row=dict(row,level_min=gift['min_level'])
            effect=effect_presentation(int(key),gift)
            if support=='gift' and gift is None:continue
            if support=='usable' and int(key) not in (2220250,2002018):continue
            if support=='supported' and not effect['effect_supported']:continue
            if support in EFFECT_FILTERS and support!='supported' and support not in effect['effect_categories']:continue
            group=category(row)
            if support in PRESETS and support not in EFFECT_FILTERS and group!=support:continue
            description=gift_presentation(gift)
            rows.append(dict(row,usable=int(key) in (2220250,2002018),gift_supported=gift is not None,
                             feature_category=group,
                             **description,**effect))
        # Exact ID first, then known consumables, then other original resources.
        rows.sort(key=lambda r:(str(r['template_id'])!=query,not r['usable'],r['template_id']))
        return dict(total=len(rows),items=rows[page*40:page*40+40],page=page)
    def offline_worker(self):
        while not self.stopping.wait(.7):
            try:
                pending=self.bus.pending()
                if not pending:continue
                with offline_lock(HERE) as free:
                    if not free:continue
                    for actor in dict.fromkeys(r['actor'] for r in pending):
                        role=self.role(actor)
                        if role is None:
                            for row in self.bus.pending(actor):self.bus.finish(row['id'],'error',{'message':'角色不存在'})
                            continue
                        try:
                            mall=self.mall_for(role)
                            self.bus.process(mall,role,self.composed_profile_for(role,mall),False)
                        except (ValueError,OSError) as error:
                            for row in self.bus.pending(actor):self.bus.finish(row['id'],'error',{'message':str(error)})
                self.worker_error=None
            except Exception as error:self.worker_error=str(error)

def handler_class(app,*,html_path=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send(self,data,status=200,ctype='application/json; charset=utf-8'):
            raw=data.encode('utf-8') if isinstance(data,str) else json.dumps(data,ensure_ascii=False).encode('utf-8')
            self.send_response(status);self.send_header('Content-Type',ctype)
            self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY')
            self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'")
            self.end_headers();self.wfile.write(raw)
        def allowed(self,auth=True):
            expected=f'127.0.0.1:{self.server.server_port}'
            if self.headers.get('Host')!=expected:return False
            origin=self.headers.get('Origin')
            if origin and origin!='http://'+expected:return False
            return not auth or secrets.compare_digest(self.headers.get('X-GM-Token',''),app.token)
        def do_GET(self):
            path=urlsplit(self.path)
            if not self.allowed(auth=path.path not in ('/','/health','/gm_ui.js')):
                self.send({'error':'仅接受本机 GM 页面请求'},403);return
            try:
                params=parse_qs(path.query)
                if path.path=='/':
                    self.send(Path(html_path or HERE/'gm_panel.html').read_text(encoding='utf-8').replace('__GM_TOKEN__',app.token),ctype='text/html; charset=utf-8')
                elif path.path=='/gm_ui.js':self.send((HERE/'gm_ui.js').read_text(encoding='utf-8'),ctype='text/javascript; charset=utf-8')
                elif path.path=='/health':self.send({'app':'tianya-local-gm','version':GM_VERSION})
                elif path.path=='/api/state':self.send(app.state(params.get('actor',[''])[0] or None))
                elif path.path=='/api/catalog':
                    page=int(params.get('page',['0'])[0])
                    if not 0<=page<=10000:raise ValueError('页码无效')
                    self.send(app.find_items(params.get('q',[''])[0][:128],params.get('kind',[''])[0],page,params.get('support',[''])[0]))
                else:self.send({'error':'页面不存在'},404)
            except (ValueError,OSError,sqlite3.Error) as error:self.send({'error':str(error)},400)
        def do_POST(self):
            if not self.allowed():self.send({'error':'请求校验失败'},403);return
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=8192:raise ValueError('命令大小无效')
                if self.headers.get('Content-Type')!='application/json':raise ValueError('需要 JSON 命令')
                data=json.loads(self.rfile.read(size))
                if self.path=='/api/command':
                    if type(data) is not dict or set(data)!={'actor_id','command','request_id'}:raise ValueError('命令字段无效')
                    role=app.role(data['actor_id'])
                    if role is None:raise ValueError('角色不存在')
                    validate_command(data['command'],app.catalog.policies)
                    mentor=data['command']['action']=='set_mentor'
                    yunshu=data['command']['action']=='cloud_city_exchange'
                    zongxiang=data['command']['action']=='open_zongxiang'
                    if mentor:resolve_mentor(app.roles(),role['actor_id'],data['command'])
                    if mentor or yunshu or zongxiang or (data['command']['action']=='wallet' and data['command']['currency'] in WALLET_LIMITS):
                        with offline_lock(HERE) as free:
                            if not free:
                                active=app.bus.active_actor()
                                bridge=app.bus.read_snapshot(active) if active else None
                                if zongxiang and (not bridge or bridge.get('gm_version',0)<12):
                                    raise ValueError('请载入新版在线 GM 或退出游戏后开启粽飘香礼盒。')
                                if yunshu and (not bridge or bridge.get('gm_version',0)<11):
                                    raise ValueError('请载入新版在线 GM 或退出游戏后兑换时光·云舒。')
                                if mentor and (not bridge or bridge.get('gm_version',0)<10):
                                    raise ValueError('登记师父需要 LiveGM v10，请等待新版角色上线或退出游戏后登记')
                                if bridge is None or bridge.get('gm_version',0)<4:
                                    raise ValueError('新货币需下次正常启动游戏后载入GM v4')
                    request_id=app.bus.submit(role['actor_id'],data['command'],data['request_id'])
                    self.send({'id':request_id,'message':'已提交，请查看操作记录确认执行结果'})
                elif self.path=='/api/cancel':
                    request_id=data.get('request_id','')
                    # Cancel races are avoided: acquire the owner lock, or defer.
                    with offline_lock(HERE) as free:
                        if not free:raise ValueError('游戏运行时不能取消，请先退出游戏')
                        row=app.bus.get(request_id)
                        if row:
                            role=app.role(row['actor'])
                            if role and request_id in app.mall_for(role).store.state.gm_history:
                                raise ValueError('该操作已经开始提交，不能取消；未完成的写入会自动恢复')
                        app.bus.finish(request_id,'cancelled',{'message':'已取消等待中的操作'})
                    self.send({'message':'已取消，已执行操作不会撤回'})
                elif self.path=='/api/shutdown':
                    self.send({'message':'GM 面板已关闭'});app.stopping.set()
                    threading.Thread(target=self.server.shutdown,daemon=True).start()
                else:self.send({'error':'接口不存在'},404)
            except (ValueError,KeyError,TypeError,OSError,sqlite3.Error) as error:self.send({'error':str(error)},400)
    return Handler

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--open',action='store_true');parser.add_argument('--stop',action='store_true');args=parser.parse_args()
    url=f'http://127.0.0.1:{PORT}/'
    try:
        with urllib.request.urlopen(url+'health',timeout=1) as response:existing=json.load(response)
        if existing.get('app')=='tianya-local-gm':
            if args.stop:
                import re
                with urllib.request.urlopen(url,timeout=3) as response:html=response.read().decode('utf-8')
                match=re.search(r"const (?:GM_TOKEN|TOKEN)='([^']+)'",html)
                if match is None:raise ValueError('GM 页面未包含服务令牌')
                token=match.group(1)
                request=urllib.request.Request(url+'api/shutdown',data=b'{}',headers={'Content-Type':'application/json','X-GM-Token':token})
                with urllib.request.urlopen(request,timeout=3) as response:json.load(response)
                return
            if args.open:webbrowser.open(url)
            return
    except (OSError,ValueError):pass
    if args.stop:return
    app=GMApp();server=ThreadingHTTPServer(('127.0.0.1',PORT),handler_class(app));server.daemon_threads=True
    threading.Thread(target=app.offline_worker,name='gm-offline',daemon=True).start()
    if args.open:webbrowser.open(url)
    print('本地 GM 已启动：'+url,flush=True)
    try:server.serve_forever(poll_interval=.3)
    except KeyboardInterrupt:pass
    finally:app.stopping.set();server.server_close()

if __name__=='__main__':main()
