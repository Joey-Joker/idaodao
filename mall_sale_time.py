"""原商城固定售卖日期；展示预告不开放购买。"""
import hashlib
import json
import time
from datetime import datetime

from mall_period_policy import LOCAL_TIME

DRAW_TICKET_UNAVAILABLE = 'draw_ticket_activity_unavailable'
DRAW_TICKET_NOTICE = '对应活动的抽奖入口暂未接通。本次购买未扣款。'


def load_sale_windows(root, catalog_raw, products):
    document = json.loads((root/'sale_windows_20261112.json').read_bytes())
    if document['schema'] != 'original-mall-sale-windows-v1':
        raise ValueError('Unsupported mall sale-window schema')
    if document['catalog_sha256'] != hashlib.sha256(catalog_raw).hexdigest():
        raise ValueError('Mall sale windows do not match original catalog')
    if document['products'] != len(products):
        raise ValueError('Mall sale-window product count mismatch')
    windows = {int(key): row for key, row in document['windows'].items()}
    for tid, product in products.items():
        if product['sell_duration'] or product['sell_time_type']:
            row = windows[tid]
            if (row['duration_hours'], row['time_type']) != (product['sell_duration'], product['sell_time_type']):
                raise ValueError(f'Mall sale-window fields mismatch: {tid}')
    return windows


def load_tianji_sale(root, products):
    tianji = json.loads((root/'tianji_season_sale_20261118.json').read_bytes())
    if tianji['schema']!='mall-tianji-sale-v1' or any(tid not in products for tid in tianji['products']):
        raise ValueError('Tianji season sale does not match original mall goods')
    season = next(row for row in tianji['seasons'] if row['id']==tianji['season'])
    start, end = (int(datetime.strptime(season[key],'%Y-%m-%d,%H:%M:%S').replace(tzinfo=LOCAL_TIME).timestamp())
                  for key in ('opens_at','ends_at'))
    window = dict(time_type=0,opens_at=start,closes_at=end+1,level=tianji['level'])
    return {tid:window for tid in tianji['products']}


def load_draw_ticket_sale(root, products):
    document = json.loads((root/'mall_activity_ticket_sale_20261120.json').read_bytes())
    if document['schema'] != 'mall-original-activity-ticket-sale-v1':
        raise ValueError('Unsupported draw ticket sale configuration')
    result = {}
    for activity in document['schedules']:
        window = None
        if activity['window'] is not None:
            first, last = (int(datetime.fromisoformat(value).replace(tzinfo=LOCAL_TIME).timestamp())
                           for value in activity['window'])
            window = dict(time_type=0, opens_at=first, closes_at=last + 1)
        for product, ticket in activity['products'].items():
            product = int(product)
            if product in result or not any(row['template_id'] == ticket for row in products[product]['items']):
                raise ValueError(f'Activity ticket does not match original product {product}')
            result[product] = window
    return result


def sale_reason(window, now=None):
    if window['time_type'] != 0:
        return 'relative_sale_clock_not_recovered'
    stamp = time.time() if now is None else now
    if stamp < window['opens_at']:
        return 'sale_not_started'
    if stamp >= window['closes_at']:
        return 'sale_ended'
    return None
