"""Persistent progression for the current ShenSi season."""
SAVE_VERSION = 253
SEASON = 2
LEVEL_LIMIT = 180


def initial():
    return dict(season=SEASON, cleared=0, experience_history={})


def progress(travel):
    value = travel.get('shensi_progress', initial())
    value.setdefault('experience_history', {})
    return value


def validate(value):
    if (type(value) is not dict or set(value) not in ({'season', 'cleared'},
                                                       {'season', 'cleared', 'experience_history'})
            or type(value['season']) is not int or value['season'] != SEASON
            or type(value['cleared']) is not int or not 0 <= value['cleared'] <= LEVEL_LIMIT):
        raise ValueError('神思之战进度存档错误')
    history = value.get('experience_history', {})
    if (type(history) is not dict or len(history) > 4096
            or any(type(token) is not str or len(token) != 97 or token[32] != '.'
                   or any(c not in '0123456789abcdef' for c in token[:32] + token[33:])
                   or type(amount) is not int or amount <= 0 for token, amount in history.items())):
        raise ValueError('神思之战阅历回执存档错误')


def ensure(travel):
    value = travel.setdefault('shensi_progress', initial())
    value.setdefault('experience_history', {})
    return value
