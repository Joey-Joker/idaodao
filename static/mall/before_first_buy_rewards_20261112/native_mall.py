"""Local original-mall purchases; native price validation and one durable commit.

The adjacent .mall.json becomes authoritative for bag and wallets together.
The old consumable save remains intact as a migration backup.
"""
import hashlib
import struct
from pathlib import Path
from mall_protocol import (decode_empty_query,decode_buy_request,build_account_info,
                           build_consume_info,build_salegift_info,build_buy_result)
from native_mall_catalog import MallCatalog,CatalogError
from native_purchase_store import PurchaseStore,PurchaseError
from native_items import build_update
from money_protocol import build_money_sync
from mall_period_policy import product_identity
from original_bag_layout import ORDINARY_SLOTS,total_slots,update_packets
from native_power4 import inventory_powers

INITIAL_WALLETS={'points':1000000,'bound_points':1000000,'score':1000000}

class Mall:
    def __init__(self,items,session_nonce,emit,*,catalog=None,wallets=None,role=None):
        self.items=items;self.actor=items.actor;self.emit=emit;self.nonce=session_nonce;self.role=role
        self.catalog=catalog or MallCatalog()
        effect=items.bag.effect_handler
        path=Path(items.save_path).with_suffix('.mall.json')
        self.store=PurchaseStore(path,self.actor,self.catalog.policies,
            initial_items=items.bag.items.values(),
            initial_equipped=getattr(items,'equipment',()),
            initial_powers=inventory_powers(effect.powers),
            initial_ready_at=effect.ready_at,
            initial_wallets=INITIAL_WALLETS if wallets is None else wallets,
            mono_clock=effect.clock)
        # The local scene currently initializes other money types to zero.
        # If replay supplies a full snapshot, retain all its unrelated metadata.
        self.money_template=build_money_sync(self.actor,(0,)*38)
        self._restore()
        items.save_path=path
        items.transfers.stack_limits.update({tid:p.stack_limit for tid,p in self.catalog.policies.items()})
        # Ordinary use/move must preserve the same wallet and receipt state.
        items.persist=self.persist
        emit('mall_initialized',actor=self.actor,path=str(path),
             wallets=dict(self.store.state.wallets),products=len(self.catalog.products))

    def _restore(self):
        state=self.store.state;effect=self.items.bag.effect_handler
        self._bag_snapshot_span=max(getattr(self,'_bag_snapshot_span',0),
            total_slots(getattr(self.items,'bag_slots',ORDINARY_SLOTS)),total_slots(state.bag_slots))
        self.items.bag.items={(i.container,i.position):i for i in state.items}
        self.items.equipment=tuple(state.equipped)
        from equipment_state import active_container
        self.items.active_equipment_container=active_container(state.cultivation['equipment'])
        self.items.installed_bags=tuple(state.installed_bags)
        self.items.bag_slots=state.bag_slots
        self.items.transfers.bag_slots=state.bag_slots
        self.items.transfers.original_layout=True
        effect.powers.update(state.powers);effect.ready_at=dict(state.ready_at)

    def persist(self):
        effect=self.items.bag.effect_handler
        self.store.commit_inventory(self.items.bag.items.values(),
            inventory_powers(effect.powers),effect.ready_at,equipped=self.items.equipment)

    def consume(self):
        # Cumulative unbound-points spending. Receipt lines are charged only once.
        return sum(line['unit_price']*line['quantity']
                   for r in self.store.state.receipts.values()
                   for line in self.store._receipt_lines(r) if line['currency']=='points')

    def account(self):
        return build_account_info(self.store.state.wallets['points'],self.consume())

    def money(self):
        packet=bytearray(self.money_template)
        for key,index in (('silver',0),('bound_silver',1),('native_money_6',6),('tiankui',9),('native_money_11',11),('shenbing_soul',13),('qingmei_tokens',15),('langwen_smelt_points',19)):
            if key in self.store.state.wallets:
                struct.pack_into('>Q',packet,20+index*8,self.store.state.wallets[key])
        struct.pack_into('>QQ',packet,20+2*8,self.store.state.wallets['bound_points'],
                         self.store.state.wallets['score'])
        return bytes(packet)

    def snapshot(self):
        """Legacy one-frame container2 helper. Gameplay uses snapshot_packets."""
        occupied={i.position for i in self.store.state.items}
        return build_update(self.store.state.items,clear=[(2,p) for p in range(total_slots(self.store.state.bag_slots)) if p not in occupied])

    def snapshot_packets(self,state=None,*,clear_slots=None):
        """Absolute current bag/install slots, bounded to600 records per3E82.

        A prepared proposal may be encoded before committing it. Include the
        old span when shrinking so no stale special items survive relocation.
        """
        from native_bag_expansion import capacity_packet,INSTALLED_SLOTS
        state=self.store.state if state is None else state
        span=max(total_slots(state.bag_slots),getattr(self,'_bag_snapshot_span',0),clear_slots or 0)
        occupied={(i.container,i.position) for i in [*state.items,*state.installed_bags]}
        clear=[(2,p) for p in range(span) if (2,p) not in occupied]
        clear.extend((3,p) for p in range(INSTALLED_SLOTS) if (3,p) not in occupied)
        return [capacity_packet(state.bag_slots),*update_packets([*state.items,*state.installed_bags],clear)]

    def personal_counts(self,now=None):
        counts={}
        if now is None:now=self.store.wall_clock()
        identities={product_identity(p,now):p['id'] for p in self.catalog.products.values()
                    if p['personal_limit_count'] and p['personal_limit_period'] in (1,2,3,4)}
        for receipt in self.store.state.receipts.values():
            for line in self.store._receipt_lines(receipt):
                commodity=identities.get(line['product_id'])
                if commodity is not None:counts[commodity]=counts.get(commodity,0)+line['quantity']
                else:
                    # Native 343BF90 patches its personal-count map; omission
                    # leaves the old value intact. Explicitly clear past windows.
                    parts=line['product_id'].split('.')
                    if len(parts)==4 and parts[0].startswith('c') and parts[0][1:].isdigit() and parts[1]=='0':
                        old=self.catalog.products.get(int(parts[0][1:]))
                        if old and old['personal_limit_count'] and old['personal_limit_period'] in (1,2,3) and parts[2]==f'p{old["personal_limit_period"]}':
                            counts.setdefault(old['id'],0)
        return counts

    def limits(self):
        from mall_protocol import build_limit_info
        return build_limit_info(personal=sorted(self.personal_counts().items()))

    def decorate_replies(self,mid,packets):
        for packet in packets:
            if int.from_bytes(packet[4:8],'big')==0x6cd and len(packet)==len(self.money_template):
                if int.from_bytes(packet[12:20],'big')==self.actor:self.money_template=packet
        if mid==0x320:return [*packets,self.money(),self.account(),self.limits()]
        return packets

    def handle_request(self,mid,inner):
        if mid in (0x3a67,0x3a69,0x3a72,0x3a74):
            decode_empty_query(inner,mid,self.actor)
            if mid==0x3a72:return [build_consume_info(self.consume())]
            if mid==0x3a74:return [build_salegift_info()]
            return [self.money(),self.account()] if mid==0x3a67 else [self.limits()]
        if mid!=0x3a6b:return None
        request=decode_buy_request(inner,self.actor)
        error=0;reason=None;committed=False
        try:
            if request['entry_type']!=0 or request['coupon_id']!=0:
                raise CatalogError('unsupported_entry_or_coupon')
            if not request['rows']:raise CatalogError('empty_cart')
            request_token=self.nonce+':'+hashlib.sha256(inner).hexdigest()
            # Exact committed retransmission can cross a calendar boundary.
            # Its immutable request hash already identifies the paid order.
            if request_token not in self.store.state.receipts:
                now=self.store.wall_clock()
                entries=[entry for row in request['rows'] for entry in self.catalog.quote(row,now=now,level=self.role['level']if self.role is not None else None)]
                counted=set(self.personal_counts(now))
                counted.update(row['commodity_id'] for row in request['rows']
                               if self.catalog.products[row['commodity_id']]['personal_limit_count'])
                if len(counted)>800:raise CatalogError('native_limit_map_capacity')
                committed=self.store.purchase_cart(entries,request_token)
        except CatalogError as exc:
            reason=str(exc);error=-68522 if reason=='commodity_not_found' else -68520
        except PurchaseError as exc:
            reason=str(exc)
            error={'Insufficient balance':-68530,'Bag is full':-68527,
                   'Purchase limit exceeded':-68524}.get(reason,-68520)
        # An I/O error propagates: never acknowledge a transaction not saved.
        if error==0:self._restore()
        self.emit('mall_purchase',actor=self.actor,rows=request['rows'],error=error,
                  reason=reason,new_commit=committed,wallets=dict(self.store.state.wallets))
        if error:return [build_buy_result(request,self.consume(),error)]
        # Native success adds personal counts locally, even on an exact retry.
        # Restore absolute counts afterwards so a lost response cannot double them.
        return [*self.snapshot_packets(),self.money(),self.account(),build_buy_result(request,self.consume()),self.limits()]

def attach_mall(items,session_nonce,emit,*,role=None):
    return Mall(items,session_nonce,emit,role=role)
