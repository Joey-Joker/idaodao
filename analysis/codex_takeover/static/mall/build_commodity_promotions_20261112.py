"""从已交叉核对的原商城表建立附赠/首购补充目录。"""
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent


def main():
    resource = HERE/'sale_resources'
    rows_raw = (resource/'CommodityTable_rows_20261112.json').read_bytes()
    first_raw = (resource/'CommodityFirstBuy_rows_20261112.json').read_bytes()
    proof = json.loads((resource/'commodity_decoding_verification_20261112.json').read_bytes())
    first_proof = json.loads((resource/'commodity_first_buy_recovery_20261112.json').read_bytes())
    assert hashlib.sha256(rows_raw).hexdigest() == proof['decoded_rows_sha256']
    assert hashlib.sha256(first_raw).hexdigest() == first_proof['decoded_rows_sha256']
    first = {row['iCommodityId']: row for row in json.loads(first_raw)}
    products = {}
    maximum_lines = 0
    for row in json.loads(rows_raw):
        maximum_lines = max(maximum_lines, len(row['itemIdArray'])+bool(row['bonusItemId'])+2*bool(row['firstBuybonusItemId']))
        if not any(row[name] for name in ('bonusHuoyuedu', 'bonusItemId', 'firstBuybonusItemId')):
            continue
        result = dict(activity=row['bonusHuoyuedu'], bonus_item=row['bonusItemId'], bonus_count=row['bonusItemCount'],
                      first_bonus_item=row['firstBuybonusItemId'], first_bonus_count=row['firstBuybonusItemCount'])
        assert bool(result['bonus_item']) == bool(result['bonus_count'])
        assert bool(result['first_bonus_item']) == bool(result['first_bonus_count'])
        if row['id'] in first:
            config = first[row['id']]
            assert 1 <= config['iFirstBuyId'] < 512
            assert config['enumPriceType'] == row['priceType']
            assert not config['bIsFree'] or config['iPrice'] == 0
            result['first'] = dict(id=config['iFirstBuyId'], price=config['iPrice'], currency=config['enumPriceType'])
        assert bool(result.get('first')) == bool(result['first_bonus_item'])
        products[str(row['id'])] = result
    assert maximum_lines == 9
    result = dict(schema='original-mall-promotions-v1',
        catalog_sha256=hashlib.sha256((HERE/'catalog.json').read_bytes()).hexdigest(),
        commodity_rows_sha256=hashlib.sha256(rows_raw).hexdigest(), first_rows_sha256=hashlib.sha256(first_raw).hexdigest(),
        maximum_cart_lines=50*maximum_lines, products=products,
        binding_policy='所有实物交付沿用该商品唯一bound标记；这是与当前商城交付契约一致的离线策略，原服务端附赠绑定例程未提供。',
        native_price='342F7EF..342F82B：首购配置价加普通单价*(数量-1)，同一次购买仅一件首购；已消费位在343C190中移出映射')
    (HERE/'commodity_promotions_20261112.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(products=len(products), first_buy=len(first), maximum_cart_lines=result['maximum_cart_lines'])))


if __name__ == '__main__':
    main()
