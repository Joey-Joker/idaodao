"""原生丢弃请求：按原bCanDrop校验，先原子保存再清除背包显示。"""
from dataclasses import asdict,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json
from native_items import NormalItem,EquipmentItem,decode_drop,build_result
from native_purchase_store import Offer,PurchaseError,MAX_RECEIPTS,transaction_lock

HERE=Path(__file__).resolve().parent

@lru_cache(maxsize=1)
def discard_rules():
    doc=json.loads((HERE/'static/mall/original_resource_audit_20261111.json').read_bytes())
    if doc['schema']!='tianya-mall-original-resource-audit-v1'or not doc['read_only']:
        raise ValueError('Original discard source missing')
    return {int(k):v for k,v in doc['discardable_items'].items()}


class Discard:
    def __init__(self,mall,nonce,emit,*,rules=None,prepare_profile=None,post_commit=None):
        self.mall=mall;self.nonce=nonce;self.emit=emit
        self.rules=discard_rules()if rules is None else rules
        self.prepare_profile=prepare_profile;self.post_commit=post_commit

    def handle_request(self,mid,inner):
        if mid!=0x3e80 or len(inner)<=28 or inner[28]!=2:return None
        request=decode_drop(inner)
        if int.from_bytes(inner[16:24],'big')!=self.mall.actor:raise ValueError('Foreign discard owner')
        store=self.mall.store
        token='discard.'+hashlib.sha256(self.nonce.encode()+b'\0'+inner).hexdigest()
        tid=0;profile=None
        try:
            with transaction_lock(store):
                store.assert_current_save()
                previous=store.state.receipts.get(token)
                if previous is not None:
                    tid=store._receipt_lines(previous)[0]['template_id']
                    self.mall._restore()
                    return [*self.mall.snapshot_packets(),build_result(2,0,tid,request['callback'])]
                source=next((i for i in store.state.items if(i.container,i.position)==(request['container'],request['position'])),None)
                tid=source.template_id if source is not None else 0
                if request['container']!=2 or type(source)not in(NormalItem,EquipmentItem):
                    raise PurchaseError('丢弃位置不是背包内的实际物品')
                if self.rules.get(tid)is not True:raise PurchaseError('原始物品规则禁止丢弃或规则尚未核验')
                if type(source)is NormalItem and source.subtype==15 and source.affix_card['reward_tid']:
                    raise PurchaseError('词缀洗练待确认结果不能丢弃')
                pending=store.state.cultivation['lingshi'].get('pending_refine')
                if pending and pending['guid']==source.guid:raise PurchaseError('灵势重铸待确认的装备不能丢弃')
                count=source.count if type(source)is NormalItem else 1
                # The native whole-stack sender leaves iCount0; positive counts
                # are explicit partial-stack discards. Never expand an oversized count.
                amount=count if request['count']==0 else request['count']
                if not 1<=amount<=count:raise PurchaseError('丢弃数量无效')
                if len(store.state.receipts)>=MAX_RECEIPTS:raise PurchaseError('丢弃操作记录已满')
                proposed=copy.deepcopy(store.state);proposed.items.remove(source)
                if amount<count:proposed.items.append(replace(source,count=count-amount))
                marker=Offer(f'discard.{tid}',tid,1,'points',0,source.flags)
                proposed.receipts[token]={'lines':[dict(asdict(marker),quantity=amount)]}
                if self.prepare_profile is not None:profile=self.prepare_profile(proposed)
                packets=[*self.mall.snapshot_packets(proposed),build_result(2,0,tid,request['callback'])]
                store._commit(proposed)
                self.mall._restore()
        except (PurchaseError,OSError) as error:
            self.emit('inventory_discard_rejected',actor=self.mall.actor,template_id=tid,reason=str(error))
            return [build_result(2,-120008,tid,request['callback'])]
        self.emit('inventory_discard_committed',actor=self.mall.actor,template_id=tid,guid=str(source.guid),
                  position=source.position,count=amount,remaining=count-amount)
        if profile is not None:packets=[*self.post_commit(profile),*packets]
        return packets
