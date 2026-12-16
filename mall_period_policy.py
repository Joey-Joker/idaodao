"""Offline calendar policy for native Month/Week/Day purchase limits.

The native enum proves the period names, not the missing server's reset hour.
Local policy: UTC+08:00 midnight, Monday week start. Receipts retain each
window in their product identity; no old receipts or balances are rewritten.
"""
from datetime import datetime,timedelta,timezone
import time

LOCAL_TIME=timezone(timedelta(hours=8))

def period_suffix(period,now=None):
    if period==4:return ''
    if period not in (1,2,3):raise ValueError('unsupported mall limit period')
    day=datetime.fromtimestamp(time.time() if now is None else now,LOCAL_TIME).date()
    if period==1:key=day.strftime('%Y%m')
    elif period==2:key=(day-timedelta(days=day.weekday())).strftime('%Y%m%d')
    else:key=day.strftime('%Y%m%d')
    return f'.p{period}.{key}'

def product_identity(product,now=None):
    suffix=period_suffix(product['personal_limit_period'],now) if product['personal_limit_count'] else ''
    return f'c{product["id"]}.0{suffix}'
