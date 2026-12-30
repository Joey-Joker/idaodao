"""Offline dungeon difficulty scaling & unscripted raid-wipe skill filter."""

DIFFICULTIES = ('original', 'solo', 'story')
LABELS = {
    'original': '原版团本',
    'solo': '单人标准',
    'story': '剧情轻松',
}


def normalize(value):
    if value is None:
        return 'original'
    if value not in DIFFICULTIES:
        raise ValueError('无效的副本难度档位')
    return value


def scale_boss_hp(base_hp, difficulty):
    """Scale boss max HP by offline difficulty mode (tuned for solo ~60k DPS)."""
    mode = normalize(difficulty)
    if base_hp <= 0 or mode == 'original':
        return base_hp
    if mode == 'solo':
        if base_hp >= 50_000_000:
            return min(5_000_000, max(100_000, int(base_hp * 0.03)))
        if base_hp >= 10_000_000:
            return min(2_500_000, max(100_000, int(base_hp * 0.12)))
        return max(10_000, int(base_hp * 0.35))
    # story: fast solo clear (~20-30s per raid boss)
    return min(1_500_000, max(10_000, int(base_hp * 0.015)))


def scale_boss_damage(raw_damage, player_max_hp, difficulty, *, scripted=False):
    """Scale incoming boss hit damage according to offline difficulty mode."""
    if raw_damage <= 0:
        return 0
    mode = normalize(difficulty)
    if mode == 'original':
        if not scripted and player_max_hp > 0 and raw_damage > player_max_hp // 2:
            return max(1, int(player_max_hp * 0.35))
        return raw_damage
    if mode == 'solo':
        scaled = max(1, int(raw_damage * 0.40))
        if player_max_hp > 0:
            cap = max(1, int(player_max_hp * 0.35))
            if scaled > cap:
                scaled = cap
        return scaled
    # story
    scaled = max(1, int(raw_damage * 0.15))
    if player_max_hp > 0:
        cap = max(1, int(player_max_hp * 0.15))
        if scaled > cap:
            scaled = cap
    return scaled


def filter_unscripted_rotation(options):
    """Filter 0-CD raid-wipe skills (factor >= 10, cd == 0) for unscripted bosses."""
    if not options:
        return options
    def _is_instant_wipe(opt):
        fields = opt.get('fields') or {}
        factor = fields.get('m_fLifeDamageFactor', 0) or 0
        cd = opt.get('cooldown_ms', 0) or 0
        return cd == 0 and factor >= 10.0

    safe = [opt for opt in options if not _is_instant_wipe(opt)]
    if safe:
        return safe
    return [dict(opt, cooldown_ms=max(4000, int(opt.get('cooldown_ms') or 0))) for opt in options]
