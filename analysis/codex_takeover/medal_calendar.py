"""The installed ordinary-channel catalogue for the seasonal medal items."""

from datetime import datetime
from functools import cache
import json
from pathlib import Path


SOURCE = Path(__file__).resolve().parent / 'static/mall/medal_resources/medal_installed_season_calendar_20261119.json'
YUNHAI_BOOK = 1801312
YUNHAI_SEASON = '12.0'
SEASON_ENDED = '该道具对应的战令赛季已结束，道具未消耗。'
SEASON_NOT_STARTED = '该道具对应的战令赛季尚未开始，道具未消耗。'
UNLOCK_UNAVAILABLE = '当前角色服务暂无法解锁此战令，道具未消耗。'


@cache
def catalogue():
    source = json.loads(SOURCE.read_bytes())
    if source['schema'] != 'mall-installed-medal-season-calendar-v1' or len(source['items']) != 62:
        raise ValueError('Invalid installed medal calendar')
    items = {}
    products = {}
    for key, row in source['items'].items():
        item = int(key)
        start = datetime.fromisoformat(row['ordinary']['start']).timestamp()
        end = datetime.fromisoformat(row['ordinary']['end']).timestamp()
        if start >= end or row['product'] in products:
            raise ValueError('Invalid installed medal season')
        items[item] = start, end
        products[row['product']] = item
    return items, products


@cache
def yunhai_window():
    from weekly_calendar_state import LOCAL_TIME

    # 此版本与安装包正式服 MedalSeasonTable 的赛季日期一致。
    source = SOURCE.with_name('MedalSeasonCfgTable_1815586679.xml.rows.json')
    sid, mid = YUNHAI_SEASON.split('.')
    row, = [entry['attributes'] for entry in json.loads(source.read_bytes())['rows']
            if (entry['attributes'].get('seasonId'), entry['attributes'].get('medalId')) == (sid, mid)]
    return tuple(datetime(*map(int, row[field].split(';')), tzinfo=LOCAL_TIME).timestamp()
                 for field in ('startTime', 'endTime'))


def _phase(window, now):
    start, end = window
    if now < start:
        return 'sale_not_started'
    if now >= end:
        return 'sale_ended'
    return None


def checkout_issue(product, now):
    items, products = catalogue()
    item = products.get(product['id'])
    if item is None:
        return None
    if not product['buy_from_daojucheng'] or product['items'] != [{'template_id': item, 'count': 1}]:
        raise ValueError('Installed medal product changed')
    return _phase(items[item], now) or 'medal_payment_channel_unavailable'


def item_use_issue(template_id, now):
    items, _ = catalogue()
    window = yunhai_window() if template_id == YUNHAI_BOOK else items.get(template_id)
    if window is None:
        return None
    phase = _phase(window, now)
    if phase:
        return {'sale_ended': SEASON_ENDED, 'sale_not_started': SEASON_NOT_STARTED}[phase]
    from native_medals import BOOKS
    return None if template_id in BOOKS else UNLOCK_UNAVAILABLE
