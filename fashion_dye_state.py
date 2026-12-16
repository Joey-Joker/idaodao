"""Persistent native dye records shared by wardrobe and avatar projection."""
import re
from fashion_dye_protocol import EMPTY_TIE_DYE,decode_tie_dye,decode_dye,encode_record

def _validate_history(history):
    if type(history)is not dict or len(history)>4096:raise ValueError('Invalid dye history count')
    for key,value in history.items():
        if type(key)is not str or re.fullmatch('[0-9a-f]{64}',key)is None or type(value)is not int or not -2**31<=value<2**31:raise ValueError('Invalid dye receipt')

def validate(records):
    if type(records)is not dict or len(records)>1600:raise ValueError('Invalid wardrobe dye count')
    for fid,record in records.items():
        if type(fid)is not int or not 1<=fid<10000:raise ValueError('Invalid dye fashion ID')
        if type(record)is not dict or set(record)not in({'flag','current','saved'},{'flag','current','saved','history'}):raise ValueError('Invalid wardrobe dye record')
        if type(record['flag'])is not int or record['flag']not in(0,1):raise ValueError('Invalid current dye flag')
        if type(record['current'])is not str or type(record['saved'])is not list or len(record['saved'])!=16:raise ValueError('Invalid saved dye slots')
        for encoded in [record['current'],*record['saved']]:
            if encoded is None:continue
            if type(encoded)is not str or len(encoded)>120:raise ValueError('Invalid saved dye wire')
            dye=decode_dye(bytes.fromhex(encoded))
            if dye['building']or dye['building_slot']:raise ValueError('Building dye in wardrobe')
        encode_record(fid,record)
        _validate_history(record.get('history',{}))
    return records

def validate_tie_records(records):
    if type(records)is not dict or len(records)>510:raise ValueError('Invalid pattern dye record count')
    for fid,record in records.items():
        if type(fid)is not int or not 1<=fid<10000:raise ValueError('Invalid pattern dye fashion ID')
        if type(record)is not dict or set(record)!={'current','saved','history'}:raise ValueError('Invalid pattern dye record')
        current,slots=record['current'],record['saved']
        if type(current)is not str or type(slots)is not list or len(slots)!=16:raise ValueError('Invalid pattern dye slots')
        for encoded in (current,*(slot for slot in slots if slot is not None)):
            if type(encoded)is not str or len(encoded)!=2*len(EMPTY_TIE_DYE):raise ValueError('Invalid stored pattern dye')
            units=decode_tie_dye(bytes.fromhex(encoded))
            if any(not unit[0] and any(unit) for unit in units):raise ValueError('Invalid disabled stored pattern')
        _validate_history(record['history'])
    return records

def selected_wire(record,index):
    if index==0:return bytes.fromhex(record['current'])
    encoded=record['saved'][index-1]if 1<=index<=16 else None
    if encoded is None:raise ValueError('Selected dye slot is missing')
    return bytes.fromhex(encoded)
