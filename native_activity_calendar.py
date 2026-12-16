"""原生日历提醒设置：按角色保存客户端提交的完整设置列表。"""
import json
import os
from pathlib import Path
import tempfile

import calendar_protocol as protocol
from native_inventory_store import atomic_replace, no_duplicate_keys

SCHEMA = 'tianya-offline-calendar-settings'
MAX_BYTES = 32768


class ActivityCalendar:
    def __init__(self, root, actor, emit, *, weekly=None, daily=None, force=None, activity=None, force_quick=None, renown=None, force_ordinary=None):
        self.actor = actor
        self.path = Path(root) / f'role_calendar_settings_{actor}.json'
        self.emit = emit
        self.weekly = weekly
        self.daily = daily
        self.force = force
        self.activity = activity
        self.force_quick = force_quick
        self.renown = renown
        self.force_ordinary = force_ordinary
        self.story = None
        self.settings = ()
        try:
            with self.path.open('rb') as stream:
                raw = stream.read(MAX_BYTES + 1)
        except FileNotFoundError:
            return
        if len(raw) > MAX_BYTES:
            raise ValueError('活动日历提醒存档超过大小限制')
        data = json.loads(raw, object_pairs_hook=no_duplicate_keys)
        if (type(data) is not dict or set(data) != {'schema', 'version', 'actor', 'settings'}
                or data['schema'] != SCHEMA or type(data['version']) is not int or data['version'] != 1
                or type(data['actor']) is not int or data['actor'] != actor):
            raise ValueError('活动日历提醒存档版本或角色不符')
        rows = data['settings']
        if (type(rows) is not list or len(rows) > 128
                or any(type(row) is not list or len(row) != 5
                       or any(type(value) is not int or not -2**31 <= value < 2**31 for value in row)
                       for row in rows)):
            raise ValueError('活动日历提醒存档字段不符')
        self.settings = tuple(tuple(row) for row in rows)

    def save(self, rows):
        # 原328B480..328B57B发送完整列表；不把一次设置误当单条增量。
        raw = json.dumps(dict(schema=SCHEMA, version=1, actor=self.actor, settings=rows),
                         ensure_ascii=False).encode('utf8')
        descriptor, name = tempfile.mkstemp(prefix=self.path.name + '.', suffix='.tmp', dir=self.path.parent)
        try:
            with os.fdopen(descriptor, 'wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            atomic_replace(name, self.path)
        finally:
            if os.path.exists(name):
                os.unlink(name)
        self.settings = rows

    def initial(self):
        from native_quick_events import projection
        from native_school_events import CHAPTERS, opening_packets
        event_packets = []
        if self.force_quick:
            state = self.force_quick.mall.store.state
            if state.quick_events:
                event_packets = projection(state)
            elif self.force_quick.role['career'] in CHAPTERS:
                event_packets = opening_packets(state, self.force_quick.role['career'])
        return [*self.daily.initial(), *self.weekly.initial(), *(self.force.initial() if self.force else ()),
                *(self.activity.initial() if self.activity else ()), *(self.force_quick.initial() if self.force_quick else ()),
                *(self.renown.initial() if self.renown else ()),*event_packets]

    @property
    def collectors(self):
        story = self.story.collectors if self.story else ()
        sailing = self.force_quick.sailing.collectors.values() if self.force_quick else ()
        return (*story, *sailing)

    def poll_replies(self):
        return [*self.daily.poll_replies(), *self.weekly.poll_replies(), *(self.force.poll_replies() if self.force else ()),
                *(self.activity.poll_replies() if self.activity else ()), *(self.force_quick.poll_replies() if self.force_quick else ()),
                *(self.renown.poll_replies() if self.renown else ()),
                *(self.force_ordinary.poll_replies() if self.force_ordinary else ()), *(self.story.poll() if self.story else ()),
                *(self.force_quick.sailing.poll() if self.force_quick else ()),
                *(self.force_quick.sailing.poll_atlas() if self.force_quick else ())]

    def handle_request(self, mid, inner):
        if self.story:
            result = self.story.handle(mid, inner)
            if result is not None:
                return result
        if self.force_ordinary is not None:
            result = self.force_ordinary.handle_request(mid, inner)
            if result is not None:
                return result
        if self.force_quick is not None:
            if mid == 0x3E80:
                result = self.force_quick.sailing.use_chart(inner)
                if result is not None:
                    return result
            result = self.force_quick.sailing.handle(mid, inner)
            if result is not None:
                return result
            result = self.force_quick.handle_request(mid, inner)
            if result is not None:
                return result
        if self.daily is not None:
            previous_weekly = self.daily.mall.store.state.weekly_calendar
            result = self.daily.handle_request(mid, inner)
            if result is not None:
                if self.weekly is not None and previous_weekly != self.daily.mall.store.state.weekly_calendar:
                    result.extend(self.weekly.packets(self.daily.mall.store.state.weekly_calendar))
                return result
        if self.weekly is not None:
            result = self.weekly.handle_request(mid, inner)
            if result is not None:
                return result
        if mid not in protocol.REQUEST_IDS:
            return None
        try:
            _, rows = protocol.decode_request(inner, self.actor)
        except ValueError as error:
            self.emit('calendar_request_rejected', actor=self.actor, mid=mid, reason=str(error))
            return []
        if mid == protocol.GET_SETTINGS_REQ:
            return [protocol.build_settings(self.settings)]
        if mid == protocol.INFO_REQ:
            return [protocol.build_info([])]
        if mid == protocol.QUERY_TIME_REQ:
            return [protocol.build_times([])]
        if mid == protocol.SET_TIME_REQ:
            # 当前离线角色尚无帮派/全帮活动调度，不能把请求保存成已设置成功。
            from native_system_chat import build_system_chat
            import time
            return [protocol.build_set_time(-120008),
                    build_system_chat('当前尚无离线帮派活动，不能设置全帮活动时间。', server_time=int(time.time()))]
        try:
            self.save(rows)
        except OSError as error:
            self.emit('calendar_settings_save_failed', actor=self.actor, reason=str(error))
            return [protocol.build_settings(self.settings, setting=True, error=-1)]
        self.emit('calendar_settings_saved', actor=self.actor, count=len(rows))
        return [protocol.build_settings(self.settings, setting=True)]

    def observe_movement(self, movement):
        if self.story and movement.moving:
            self.story.meditation = None
        packets = self.force_ordinary.observe_movement(movement) if self.force_ordinary else []
        if self.force_quick and movement.sampled:
            packets.extend(self.force_quick.sailing.poll())
        return packets

    def observe_casts(self, packets):
        return self.force_ordinary.observe_casts(packets) if self.force_ordinary else []
