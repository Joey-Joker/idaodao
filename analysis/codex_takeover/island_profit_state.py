"""Global Island profit, separate from the role's Song money balance."""

from weekly_calendar_state import week_start

WEEKLY_LIMIT_NOTICE = '本周宋钱利润不足10000无法使用。'
BALANCE_LIMIT_NOTICE = '宋钱已达上限无法使用。'


def validate(progress):
    if type(progress) is not dict:
        raise ValueError('Invalid island profit record')
    if not progress:
        return
    if set(progress) != {'total', 'weekly', 'updated'}:
        raise ValueError('Invalid island profit fields')
    total, weekly, updated = (progress[key] for key in ('total', 'weekly', 'updated'))
    if (any(type(value) is not int for value in (total, weekly, updated))
            or not 0 <= weekly <= total < 2**63 or not 0 < updated < 2**31):
        raise ValueError('Invalid island profit values')


def detail(progress, now):
    if not progress:
        return 0, 0, 0
    updated = progress['updated']
    weekly = progress['weekly'] if week_start(now) == week_start(updated) else 0
    return progress['total'], weekly, updated


def credit(progress, now, amount, maximum, *, notice=WEEKLY_LIMIT_NOTICE):
    from native_purchase_store import PurchaseError

    total, weekly, _ = detail(progress, now)
    if weekly + amount > maximum:
        raise PurchaseError(notice)
    return dict(total=total + amount, weekly=weekly + amount, updated=int(now))
