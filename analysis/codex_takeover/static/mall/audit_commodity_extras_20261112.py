"""完整原表新恢复的附赠字段；与主商品交付验证分开记录。"""
from collections import Counter
from pathlib import Path
import hashlib
import json
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from native_mall_catalog import MallCatalog, CatalogError


def main():
    raw = (HERE/'sale_resources/CommodityTable_rows_20261112.json').read_bytes()
    proof = json.loads((HERE/'sale_resources/commodity_decoding_verification_20261112.json').read_bytes())
    assert hashlib.sha256(raw).hexdigest() == proof['decoded_rows_sha256']
    catalog = MallCatalog()
    verified = json.loads((HERE/'promotions_verification_20261112.json').read_bytes())
    assert verified['schema'] == 'mall-promotions-transaction-verification-v1'
    for name, digest in verified['source_hashes'].items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == digest, name
    regular = set(verified['current_regular_bonus_products'])
    first_products = set(verified['current_first_buy_product_ids'])
    recorded = time.time()
    rows = []
    counts = {field: Counter() for field in ('bonusHuoyuedu', 'bonusItemId', 'firstBuybonusItemId')}
    for source in json.loads(raw):
        fields = {name: source[name] for name in ('bonusHuoyuedu', 'bonusItemId', 'bonusItemCount',
                  'firstBuybonusItemId', 'firstBuybonusItemCount') if source[name]}
        if not fields:
            continue
        product = catalog.products[source['id']]
        price = 0 if product['is_free'] else product['discount'] if product['use_discount'] else product['price']
        try:
            catalog.quote(dict(commodity_id=source['id'], count=1, price=price, price_type=product['currency_id']), now=recorded, level=200)
        except CatalogError as error:
            status = str(error)
        else:
            status = 'primary_quote_supported'
        for field in counts:
            if source[field]:
                counts[field][status] += 1
        rows.append(dict(id=source['id'], name=source['itemName'], fields=fields, primary_purchase=status,
                         ordinary_bonus_delivery='fixture_verified' if source['id'] in regular else 'guarded_or_historical_only',
                         first_bonus_delivery='fixture_verified' if source['id'] in first_products else 'guarded_or_historical_only',
                         purchase_activity_reward='pending' if source['bonusHuoyuedu'] else 'none'))
    report = dict(schema='original-commodity-extra-rewards-audit-v1', recorded_at_epoch=recorded,
        decoded_rows_sha256=hashlib.sha256(raw).hexdigest(), products_with_fields=len(rows),
        counts={name: dict(values) for name, values in counts.items()}, products=rows,
        verification_sha256=hashlib.sha256((HERE/'promotions_verification_20261112.json').read_bytes()).hexdigest(),
        scope='六款当前普通附赠及21款当前首购已用临时存档核对交付。其余原附赠行仍受售卖期/下架/脚本等门槛。购买活跃度未恢复时禁止扣款。所有附赠沿用商品唯一bound标记，是明确离线策略；原服务端独立附赠绑定例程未恢复，游戏画面未验收。')
    (HERE/'commodity_extra_rewards_audit_20261112.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(products=len(rows), counts=report['counts']), ensure_ascii=False))


if __name__ == '__main__':
    main()
