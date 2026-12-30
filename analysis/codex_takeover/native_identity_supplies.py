"""Explicit local-priced, daily-limited supplies at a real original vendor.

Prices use original money-type1 base values. Local placement at shop3023 and
daily limits are user-approved offline policy, not recovered dynamic economy.
"""
import copy,hashlib,json,struct
from pathlib import Path
from functools import lru_cache
from npc_protocol import (NpcShopStock,decode_npc_shop_open_request,decode_npc_shop_buy_request,
    build_npc_shop_buy_response,build_npc_shop_open_response,build_npc_shop_stock_sync,decode_npc_shop_stock_request)
from cultivation_state import validate_json
from identity_supply_protocol import personal_limits,is_limit_request
from native_purchase_store import PurchaseError

POLICY='offline-original-silver-base-daily-supplies-shop3023-v1'
SHOP=3023
RULES={3623:dict(template_id=4022002,price=1455,daily=8,flags=1),
       4022:dict(template_id=4024004,price=5000,daily=1,flags=0),
       3654:dict(template_id=2100123,price=5819,daily=20,flags=1)}
HERE=Path(__file__).resolve().parent

@lru_cache(maxsize=1)
def resources():
    path=HERE/'static/identity/activity_resources_20261101_101219.json';blob=path.read_bytes();doc=json.loads(blob)
    if doc.get('read_only')is not True or doc.get('method')!='ReadProcessMemory':raise ValueError('owned original supplies capture required')
    source=doc['snapshot']['identity_supplies']
    if source['schema']!='original-identity-supply-shelves-rpm-v1'or source['stride']!=0x2a0 or source['source_table']!=0x558:raise ValueError('original supplies table layout')
    out={}
    for row in source['rows']:
        s=row['source'];sid=s['shelf_id']
        if sid not in RULES:continue
        raw=bytes.fromhex(row['raw']);rule=RULES[sid];cost=s['costs'][0]
        if len(raw)!=0x2a0 or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']or struct.unpack_from('<II',raw)!=(sid,rule['template_id']):raise ValueError('original supply raw identity/SHA')
        if struct.unpack_from('<ii',raw,0x10)!=(1,rule['price'])or cost['money_type']!=1 or cost['cost_param1']!=rule['price']:raise ValueError('original silver base price differs')
        if(s['bound']!=rule['flags']or s['pack_num']!=1 or s['show_condition']or s['buy_condition']or s['confirm_condition']or s['time_limit_condition']or s['suit_subitems']or any(c['money_type']for c in s['costs'][1:])):raise ValueError('original supply extra conditions unsupported')
        out[sid]=dict(source=copy.deepcopy(s),raw_sha256=row['raw_sha256'],source_sha256=hashlib.sha256(blob).hexdigest(),**rule)
    if set(out)!=set(RULES):raise ValueError('original supply three-shelf coverage')
    from identity_hunting_resources import initial_uses
    if initial_uses(4022002)!=50:raise ValueError('original supplied quiver50 uses changed')
    return out

def initial_state():return dict(version=1,days={},last_time=0)
def validate_state(state):
    validate_json(state)
    if type(state)is not dict or set(state)!=set(initial_state())or state['version']!=1 or type(state['days'])is not dict or len(state['days'])>7 or type(state['last_time'])is not int or state['last_time']<0:raise ValueError('identity supply state')
    for day,rows in state['days'].items():
        if not day.isdigit()or type(rows)is not dict or set(rows)-{str(k)for k in RULES}:raise ValueError('identity supply day/shelf')
        for sid,n in rows.items():
            if type(n)is not int or not 0<=n<=RULES[int(sid)]['daily']:raise ValueError('identity supply quota')
    return copy.deepcopy(state)
def day_key(now):
    if type(now)is not int or not 0<=now<2**31:raise ValueError('supply server time')
    return str((now+28800)//86400)
def next_day(now):return ((now+28800)//86400+1)*86400-28800

class Supplies:
    def __init__(self,host):
        self.h=host;self.c=host.c;self.opened=None;self.quota_day=None;resources()
        terrain=getattr(host,'terrain',None);factory=getattr(terrain,'enable_supply_ui',None)
        self.ui=factory(wall_clock=host.clock)if callable(factory)else None
        self._ui_notice_queued=False;self._ui_was_ready=False
        self.pending_open=None;self.open_sent=False
        from native_identity_escort_supply import EscortSupply
        self.escort=EscortSupply(self,ui_ready=self.local_ui_ready)
    def local_ui_ready(self):
        if self.ui is None or self.opened is None:return False
        scene,mid,npc,_=self.opened
        return self.ui.ready(scene,self.h.mall.actor,mid,npc)
    @property
    def state(self):return validate_state(self.h.state['activities'].get('supplies',initial_state()))
    def remaining(self,sid,now=None):
        now=int(self.h.clock())if now is None else now;state=self.state
        if now<state['last_time']:return 0
        return RULES[sid]['daily']-state['days'].get(day_key(now),{}).get(str(sid),0)
    def stocks(self,shop_id):
        if shop_id!=SHOP:return []
        self.h.mall.store.assert_current_save()
        now=int(self.h.clock())
        return [*[NpcShopStock(sid,limited=1,stock_mode=1,current_stock=self.remaining(sid,now),next_refresh=next_day(now),
            price=(r['price'],0,0),original_price=(r['price'],0,0))for sid,r in resources().items()],*self.escort.stocks(shop_id)]
    def limit_packets(self):
        """Full native personal-limit snapshot; existing ordinary shops have none.

        Original personal_limit=1 on arrow/shovel. Extra original iStock adds
        7/19 to that base. Rod's original personal_limit=0 has no native UI
        gate; its daily1 is still enforced atomically by this server.
        Refuse to erase newly implemented foreign quotas if the catalog grows.
        """
        self.h.mall.store.assert_current_save()
        shops=getattr(self.c,'npc_shops',None)
        if not shops:raise ValueError('native shops required for complete personal-limit snapshot')
        if any(v['source']['personal_limit']for v in shops.catalog['shelves'].values()):raise ValueError('foreign personal quotas require unified snapshot provider')
        now=int(self.h.clock());rows=[]
        for sid in(3623,3654):
            rule=resources()[sid];base=rule['source']['personal_limit']
            if base!=1 or rule['source']['combine_limit']:raise ValueError('audited personal-limit base1 required')
            rows.append(dict(iSiid=sid,dwCount=rule['daily']-self.remaining(sid,now),iRefresh=0,iLast_refresh=0,iStock=rule['daily']-base))
        return [personal_limits(rows)]
    def _bound(self,npc,shop):
        shops=getattr(self.c,'npc_shops',None)
        if shop!=SHOP or not shops or shops.world is not self.c.npcs:return False
        world=self.c.npcs
        if getattr(world,'owner',None)!=self.h.mall.actor or getattr(world,'map_id',None)!=self.c.travel.location['map_id']or getattr(world,'ready',False)is not True:return False
        # Existing original binding walks the CURRENT world's unconditional
        # function tree; its interaction_point checks visibility/native3m XYZ.
        return shops._bound(npc,shop)
    def _scope(self):return self.c.npcs.scene,self.c.travel.location['map_id']
    def close(self):
        if self.ui:self.ui.revoke()
        shops=getattr(self.c,'npc_shops',None)
        if self.opened and shops and shops.opened==(self.opened[0],self.opened[2],SHOP):shops.opened=None
        self.opened=None;self.quota_day=None;self._ui_notice_queued=False;self._ui_was_ready=False
        self.pending_open=None;self.open_sent=False
        return []
    def poll_replies(self):
        packets=[]
        if self.opened:
            try:self.h.mall.store.assert_current_save()
            except PurchaseError:return self.close()
        if self.opened and(not self.c.scene_ready or self.h.mall.store.state.powers[0][0]<=0 or
                           self.opened[:2]!=self._scope()or not self._bound(self.opened[2],SHOP)):self.close()
        if self.opened:
            day=day_key(int(self.h.clock()))
            if day!=self.quota_day:
                self.quota_day=day
                packets.extend(self.limit_packets())
            if self.ui:
                try:
                    if not self._ui_notice_queued:
                        from native_system_chat import build_system_chat
                        packets.append(build_system_chat('【本地银两补给】高级镖旗61级起购，5000银两/面，每角色每日限购10面；其余补给按列表银两价。',server_time=int(self.h.clock())))
                        self._ui_notice_queued=True
                    scene,mid,npc,_=self.opened
                    # Authorization derives from the actual nearby open request.
                    # Prepare cache before the FIRST native UI construction;
                    # ordinary-shop stock updates do not rebuild its page list.
                    self.ui.publish(scene,self.h.mall.actor,mid,npc,notice_queued=self._ui_notice_queued,prepare_open=True)
                    ready=self.local_ui_ready()
                    if self.pending_open and ready:
                        packets.append(build_npc_shop_open_response(npc,SHOP,self.c.npc_shops._stocks(SHOP),error=0))
                        self.pending_open=None;self.open_sent=True
                        packets.extend(self.limit_packets())
                        self.h.emit('identity_supply_open_prepared',npc=npc,shop=SHOP,first_open_only=True)
                    elif self.pending_open and not self.pending_open['started']<=self.h.clock()<self.pending_open['deadline']:
                        self.close()
                        packets.append(build_npc_shop_open_response(npc,SHOP,error=-1))
                        self.h.emit('identity_supply_open_rejected',reason='native catalog preparation timed out',npc=npc,shop=SHOP)
                    self._ui_was_ready=ready
                except(OSError,ValueError,TypeError,KeyError)as error:
                    self.h.emit('identity_supply_ui_unavailable',reason=str(error))
        return packets
    def handle_request(self,mid,inner):
        if mid!=0x37de or len(inner)<29:return None
        result=self.escort.handle_request(mid,inner)
        if result is not None:return result
        if inner[28]==1:
            req=decode_npc_shop_open_request(inner,self.h.mall.actor);self.close()
            if req['shop_id']==SHOP:
                try:self.h.mall.store.assert_current_save()
                except PurchaseError as error:
                    self.h.emit('identity_supply_open_rejected',reason=str(error),npc=req['npc'],shop=SHOP)
                    return [build_npc_shop_open_response(req['npc'],SHOP,error=-1)]
            if self._bound(req['npc'],req['shop_id']):
                self.opened=(*self._scope(),req['npc'],SHOP)
                if self.ui:
                    # Validate/set ordinary shop metadata now but HOLD its open
                    # packet. One stock-only seed can initialize an absent cache
                    # without opening/toggling any panel or granting any items.
                    self.c.npc_shops.handle_request(mid,inner)
                    now=self.h.clock();self.pending_open=dict(started=now,deadline=now+10)
                    return [build_npc_shop_stock_sync([dict(npc=req['npc'],shop_id=SHOP,stocks=self.c.npc_shops._stocks(SHOP))])]
                self.open_sent=True
            return None # Root appends stocks() to the ordinary original open.
        if inner[28]==7:
            try:
                is_limit_request(inner,self.h.mall.actor)
                if not self.opened:
                    if not getattr(self.c,'npc_shops',None):return []
                    return self.limit_packets()
                self.h._ready()
                if self.opened[:2]!=self._scope()or not self._bound(self.opened[2],SHOP):self.close();return []
                packets=self.limit_packets();self.quota_day=day_key(int(self.h.clock()))
                return packets
            except ValueError as error:
                self.h.emit('identity_supply_limit_query_rejected',reason=str(error));return []
        if inner[28]==9:
            try:
                shops=decode_npc_shop_stock_request(inner,self.h.mall.actor)
                if SHOP not in shops:return None
                if shops!=[SHOP]:raise ValueError('mixed shop stock refresh requires unified provider')
                self.h._ready()
                if not self.opened:return []
                if self.opened[:2]!=self._scope()or not self._bound(self.opened[2],SHOP):
                    self.close();return []
                return [build_npc_shop_stock_sync([dict(npc=self.opened[2],shop_id=SHOP,stocks=self.c.npc_shops._stocks(SHOP))])]
            except (ValueError,TypeError)as error:
                self.h.emit('identity_supply_stock_query_rejected',reason=str(error));return []
        if inner[28]!=2:return None
        req=decode_npc_shop_buy_request(inner,self.h.mall.actor);sid=req['shelf_id']
        if sid not in RULES:return None
        command=dict(action='local_supply_purchase',**req);now=int(self.h.clock())
        try:
            self.h._ready()
            if not self.open_sent:raise ValueError('local supply shop is still preparing')
            if self.opened!=(*self._scope(),req['npc'],SHOP)or not self._bound(req['npc'],req['shop_id']):raise ValueError('local supplies require nearby original opened杂货店3023')
            self.limit_packets() # Validate full-snapshot ownership BEFORE committing money/items.
            old=self.h.tx.previous('supply_purchase',command,inner)
            if old is not None:return [*old,*self.h.mall.snapshot_packets(),self.h.mall.money(),*self.limit_packets()]
            rule=resources()[sid];count=req['count'];state=self.state
            if now<state['last_time']or type(count)is not int or not 1<=count<=self.remaining(sid,now):raise ValueError('本地补给今日购买次数不足')
            day=day_key(now);state['days'].setdefault(day,{})[str(sid)]=state['days'].get(day,{}).get(str(sid),0)+count
            state['days']={k:v for k,v in state['days'].items()if int(k)>=int(day)-6};state['last_time']=now
            new=copy.deepcopy(self.h.state);new['activities']['supplies']=validate_state(state)
            remaining=rule['daily']-state['days'][day][str(sid)]
            packet=build_npc_shop_buy_response(req['npc'],SHOP,sid,count,stock=remaining,error=0,next_buy=next_day(now))
            plan=self.h._plan(new,costs={'silver':rule['price']*count},grants=[dict(template_id=rule['template_id'],amount=count,flags=rule['flags'])],response=[packet])
            out=self.h._commit('supply_purchase',command,inner,plan)
            self.h.emit('identity_supply_purchased',shelf_id=sid,template_id=rule['template_id'],count=count,silver=rule['price']*count,remaining=remaining,policy=POLICY)
            return [*out,*self.limit_packets()]
        except ValueError as error:
            self.h.emit('identity_supply_rejected',shelf_id=sid,reason=str(error))
            return [build_npc_shop_buy_response(req['npc'],req['shop_id'],sid,req['count'],stock=self.remaining(sid,now),error=-1,next_buy=next_day(now))]
