"""琅纹品质来自固定250项原缓存快照，可在选角前发布一次绑定。"""
from pathlib import Path
from functools import lru_cache
import hashlib,json,struct

ROOT=Path(__file__).resolve().parent
BINDING=ROOT/'static/equipment_growth/langwen_quality_binding.json'
REQUEST=ROOT/'static/equipment_growth/langwen_quality_read_request.json'
REQUEST_SHA='bfa6b5eb166b632a02851622ddd567491fcbb177c6c3f96278c65af1d544b71b'
EXE_SHA='e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'

def read_capture(path):
    raw=Path(path).read_bytes()
    if len(raw)>512*1024:raise ValueError('琅纹品质快照超过固定读取范围')
    request_raw=REQUEST.read_bytes()
    if hashlib.sha256(request_raw).hexdigest()!=REQUEST_SHA:raise ValueError('琅纹固定品质请求已改变')
    request=json.loads(request_raw);capture=json.loads(raw);data=capture['conditions']
    if (capture['schema']!='owned-fixed250-langwen-quality-prefix20-v1'or capture['exe_sha256']!=EXE_SHA or
        capture['read_only']is not True or capture['capture_complete']is not True or data['capture_complete']is not True or
        capture['native_calls']is not False or capture['process_writes']is not False or capture['resource_loading']is not False or
        data['requested_ids']!=request['ids']or data['missing_ids']or
        capture['sources'][REQUEST.relative_to(ROOT).as_posix()]!=REQUEST_SHA):raise ValueError('琅纹品质快照不是完整的原版只读采集')
    if set(data['rows'])!={str(v)for v in request['ids']}:raise ValueError('琅纹品质快照与原培养物品集合不一致')
    result={}
    for key,row in data['rows'].items():
        prefix=bytes.fromhex(row['raw_prefix_hex'])
        if (len(prefix)!=20 or type(row['quality'])is not int or row['template_id']!=int(key)or
            struct.unpack_from('<i',prefix)[0]!=int(key)or struct.unpack_from('<i',prefix,16)[0]!=row['quality']):
            raise ValueError('琅纹品质与原缓存前缀不一致')
        result[int(key)]=row['quality']
    return result,hashlib.sha256(raw).hexdigest()

def bind_capture(path):
    path=Path(path).resolve()
    if path.parent!=BINDING.parent:raise ValueError('琅纹品质必须保留在本任务证据目录')
    values,digest=read_capture(path)
    if BINDING.exists():
        if qualities()!=values:raise ValueError('新琅纹品质与已绑定原数据不同，不能覆盖')
        return False
    binding=dict(schema='original-fixed250-langwen-quality-binding-v1',capture=path.relative_to(ROOT).as_posix(),sha256=digest,request_sha256=REQUEST_SHA)
    with BINDING.open('x',encoding='utf8')as stream:json.dump(binding,stream,ensure_ascii=False,indent=2)
    return True

@lru_cache(maxsize=1)
def qualities():
    binding=json.loads(BINDING.read_bytes())
    if binding['schema']!='original-fixed250-langwen-quality-binding-v1'or binding['request_sha256']!=REQUEST_SHA:
        raise ValueError('琅纹品质绑定无效')
    path=(ROOT/binding['capture']).resolve()
    if path.parent!=BINDING.parent:raise ValueError('琅纹品质绑定路径无效')
    values,digest=read_capture(path)
    if digest!=binding['sha256']:raise ValueError('琅纹原品质快照已改变')
    return values
