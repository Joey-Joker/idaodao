"""Strict container-2 transfer handler layered before the ordinary use handler.

Wire action1 is verified at3b0ad40/3b0adf0. Bag capacity and per-template stack
limits must be supplied by the caller from its initialized native bag/resources.
Zero source-out count is rejected until its caller semantics are verified.
"""
from collections import Counter
from dataclasses import replace
from native_items import NormalItem, EquipmentItem, decode_transfer, build_update, build_result,normal_extension_key
from original_bag_layout import ORDINARY_SLOTS,total_slots,valid_item_position


def _count(item):
    return item.count if isinstance(item, NormalItem) else 1


def _totals(items):
    total=Counter()
    for item in items.values():
        total[(type(item).__name__,item.template_id,item.flags,getattr(item,'subtype',0),getattr(item,'fish_weight',0),item.use_count,item.expire_time,item.expire_duration,
               normal_extension_key(item)if type(item)is NormalItem else None)]+=_count(item)
    return total


class MoveRejected(ValueError):
    pass


def compatible_stacks(source, destination):
    return (isinstance(source, NormalItem) and isinstance(destination, NormalItem)
            and source.subtype not in (15, 17) and destination.subtype not in (15, 17)
            and (source.template_id, source.flags, source.subtype, source.fish_weight, source.use_count)
            == (destination.template_id, destination.flags, destination.subtype, destination.fish_weight, destination.use_count)
            and normal_extension_key(source) == normal_extension_key(destination))


def move_stack(items, source_key, destination_key, amount, stack_limits, allocate_guid):
    source = items[source_key]
    if type(source) is NormalItem and source.subtype == 15 and amount != source.count:
        raise MoveRejected('affix card candidate cannot be duplicated by splitting its stack')
    proposed = dict(items)
    destination = items.get(destination_key)
    container, position = destination_key
    if destination is None:
        if amount == _count(source):
            proposed[destination_key] = replace(source, container=container, position=position)
            del proposed[source_key]
            operation = 'move'
        else:
            limit = stack_limits.get(source.template_id)
            if not isinstance(source, NormalItem) or limit is None or not amount <= limit <= 65535:
                raise MoveRejected('split requires verified normal-item stack limit')
            proposed[source_key] = replace(source, count=source.count - amount)
            proposed[destination_key] = replace(source, count=amount, container=container, position=position,
                                                guid=allocate_guid(proposed))
            operation = 'split'
    elif compatible_stacks(source, destination):
        limit = stack_limits.get(source.template_id)
        if limit is None or not destination.count + amount <= limit <= 65535:
            raise MoveRejected('merge requires enough verified stack capacity')
        proposed[destination_key] = replace(destination, count=destination.count + amount)
        if amount == source.count:
            del proposed[source_key]
        else:
            proposed[source_key] = replace(source, count=source.count - amount)
        operation = 'merge'
    else:
        if amount != _count(source):
            raise MoveRejected('partial transfer cannot swap occupied slots')
        if not isinstance(destination, (NormalItem, EquipmentItem)):
            raise MoveRejected('destination item is unsupported')
        proposed[source_key] = replace(destination, container=source_key[0], position=source_key[1])
        proposed[destination_key] = replace(source, container=container, position=position)
        operation = 'swap'
    if _totals(items) != _totals(proposed):
        raise AssertionError('inventory conservation failure')
    return proposed, operation


class BagTransfers:
    def __init__(self, inventory, *, bag_slots, stack_limits, zero_means_all=False):
        if not isinstance(bag_slots,int) or not 1<=bag_slots<=65536:
            raise ValueError('explicit valid initialized bag capacity required')
        self.inventory=inventory
        self.bag_slots=bag_slots
        self.original_layout=bag_slots>=ORDINARY_SLOTS
        self.stack_limits=dict(stack_limits)
        self.zero_means_all=zero_means_all
        self.last_request=None
        self.last_result=None
        self.next_guid=0x7000000000000100

    def _allocate_guid(self, items):
        existing={item.guid for item in items.values()}
        while self.next_guid in existing:
            self.next_guid+=1
        result=self.next_guid
        self.next_guid+=1
        return result

    def handle_request(self, mid, inner):
        if mid!=0x3e80 or len(inner)<=28 or inner[28]!=1:
            return None
        request=decode_transfer(inner)
        self.last_request=request
        current=self.inventory.items
        source_key=(request['source'],request['source_slot'])
        destination_key=(request['destination'],request['destination_slot'])
        source=current.get(source_key)
        tid=source.template_id if source else 0
        def reject(reason):
            self.last_result=dict(accepted=False,reason=reason)
            return [build_result(1,-120008,tid,request['callback'])]
        if request['source']!=2 or request['destination']!=2:
            return reject('only ordinary container2 is supported')
        limit=total_slots(self.bag_slots) if self.original_layout else self.bag_slots
        if not all(0<=slot<limit for slot in (source_key[1],destination_key[1])):
            return reject('slot exceeds initialized bag capacity')
        if not isinstance(source,(NormalItem,EquipmentItem)):
            return reject('source slot is empty or unsupported')
        amount=request['count']
        if amount==0 and self.zero_means_all:
            amount=_count(source)
        if not 1<=amount<=_count(source):
            return reject('source-out quantity is zero or exceeds stack')
        if source_key==destination_key:
            self.last_result=dict(accepted=True,operation='same-slot no-op')
            return [build_result(1,0,tid,request['callback'])]
        try:
            proposed,operation=move_stack(current,source_key,destination_key,amount,self.stack_limits,self._allocate_guid)
        except MoveRejected as error:
            return reject(str(error))
        if self.original_layout and any(not valid_item_position(item,item.position,self.bag_slots) for item in proposed.values()):
            return reject('only original food/crop items may occupy special area')
        guids=[item.guid for item in proposed.values()]
        if len(guids)!=len(set(guids)):
            raise ValueError('duplicate item GUID in inventory')
        affected=(source_key,destination_key)
        packet=build_update([proposed[k] for k in affected if k in proposed],
                            clear=[k for k in affected if k not in proposed])
        result=build_result(1,0,tid,request['callback'])
        self.inventory.items=proposed
        self.last_result=dict(accepted=True,operation=operation,count=amount)
        return [packet,result]


if __name__=='__main__':
    import struct
    from native_items import Inventory
    bag=Inventory([NormalItem(1,101,5,0),NormalItem(2,102,3,1)])
    handler=BagTransfers(bag,bag_slots=10,stack_limits={1:9,2:9})
    def req(src,dst,count,source=2,destination=2):
        body=struct.pack('>BBHBHHi',1,source,src,destination,dst,count,77)
        return struct.pack('>II',28+len(body),0x3e80)+bytes(16)+struct.pack('>I',0x3e80)+body
    def apply(src,dst,count,**kw):
        before=_totals(bag.items)
        result=handler.handle_request(0x3e80,req(src,dst,count,**kw))
        assert _totals(bag.items)==before
        return result
    assert len(apply(0,2,5))==2 and bag.items[(2,2)].guid==101
    assert len(apply(2,1,5))==2 and bag.items[(2,1)].guid==101 and bag.items[(2,2)].guid==102
    assert len(apply(1,3,2))==2 and bag.items[(2,3)].guid not in (101,102)
    assert len(apply(3,1,2))==2 and (2,3) not in bag.items and bag.items[(2,1)].count==5
    for src,dst,count,kw in [(1,10,1,{}),(1,2,1,{}),(1,4,0,{}),(1,4,6,{}),(1,4,1,{'destination':1})]:
        before=dict(bag.items)
        assert len(apply(src,dst,count,**kw))==1 and bag.items==before
    assert len(apply(1,1,5))==1 and bag.items[(2,1)].count==5
    # Reject an over-limit merge without modifying either stack.
    apply(1,3,1)
    handler.stack_limits[1]=4
    before=dict(bag.items)
    assert len(apply(3,1,1))==1 and bag.items==before
    print('move/swap/split/merge, GUID preservation, quantity conservation and rejection atomicity passed')
