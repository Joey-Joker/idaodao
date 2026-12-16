"""User-approved local rising-odds gifts; counters commit with inventory."""

MODE = "offline_progressive_pity"
ENABLED = frozenset((2491252, 2491253, 1801419, 19231, 19232, 19724, 2491234))
COUNTER_KEYS = {2491252: "65000", 2491253: "65001", 1801419: "65002",
                19231: "65003", 19232: "65004", 19724: "65005", 2491234: "65006"}
LIMIT = 20
BASE_BP = STEP_BP = 500


def draw(rule, batch, progress, randbelow):
    key = rule["progress_key"]
    misses, hits = progress.get(key, (0, 0))
    rare = [choice for choice in rule["progressive_choices"] if choice["rare"]]
    ordinary = [choice for choice in rule["progressive_choices"] if not choice["rare"]]
    planned = [(grant, batch) for grant in rule["grants"]]
    outcomes, wallets = [], []
    for _ in range(batch):
        chance = min(10000, BASE_BP + STEP_BP * misses)
        forced = misses + 1 == LIMIT
        hit = forced or randbelow(10000) < chance
        choices = rare if hit else ordinary
        ticket = randbelow(sum(choice["weight"] for choice in choices))
        for choice in choices:
            if ticket < choice["weight"]:
                break
            ticket -= choice["weight"]
        if hit:
            misses, hits = 0, min(65535, hits + 1)
        else:
            misses += 1
        planned.extend((grant, 1) for grant in choice["grants"])
        wallets.extend(choice["wallets"])
        outcomes.append(dict(choice_id=choice["choice_id"], rare=hit,
                             guaranteed=forced, probability_bp=chance))
        if rule.get("cached_pools"):
            from gift_cached_random_rules import draw_cached
            extra, results, money = draw_cached(
                dict(grants=[], cached_pools=rule["cached_pools"]), randbelow, include_wallets=True)
            planned.extend(extra)
            outcomes.extend(results)
            wallets.extend(money)
    progress[key] = [misses, hits]
    return planned, outcomes, wallets
