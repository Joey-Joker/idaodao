"""不朽的原变身状态和临时动作。"""

ROOT = 20201473
RELEASE = 20201474
SPREAD = 20201477
FORMS = frozenset((401744, 401745, 401746))
APPEARANCE = 401747
BUFFS = FORMS | {APPEARANCE}
DURATION_MS = 30000
STATUSES = ((54, 1),)


def owns_buff(row):
    return (row['id'] in BUFFS and row['native']
            and row.get('literal_book_anchor') == ROOT
            and row.get('literal_book_source') in (ROOT, SPREAD))


def active_form(state, actor, now):
    return any(row['id'] in FORMS and owns_buff(row) and row['until'] > now
               for row in state['buffs'].get(str(actor), {}).values())


def target_context(snapshot):
    return dict(target=snapshot.lease.actor, owned_duet_target=dict(
        gender=snapshot.profile['_role_gender'],
        battle=snapshot.context['native_status']['battle']['value']))
