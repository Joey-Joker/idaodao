"""7D97/7D98钥匙开箱；原3BBF4C0/570/600及3BBF8F0协议。"""
import struct
from native_items import response

REQUEST=0x7d97;RESPONSE=0x7d98


def decode_request(inner,actor):
    if (len(inner)!=42 or struct.unpack_from('>II',inner)!=(42,REQUEST)
        or int.from_bytes(inner[24:28],'big')!=REQUEST):raise ValueError('Invalid key-box request envelope')
    if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('Foreign key-box request actor')
    container,position,count,key_id,bound=struct.unpack_from('>BiiiB',inner,28)
    if bound not in(0,1):raise ValueError('Invalid key-box binding flag')
    return dict(container=container,position=position,count=count,key_id=key_id,bound=bound)


def result(command,error=0):
    return response(RESPONSE,struct.pack('>iBiiiB',error,command['container'],command['position'],
        command['count'],command['key_id'],command['bound']))
