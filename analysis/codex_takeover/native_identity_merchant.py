"""Original remote three-city trade at an actual original merchant NPC.

No game process access or main-module changes. Root supplies lifecycle routing
and registers identity_merchant.validate_state on activities.merchant.
"""
import copy
import identity_merchant as rules
import identity_merchant_protocol as wire
from native_purchase_store import PurchaseError

REQUESTS=wire.REQUESTS
ERROR=-120008

class Merchant:
    def __init__(self,host,*,terrain=None):
        self.h=host;self.c=host.c;self.terrain=terrain;self._next_poll=0;self._interaction=None
    @property
    def state(self):return rules.validate_state(self.h.state['activities'].get('merchant',rules.initial_state()))
    def _identity(self,state):
        rules.validate_state(state);new=copy.deepcopy(self.h.state);new['activities']['merchant']=copy.deepcopy(state);return new
    def _sync(self):return [rules.snapshot(self.state,self.h.mall.actor,int(self.h.clock()))]
    def _point(self,rid):
        npcs=self.c.npcs
        point=npcs.interaction_point(rid)
        if not point or point.get('template_id')!=168003:raise ValueError('行商接引人已不在原交互距离或同一层')
        mid=self.c.travel.location['map_id'];original=rules.catalog().brokers.get(mid)
        if not original or point.get('instance_id')!=original['instance_id']or point.get('x')!=original['x']or point.get('y')!=original['y']:
            raise ValueError('该NPC不是此原地图行商接引人点位')
        # interaction_point validates actual native3D300cm radius and layer.
        # No packet-supplied merchant ID/position is accepted or fabricated.
        return mid
    def remember_interaction(self,rid=None):
        """Call after actual successful WorldNpcs talk (not arbitrary packets).

        Original menu closes conversation when opening its trade panel. Keep
        only this same-role/scene merchant capability; every use still needs
        original native300cm/layer proximity. Newscene/role loses capability.
        """
        rid=rid if rid is not None else getattr(self.c.npcs,'talking',None)
        if not rid or rid!=getattr(self.c.npcs,'talking',None):return False
        try:mid=self._point(rid)
        except ValueError:
            self._interaction=None;return False
        self._interaction=dict(rid=rid,scene=self.c.npcs.scene,map_id=mid,actor=self.h.mall.actor)
        return True
    def _broker(self):
        self.h._ready();rules.require_merchant(dict(level=self.h.role['level'],gender=self.h.gender()),self.h.state['core'])
        if self.c.instance_id or self.h.mall.store.state.travel.get('instance'):raise ValueError('行商仅限原公共地图商人')
        self.remember_interaction();scope=self._interaction
        if not scope or scope['scene']!=self.c.npcs.scene or scope['actor']!=self.h.mall.actor or scope['map_id']!=self.c.travel.location['map_id']:
            self._interaction=None;raise ValueError('请先与原行商接引人实际交互')
        return self._point(scope['rid'])
    def _commit(self,q,operation,command,inner,ack=()):
        response=[*ack,rules.snapshot(q['state_after'],self.h.mall.actor,int(self.h.clock()))]
        packets=self.h._commit('merchant_'+operation,command,inner,self.h._plan(self._identity(q['state_after']),
            costs=q['costs'],wallet_grants=q['wallet_grants'],response=response))
        self.h.emit('identity_merchant_'+operation,actor=self.h.mall.actor,**q['metadata'])
        return packets
    def _due(self):
        gongli=getattr(self.c,'profile',{}).get('_ratings',{}).get('gongli',0)
        if type(gongli)is not int or gongli<0:raise ValueError('原角色实际功力无效')
        q=rules.due(self.state,int(self.h.clock()),gongli=gongli)
        if q is None:return []
        command=dict(action='merchant_'+q['operation'],batch=q['token'])
        return self._commit(q,q['operation'],command,(q['operation']+':'+q['token']).encode())
    def initial(self):return [*self._due(),*self._sync()]
    def poll_replies(self):
        self.remember_interaction()
        if self._interaction and(self._interaction['scene']!=self.c.npcs.scene or self._interaction['actor']!=self.h.mall.actor
            or self._interaction['map_id']!=self.c.travel.location['map_id']):self._interaction=None
        if self.h.clock()<self._next_poll:return []
        self._next_poll=self.h.clock()+1
        return self._due()
    def close(self):
        self._interaction=None
        try:return self._due()
        except PurchaseError as error:
            if str(error)!='角色存档已在其他会话更新，请重新登录。':raise
            return []
    def _replay(self,command,inner):
        operation={'merchant_buy':'buy','merchant_sell':'allocate'}.get(command['action'])
        if operation is None:return None
        previous=self.h.tx.previous('merchant_'+operation,command,inner)
        if previous is None:return None
        return [p for p in previous if int.from_bytes(p[4:8],'big')in(0x80ec,0x80ee)]+self._sync()
    def handle_request(self,mid,inner):
        if mid not in REQUESTS:return None
        command=None;due=[]
        try:
            command=wire.decode_request(mid,inner,self.h.mall.actor)
            self.h.mall.store.assert_current_save()
            due=self._due();previous=self._replay(command,inner)
            if previous is not None:return due+previous
            if command['action']=='merchant_xiashang':raise ValueError('原侠商位面尚未恢复，不能假成功')
            if command.get('reserved',0)!=0:raise ValueError('原行商占位参数无效')
            midmap=self._broker()
            if command['action']=='merchant_query':return due+self._sync()
            if command['action']=='merchant_current_prices':return due+[rules.current_prices(self.state,int(self.h.clock()))]
            role=dict(level=self.h.role['level'],gender=self.h.gender())
            if command['action']=='merchant_buy':
                q=rules.buy(self.state,command['counts'],int(self.h.clock()),role=role,core=self.h.state['core'],
                    token=self.h.tx.token('merchant_buy',inner),map_id=midmap,silver=self.h.mall.store.state.wallets.get('silver',0))
                return due+self._commit(q,'buy',command,inner,[wire.result(0x80ec)])
            if command['action']=='merchant_sell':
                q=rules.allocate(self.state,command['rows'],int(self.h.clock()),role=role,core=self.h.state['core'])
                return due+self._commit(q,'allocate',command,inner,[wire.result(0x80ee)])
            raise ValueError('原行商命令尚未恢复')
        except ValueError as error:
            self.h.emit('identity_merchant_rejected',action=command.get('action')if command else'parse',reason=str(error))
            if command and command['mid']!=0x80ef:return due+[wire.failure(command,ERROR)]
            #80F0 has no ret field; only the current owner may return a snapshot.
            try:self.h.mall.store.assert_current_save()
            except PurchaseError:return due
            return due+self._sync()
