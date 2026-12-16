"""Original gold gem voucher sale and personal gem fragment shop."""

from functools import cache
import json
from pathlib import Path


SOURCE = Path(__file__).resolve().parent / 'static/market/gem_fragment_exchange_original_20261119.json'
TICKET, FRAGMENT, SHOP = 2490276, 150263, 4104


@cache
def original():
    data = json.loads(SOURCE.read_bytes())
    sale = data['source_items'][str(TICKET)]
    if (data['schema'] != 'gem-fragment-original-contract-v1'
        or data['shop']['shop_id'] != SHOP
        or len(data['shelves']) != 35
        or (sale['bSellAble'], sale['nSellMoneyType'], sale['nSellCost'], sale['nSellItem'], sale['nSellItemNum'])
           != (True, 2, 0, FRAGMENT, 2)):
        raise ValueError('Invalid original gem voucher exchange')
    return data
