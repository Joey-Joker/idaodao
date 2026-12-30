"""Read-only selection-room view of the same authoritative wardrobe store."""
import threading
from pathlib import Path
from functools import lru_cache
from native_purchase_store import PurchaseStore

ORIGINAL_ACTOR=0x10000034fa031
_APPEARANCE_CACHE={}
_APPEARANCE_LOCK=threading.Lock()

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
    try:
        st=path.stat()
    except FileNotFoundError:
        return None
    if policies is None:
        from native_purchase_store import _FAMILY_JOURNAL, disk_write_seq
        has_journal=(path.parent/_FAMILY_JOURNAL).exists()
        sig=(st.st_mtime_ns,st.st_size,disk_write_seq(path))
        key=(str(path),role['actor_id'])
        if not has_journal:
            with _APPEARANCE_LOCK:
                hit=_APPEARANCE_CACHE.get(key)
            if hit is not None and hit[0]==sig:
                return hit[1]
        store=PurchaseStore(path,role['actor_id'],item_policies())
        if not (path.parent/_FAMILY_JOURNAL).exists():
            try:
                st2=path.stat()
                sig2=(st2.st_mtime_ns,st2.st_size,disk_write_seq(path))
            except OSError:
                sig2=sig
            with _APPEARANCE_LOCK:
                if len(_APPEARANCE_CACHE)>64:_APPEARANCE_CACHE.clear()
                _APPEARANCE_CACHE[key]=(sig2,store.state)
        return store.state
    store=PurchaseStore(path,role['actor_id'],policies)
    return store.state
