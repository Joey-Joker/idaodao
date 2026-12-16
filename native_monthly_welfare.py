"""用户授权的免绑月福利；余额与领取标记在同一事务提交。"""
import copy,hashlib,time
import monthly_welfare_protocol as wire
import welfare_state
from native_purchase_store import PurchaseError,MAX_MONEY
from native_system_chat import build_system_chat
ERROR=-120008
class MonthlyWelfare:
    def __init__(self,mall,nonce,emit,*,clock=time.time):self.mall,self.nonce,self.emit,self.clock=mall,nonce,emit,clock
    def initial(self):
        p=self.mall.store.state.monthly_welfare
        return wire.status(p['first'],p['monthly'],int(self.clock()))
    def handle_request(self,mid,inner):
        if mid not in wire.REQUESTS:return None
        try:_,kind=wire.decode(inner,self.mall.actor)
        except ValueError as error:self.emit('monthly_welfare_request_rejected',reason=str(error));return[]
        if mid==wire.STATUS_REQ:return[self.initial()]
        store=self.mall.store;proposed=copy.deepcopy(store.state);p=proposed.monthly_welfare
        key=self.nonce+'.'+hashlib.sha256(inner).hexdigest()
        if key in p['history']:return[*self.mall.snapshot_packets(),self.mall.money(),bytes.fromhex(p['history'][key]),self.initial()]
        try:
            if len(p['history'])>=4096:raise PurchaseError('每月福利事务记录已满')
            now=int(self.clock());day=welfare_state.today(now)
            if kind==0:
                if p['first']:raise PurchaseError('首次福利已经领取')
                amount=wire.FIRST_POINTS;p['first']=now
            else:
                previous=welfare_state.today(p['monthly'])if p['monthly']else None
                if previous and (previous.year,previous.month)>=(day.year,day.month):raise PurchaseError('本月福利已经领取')
                amount=wire.MONTHLY_POINTS;p['monthly']=now
            balance=proposed.wallets.get('bound_points',0)+amount
            if balance>MAX_MONEY:raise PurchaseError('绑定点券余额超出上限')
            proposed.wallets['bound_points']=balance;reply=wire.claim(kind);p['history'][key]=reply.hex()
            store._commit(proposed)
        except(PurchaseError,OSError)as error:
            self.emit('monthly_welfare_rejected',actor=self.mall.actor,reason=str(error))
            return[wire.claim(kind,ERROR),build_system_chat(str(error),server_time=int(self.clock())),self.initial()]
        self.mall._restore();self.emit('monthly_welfare_committed',actor=self.mall.actor,claim_kind=kind,amount=amount)
        return[*self.mall.snapshot_packets(),self.mall.money(),reply,self.initial()]
