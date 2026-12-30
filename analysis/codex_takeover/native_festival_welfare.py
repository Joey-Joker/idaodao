"""原节日礼查询、活动日期和每角色一次的原子发奖。"""
import copy,json,struct,time
from dataclasses import asdict
from datetime import datetime,timedelta
from pathlib import Path
from native_items import response
from native_purchase_store import Offer,PurchaseError,MAX_RECEIPTS,MAX_MONEY
from native_system_chat import build_system_chat
from gift_simple_rules import MONEY
import welfare_state
SOURCE=Path(__file__).resolve().parent/'static/welfare/3151aab5fc4e4de4b188774695fee73e_tabs_growth_resources.json'
INFO_REQ,INFO_RSP,CLAIM_REQ,CLAIM_RSP=0x79e1,0x79e2,0x79e3,0x79e4
ERROR=-120008
class Festival:
    def __init__(self,mall,emit,*,clock=time.time):
        self.mall,self.emit,self.clock=mall,emit,clock;self.announced=False
        capture=json.loads(SOURCE.read_bytes())
        if not capture['read_only']or not capture['capture_complete']:raise ValueError('节日福利完整原始配置缺失')
        tables=capture['tables'];self.rows={r['id']:r for r in tables['festival']};self.rewards=tables['common_rewards'];self.latest=tables['latest']
        for row in self.rewards.values():
            if any(row[k]for k in('friendly_value','friendly_op_type','friendly_op_id','xiuwei','title_ids','achievement_ids','force_ids','force_points','score_types','score_counts','tongxin_exp','mentor_points')):raise ValueError('节日原奖励含尚未恢复的效果')
            if len(row['item_ids'])!=len(row['item_counts'])or len(row['item_ids'])!=len(row['item_bind'])or len(row['money_types'])!=len(row['money_counts']):raise ValueError('节日原奖励数组长度不符')
            if any(k not in MONEY for k in row['money_types']):raise ValueError('节日原奖励货币类型未恢复')
    def active(self,row):
        now=datetime.fromtimestamp(self.clock(),welfare_state.ZONE)
        def stamp(value):return datetime(*value[:3],tzinfo=welfare_state.ZONE)+timedelta(hours=value[3],minutes=value[4],seconds=value[5])
        return bool(row['valid'])and stamp(row['start'])<=now<=stamp(row['end'])
    def info(self,base=1):
        flags=bytearray(32)
        for gid in self.rows:
            if base<=gid<base+256 and 'festival.gift.'+str(gid)in self.mall.store.state.receipts:flags[(gid-base)//8]|=1<<((gid-base)%8)
        return response(INFO_RSP,struct.pack('>i',base)+flags+struct.pack('>i',0))
    def initial(self):
        packets=[self.info()]
        if not self.announced:
            self.announced=True
            if not any(self.active(r)for r in self.rows.values()):
                packets.append(build_system_chat('当前原表的节日福利均已结束。每日签到、天涯会员、免绑每月福利可使用。',server_time=int(self.clock())))
        return packets
    def handle_request(self,mid,inner):
        if mid not in(INFO_REQ,CLAIM_REQ):return None
        if(len(inner)!=32 or struct.unpack_from('>II',inner)!=(32,mid)or int.from_bytes(inner[16:24],'big')!=self.mall.actor or int.from_bytes(inner[24:28],'big')!=mid):
            self.emit('festival_request_rejected',reason='节日请求身份或长度不符');return[]
        gid=struct.unpack_from('>i',inner,28)[0]
        if mid==INFO_REQ:
            if gid not in self.rows:return[]
            return[self.info(gid)]
        reply=lambda error:response(CLAIM_RSP,struct.pack('>ii',gid,error))
        store=self.mall.store;key='festival.gift.'+str(gid)
        if key in store.state.receipts:return[*self.mall.snapshot_packets(),self.mall.money(),reply(0),self.info()]
        try:
            row=self.rows.get(gid)
            if row is None or not self.active(row):raise PurchaseError('该节日福利尚未开放或已经结束')
            if len(store.state.receipts)>=MAX_RECEIPTS:raise PurchaseError('福利事务记录已满')
            if row['reward_type']==0:goods=[(row['reward_id'],row['reward_count'],row['bound'])];wallets=[]
            elif row['reward_type']==1:
                reward=self.rewards[str(row['reward_id'])];goods=list(zip(reward['item_ids'],reward['item_counts'],reward['item_bind']));wallets=list(zip(reward['money_types'],reward['money_counts']))
            else:raise ValueError('节日原奖励类型不符')
            proposed=copy.deepcopy(store.state);lines=[]
            for i,(tid,count,bound)in enumerate(goods):
                offer=Offer(f'festival.{gid}.{i}',tid,count,'points',0,bound);store._offer(offer);store._deliver(proposed,offer,1);lines.append(dict(asdict(offer),quantity=1))
            if not lines:raise ValueError('节日原奖励缺少物品事务标记')
            for kind,count in wallets:
                currency=MONEY[kind];balance=proposed.wallets.get(currency,0)+count
                if balance>MAX_MONEY or currency=='bound_silver'and balance>500000000000:raise PurchaseError('节日奖励余额超出原上限')
                proposed.wallets[currency]=balance
            proposed.receipts[key]=dict(lines=lines);store._commit(proposed)
        except(PurchaseError,OSError)as error:
            self.emit('festival_claim_rejected',actor=self.mall.actor,gift=gid,reason=str(error))
            return[reply(ERROR),build_system_chat(str(error),server_time=int(self.clock())),self.info()]
        self.mall._restore();self.emit('festival_claim_committed',actor=self.mall.actor,gift=gid)
        return[*self.mall.snapshot_packets(),self.mall.money(),reply(0),self.info()]
