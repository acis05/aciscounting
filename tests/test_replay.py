import unittest
from app.replay import ReplayNode, plan_replay

class ReplayPlanTests(unittest.TestCase):
    def node(self, id, day, items, source=0):
        return ReplayNode(id, '2026-12-'+str(day).zfill(2), frozenset(items), source)

    def test_unrelated_and_earlier_items_stay_untouched(self):
        nodes=[self.node(5,6,{3}),self.node(2,3,{2}),self.node(4,5,{1,2}),self.node(6,7,{2})]
        self.assertEqual(plan_replay(nodes,{1},1),[4,6])

    def test_same_date_id_order(self):
        nodes=[self.node(9,3,{1}),self.node(3,3,{1,2}),self.node(5,3,{2})]
        self.assertEqual(plan_replay(nodes,{1},1),[3,5,9])

    def test_linked_return_without_item_overlap(self):
        nodes=[self.node(3,3,{8},1),self.node(4,4,{8}),self.node(5,5,{9})]
        self.assertEqual(plan_replay(nodes,{2},1),[3,4])

    def test_empty_or_invalid_item_id_not_connected(self):
        self.assertEqual(plan_replay([self.node(3,1,{0})],{0},1),[])
