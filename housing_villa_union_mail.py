"""预共建退出通知与关系变更共用一次世界账本提交。"""
import housing_villa_auction as auction


MAIL_PREFIX = auction.MAIL_PREFIX | (1 << 47)


def validate(inbox, epoch):
    from native_purchase_store import PurchaseError, integer

    if type(inbox) is not dict:
        raise PurchaseError('预共建通知账本无效')
    for key, record in inbox.items():
        if (type(key) is not str or not key.isascii() or not key.isdecimal()
                or str(int(key)) != key or type(record) is not dict
                or record.keys() not in ({'actor', 'departed', 'name', 'dissolved', 'sent', 'read_at'},
                                         {'actor', 'departed', 'name', 'dissolved', 'sent', 'read_at', 'kind'})):
            raise PurchaseError('预共建通知记录无效')
        integer(int(key), MAIL_PREFIX + 1, MAIL_PREFIX + len(inbox), '预共建通知编号')
        integer(record['actor'], 1, 2**64-1, '预共建通知收件人')
        integer(record['departed'], 1, 2**64-1, '预共建退出成员')
        integer(record.get('kind', 0), 0, 1, '共建通知类型')
        if record['actor'] == record['departed'] or type(record['dissolved']) is not bool:
            raise PurchaseError('预共建退出通知对象无效')
        name = record['name']
        if type(name) is not str or not name or '\0' in name:
            raise PurchaseError('预共建退出成员名称无效')
        try:
            size = len(name.encode('utf8'))
        except UnicodeEncodeError as error:
            raise PurchaseError('预共建退出成员名称编码无效') from error
        if size > 31:
            raise PurchaseError('预共建退出成员名称超长')
        sent = integer(record['sent'], epoch, auction.MAX_TIME, '预共建通知时间')
        integer(record['read_at'], sent if record['read_at'] else 0, auction.MAX_TIME, '预共建通知阅读时间')


def stage(state, members, departed, name, now, *, dissolved, kind=0):
    inbox = state.setdefault('union_mail', {})
    for actor in members:
        if actor != departed:
            key = str(MAIL_PREFIX + len(inbox) + 1)
            inbox[key] = dict(actor=actor, departed=departed, name=name, dissolved=dissolved, sent=now, read_at=0)
            if kind:
                inbox[key]['kind'] = kind


def rows(store):
    state = auction.world_state(store)
    for key, record in (state['union_mail'].items() if state else ()):
        if record['actor'] == store.actor:
            title = '邻里共建' if record.get('kind', 0) else '预共建'
            suffix = f'{title}关系已解除。' if record['dissolved'] else f'其余成员的{title}关系保留。'
            yield dict(id=int(key), sender='工部承议郎', title=title + '成员退出通知',
                       text=f"少侠{record['name']}已退出{title}关系。{suffix}", sent=record['sent'],
                       read_at=record['read_at'], expires=auction.MAX_TIME, claimed=True, attachments=(),
                       villa_union_notice=True)


def read(mailbox, row, now):
    import family_drunk_mail_protocol as wire
    from native_purchase_store import PurchaseError, _replace_purchase_bytes, purchase_save_guard, transaction_lock

    store = mailbox.store
    with transaction_lock(store), purchase_save_guard:
        state = auction.world_state(store)
        record = state['union_mail'][str(row['id'])]
        if record['actor'] != store.actor:
            raise PurchaseError('预共建通知不属于当前角色')
        if not record['read_at']:
            record['read_at'] = max(now, record['sent'])
            _replace_purchase_bytes(store.path.parent / auction.WORLD_FILE, auction.encode_world(state))
        return [wire.read_mail(store.actor, mailbox.role['name'], dict(row, read_at=record['read_at']))]
