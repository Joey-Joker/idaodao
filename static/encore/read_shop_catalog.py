"""复用已核对的ShopItem布局，只读原生返场两家商店。"""
from pathlib import Path
import hashlib
import json
import sys
import types

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import read_entry_buff_conditions as original
import read_fitting_lottery_shop_resources as source

SHOPS = (4376, 4415)
globals_for_capture = dict(source.capture.__globals__, SHOPS=SHOPS)
capture = types.FunctionType(source.capture.__code__, globals_for_capture)
namespace = dict(original.run.__globals__)
namespace.update(load_request=lambda: {}, capture=capture, BoundedRead=source.BoundedRead,
    MAX_BYTES=source.MAX_BYTES, MAX_SECONDS=source.MAX_SECONDS,
    source_hashes=lambda request: {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (Path(__file__), Path(source.__file__))})
result = types.FunctionType(original.run.__code__, namespace)(sys.argv[1])
result['schema'] = 'owned-fashion-encore-shop-resources-v1'
dest = HERE / 'shop_snapshot.json'
dest.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
catalog_builder = types.FunctionType(source.build_catalog.__code__, dict(source.build_catalog.__globals__, SHOPS=SHOPS))
catalog = catalog_builder(result, dest)
catalog['schema'] = 'tianya-original-fashion-encore-shops-v1'
(HERE / 'shop_catalog.json').write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding='utf8')
print('返场商店', len(catalog['shops']), '货架', len(catalog['shelves']))
