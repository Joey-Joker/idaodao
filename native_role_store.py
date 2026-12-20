"""Atomic local character identities; preserves supplied native appearance bytes."""
import json,os,re,tempfile
from pathlib import Path
from build_create_role_probe import Reader

SCHEMA='tianya-offline-roles'
MAX_ROLES=10
DELETE_TIMES={'delete_at','delete_protect_until'}

def validate(role):
    fields=('actor_id','name','model','career','level','map_id','map_x','map_y','create_time')
    if type(role) is not dict or any(k not in role for k in fields) or set(role)-set(fields)-{'newbie_flag','name_history','face_request','shengyuan_eligible','last_login'}-DELETE_TIMES:raise ValueError('invalid local role fields')
    if 'last_login' in role and (type(role['last_login']) is not int or not 0<=role['last_login']<2**32):raise ValueError('invalid last_login')
    if DELETE_TIMES.issubset(role):raise ValueError('conflicting role deletion states')
    for key in DELETE_TIMES.intersection(role):
        if type(role[key]) is not int or not 0<role[key]<2**31:raise ValueError('invalid '+key)
    if 'shengyuan_eligible' in role and role['shengyuan_eligible'] is not True:raise ValueError('invalid shengyuan eligibility')
    if type(role['actor_id']) is not int or not 0<role['actor_id']<2**64:raise ValueError('invalid role RID')
    if type(role['career']) is not int or not 0<=role['career']<32:raise ValueError('invalid career')
    _name(role['name'])
    if 'name_history' in role:
        history=role['name_history']
        if (type(history)is not dict or set(history)!={'initial','previous','last','request'}
            or type(history['last'])is not int or not 0<history['last']<2**31
            or type(history['previous'])is not list or len(history['previous'])>2
            or type(history['request'])is not str or re.fullmatch('[0-9a-f]{64}',history['request']) is None):
            raise ValueError('invalid role name history')
        for name in (history['initial'],*history['previous']):_name(name)
    if 'face_request' in role and (type(role['face_request']) is not str or not re.fullmatch('[0-9a-f]{64}',role['face_request'])):
        raise ValueError('invalid role face request')
    if type(role['model']) is not str or len(role['model'])>2928:raise ValueError('invalid model encoding')
    model=bytes.fromhex(role['model']);r=Reader(model);r.model();r.end()
    if type(role['level']) is not int or not 1<=role['level']<=200:raise ValueError('original offline levels1..200 supported')
    for key in ('map_id','map_x','map_y','create_time','newbie_flag'):
        value=role.get(key,0)
        if type(value) is not int or not -2**31<=value<2**31:raise ValueError('invalid '+key)
    if role['map_id']<=0 or role['create_time']<0:raise ValueError('invalid map/time')
    return role

def _name(name):
    if type(name)is not str or not 1<=len(name.encode('utf-8'))<=31 or '\0' in name:raise ValueError('invalid name')

def _object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('duplicate JSON key')
        result[key]=value
    return result

def load_roles(path):
    return load_role_store(path)[0]

def load_role_store(path):
    from native_purchase_store import purchase_save_guard, _recover_family_save

    path=Path(path)
    with purchase_save_guard:
        if path.name=='offline_roles.json':_recover_family_save(path.parent)
        return _load_role_store(path)

def _load_role_store(path):
    try:
        with path.open('rb') as stream:raw=stream.read(65537)
    except FileNotFoundError:return None,0
    return _decode_roles(raw)

def _decode_roles(raw):
    if len(raw)>65536:raise ValueError('oversized role store')
    doc=json.loads(raw.decode('utf-8'),object_pairs_hook=_object)
    if type(doc) is not dict or doc.get('schema')!=SCHEMA or type(doc.get('version')) is not int or doc['version'] not in (1,2,3):raise ValueError('unsupported role store')
    keys={'schema','version','roles'}
    if doc['version']==3:keys.add('last_actor_id')
    if set(doc)!=keys:raise ValueError('invalid role store fields')
    roles=doc['roles']
    if not isinstance(roles,list) or len(roles)>MAX_ROLES:raise ValueError('native role count exceeds10')
    for role in roles:validate(role)
    if doc['version']==1 and any('name_history' in r or 'face_request' in r for r in roles):raise ValueError('Role edits require role schema2')
    if len({r['actor_id'] for r in roles})!=len(roles) or len({r['name'] for r in roles})!=len(roles):raise ValueError('duplicate role identity')
    if doc['version']<3 and any(DELETE_TIMES.intersection(r) for r in roles):raise ValueError('Role deletion requires schema3')
    highest=max((r['actor_id'] for r in roles),default=0)
    last=doc.get('last_actor_id',highest)
    if type(last) is not int or not highest<=last<2**64:raise ValueError('invalid last role RID')
    return roles,last

def encode_roles(roles,*,last_actor_id=0):
    if type(roles) is not list or len(roles)>MAX_ROLES:raise ValueError('native role count exceeds10')
    for role in roles:validate(role)
    if len({r['actor_id'] for r in roles})!=len(roles) or len({r['name'] for r in roles})!=len(roles):raise ValueError('duplicate role identity')
    version=2 if any('name_history' in r or 'face_request' in r for r in roles) else 1
    doc={'schema':SCHEMA,'version':version,'roles':roles}
    # A retired RID still owns its separate inventory, skill bar and social saves.
    highest=max((r['actor_id'] for r in roles),default=0)
    if last_actor_id>highest or any(DELETE_TIMES.intersection(r) for r in roles):
        doc.update(version=3,last_actor_id=max(last_actor_id,highest))
    data=json.dumps(doc,ensure_ascii=False,indent=2,allow_nan=False).encode('utf-8')
    if len(data)>65536:raise ValueError('oversized role store')
    return data

def prepare_role_edit(before,proposed):
    roles,last=_decode_roles(before)
    updated,_=_decode_roles(proposed)
    if [r['actor_id'] for r in updated]!=[r['actor_id'] for r in roles]:
        raise ValueError('Role list changed during edit')
    return encode_roles(updated,last_actor_id=last)

def apply_role_edits(role, saved):
    if 'name_history' in saved:
        role.update(name=saved['name'],name_history=saved['name_history'])
    if 'face_request' in saved and role['career']==saved['career']:
        role.update(model=saved['model'],face_request=saved['face_request'])
    if 'last_login' in saved and 'last_login' not in role:
        role['last_login']=saved['last_login']

def save_roles(path,roles):
    from native_purchase_store import purchase_save_guard, _recover_family_save

    path=Path(path)
    with purchase_save_guard:
        if path.name=='offline_roles.json':_recover_family_save(path.parent)
        saved,last=_load_role_store(path)
        if path.name=='offline_roles.json':
            existing={r['actor_id']:r for r in saved or ()}
            roles=[dict(r) for r in roles]
            for role in roles:
                if role['actor_id'] in existing:
                    apply_role_edits(role,existing[role['actor_id']])
        _write_roles(path,encode_roles(roles,last_actor_id=last))

def _write_roles(path,data):
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode='wb',dir=path.parent,prefix=path.name+'.',suffix='.tmp',delete=False) as f:
            tmp=Path(f.name)
            f.write(data)
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,path);tmp=None
    finally:
        if tmp is not None:
            try:tmp.unlink()
            except OSError:pass
