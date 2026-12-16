"""师妹转职时只移动超过目标门派上限的武艺，转回时撤销当时的移动。"""
from native_child_catalog import TRAINING_ATTRIBUTES, training_cap


def validate_training(records):
    from child_state import MAX_CHILDREN

    if type(records) is not list or not 1 <= len(records) <= MAX_CHILDREN:
        raise ValueError('师妹转职记录数量无效。')
    seen = set()
    for row in records:
        if (type(row) is not list or len(row) != 1 + len(TRAINING_ATTRIBUTES)
                or any(type(n) is not int for n in row) or not 0 < row[0] < 2**64
                or row[0] in seen or sum(row[1:]) or not any(row[1:])
                or any(abs(n) >= 2**31 for n in row[1:])):
            raise ValueError('师妹武艺转移记录无效。')
        seen.add(row[0])


def _distribute(values, amount, space):
    # 整点按比例分摊，余点按小数余数从大到小补足，同余数沿用原属性顺序。
    total = sum(space)
    if amount > total:
        raise ValueError('师妹武艺总点数超过目标门派上限，无法无损转职。')
    fractions = []
    for slot, weight in enumerate(space):
        added, residue = divmod(amount * weight, total)
        values[slot] += added
        fractions.append(residue)
    for slot in sorted(range(len(space)), key=fractions.__getitem__, reverse=True)[:sum(fractions)//total]:
        values[slot] += 1


def prepare_training(children, source, target, *, undo=()):
    shifts = {rid: delta for rid, *delta in undo}
    records = []
    slots = range(len(TRAINING_ATTRIBUTES))
    for child in children:
        before = child['prime'][:len(slots)]
        values = before.copy()
        if child['rid'] in shifts:
            values = [v+d for v,d in zip(values,shifts[child['rid']],strict=True)]
            if min(values) < 0:
                raise ValueError('师妹武艺与原转职记录不符，无法还原。')
        caps = [training_cap(target,child,1,i) for i in slots]
        values = [min(values[i],caps[i]) for i in slots]
        excess = sum(before) - sum(values)
        if excess:
            room = [caps[i] - values[i] for i in slots]
            gains = [min(room[i],max(0,caps[i]-training_cap(source,child,1,i))) for i in slots]
            if excess <= sum(gains):
                _distribute(values,excess,gains)
            else:
                # 期间新练的点数可能已占用原本能容纳溢出的属性。
                values = [values[i]+gains[i] for i in slots]
                _distribute(values,excess-sum(gains),[room[i]-gains[i] for i in slots])
        if before != values:
            child['prime'][:len(slots)] = values
            records.append([child['rid'], *(before[i]-values[i] for i in slots)])
    return records
