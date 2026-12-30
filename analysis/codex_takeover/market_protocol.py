"""Native 37DE/37DD action9 shop groups; static codec evidence in static/market."""
import struct
from native_items import response
from npc_protocol import build_npc_shop_open_response

def decode_group_request(inner,actor):
    if len(inner)<33 or struct.unpack_from('>II',inner)!=(len(inner),0x37de):raise ValueError('market group header')
    if int.from_bytes(inner[16:24],'big')!=actor or int.from_bytes(inner[24:28],'big')!=0x37de or inner[28]!=9:
        raise ValueError('market group owner or action')
    count=struct.unpack_from('>i',inner,29)[0]
    if not 0<=count<=5 or len(inner)!=33+4*count:raise ValueError('market group bounds')
    shops=list(struct.unpack_from('>'+str(count)+'I',inner,33))
    if any(s==0 for s in shops) or len(set(shops))!=len(shops):raise ValueError('market shop IDs')
    return shops

def build_group_response(shops=(),*,error=0,dynamic_shops=()):
    # Every child is the existing stOpen decoder, without its action byte.
    shops=list(shops)
    if not 0<=len(shops)<=5 or type(error) is not int or not -2**31<=error<2**31:raise ValueError('market group result')
    children=[]
    for shop_id,stocks,shop_error in shops:
        packet=build_npc_shop_open_response(0,shop_id,stocks,error=shop_error,
                                           dynamic=int(shop_error==0 and shop_id in dynamic_shops),allow_global=True)
        children.append(packet[13:])
    return response(0x37dd,struct.pack('>Bii',9,error,len(shops))+b''.join(children))

def decode_global_open_request(inner,actor):
    if len(inner)!=41 or struct.unpack_from('>II',inner)!=(41,0x37de):raise ValueError('market open header')
    if int.from_bytes(inner[16:24],'big')!=actor or int.from_bytes(inner[24:28],'big')!=0x37de or inner[28]!=1:
        raise ValueError('market open identity')
    target,shop=struct.unpack_from('>QI',inner,29)
    if target or not shop:raise ValueError('market open target')
    return shop
