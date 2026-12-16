"""临时时装到期后的有效穿戴视图，保留原保存配置和染色记录。"""
import struct
from fashion_protocol import decode_set_wire

def effective_set_wire(wire,owned,now):
    outfit=decode_set_wire(wire);result=bytearray(wire);dye_start=145+len(outfit['name'])
    for slot,fid in enumerate(outfit['fashion_ids']):
        expiry=owned.get(fid,0)
        if type(expiry)is not int or not 0<=expiry<=2**31-1:raise ValueError('Invalid fashion expiry')
        if fid and expiry and expiry<=now:
            for offset in(4*slot,dye_start+4*slot,dye_start+140+4*slot):struct.pack_into('>i',result,offset,0)
    return bytes(result)
