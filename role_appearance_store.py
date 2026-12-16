"""Read-only selection-room view of the same authoritative wardrobe store."""
from pathlib import Path
from functools import lru_cache
from native_purchase_store import PurchaseStore

ORIGINAL_ACTOR=0x10000034fa031

@lru_cache(maxsize=1)
def item_policies():
    from native_mall_catalog import MallCatalog
    return MallCatalog().policies

def store_path(root,actor):
    if type(actor) is not int or not 0<actor<2**64:raise ValueError('Invalid appearance actor')
    root=Path(root)
    # Same paths as Items.save_path followed by Mall's .mall.json suffix.
    return root/('offline_inventory.mall.json' if actor==ORIGINAL_ACTOR else f'role_inventory_{actor}.mall.json')

def load_state(root,role,*,policies=None):
    """Never instantiate Mall/Fashion or create defaults while listing roles.

    PurchaseStore validates ownership/schema and migrates older state in memory
    only. No commit occurs here. Re-read on every list so a newly saved outfit
    is visible without copying it into the identity/model save.
    """
    path=store_path(root,role['actor_id'])
    if not path.exists():return None
    store=PurchaseStore(path,role['actor_id'],item_policies() if policies is None else policies)
    return store.state
