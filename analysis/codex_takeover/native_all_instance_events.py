"""Exact original exit-control bindings for65 private maps; no stage guesses."""
from functools import lru_cache
from all_dungeon_entry_catalog import AllDungeonEntryCatalog

EXIT_ONLY=11611
@lru_cache(maxsize=1)
def bindings():
    catalog=AllDungeonEntryCatalog();result=catalog.exit_logic_map()
    if len(result)!=64 or EXIT_ONLY in result or len(catalog.data['entries'])!=65:raise ValueError('All-dungeon exit bindings changed')
    result[EXIT_ONLY]=None
    from heart_sword_content import panel
    for route in panel()[1].values():
        result[route['target']['map_id']]=route['logic_id']
    return result

def logic_id(map_id):
    if type(map_id)is not int or map_id not in bindings():raise ValueError('Unverified dungeon exit map')
    return bindings()[map_id]
