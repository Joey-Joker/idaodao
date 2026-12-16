"""Default-disabled escort-flag purchase adapter; frontend proof still needed.

Tests may inject a readiness callable to verify backend interfaces. That is not
native UI acceptance and must never make the production default ready.
"""
import copy,math
import identity_escort_local_supply as rules
from npc_protocol import NpcShopStock,decode_npc_shop_buy_request,build_npc_shop_buy_response

KEY='escort_local_supply'
SHOP=3023
SHELF=2225
OPERATION='escort_supply_purchase'
validate_state=rules.validate_state

class EscortSupply:
 def __init__(self,supplies,*,ui_ready=None):
  if ui_ready is not None and not callable(ui_ready):raise ValueError('escort supply frontend readiness must be a verified provider')
  self.supplies=supplies;self.h=supplies.h;self.c=supplies.c;self.ui_ready=ui_ready
 def _ready_ui(self):return callable(self.ui_ready)and self.ui_ready()is True
 @property
 def state(self):return rules.validate_state(self.h.state['activities'].get(KEY,rules.initial_state(self.h.mall.actor)),actor=self.h.mall.actor)
 def _now(self):
  value=self.h.clock()
  if type(value)not in(int,float)or not math.isfinite(value)or not 0<=value<2**31:raise ValueError('escort supply server time')
  now=int(value);refresh=(rules.day_utc8(now)+1)*86400-28800
  if refresh>=2**31:raise ValueError('escort supply native signed refresh overflow')
  return now
 def _quota(self,now):
  state=self.state;day=rules.day_utc8(now)
  remaining=0 if now<state['last_now']else rules.DAILY_LIMIT-(state['purchased']if state['day_utc8']==day else 0)
  return remaining,(day+1)*86400-28800
 def stocks(self,shop_id):
  if shop_id!=SHOP:return []
  try:
   if not self._ready_ui():return []
   rules.metadata() # Exact retained item/barter source guard; no source change.
   now=self._now();remaining,refresh=self._quota(now)
   return [NpcShopStock(SHELF,limited=1,stock_mode=1,current_stock=remaining,next_refresh=refresh,
      price=(rules.PRICE_SILVER,0,0),original_price=(rules.PRICE_SILVER,0,0))]
  except(OSError,ValueError,TypeError,KeyError)as error:
   self.h.emit('identity_escort_supply_stock_unavailable',reason=str(error));return []
 def _response(self,req,*,error,now):
  remaining,refresh=self._quota(now)
  return build_npc_shop_buy_response(req['npc'],req['shop_id'],SHELF,req['count'],
    stock=remaining,error=error,next_buy=refresh)
 def handle_request(self,mid,inner):
  if mid!=0x37de or len(inner)<45 or inner[28]!=2 or int.from_bytes(inner[41:45],'big',signed=True)!=SHELF:return None
  try:req=decode_npc_shop_buy_request(inner,self.h.mall.actor)
  except(ValueError,TypeError,KeyError)as error:
   self.h.emit('identity_escort_supply_rejected',phase='protocol',reason=str(error));return []
  now=None
  try:
   now=self._now()
   if not self._ready_ui():raise ValueError('escort supply native frontend has not been verified')
   self.h._ready()
   if type(self.h.role.get('level'))is not int or self.h.role['level']<61:raise ValueError('高级镖旗本地补给需要61级')
   parent=self.supplies
   if not parent.open_sent:raise ValueError('escort supply shop is still preparing')
   if(req['shop_id']!=SHOP or parent.opened!=(*parent._scope(),req['npc'],SHOP)or
      not parent._bound(req['npc'],SHOP)):raise ValueError('escort supply requires actually opened nearby original NPC shop3023')
   if now<self.state['last_now']:raise ValueError('escort local supply server clock rollback')
   command=dict(action='escort_local_supply_purchase',**req)
   old=self.h.tx.previous(OPERATION,command,inner)
   if old is not None:
    # The stored response contains yesterday's stock. Replay only fresh
    # absolute stock/inventory/money, never an old delivery or stale quota.
    return [self._response(req,error=0,now=now),*self.h.mall.snapshot_packets(),self.h.mall.money()]
   q=rules.quote_purchase(self.state,actor=self.h.mall.actor,now=now,count=req['count'],receipt=self.h.tx.token(OPERATION,inner))
   proposed=copy.deepcopy(self.h.state);proposed['activities'][KEY]=q['state_after']
   packet=build_npc_shop_buy_response(req['npc'],SHOP,SHELF,req['count'],stock=q['remaining'],error=0,next_buy=q['next_refresh'])
   plan=self.h._plan(proposed,costs=q['costs'],grants=q['grants'],response=[packet])
   out=self.h._commit(OPERATION,command,inner,plan,now_ms=now*1000)
   self.h.emit('identity_escort_supply_purchased',shelf_id=SHELF,template_id=rules.TEMPLATE_ID,count=req['count'],
     silver=q['costs'].get('silver',0),remaining=q['remaining'],policy=rules.POLICY,price_is_local=True,
     original_silver_price_recovered=False,frontend_ready_provider=True)
   return out
  except(OSError,ValueError,TypeError,KeyError)as error:
   self.h.emit('identity_escort_supply_rejected',phase='purchase',reason=str(error))
   if now is None:return []
   try:return [self._response(req,error=-1,now=now)]
   except(ValueError,TypeError,KeyError,OSError):return []
