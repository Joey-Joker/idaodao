"""固定23个旧限时坐骑/马具原资源；沿用4MiB/10秒归属保护。"""
from pathlib import Path
import argparse,hashlib,json,types
import read_entry_buff_conditions as guard
from static.movement import read_mount_equipment_resources as reader

HERE=Path(__file__).resolve().parent
SCOPE=HERE/'static/items/5b00143d8eca450397f2b83cc80e09be_timed_equipment_use_texts.json'

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args()
    source=json.loads(SCOPE.read_bytes())
    wanted=sorted(int(key)for key,row in source['use_texts'].items()if row['szTypeTips']in('坐骑','马具'))
    if len(wanted)!=23:raise ValueError('Original 23 legacy mount scope changed')
    request=dict(item_ids=wanted)
    paths=[Path(__file__),Path(guard.__file__),Path(reader.__file__),SCOPE]
    namespace=dict(guard.run.__globals__)
    namespace.update(load_request=lambda:request,capture=reader.capture,
        source_hashes=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths})
    out=HERE/'static/movement'/(args.session+'_legacy_mount_resources.json')
    if out.exists():raise FileExistsError('Owned legacy mount capture already exists')
    result=types.FunctionType(guard.run.__code__,namespace)(args.session);result['schema']='owned-legacy-mount-resources-v1'
    with out.open('x',encoding='utf-8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(read_only=result['read_only'],items=len(result['conditions']['items']),bytes=result['bytes_read']),ensure_ascii=False))
