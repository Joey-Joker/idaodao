"""原盟会测卦和加入流程，成员身份由统一社交存档提交。"""
import random
import time

import alliance_protocol as protocol
from native_system_chat import build_system_chat
from skill_protocol import request_body


class NativeAlliance:
    REQUESTS = {protocol.INFO_REQUEST, protocol.JOIN_REQUEST, protocol.LEAVE_REQUEST,
                protocol.CHOOSE_REQUEST, protocol.STATUS_REQUEST, protocol.SET_CHOOSE_REQUEST,
                protocol.RECOMMEND_REQUEST, protocol.DIVINATION_REQUEST}

    def __init__(self, actor, role, social, emit, *, clock=time.time):
        self.actor, self.emit, self.clock = actor, emit, clock
        self.role, self.social = role, social

    def initial(self):
        return [protocol.build_choice()]

    def _info(self, alliance_id):
        return protocol.build_info(alliance_id, family_count=sum(
            family['alliance'] == alliance_id for family in self.social.families()))

    def handle_request(self, mid, inner):
        if mid not in self.REQUESTS:
            return None
        try:
            body = request_body(mid, inner)
            if int.from_bytes(inner[16:24], 'big') != self.actor:
                return []
            if mid in (protocol.RECOMMEND_REQUEST, protocol.DIVINATION_REQUEST):
                if body != b'\0':
                    raise ValueError('盟会测卦字段错误')
                alliance_id = self.social.divination(self.actor)
                if not alliance_id:
                    alliance_id = self.social.set_divination(self.actor, random.choice((5, 6)))
                self.emit('alliance_divination', actor=self.actor, mid=mid, alliance_id=alliance_id)
                return [protocol.build_divination(alliance_id, recommendation=mid == protocol.RECOMMEND_REQUEST)]
            if mid in (protocol.INFO_REQUEST, protocol.STATUS_REQUEST):
                if len(body) != 1:
                    raise ValueError('盟会查询字段长度错误')
                if mid == protocol.INFO_REQUEST and body[0] == 0:
                    membership = self.social.membership(self.actor)
                    if membership['alliance_id']:
                        return [self._info(membership['alliance_id'])]
                    return [self._info(5), self._info(6), protocol.build_choice()]
                packet = self._info(body[0]) if mid == protocol.INFO_REQUEST else protocol.build_status(body[0])
                self.emit('alliance_query', actor=self.actor, mid=mid, alliance_id=body[0])
                if mid == protocol.STATUS_REQUEST:
                    return [packet, build_system_chat('当前离线世界暂无盟会强弱统计。', server_time=int(self.clock()))]
                return [packet]
            if mid == protocol.CHOOSE_REQUEST:
                if len(body) != 4:
                    raise ValueError('盟会归属查询字段长度错误')
                return [protocol.build_choice()]
            if mid == protocol.SET_CHOOSE_REQUEST:
                if len(body) != 1 or body[0] not in (5, 6):
                    raise ValueError('盟会投票字段错误')
                packets = [protocol.build_choose_rejected(body[0])]
                text = '当前没有可参与的转盟投票，本次选择未生效。'
            elif mid == protocol.JOIN_REQUEST:
                if not body or body[0] not in (0, 1) or len(body) != (2 if body[0] == 0 else 1):
                    raise ValueError('加入盟会字段长度错误')
                alliance_id = body[1] if body[0] == 0 else self.social.divination(self.actor)
                try:
                    if body[0] == 1 and not alliance_id:
                        raise ValueError('请先完成测卦，再确认卦象。')
                    membership = self.social.join_alliance(self.actor, alliance_id)
                except (ValueError, OSError) as error:
                    self.emit('alliance_join_failed', actor=self.actor, alliance_id=alliance_id, reason=str(error))
                    packets = [protocol.build_join_result(body[0], alliance_id, result=-1)]
                    text = str(error) if isinstance(error, ValueError) else '盟会身份保存失败，本次加入未生效。'
                else:
                    self.emit('alliance_joined', actor=self.actor, join_type=body[0], alliance_id=membership['alliance_id'])
                    return [protocol.build_join_result(body[0], membership['alliance_id']),
                            build_system_chat('已加入盟会，现在可以创建或申请加入帮派。', server_time=int(self.clock()))]
            else:
                if len(body) != 4:
                    raise ValueError('退出盟会字段长度错误')
                packets = [protocol.build_leave_rejected()]
                text = ('当前暂未开放退出盟会。' if self.social.membership(self.actor)['alliance_id']
                        else '当前角色没有盟会，无需退出。')
            self.emit('alliance_operation_rejected', actor=self.actor, mid=mid, reason=text)
            return [*packets, build_system_chat(text, server_time=int(self.clock()))]
        except ValueError as error:
            self.emit('alliance_request_rejected', actor=self.actor, mid=mid, reason=str(error))
            return [build_system_chat(str(error), server_time=int(self.clock()))]
        except OSError as error:
            self.emit('alliance_save_failed', actor=self.actor, mid=mid, reason=str(error))
            return [build_system_chat('盟会存档读写失败，请重新打开面板。', server_time=int(self.clock()))]
