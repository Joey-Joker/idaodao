"""Pure original cooking message payload codecs (no transport or state writes).

Evidence: static/identity/cooking_codec_functions_native.txt and cooking_nested_native.txt.
All payloads exclude the outer message ID/transport framing. Native integers are BE;
fixed array capacities are 200 recipes, 10 materials, 5 products, 128 box selections.
"""
from __future__ import annotations
import struct

INFO_REQ=0x7DC9
INFO_RSP=0x7DCA
COOK_REQ=0x7DCB
COOK_RSP=0x7DCC
PROF_SYNC=0x7DCD
OPEN_BOX_REQ=0x7DCE
OPEN_BOX_RSP=0x7DCF
MAX_RECIPES=200
MAX_MATERIALS=10
MAX_PRODUCTS=5
MAX_SELECTIONS=128

class CookingProtocolError(ValueError):
    pass

def _i(value):
    if type(value) is not int or not -(1<<31)<=value<(1<<31):
        raise CookingProtocolError('integer outside signed native 32-bit range')
    return struct.pack('>i',value)

def _q(value):
    if type(value) is not int or not 0<=value<1<<64:
        raise CookingProtocolError('RID outside native unsigned 64-bit range')
    return struct.pack('>Q',value)

def _count(values,maximum):
    values=list(values)
    if len(values)>maximum:raise CookingProtocolError('native array capacity exceeded')
    return values

class _Reader:
    def __init__(self,data):self.data=memoryview(data);self.offset=0
    def take(self,fmt):
        n=struct.calcsize(fmt)
        if self.offset+n>len(self.data):raise CookingProtocolError('truncated payload')
        v=struct.unpack_from(fmt,self.data,self.offset);self.offset+=n
        return v[0] if len(v)==1 else v
    def count(self,maximum):
        n=self.take('>i')
        if not 0<=n<=maximum:raise CookingProtocolError('invalid native array count')
        return n
    def end(self):
        if self.offset!=len(self.data):raise CookingProtocolError('trailing payload data')

def info_request(reserved=0):
    """Original INFO_REQ contains one i32; normal UI uses zero (223B6AD etc.)."""
    return _i(reserved)

def parse_info_request(payload):
    r=_Reader(payload);out={'reserved':r.take('>i')};r.end();return out

def info_response(recipes):
    """Absolute per-recipe proficiency; absent recipes remain undiscovered."""
    rows=_count(recipes,MAX_RECIPES)
    return _i(len(rows))+b''.join(_i(a)+_i(b) for a,b in rows)

def parse_info_response(payload):
    r=_Reader(payload);out={'recipes':[r.take('>ii') for _ in range(r.count(MAX_RECIPES))]};r.end();return out

def cook_request(recipe_id,materials,*,not_bound=0,fire_rid=0):
    mats=_count(materials,MAX_MATERIALS)
    return _i(recipe_id)+_i(not_bound)+_i(len(mats))+b''.join(_i(a)+_i(b)+_i(c) for a,b,c in mats)+_q(fire_rid)

def parse_cook_request(payload):
    r=_Reader(payload);out={'recipe_id':r.take('>i'),'not_bound':r.take('>i')}
    out['materials']=[{'container':a,'slot':b,'amount':c} for a,b,c in (r.take('>iii') for _ in range(r.count(MAX_MATERIALS)))]
    out['fire_rid']=r.take('>Q');r.end();return out

def cook_response(ret,recipe_id=0,recipe_exp=0,*,critical=False,products=()):
    p=_count(products,MAX_PRODUCTS)
    if type(critical) is not bool:raise CookingProtocolError('critical must be bool')
    return _i(ret)+_i(recipe_id)+_i(recipe_exp)+bytes([int(critical)])+_i(len(p))+b''.join(_i(a)+_i(b) for a,b in p)

def parse_cook_response(payload):
    r=_Reader(payload);out={'ret':r.take('>i'),'recipe_id':r.take('>i'),'recipe_exp':r.take('>i'),'critical':r.take('>B')}
    out['products']=[r.take('>ii') for _ in range(r.count(MAX_PRODUCTS))];r.end();return out

def proficiency_sync(recipe_id,proficiency):return _i(recipe_id)+_i(proficiency)

def parse_proficiency_sync(payload):
    r=_Reader(payload);out={'recipe_id':r.take('>i'),'proficiency':r.take('>i')};r.end();return out

def open_box_request(box_id,box_pos,box_count,select_items=()):
    a=_count(select_items,MAX_SELECTIONS)
    return _i(box_id)+_i(box_pos)+_i(box_count)+_i(len(a))+b''.join(_i(v) for v in a)

def parse_open_box_request(payload):
    r=_Reader(payload);out={'box_id':r.take('>i'),'box_pos':r.take('>i'),'box_count':r.take('>i')}
    out['select_items']=[r.take('>i') for _ in range(r.count(MAX_SELECTIONS))];r.end();return out

def open_box_response(ret,box_id=0,box_pos=0,count=0):return b''.join(map(_i,(ret,box_id,box_pos,count)))

def parse_open_box_response(payload):
    r=_Reader(payload);a=r.take('>iiii');r.end();return dict(zip(('ret','box_id','box_pos','count'),a))
