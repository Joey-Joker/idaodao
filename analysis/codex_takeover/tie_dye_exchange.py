"""Original shop returns for the fourteen patterns from the three tie-dye boxes."""
from functools import cache
import json
from pathlib import Path


SOURCE = Path(__file__).resolve().parent / 'static/mall/tie_dye_gift_original_items_20261119.json'
PATTERN_SALES = frozenset((3000407, 3000406, 3000408, 3000412, 3000440, 3000439, 3000441,
                           3000438, 3000437, 3000764, 3000762, 3000763, 3000765, 3000761))


@cache
def pattern_sale(template):
    source = json.loads(SOURCE.read_bytes())
    row = source['items'][str(template)]
    if (source['schema'] != 'tianya-tie-dye-gift-original-items-v1' or row['dwStringID'] != template
            or (row['bSellAble'], row['nSellMoneyType'], row['nSellCost'], row['nSellItem']) != (True, 2, 0, 3000414)
            or row['nSellItemNum'] != (2 if template in (3000439, 3000440, 3000441) else 5)):
        raise ValueError(f'Unexpected original tie-dye shop return for {template}')
    return row['nSellItem'], row['nSellItemNum']
