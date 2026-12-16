"""原TitleInfo：最多24字节文本、NUL及8个称号槽；DA3类型19。"""
import struct
from build_create_role_probe import Reader,cs
from native_items import response


def encode(slots,text):
    slots=tuple(slots)
    if len(slots)!=8 or any(type(t)is not int or not 0<=t<=65535 for t in slots):
        raise ValueError('TitleInfo requires8 u16 slots')
    raw=text.encode('utf8')
    if b'\0'in raw:raise ValueError('TitleInfo embedded NUL')
    # 原3ac15e0仅接收char[25]；展示文本在原字节预算内保留完整字符。
    raw=raw[:24].decode('utf8',errors='ignore').encode('utf8')
    return cs(raw)+struct.pack('>8H',*slots)


def decode(wire):
    r=Reader(wire);text=r.string()
    if len(text)>24 or b'\0'in text:raise ValueError('TitleInfo text bound')
    text=text.decode('utf8');slots=struct.unpack('>8H',r.take(16));r.end()
    return text,slots


def update(actor,wire):
    return response(0xda3,struct.pack('>QBBB',actor,1,0,19)+wire)
