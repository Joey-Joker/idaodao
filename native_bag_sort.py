"""Pure atomic native action5 plans, ordinary32 plus original food/crop area.

No sorting heuristic, new GUID allocation, persistence, live calls or capacity
expansion. Client-provided ordered merges execute before ordered swaps.
"""
from collections import Counter
from dataclasses import asdict,replace
import copy,math
from native_items import NormalItem,EquipmentItem,build_result,build_update,normal_extension_key
from equipment_protocol import ERROR_CODES
from original_bag_layout import ORDINARY_SLOTS,MAX_ORDINARY_SLOTS,total_slots,valid_item_position,update_packets


class _Reject(Exception):
    def __init__(self,error,reason):self.error=error;self.reason=reason


def _error(symbol,reason):raise _Reject(ERROR_CODES[symbol],reason)


def _integer(value,low,high):return type(value) is int and low<=value<=high


def _items(rows,bag_slots):
    if type(rows) not in (list,tuple) or len(rows)>total_slots(bag_slots):raise ValueError('invalid saved bag rows')
    out={};guids=set()
    for row in rows:
        if type(row) is dict:
            try:row=NormalItem(**row) if 'count' in row else EquipmentItem(**row)
            except TypeError as exc:raise ValueError('unknown saved item fields') from exc
        if type(row) not in (NormalItem,EquipmentItem):raise ValueError('unknown saved item type')
        if row.container!=2 or not valid_item_position(row,row.position,bag_slots):raise ValueError('saved item outside original bag area')
        if not _integer(row.guid,1,2**64-1) or not _integer(row.template_id,1,2**32-1) or not _integer(row.flags,0,255):raise ValueError('invalid saved item identity')
        if not all(_integer(v,0,2**32-1)for v in(row.expire_time,row.expire_duration)):raise ValueError('invalid saved item lifetime')
        if type(row) is NormalItem:
            if not _integer(row.furniture_fs,-2**31,2**31-1):raise ValueError('invalid saved furniture fs')
            if not _integer(row.count,1,65535) or row.subtype not in (0,1,14,15,17):raise ValueError('invalid saved stack')
            if row.subtype==14:
                from housing_villa_item import validate_item
                validate_item(row)
            elif row.villa_furniture is not None:raise ValueError('Villa furniture data on unrelated item')
            if row.subtype==15:
                from affix_card_item import validate_item
                validate_item(row.template_id,row.affix_card)
            elif row.affix_card is not None:raise ValueError('affix card data on unrelated item')
            if row.subtype==17:
                from identity_pet_cage_extension import validate_item
                validate_item(row.template_id,row.pet_pro)
                if row.count!=1 or row.fish_weight or row.use_count:raise ValueError('invalid extended pet cage stack')
            elif row.pet_pro is not None:raise ValueError('pet data on unrelated item')
        if row.guid in guids or row.position in out:raise ValueError('duplicate saved bag GUID/position')
        guids.add(row.guid);out[row.position]=copy.deepcopy(row)
    return out


def _totals(rows):
    totals=Counter()
    for item in rows.values():
        # Equipment identity/attributes are invariant; normal stacks may retire
        # an exhausted source GUID but can never change template/flags/subtype.
        if type(item) is NormalItem:totals[('normal',item.template_id,item.flags,item.subtype,item.fish_weight,item.use_count,normal_extension_key(item))]+=item.count
        else:
            data=asdict(item);data.pop('position')
            import json
            totals[('equipment',json.dumps(data,sort_keys=True,separators=(',',':')))]+=1
    return totals


def quote(role,progress,command,now):
    """role.inventory rows -> bag_replacement final dataclass list.

    role.bag_slots is the authoritative current ordinary capacity; stack_limits
    {int template: int limit} is only
    required for merges. Optional locked_guids is an explicit authoritative
    GUID collection, never guessed from unrelated item flags.
    Returns native failure ACK and no replacement on any invalid operation.
    """
    if type(role) is not dict or not _integer(role.get('bag_slots'),ORDINARY_SLOTS,MAX_ORDINARY_SLOTS):raise ValueError('explicit original ordinary capacity required')
    bag_slots=role['bag_slots'];limit_slots=total_slots(bag_slots)
    if type(progress) is not dict or type(command) is not dict:raise ValueError('sort quote inputs')
    if type(now) not in (int,float) or not math.isfinite(now) or now<0:raise ValueError('invalid sort clock')
    before=_items(role.get('inventory'),bag_slots);proposed=copy.deepcopy(before)
    callback=command.get('callback',0)
    if not _integer(callback,-2**31,2**31-1):raise ValueError('invalid sort callback')
    def reject(error,reason):
        return {'progress':copy.deepcopy(progress),'response':[build_result(5,error,0,callback)],'notifications':[],'error':error,'reason':reason}
    try:
        if command.get('action')!=5 or command.get('operation','sort')!='sort':_error('XYERR_QSCONT_INVALID_ACT_TYPE','not native action5')
        if command.get('container')!=2 or type(command.get('container')) is not int:_error('XYERR_QSCONT_INVALID_CONT_TYPE','only ordinary bag2')
        merges=command.get('merges');swaps=command.get('swaps')
        if type(merges) is not list or type(swaps) is not list or len(merges)>128 or len(swaps)>128:_error('XYERR_QSCONT_INVALID_REQ_COUNT','native sort count bounds')
        locked=set(role.get('locked_guids',()))
        limits=role.get('stack_limits',{})
        if type(limits) is not dict:raise ValueError('stack_limits must be explicit mapping')
        def locations(row,merge=False):
            fields={'source_slot','destination_slot','count'} if merge else {'source_slot','destination_slot'}
            if type(row) is not dict or set(row)!=fields:_error('XYERR_QSCONT_INVALID_REQ_COUNT','invalid sort record fields')
            a,b=row['source_slot'],row['destination_slot']
            if not _integer(a,0,limit_slots-1) or not _integer(b,0,limit_slots-1):_error('XYERR_QSCONT_INVALID_SLOT_IDX','sort slot outside original bag areas')
            if any(proposed.get(x) is not None and proposed[x].guid in locked for x in (a,b)):_error('XYERR_QSCONT_ITEM_LOCKED','sort touches authoritative locked item')
            return a,b
        for row in merges:
            a,b=locations(row,True)
            if a==b:_error('XYERR_QSCONT_INVALID_SLOT_IDX','merge source equals destination')
            source,dest=proposed.get(a),proposed.get(b)
            if source is None or dest is None:_error('XYERR_QSCONT_SLOT_EMPTY','merge needs two existing stacks')
            if type(source) is not NormalItem or type(dest) is not NormalItem or source.subtype!=0 or dest.subtype!=0:_error('XYERR_QSCONT_INVALID_TRANS_DIRECT','cannot merge equipment or extended item')
            if (source.template_id,source.flags,source.subtype,source.fish_weight,source.use_count)!=(dest.template_id,dest.flags,dest.subtype,dest.fish_weight,dest.use_count):_error('XYERR_QSCONT_INVALID_TRANS_DIRECT','merge identities/binding/weight/use counts differ')
            if normal_extension_key(source)!=normal_extension_key(dest):_error('XYERR_QSCONT_INVALID_TRANS_DIRECT','merge item lifetimes or original fields differ')
            amount=row['count']
            if not _integer(amount,1,source.count):_error('XYERR_QSCONT_INVALID_REQ_COUNT','invalid/zero merge quantity')
            limit=limits.get(source.template_id)
            if not _integer(limit,1,65535):_error('XYERR_QSCONT_ITEM_PTT_NOT_EXIST','no verified stack limit')
            if source.count>limit or dest.count+amount>limit:_error('XYERR_QSCONT_SLOT_REACH_MAX_STACK','merge exceeds original stack limit')
            proposed[b]=replace(dest,count=dest.count+amount)
            if amount==source.count:del proposed[a]
            else:proposed[a]=replace(source,count=source.count-amount)
        for row in swaps:
            a,b=locations(row)
            if a==b:continue
            if max(a,b)>=bag_slots and not any(proposed.get(x) is not None for x in (a,b)):
                _error('XYERR_QSCONT_SLOT_EMPTY','special-area swap has no item')
            source,dest=proposed.pop(a,None),proposed.pop(b,None)
            if source is not None:proposed[b]=replace(source,position=b)
            if dest is not None:proposed[a]=replace(dest,position=a)
            if any(not valid_item_position(item,item.position,bag_slots) for item in proposed.values()):
                _error('XYERR_QSCONT_INVALID_SLOT_IDX','only original food/crop items may occupy special area')
        if _totals(before)!=_totals(proposed):raise AssertionError('sort conservation failure')
        final=[proposed[k] for k in sorted(proposed)]
        if len({x.guid for x in final})!=len(final):raise AssertionError('sort duplicated GUID')
        affected=[k for k in sorted(set(before)|set(proposed)) if before.get(k)!=proposed.get(k)]
        out={'progress':copy.deepcopy(progress),'response':[build_result(5,0,0,callback)],'notifications':[],'affected_slots':affected}
        if affected:
            out['bag_replacement']=final
            out['notifications']=update_packets([proposed[k] for k in affected if k in proposed],[(2,k) for k in affected if k not in proposed])
        return out
    except _Reject as exc:return reject(exc.error,exc.reason)
