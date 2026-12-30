"""进入角色及已提交名望变化主动同步；不伪造排名或余额查询请求。"""
from renown_protocol import build_sync


class Renown:
    def __init__(self, mall):
        self.mall = mall
        self.sent = None

    def initial(self):
        data = self.mall.store.state.renown
        packet = build_sync(data)
        self.sent = dict(data)
        return [packet]

    def poll_replies(self):
        if self.mall.store.state.renown == self.sent:
            return []
        return self.initial()
