"""燕回武曲两条装饰器的原始双副本与完整尾部复核。"""
import hashlib
import json
from pathlib import Path

import native_knack_semantics as decoder


def audit():
    root = Path(__file__).resolve().parents[2]
    catalog_path = root / 'static/knack/deco_groups.json'
    catalog = json.loads(catalog_path.read_bytes())
    rows = []
    for did in (16112100, 16112101):
        definition = catalog['definitions'][str(did)]
        copies = []
        for source in definition['sources']:
            path = root / 'static/shenbing' / source['slice']
            blob = path.read_bytes()
            start = source['slice_offset']
            raw = blob[start:start+source['row_length']]
            assert hashlib.sha256(raw).hexdigest() == source['row_sha256']
            tail = decoder.decode_tail(raw,source['prefix_length'],split_resource=source['source_resource'])
            copies.append(dict(source=source,slice_sha256=hashlib.sha256(blob).hexdigest(),tail=tail))
        assert len(copies) == 2
        assert decoder._semantic(copies[0]['tail']) == decoder._semantic(copies[1]['tail'])
        assert all(f['null'] and not f['frames'] for f in copies[0]['tail']['functions'].values())
        rows.append(dict(id=did,fields=definition['fields'],type=definition['type'],copies=copies))
    return dict(catalog_sha256=hashlib.sha256(catalog_path.read_bytes()).hexdigest(),rows=rows,
                conclusions=[
                    '16112100为DF_COSTEXTRA/type2，16112101为DF_PENETRATION/type3。',
                    '两条装饰器的四个已序列化QS槽均空；不能据字段编号构造161141授予调用。',
                    '16112100原文为保留两点剑意/规避大部分攻击，16112101旧文为一点/所有攻击；继续以当前长说明为准。',
                    '原客户端装饰器结构未携带DF_COSTEXTRA/DF_PENETRATION的服务端回调载荷；161141授予、规避分类和落地移除仍缺依据。'],
                runtime_observed=False,grants_added=False)


if __name__ == '__main__':
    print(json.dumps(audit(),ensure_ascii=False,indent=2))
