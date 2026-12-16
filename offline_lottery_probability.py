"""用户授权本地抽奖：递增稀有概率，分区内等概率。"""


def choose(candidates, rare, misses, randbelow):
    """rare为稀有候选ID集合；misses为连续未命中次数0..19。"""
    if not 0 <= misses < 20:
        raise ValueError('Invalid offline lottery miss count')
    rare_choices = [candidate for candidate in candidates if candidate in rare]
    ordinary = [candidate for candidate in candidates if candidate not in rare]
    if not rare_choices or not ordinary:
        raise ValueError('Offline lottery requires rare and ordinary candidates')
    hit = misses == 19 or randbelow(10000) < 500 * (misses + 1)
    partition = rare_choices if hit else ordinary
    return partition[randbelow(len(partition))], 0 if hit else misses + 1
