"""按本地角色存档回答已接入界面的姓名查询。"""
from pathlib import Path

from native_role_store import load_roles
from native_social import role_fields
import social_actor_protocol as protocol


class NativeSocialNames:
    def __init__(self, actor, role, root, emit):
        self.actor, self.role, self.root, self.emit = actor, role, Path(root), emit

    def handle_request(self, mid, inner):
        if mid != protocol.QUERY_REQ:
            return None
        try:
            query = protocol.decode_request(inner, self.actor)
            roles = {role['actor_id']: role for role in load_roles(self.root / 'offline_roles.json') or []}
            roles[self.actor] = self.role
            found = [dict(roles[actor], **role_fields(self.root, roles[actor]))
                     for actor in query['actors'] if actor in roles]
            packet = protocol.build_result(found, query['callback'])
        except (ValueError, OSError) as error:
            self.emit('social_names_rejected', actor=self.actor, reason=str(error))
            return []
        self.emit('social_names_reply', actor=self.actor, requested=len(query['actors']), returned=len(found))
        return [packet]
