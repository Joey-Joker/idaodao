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


def reward_item_roots(root):
    """商城主商品与附赠共用入口，供礼包规则加载器遍历后续奖励。"""
    raw = (root/'catalog.json').read_bytes()
    products = json.loads(raw)['products']
    promotions = load_promotions(root, raw)
    return ({str(item['template_id']) for product in products for item in product['items']}
            | {str(row[field]) for row in promotions.values() for field in ('bonus_item', 'first_bonus_item') if row[field]})
