"""返场原生界面与事务；拼图采用用户确认的随机格/重复格/原保底规则。"""
import copy
import hashlib
import json
from pathlib import Path
import secrets

from fashion_encore_protocol import (
    INFO_REQ, EXPLORE_REQ, WISH_REQ, LIST_REQ, decode_request,
    build_info, build_explore, build_wish, build_list, SCORE_REQ, CLAIM_REQ, build_scores, build_claim,
)
from native_fitting_lottery import WEEKLY_SCORE_RULES
from native_purchase_store import Offer, PurchaseError, transaction_lock

CATALOG = Path(__file__).resolve().parent / 'static/encore/runtime_catalog.json'
POLICY = 'user-offline-encore-random-cell-original-guarantee-v1'
ERROR = -120008


class FashionEncore:
    def __init__(self, mall, nonce, emit, *, catalog=None, randbelow=secrets.randbelow, lingshi=None):
        self.mall = mall
        self.nonce = nonce
        self.emit = emit
        self.randbelow = randbelow
        self.lingshi = lingshi
        self.catalog = json.loads(CATALOG.read_text(encoding='utf8')) if catalog is None else catalog
        self.phase = self.catalog['latest_phase']
        self.fixed = {r['nMainCfgID'] for r in self.catalog['activities'] if r['nNumber'] == self.phase}
        # 原生许愿消息使用许愿表行号；存档与探索使用主配置号。
        self.candidates = {r['nId']: r['nMainCfgID'] for r in self.catalog['wishes'] if r['nNumber'] == self.phase}
        from fashion_encore_shop import EncoreShop
        self.shop = EncoreShop(mall, nonce, emit)
        self.rewards = json.loads((CATALOG.parent / 'reward_catalog.json').read_text(encoding='utf8'))
        emit('fashion_encore_initialized', actor=mall.actor, phase=self.phase, policy=POLICY)

    def phase_state(self, progress):
        if progress['phase'] == self.phase:
            return progress['last_wishes'], progress['wishes']
        if progress['phase'] > self.phase:
            raise PurchaseError('返场存档期次高于当前原生资源')
        return progress['wishes'], []

    def rows(self, config_ids):
        saved = self.mall.store.state.fashion_encore['garments']
        result = []
        for config_id in sorted(config_ids):
            row = saved.get(str(config_id))
            result.append((config_id, 0, 0, 0) if row is None else
                          (config_id, row['bitmap'], row['guarantee'], row['completed']))
        return result

    def initial(self):
        progress = self.mall.store.state.fashion_encore
        previous, wishes = self.phase_state(progress)
        wish_ids = {main_id: row_id for row_id, main_id in self.candidates.items()}
        return build_info(self.phase, progress['total'], self.rows(self.fixed | set(previous)),
                          previous, [wish_ids[main_id] for main_id in wishes], self.phase)

    def scores(self):
        progress = self.mall.store.state.fashion_encore
        records = [(0, (), 0, 0) for _ in range(11)]
        records[10] = (progress['total'], progress['claimed'], 0, 0)
        if self.lingshi is not None:
            for score_type in WEEKLY_SCORE_RULES:
                records[score_type] = self.lingshi.score_record(score_type)
        return build_scores(records)

    def prepare(self, proposed):
        progress = proposed.fashion_encore
        previous, wishes = self.phase_state(progress)
        progress.update(phase=self.phase, last_wishes=list(previous), wishes=list(wishes))
        return progress

    def grant(self, proposed, item_id, amount):
        offer = Offer('encore.reward.' + str(item_id), item_id, amount, 'points', 0, 1)
        self.mall.store._offer(offer)
        self.mall.store._deliver(proposed, offer, 1)

    def explore(self, proposed, config_id, custom, count):
        progress = self.prepare(proposed)
        if config_id not in self.fixed | set(progress['last_wishes']):
            raise PurchaseError('该外观不属于本期返场或上期许愿')
        if custom not in (0, 1) or not 1 <= count <= 200 or (not custom and count not in (1, 10)):
            raise PurchaseError('返场探索次数错误')
        cfg = self.catalog['main'][str(config_id)]
        row = progress['garments'].setdefault(str(config_id), dict(bitmap=0, guarantee=0, completed=0))
        cells = cfg['m_PuzzleCount'] ** 2
        full = (1 << cells) - 1
        if row['completed'] and not cfg['isRepeatable']:
            raise PurchaseError('该外观拼图已经完成')
        if row['bitmap'] & ~full:
            raise PurchaseError('返场存档拼图范围与原始外观配置不符')
        prizes = {}
        used = 0
        for _ in range(count):
            if row['bitmap'] == full:
                if not cfg['isRepeatable']:
                    break
                row['bitmap'] = 0
                row['guarantee'] = 0
            self.mall.store._consume_exchange_items(proposed, cfg['nItemType1'], cfg['nCostParam1'])
            used += 1
            progress['total'] += 1
            old = row['bitmap']
            cell = self.randbelow(cells)
            row['guarantee'] += 1
            if old & (1 << cell) and row['guarantee'] >= cfg['sBreakEven']:
                unopened = [i for i in range(cells) if not old & (1 << i)]
                cell = unopened[self.randbelow(len(unopened))]
            row['bitmap'] |= 1 << cell
            if row['bitmap'] != old:
                row['guarantee'] = 0
                piece = cfg['puzzle_piece_item_id']
                prizes[piece] = prizes.get(piece, 0) + 1
            for item_id, chance in zip(cfg['nOneSSRIdArray'], cfg['nOneSSRIdRatioArray']):
                if chance and (chance == 100 or self.randbelow(100) < chance):
                    self.grant(proposed, item_id, 1)
                    prizes[item_id] = prizes.get(item_id, 0) + 1
            if row['bitmap'] == full:
                self.grant(proposed, cfg['nGarmentItem'], 1)
                prizes[cfg['nGarmentItem']] = prizes.get(cfg['nGarmentItem'], 0) + 1
                row['completed'] += 1
        return build_explore(config_id, custom, used, row['bitmap'], sorted(prizes.items()),
                             row['guarantee'], row['completed'])

    def wish(self, proposed, choices):
        if len(set(choices)) != len(choices) or any(value not in self.candidates for value in choices):
            raise PurchaseError('许愿列表重复或包含本期候选以外的外观')
        self.prepare(proposed)['wishes'] = [self.candidates[row_id] for row_id in choices]
        return build_wish()

    def claim(self, proposed, score_type, stage, cycle):
        cfg = self.rewards['score']
        if score_type != 10 or cycle != 0 or stage not in cfg['stages']:
            raise PurchaseError('返场次数奖励阶段或周期不符')
        progress = self.prepare(proposed)
        index = cfg['stages'].index(stage)
        if stage in progress['claimed'] or progress['total'] < cfg['counts'][index]:
            raise PurchaseError('次数奖励已领取或探索次数不足')
        reward = self.rewards['rewards'][str(cfg['reward_ids'][index])]
        if reward['other_types'] or reward['other_counts']:
            raise PurchaseError('返场次数奖励包含尚未恢复的奖励类型')
        for item_id, count, bound in zip(reward['item_ids'], reward['counts'], reward['bound']):
            offer = Offer('encore.milestone.' + str(stage), item_id, count, 'points', 0, bound)
            self.mall.store._offer(offer)
            self.mall.store._deliver(proposed, offer, 1)
        progress['claimed'].append(stage)
        return build_claim(stage)

    def handle_request(self, mid, inner):
        if mid == 0x37de:
            return self.shop.handle_request(mid, inner)
        if mid == CLAIM_REQ:
            score_type = int.from_bytes(inner[28:32], 'big')
            if score_type != 10 and (self.lingshi is None or score_type not in WEEKLY_SCORE_RULES):
                return None
        if mid not in (INFO_REQ, EXPLORE_REQ, WISH_REQ, LIST_REQ, SCORE_REQ, CLAIM_REQ):
            return None
        try:
            _, values = decode_request(inner, self.mall.actor)
        except ValueError as error:
            self.emit('fashion_encore_request_rejected', actor=self.mall.actor, opcode=mid, reason=str(error))
            return []
        store = self.mall.store
        token = self.nonce + '.' + hashlib.sha256(inner).hexdigest()
        try:
            with transaction_lock(store):
                store.assert_current_save()
                if mid == INFO_REQ:
                    return [self.scores(), self.initial()]
                if mid == SCORE_REQ:
                    return [self.scores()]
                if mid == LIST_REQ:
                    return [build_list(self.rows({int(key) for key in self.catalog['main']}))]
                if mid == CLAIM_REQ and values[0] in WEEKLY_SCORE_RULES:
                    result = self.lingshi.claim_weekly_score(*values)
                    return result if int.from_bytes(result[-1][12:16], 'big', signed=True) else [*result, self.scores()]
                previous = store.state.fashion_encore['history'].get(token)
                if previous is not None:
                    return [*self.mall.snapshot_packets(), bytes.fromhex(previous), self.scores(), self.initial()]
                proposed = copy.deepcopy(store.state)
                if len(proposed.fashion_encore['history']) >= 4096:
                    raise PurchaseError('返场事务记录已满')
                if mid == EXPLORE_REQ:
                    packet = self.explore(proposed, *values)
                elif mid == WISH_REQ:
                    packet = self.wish(proposed, values)
                else:
                    packet = self.claim(proposed, *values)
                proposed.fashion_encore['history'][token] = packet.hex()
                store._commit(proposed)
                self.mall._restore()
                self.emit('fashion_encore_committed', actor=self.mall.actor, opcode=mid, request=values, policy=POLICY)
                return [*self.mall.snapshot_packets(), packet, self.scores(), self.initial()]
        except (PurchaseError, OSError) as error:
            self.emit('fashion_encore_rejected', actor=self.mall.actor, opcode=mid, reason=str(error))
            if mid in (INFO_REQ, SCORE_REQ, LIST_REQ):
                return []
            if mid == WISH_REQ:
                return [build_wish(ERROR)]
            if mid == CLAIM_REQ:
                return [build_claim(values[1], ERROR, score_type=values[0])]
            row = store.state.fashion_encore['garments'].get(str(values[0]))
            bitmap, guarantee, completed = (0, 0, 0) if row is None else (row['bitmap'], row['guarantee'], row['completed'])
            return [build_explore(*values, bitmap, [], guarantee, completed, error=ERROR)]
