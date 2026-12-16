"""羽林宫多Store完整草稿writer；不负责确认ticket、准入或场景激活。

commit([(store, before_state, draft), ...])要求before_state仍为source.state，
draft为分离草稿。锁内复核同根、规范路径、唯一actor、磁盘CAS及社会版本。
复用family journal格式及恢复器；journal原子替换是唯一共同提交点，后续
逐文件替换只是完成已提交事务。正常返回None。FamilySavePending表示已经
提交，不得退款或重新扣费；下次Store读取会恢复完整after-image。

仅source发布完整草稿；其他同路径live Store保留状态和旧digest，并提升
social_revision使旧草稿失效，不能把旧travel/powers写回。调用方仍须在同一
purchase_save_guard内完成业务复核/构造草稿；此writer不提供跨进程文件锁。
before_journal在全部序列化成功后、共同journal替换前复核域围栏/截止；
回调不得修改Store或草稿，拒绝时不写盘、不发布。
"""
from base64 import b64encode
from copy import deepcopy
import json

import native_purchase_store as saves
from role_appearance_store import store_path


def commit(proposals, *, before_journal=None):
    proposals = tuple(proposals)
    if not 1 <= len(proposals) <= saves.MAX_ROLES:
        raise ValueError('羽林宫事务角色数超出family journal容量')
    with saves.purchase_save_guard:
        root = proposals[0][0].path.resolve().parent
        actors = set()
        for store, before, draft in proposals:
            path = store.path.resolve()
            if path.parent != root or path != store_path(root, store.actor).resolve():
                raise ValueError('羽林宫事务需要同根规范角色存档路径')
            if store.actor in actors:
                raise ValueError('羽林宫事务角色不能重复')
            actors.add(store.actor)
            if store.state is not before or draft is before:
                raise ValueError('羽林宫事务source已改变或草稿未分离')
            if (before._social_revision != store.social_revision
                    or draft._social_revision != store.social_revision):
                raise ValueError('羽林宫事务source社会版本已改变')
            if store.persisted_sha256 is None:
                raise ValueError('羽林宫事务需要已持久保存的角色')
        saves._recover_family_save(root)
        rows = []
        updates = []
        from achievement_events import record_changes
        for store, before, draft in proposals:
            store.assert_current_save()
            state = deepcopy(draft)
            record_changes(before, state, store)
            data = store._serialize(state)
            after = saves._save_digest(data)
            rows.append([store.actor, store.persisted_sha256, after,
                         b64encode(data).decode('ascii')])
            peers = tuple(saves._live_stores[store.path.resolve()])
            updates.append((store, state, after, peers))
        journal = root / saves._FAMILY_JOURNAL
        if before_journal is not None:
            before_journal()
        saves._replace_purchase_bytes(
            journal, json.dumps(rows, separators=(',', ':')).encode('ascii'))
        # 此后不能回滚资源；完整after-image已由现有恢复器接管。
        for source, state, after, peers in updates:
            for peer in peers:
                peer.social_revision += 1
            state._social_revision = source.social_revision
            source.state = state
            source.persisted_sha256 = after
        saves._finish_family_save(journal, rows)
