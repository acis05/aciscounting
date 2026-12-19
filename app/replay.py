"""Deterministic planning for chronological recalculation.

Items connect inventory documents across warehouses (moving average is per item).
A multi-item document can introduce another affected item for subsequent documents.
No data is changed by this planner.
"""
from typing import NamedTuple

class ReplayNode(NamedTuple):
    id: int
    date: str
    items: frozenset
    source_id: int = 0

def plan_replay(nodes, affected_items, changed_id):
    affected = set(affected_items) - {0}
    sources = {changed_id}
    result = []
    for node in sorted(nodes, key=lambda n: (n.date, n.id)):
        if affected.intersection(node.items) or (node.source_id and node.source_id in sources):
            result.append(node.id)
            affected.update(node.items - {0})
            sources.add(node.id)
    return result
