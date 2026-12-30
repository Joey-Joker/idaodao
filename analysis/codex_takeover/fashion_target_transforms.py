"""变茶茶与来蹭蹭由施放者授予，退出技能属于姿态持有者。"""

TRANSFORMS = {
    20201514: (401815, 20201515),
    20201516: (401816, 20201517),
}
BUFF_ROOTS = {buff: root for root, (buff, _) in TRANSFORMS.items()}
STATUSES = ((54, 1),)


def owns_transform(row):
    root = BUFF_ROOTS.get(row['id'])
    return (root is not None and row['native']
            and row.get('literal_book_source') == row.get('literal_book_anchor') == root)
