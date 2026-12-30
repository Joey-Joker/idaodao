"""馥郁行囊原生3E80使用入口；副作用由同一Store事务后端提交。"""
from hashlib import sha256

from native_items import build_result, build_used, decode_use
from native_purchase_store import PurchaseError
from native_system_chat import build_system_chat
from native_fybattle_item_uses import CURRENCY_ITEMS, ItemUses
from native_fybattle_identify import Identify, resources as identify_resources


class Use:
    def __init__(self, backend, role, nonce, emit, *, money_sync=None):
        self.backend = backend
        self.role = role
        self.nonce = nonce
        self.emit = emit
        self.money_sync = money_sync
        self.item_uses = ItemUses(backend)
        self.identify = Identify(backend)
        if role['actor_id'] != backend.store.actor or nonce != backend.nonce:
            raise ValueError('馥郁原生入口角色或会话不一致')

    def handle_request(self, mid, inner, *, command_id=None):
        if (mid != 0x3e80 or len(inner) < 30 or inner[28] not in (3, 7, 8)
                or inner[29] not in (41, 42, 43)):
            return None
        request = decode_use(inner)
        actor = self.backend.store.actor
        if int.from_bytes(inner[16:24], 'big') != actor:
            raise ValueError('foreign fybattle request owner')
        source_id = 0
        try:
            if (request['action'] != 3 or request['container'] != 42
                    or request['batch'] not in (0, 1) or request['reward']
                    or request['slots'] or request['amounts'] or request['target_type']
                    or any(request['target'])):
                raise PurchaseError('本批馥郁礼包仅支持行囊内单次开启')
            state = self.backend._state()
            # 与普通礼包相同，原请求头序号区分同一格子的不同点击。
            token = sha256(b'fybattle.use\0' + self.nonce.encode() + state['instance_id'].to_bytes(8, 'big') + inner + (b'' if command_id is None else command_id.encode('ascii'))).hexdigest()
            previous = state['receipts'].get(token)
            replay = previous is not None
            if replay:
                source_guid = previous['command']['source_guid']
                source_id = previous['response']['source_id']
                bound = 0
            else:
                source = next((row for row in state['containers']['bag'] if row['slot'] == request['position']), None)
                if source is None:
                    raise PurchaseError('馥郁行囊中没有该物品')
                source_id, source_guid, bound = source['template_id'], source['guid'], int(source['bound'])
            if source_id in CURRENCY_ITEMS:
                if self.money_sync is None:
                    raise PurchaseError('侠影令原生钱包同步服务未接通')
                self.item_uses.money(instance_id=state['instance_id'], source_guid=source_guid, token=token, role=self.role)
            elif str(source_id) in identify_resources()['wrappers']:
                self.identify.use(instance_id=state['instance_id'], source_guid=source_guid, token=token, role=self.role)
            else:
                self.backend.open(instance_id=state['instance_id'], source_guid=source_guid, token=token, role=self.role)
        except (PurchaseError, OSError) as error:
            self.emit('fybattle_use_rejected', actor=actor, source_id=source_id, reason=str(error))
            return [build_system_chat(str(error), server_time=int(self.backend.store.wall_clock())),
                    build_result(request['action'], -120008, source_id, request['callback'])]
        packets = list(self.backend.last_packets)
        if source_id in CURRENCY_ITEMS:
            packets.append(self.money_sync())
        if not replay:
            packets.append(build_used(source_id, 1, bound))
        packets.append(build_result(request['action'], 0, source_id, request['callback']))
        self.emit('fybattle_source_opened', actor=actor, source_id=source_id, replay=replay)
        return packets
