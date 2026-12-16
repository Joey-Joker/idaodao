"""钥匙开箱的真实库存扣除、原权重发奖和同一次原子保存。"""
from collections import Counter
from dataclasses import asdict,replace
import copy,hashlib,secrets,time
from key_box_catalog import BREAKTHROUGH_BOX, LANGWEN_BOX, draw_index, load_catalog
from key_box_protocol import REQUEST,decode_request,result
from native_items import NormalItem
from native_purchase_store import Offer,PurchaseError,MAX_RECEIPTS,purchase_save_guard,transaction_lock
from native_identity_cook_boxes import COUNT_REQ,shared_counter_packet
import identity_vitality_items as counts


class KeyBoxes:
    def __init__(self,mall,role,nonce,emit,*,catalog=None,randbelow=secrets.randbelow,clock=time.time):
        self.mall=mall;self.role=role;self.nonce=nonce;self.emit=emit;self.randbelow=randbelow;self.clock=clock
        self.catalog=load_catalog()if catalog is None else catalog
        self.emit('key_box_rules_initialized',actor=mall.actor,items=sorted(map(int,self.catalog['items'])),unsupported=self.catalog['unsupported'])

    def handle_request(self,mid,inner):
        if mid==COUNT_REQ:
            from skill_protocol import request_body
            body=request_body(mid,inner)
            if len(body)!=1 or int.from_bytes(inner[16:24],'big')!=self.mall.actor:raise ValueError('Invalid key-box count query')
            try:
                with transaction_lock(self.mall.store),purchase_save_guard:
                    self.mall.store.assert_current_save()
                    return [shared_counter_packet(self.mall.store.state.identity,int(self.clock()))]
            except (OSError,PurchaseError) as error:
                self.emit('key_box_count_rejected',actor=self.mall.actor,reason=str(error))
                return []
        if mid!=REQUEST:return None
        with transaction_lock(self.mall.store),purchase_save_guard:
            return self._open(inner)

    def _open(self,inner):
        request=decode_request(inner,self.mall.actor);store=self.mall.store
        token='keybox.'+self.nonce+'.'+hashlib.sha256(inner).hexdigest()
        source=self.mall.items.bag.items.get((request['container'],request['position']))
        tid=source.template_id if type(source)is NormalItem else 0
        try:
            store.assert_current_save()
            if token in store.state.receipts:return [*self.mall.snapshot_packets(),shared_counter_packet(store.state.identity,int(self.clock())),result(request)]
            row=self.catalog['items'].get(str(tid))
            if tid in (BREAKTHROUGH_BOX,LANGWEN_BOX):
                from native_gifts import runtime_catalog
                row = runtime_catalog()['items'][str(tid)]
                if request['count'] != 1:raise PurchaseError(row['gift_label']+'只能逐个开启')
                if store.mono_clock() < store.state.gift_ready_at.get(tid,0):
                    raise PurchaseError(row['gift_label']+'调息中')
            if request['container']!=2 or row is None or type(source)is not NormalItem or source.subtype:
                raise PurchaseError('位置不是支持钥匙开箱的实际宝箱')
            count=request['count']
            if not 1<=count<=min(source.count,65535):raise PurchaseError('开箱数量无效或不足')
            if self.role['level']<row['min_level']or row['max_level']and self.role['level']>row['max_level']:
                raise PurchaseError('未达到原宝箱使用等级')
            key=next((k for k in row['keys']if k['template_id']==request['key_id']),None)
            if key is None:raise PurchaseError('此钥匙不能开启该宝箱')
            keys=sorted((i for i in store.state.items if type(i)is NormalItem and i.container==2
                and i.subtype==0 and i.template_id==key['template_id']and int(bool(i.flags&1))==request['bound']),key=lambda i:i.position)
            needed=count*key['cost']
            if sum(i.count for i in keys)<needed:raise PurchaseError('所选绑定类型的钥匙不足')
            if len(store.state.receipts)>=MAX_RECEIPTS:raise PurchaseError('开箱记录已满')
            proposed=copy.deepcopy(store.state)
            now_ms=int(self.clock()*1000);now=now_ms//1000
            if row['count_limit_id']:
                state=counts.validate_state(proposed.identity['activities'].get('vitality_items',{}))
                if now_ms<state['last_ms']:raise PurchaseError('物品次数限制时钟倒退')
                lid=str(row['count_limit_id']);limit=row['count_limit'];periods=counts.period_keys(now,limit)
                entry=state['counts'].get(lid,dict(day_key='',week_key='',day_count=0,week_count=0))
                for label in('day','week'):
                    if entry[label+'_key']!=periods[label]:entry[label+'_key']=periods[label];entry[label+'_count']=0
                    cap=limit[label+'_limit']
                    if cap>=0 and entry[label+'_count']+count>cap:raise PurchaseError('已达原宝箱共享'+label+'次数限制')
                    entry[label+'_count']+=count
                state['counts'][lid]=entry
                state['last_ms']=now_ms;proposed.identity['activities']['vitality_items']=counts.validate_state(state)
            original=next(i for i in proposed.items if i.guid==source.guid)
            if original!=source:raise ValueError('Key-box source differs from authoritative inventory')
            proposed.items.remove(source)
            if source.count>count:proposed.items.append(replace(source,count=source.count-count))
            consumed=[]
            for item in keys:
                amount=min(needed,item.count);proposed.items.remove(item)
                if amount<item.count:proposed.items.append(replace(item,count=item.count-amount))
                consumed.append(dict(guid=str(item.guid),count=amount));needed-=amount
                if needed==0:break
            outcomes=Counter(draw_index(key,self.randbelow) for _ in range(count))
            entries=[]
            for index,quantity in sorted(outcomes.items()):
                choice=key['choices'][index];bound=int(bool(request['bound']) or choice['binding']==2 or choice.get('bound') is True)
                offer=Offer(f'keybox.{tid}.{request["key_id"]}.{request["bound"]}.{index}',choice['template_id'],choice['count'],'points',0,bound)
                store._offer(offer);store._deliver(proposed,offer,quantity)
                entries.append(dict(asdict(offer),quantity=quantity))
            proposed.receipts[token]={'lines':entries}
            if tid == BREAKTHROUGH_BOX:
                proposed.gift_ready_at[tid] = store.mono_clock()+row['cooldown_ms']/1000
            packets=[*self.mall.snapshot_packets(proposed),shared_counter_packet(proposed.identity,now),result(request)]
            store._commit(proposed)
        except (OSError,PurchaseError) as error:
            self.emit('key_box_open_rejected',actor=self.mall.actor,template_id=tid,reason=str(error))
            return [result(request,-120008)]
        self.mall._restore()
        self.emit('key_box_opened',actor=self.mall.actor,template_id=tid,source_guid=str(source.guid),count=count,
            key_id=request['key_id'],key_bound=request['bound'],keys=consumed,pool_id=key['pool_id'],
            count_limit_id=row['count_limit_id'],
            rewards=[dict(template_id=e['template_id'],count=e['pack_count']*e['quantity'],bound=e['flags'])for e in entries])
        return packets
