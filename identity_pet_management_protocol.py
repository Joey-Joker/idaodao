"""Original PET rename/delete codec only; no fees, ownership store or mutation.

48DB tags 2/5; 48DC both return QWORD RID (no empty-union byte).
Names use the native BE32 byte length, including one terminal NUL, at most32.
Nonempty UTF-8 is the existing UI/server validation boundary, not a new filter.
"""
import struct
from native_items import response
from skill_protocol import request_body
from identity_hunting_pet_protocol import encode_record

REQUEST_ID=0x48db
REPLY_ID=0x48dc
NOTIFY_ID=0x48dd
DELETE=2
RENAME=5
ERROR_INVALID_REQUEST=-135003
ERROR_CANNOT_SET_NAME=-135005
ERROR_NOT_EXIST=-135009
ERROR_DEAD=-135010


def _rid(value):
    if type(value)is not int or not 0<value<2**64:raise ValueError('pet management RID')
    return value


def _name(name):
    if type(name)is not str or not name or '\0'in name:raise ValueError('nonempty pet name without NUL required')
    try:raw=name.encode('utf8')
    except UnicodeError as exc:raise ValueError('pet name UTF-8')from exc
    if not 1<=len(raw)<=31:raise ValueError('native pet name maximum31 UTF-8 bytes')
    return raw+b'\0'


def rename_body(rid,name):
    raw=_name(name)
    return bytes([RENAME])+struct.pack('>QI',_rid(rid),len(raw))+raw


def delete_body(rid):return bytes([DELETE])+struct.pack('>Q',_rid(rid))


def decode_request(inner,owner):
    _rid(owner)
    body=request_body(REQUEST_ID,inner)
    if int.from_bytes(inner[16:24],'big')!=owner:raise ValueError('pet management owner')
    if not body:raise ValueError('pet management tag missing')
    if body[0]==DELETE:
        if len(body)!=9:raise ValueError('pet delete exact length')
        return dict(action='delete_pet',rid=_rid(struct.unpack_from('>Q',body,1)[0]))
    if body[0]!=RENAME:raise ValueError('unsupported pet management tag')
    if len(body)<14:raise ValueError('pet rename truncated')
    rid,length=struct.unpack_from('>QI',body,1)
    if not 1<=length<=32 or len(body)!=13+length:raise ValueError('native pet name length')
    raw=body[13:]
    if raw[-1:]!=b'\0' or b'\0'in raw[:-1]:raise ValueError('native pet name terminator')
    try:name=raw[:-1].decode('utf8')
    except UnicodeError as exc:raise ValueError('pet name UTF-8')from exc
    _name(name)
    return dict(action='rename_pet',rid=_rid(rid),name=name)


def _reply(tag,rid,error):
    if type(error)is not int or not -(2**31)<=error<2**31:raise ValueError('pet reply I32 error')
    return response(REPLY_ID,struct.pack('>iBQ',error,tag,_rid(rid)))


def delete_reply(rid,*,error=0):return _reply(DELETE,rid,error)
def rename_reply(rid,*,error=0):return _reply(RENAME,rid,error)
def delete_notify(rid):return response(NOTIFY_ID,b'\x05'+struct.pack('>Q',_rid(rid)))
def info_sync(record):return response(NOTIFY_ID,b'\x0d'+encode_record(record))
