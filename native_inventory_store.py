"""Strict versioned persistence for the current 32-slot offline consumable bag.

load_state returns None ONLY when the save is absent. Corruption or incompatible
actor/version raises SaveError; callers must not replace it with starter items.
ready_at uses the same monotonic clock as ItemEffects. The file stores epoch
expiry times so an ordinary restart does not reset cooldowns. Changing the
machine clock or editing files is outside this local persistence guarantee.
One owning server writes this file; this module is not a multi-writer database.
"""
from dataclasses import asdict, dataclass
import json
import math
import os
from pathlib import Path
import tempfile
import time
from native_item_cooldowns import ITEM_CD
from native_items import NormalItem

VERSION=1
SCHEMA='tianya-offline-consumables'
LIMITS={2220250:9999,2002018:9999}
COOLDOWNS={tid:row['individual_ms']/1000 for tid,row in ITEM_CD.items()}
MAX_BYTES=65536

# A normal Windows read handle can temporarily deny DELETE sharing during an
# atomic replacement. Retry that OS condition only, using the SAME flushed
# temporary file. This is not a multi-writer merge or a general I/O retry.
ATOMIC_REPLACE_BACKOFF=(.01,.02,.04,.08,.15)

def _sharing_violation(error):
    if os.name!='nt':return False
    winerror=getattr(error,'winerror',None)
    return winerror in (5,32,33) or (winerror is None and isinstance(error,PermissionError) and error.errno==13)

def atomic_replace(source,target):
    """At most6 replace attempts /0.30s fixed backoff; callers own fsync/state.

    No file is rewritten on retry. Permanent/non-sharing failure propagates;
    the owning writer keeps its old state and removes its temporary as before.
    """
    for attempt in range(len(ATOMIC_REPLACE_BACKOFF)+1):
        try:os.replace(source,target);return
        except OSError as error:
            if not _sharing_violation(error) or attempt==len(ATOMIC_REPLACE_BACKOFF):raise
            time.sleep(ATOMIC_REPLACE_BACKOFF[attempt])

class SaveError(ValueError):
    pass

@dataclass
class BagState:
    items: list
    powers: dict
    ready_at: dict

def integer(value,lo,hi,name):
    if type(value) is not int or not lo<=value<=hi:
        raise SaveError('Invalid '+name)
    return value

def number(value,name):
    if type(value) not in (int,float) or not math.isfinite(value) or value<0:
        raise SaveError('Invalid '+name)
    return float(value)

def keys(value,wanted,name):
    if type(value) is not dict or set(value)!=set(wanted):
        raise SaveError('Invalid '+name+' fields')

def no_duplicate_keys(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise SaveError('Duplicate JSON key: '+key)
        result[key]=value
    return result

def decode(data,actor_id,wall_now,mono_now):
    integer(actor_id,1,2**64-1,'expected actor')
    keys(data,('schema','version','actor_id','bag_slots','saved_at','items','powers','cooldowns'),'save')
    if data['schema']!=SCHEMA or type(data['version']) is not int or data['version']!=VERSION:
        raise SaveError('Unsupported save schema/version')
    if integer(data['actor_id'],1,2**64-1,'actor')!=actor_id:
        raise SaveError('Save belongs to another actor')
    if integer(data['bag_slots'],32,32,'bag capacity')!=32:raise SaveError('Bag capacity')
    saved=number(data['saved_at'],'save timestamp')
    wall=number(wall_now,'wall clock');mono=number(mono_now,'monotonic clock')
    rows=data['items']
    if type(rows) is not list or len(rows)>32:raise SaveError('Invalid items array')
    items=[];guids=set();positions=set()
    for row in rows:
        keys(row,('template_id','guid','count','position','container','flags','subtype'),'item')
        tid=integer(row['template_id'],1,2**32-1,'template')
        if tid not in LIMITS:raise SaveError('Unsupported item template')
        guid=integer(row['guid'],1,2**64-1,'item GUID')
        position=integer(row['position'],0,31,'bag position')
        integer(row['count'],1,LIMITS[tid],'stack count')
        integer(row['container'],2,2,'container')
        integer(row['flags'],0,0,'flags');integer(row['subtype'],0,0,'subtype')
        if guid in guids or position in positions:raise SaveError('Duplicate GUID or occupied slot')
        guids.add(guid);positions.add(position);items.append(NormalItem(**row))
    keys(data['powers'],('0','1'),'powers')
    powers={}
    for index in (0,1):
        pair=data['powers'][str(index)]
        if type(pair) is not list or len(pair)!=2:raise SaveError('Invalid power pair')
        maximum=integer(pair[1],1,0x7fffffff,'power maximum')
        current=integer(pair[0],0,maximum,'current power')
        powers[index]=(current,maximum)
    if type(data['cooldowns']) is not dict:raise SaveError('Invalid cooldown map')
    ready={}
    for key,expiry in data['cooldowns'].items():
        if key not in {str(k) for k in COOLDOWNS}:raise SaveError('Unsupported cooldown template')
        tid=int(key);expiry=number(expiry,'cooldown expiry')
        if expiry<saved or expiry-saved>COOLDOWNS[tid]+0.001:
            raise SaveError('Cooldown outside verified duration')
        # A backwards clock does not manufacture a longer-than-original wait.
        remaining=max(0,expiry-max(wall,saved))
        if remaining:ready[tid]=mono+remaining
    return BagState(items,powers,ready)

def load_state(path,actor_id,*,wall_now=None,mono_now=None):
    wall=time.time() if wall_now is None else wall_now
    mono=time.monotonic() if mono_now is None else mono_now
    try:
        with Path(path).open('rb') as stream:raw=stream.read(MAX_BYTES+1)
    except FileNotFoundError:return None
    except OSError as error:raise SaveError('Cannot read save: '+str(error)) from error
    if len(raw)>MAX_BYTES:raise SaveError('Save exceeds size limit')
    try:
        data=json.loads(raw.decode('utf-8'),object_pairs_hook=no_duplicate_keys)
        return decode(data,actor_id,wall,mono)
    except (UnicodeError,json.JSONDecodeError,TypeError,KeyError) as error:
        raise SaveError('Malformed save: '+str(error)) from error

def save_state(path,actor_id,items,powers,ready_at,*,wall_now=None,mono_now=None):
    """Persist validated items/powers and ItemEffects.ready_at, then replace atomically."""
    wall=number(time.time() if wall_now is None else wall_now,'wall clock')
    mono=number(time.monotonic() if mono_now is None else mono_now,'monotonic clock')
    rows=[]
    for item in items:
        if type(item) is not NormalItem:raise SaveError('Only NormalItem is supported')
        if item.fish_weight:raise SaveError('Fish weights require purchase-state persistence')
        if type(item.furniture_fs)is not int or item.furniture_fs:raise SaveError('Furniture fs requires purchase-state persistence')
        if item.use_count:raise SaveError('Remaining uses require purchase-state persistence')
        if type(item.expire_time)is not int or type(item.expire_duration)is not int or item.expire_time or item.expire_duration:raise SaveError('Item lifetime requires purchase-state persistence')
        if item.pet_pro is not None:raise SaveError('Pet cage extensions require purchase-state persistence')
        if item.xinfa_fragment is not None:raise SaveError('Xinfa fragments require purchase-state persistence')
        if item.affix_card is not None:raise SaveError('Affix card extensions require purchase-state persistence')
        if item.house_deed is not None:raise SaveError('House deed extensions require purchase-state persistence')
        if item.villa_furniture is not None:raise SaveError('Villa furniture extensions require purchase-state persistence')
        values=asdict(item);values.pop('fish_weight');values.pop('furniture_fs');values.pop('use_count');values.pop('pet_pro');values.pop('xinfa_fragment');values.pop('affix_card');values.pop('expire_time');values.pop('expire_duration');values.pop('house_deed');values.pop('villa_furniture');rows.append(values)
    if set(powers)!={0,1} or any(type(k) is not int for k in powers):
        raise SaveError('Expected HP and inner-power state')
    cooldowns={}
    for tid,deadline in ready_at.items():
        if type(tid) is not int or tid not in COOLDOWNS:raise SaveError('Unsupported cooldown')
        remaining=max(0,number(deadline,'cooldown deadline')-mono)
        if remaining>COOLDOWNS[tid]+0.001:raise SaveError('Cooldown exceeds configured duration')
        if remaining:cooldowns[str(tid)]=wall+remaining
    data=dict(schema=SCHEMA,version=VERSION,actor_id=actor_id,bag_slots=32,saved_at=wall,
              items=sorted(rows,key=lambda x:x['position']),
              powers={str(k):list(v) for k,v in powers.items()},cooldowns=cooldowns)
    decode(data,actor_id,wall,mono)
    encoded=(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode('utf-8')
    if len(encoded)>MAX_BYTES:raise SaveError('Save exceeds size limit')
    target=Path(path);temporary=None
    try:
        with tempfile.NamedTemporaryFile(mode='wb',dir=target.parent,prefix=target.name+'.',suffix='.tmp',delete=False) as stream:
            temporary=Path(stream.name)
            stream.write(encoded);stream.flush();os.fsync(stream.fileno())
        atomic_replace(temporary,target)
        temporary=None
    except OSError as error:raise SaveError('Cannot commit save: '+str(error)) from error
    finally:
        if temporary is not None:
            try:temporary.unlink()
            except OSError:pass
