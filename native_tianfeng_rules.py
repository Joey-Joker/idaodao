"""用户给定的挑战天峰会八荒血量与阶段标准，2026-11-05。"""
MAP_ID = 10531
THRESHOLDS = {1: (80, 30), 2: (80, 50, 30), 3: (80, 50, 30),
              4: (90, 60, 30), 5: (70, 30)}

def phase(boss_id, hp, maximum):
    return sum(hp * 100 <= maximum * percent for percent in THRESHOLDS[boss_id])

def apply_content(result):
    if result['map_id'] == MAP_ID:
        jiangshan = next(b for b in result['bosses'] if b['boss_id'] == 1)
        jiangshan['max_hp'] = 3000000
        jiangshan['differences'].append('2026-11-05用户标准：江山总血量300万；原始属性快照保留。')
    return result
