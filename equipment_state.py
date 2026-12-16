"""The native active physical equipment page (1 PVE, 8 PVP)."""
def active_container(progress):
    if type(progress) is not dict or set(progress)-{'active_container'}:raise ValueError('Invalid equipment page state')
    selected=progress.get('active_container',1)
    if type(selected) is not int or selected not in (1,8):raise ValueError('Invalid active equipment page')
    return selected

def select(progress,selected):
    active_container(progress)
    if type(selected) is not int or selected not in (1,8):raise ValueError('Invalid requested equipment page')
    return {'active_container':selected}
