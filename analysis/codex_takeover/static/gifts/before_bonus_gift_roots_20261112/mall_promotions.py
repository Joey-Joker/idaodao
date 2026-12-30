"""商城附赠和首购配置；购买历史仍以同一原子事务的收据为准。"""
import hashlib
import json
import re

PRIMARY = re.compile(r'c([1-9]\d*)\.0(?:\.p[123]\.\d+)?(?:\.first)?\Z')


def load_promotions(root, catalog_raw):
    document = json.loads((root/'commodity_promotions_20261112.json').read_bytes())
    if document['schema'] != 'original-mall-promotions-v1':
        raise ValueError('Unsupported mall promotion schema')
    if document['catalog_sha256'] != hashlib.sha256(catalog_raw).hexdigest():
        raise ValueError('Mall promotions do not match original catalog')
    return {int(key): row for key, row in document['products'].items()}


def primary_commodity(identity):
    match = PRIMARY.fullmatch(identity)
    return int(match[1]) if match else None
