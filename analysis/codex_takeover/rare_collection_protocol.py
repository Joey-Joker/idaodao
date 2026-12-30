"""原356C/356D、3576/3577及35A4/35A5收藏协议。"""
import struct

from rare_collection_state import DEFAULT_THEME, FREE_BACKGROUNDS, atlas_catalog, catalog, collected, unlocked_themes, xinli
from skill_protocol import request_body, response

BACKGROUND_UNLOCK = 0x3569
BACKGROUNDS = 0x356a
DATA = 0x356c
COLLECT = 0x35a4
REWARD = 0x3572
COND_REWARD = 0x3574
THEME_CHANGE = 0x357c
THEME_UNLOCK = 0x357e
REQUESTS = {BACKGROUNDS, DATA, COLLECT, REWARD, COND_REWARD, THEME_CHANGE}


def decode(mid, inner, actor):
    body = request_body(mid, inner)
    if int.from_bytes(inner[16:24], 'big') != actor:
        raise ValueError('奇珍收藏请求角色不匹配')
    if mid in (BACKGROUNDS, DATA):
        # 原查询带一字节占位，保留已有离线空请求。
        if len(body) > 1:
            raise ValueError('奇珍收藏查询长度错误')
        return []
    if mid == REWARD:
        if len(body) != 5:
            raise ValueError('收藏心力领奖长度错误')
        return struct.unpack('>iB', body)
    if mid == COND_REWARD:
        if len(body) != 9:
            raise ValueError('奇珍套系领奖长度错误')
        return struct.unpack('>Bii', body)
    if mid == THEME_CHANGE:
        if len(body) != 4:
            raise ValueError('琉璃宝盒主题切换长度错误')
        return struct.unpack('>i', body)[0]
    if len(body) < 4:
        raise ValueError('奇珍收藏数量缺失')
    count, = struct.unpack_from('>i', body)
    if not 1 <= count <= 30 or len(body) != 4 + 8*count:
        raise ValueError('奇珍收藏数量或长度错误')
    positions = struct.unpack_from(f'>{count}i', body, 4)
    amounts = struct.unpack_from(f'>{count}i', body, 4+4*count)
    if len(set(positions)) != count or any(not 0 <= p < 300 for p in positions) or any(a != 1 for a in amounts):
        raise ValueError('奇珍藏珍需不同的有效槽位，原客户端每堆提交一件')
    return [list(row) for row in zip(positions, amounts, strict=True)]


def cards(data):
    definitions = catalog()[0]
    paintings = atlas_catalog()['cards']
    body = struct.pack('>i', len(data))
    for key, times in sorted(data.items(), key=lambda row: int(row[0])):
        cid = int(key)
        if key in paintings:
            # 书画不携带奇珍的实物编号，离线使用保留扩展类型及空值。
            body += struct.pack(f'>{len(times)+4}i', cid, len(times), *times, 0, 0)
            continue
        best = max(index for index, stamp in enumerate(times) if stamp)
        body += struct.pack('>7i', cid, 3, *times, 5, definitions[cid]['goods'][best])
    return body + struct.pack('>i', 0)


def sync(data, cond_claimed=()):
    return [response(0x3577, cards(data)), response(0x3576, struct.pack('>i', xinli(data, cond_claimed)))]


def background_data(unlocked):
    ids = (*FREE_BACKGROUNDS, *unlocked)
    return struct.pack(f'>{len(ids)+1}i', len(ids), *ids)


def background_unlocked(background):
    return response(BACKGROUND_UNLOCK, struct.pack('>i', background))


def backgrounds(unlocked):
    return response(BACKGROUNDS+1, bytes(4) + background_data(unlocked))


def info(data, claimed=(), cond_claimed=(), send_claimed=(), *, selected=DEFAULT_THEME, themes=(), backgrounds=()):
    body = struct.pack('>2i', 0, xinli(data, cond_claimed)) + background_data(backgrounds) + cards(data) + struct.pack('>i', len(claimed))
    body += b''.join(struct.pack('>iB', exp,index) for exp,index in sorted(claimed))
    conditions = sorted([*cond_claimed, *send_claimed])
    body += struct.pack('>i', len(conditions))
    body += b''.join(struct.pack('>i', cid) for cid in conditions)
    body += struct.pack('>2i', selected, len(themes)) + b''.join(struct.pack('>i', theme) for theme in themes)
    return response(DATA+1, body)


def state_info(state):
    from rare_exchange_state import claimed

    return info(collected(state), state.rare_rewards, state.rare_cond_rewards, claimed(state),
                selected=state.rare_collection_themes.get('selected', DEFAULT_THEME), themes=unlocked_themes(state),
                backgrounds=state.rare_backgrounds)


def theme_unlocked(theme):
    return response(THEME_UNLOCK, struct.pack('>i', theme))


def theme_result(error, theme):
    return response(THEME_CHANGE+1, struct.pack('>ii', error, theme))


def result(error, rows):
    return response(COLLECT+1, struct.pack('>ii', error, len(rows))
                    + b''.join(struct.pack('>i', p) for p,a in rows)
                    + b''.join(struct.pack('>i', a) for p,a in rows))


def reward_result(error, exp, index):
    return response(REWARD+1, struct.pack('>iiB', error, exp, index))


def cond_reward_result(error, kind, group, condition):
    return response(COND_REWARD+1, struct.pack('>iBii', error, kind, group, condition))
