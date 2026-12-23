import unittest
from datetime import date
from app.permissions import (
    APP_VERSION, PRO_PRICE_IDR, PRO_PRICE_LABEL, MODULES, ACTIONS, ROLES, doc_module, is_allowed,
    role_matrix, matrix_from_form, subscription_info,
)

class PermissionTests(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len(MODULES),45)
        self.assertEqual(len(ACTIONS),4)
        self.assertTrue(all(len(k)<=40 for k in MODULES))
        self.assertEqual(MODULES['documents/journal'][2],('view','create','edit','delete'))
        self.assertEqual(MODULES['masters/customer'][2],('view','create','edit','delete'))
        self.assertEqual(MODULES['reports/profit'][2],('view',))

    def test_per_module_independent_crud(self):
        stored={('documents/sale','view'):True,('documents/sale','create'):True,
                ('documents/sale','edit'):False,('documents/sale','delete'):False,
                ('documents/purchase','view'):False,('documents/sale','post'):False}
        self.assertTrue(is_allowed('sales',stored,'documents/sale','create'))
        self.assertFalse(is_allowed('sales',stored,'documents/sale','edit'))
        self.assertFalse(is_allowed('sales',stored,'documents/sale','delete'))
        self.assertFalse(is_allowed('sales',stored,'documents/sale','post'))
        self.assertFalse(is_allowed('sales',stored,'documents/purchase','view'))
        self.assertFalse(is_allowed('sales',stored,'documents/purchase','create'))

    def test_view_denial_overrides_any_action(self):
        stored={('documents/journal','view'):False,('documents/journal','create'):True,
                ('documents/journal','post'):True}
        for action in ACTIONS:
            self.assertFalse(is_allowed('admin',stored,'documents/journal',action))

    def test_legacy_compatibility_and_new_override(self):
        legacy={('masters','read'):True,('masters','write'):False,('documents','read'):True,
                ('documents','write'):True,('documents','post'):False}
        self.assertTrue(is_allowed('admin',legacy,'masters/item','view'))
        self.assertFalse(is_allowed('admin',legacy,'masters/item','edit'))
        self.assertTrue(is_allowed('admin',legacy,'documents/sale','create'))
        self.assertFalse(is_allowed('admin',legacy,'documents/sale','post'))
        self.assertTrue(is_allowed('admin',legacy,'documents/sale','delete'))
        legacy[('masters/item','edit')]=True
        self.assertTrue(is_allowed('admin',legacy,'masters/item','edit'))
        self.assertFalse(is_allowed('admin',legacy,'masters/customer','edit'))

    def test_default_effective_matrix(self):
        self.assertTrue(role_matrix('admin',{})[('documents/journal','create')])
        self.assertNotIn(('documents/journal','post'),role_matrix('admin',{}))
        self.assertFalse(role_matrix('viewer',{})[('documents/journal','create')])
        self.assertTrue(role_matrix('viewer',{})[('documents/journal','view')])
        self.assertFalse(role_matrix('viewer',{})[('audit-trail','view')])

    def test_legacy_aliases(self):
        stored={('documents/cash_in','view'):False,('documents/cash_out','view'):True}
        self.assertEqual(doc_module('bank_in'),'documents/cash_in')
        self.assertFalse(is_allowed('admin',stored,'documents/bank_in','view'))
        self.assertTrue(is_allowed('admin',stored,'documents/bank_out','view'))

    def test_owner_and_fixed_permissions(self):
        for module,(_,_,actions) in MODULES.items():
            for action in actions:self.assertTrue(is_allowed('owner',{(module,action):False},module,action))
        self.assertTrue(is_allowed('owner',{},'access','edit'))
        self.assertFalse(is_allowed('admin',{('access','manage'):True,('access','edit'):True},'access','edit'))
        self.assertTrue(is_allowed('admin',{('access','manage'):True},'access','view'))
        for role in ROLES:
            self.assertTrue(is_allowed(role,{('settings/plan','view'):False},'settings/plan','view'))
            self.assertFalse(is_allowed(role,{},'reports/balance','delete'))

    def test_matrix_save_whitelists_actions(self):
        f={'documents/sale_view':'1','documents/sale_edit':'1','documents/purchase_create':'1',
           'reports/balance_delete':'1','access_edit':'1','settings/plan_view':'0','unknown_create':'1'}
        matrix=matrix_from_form(f)
        self.assertTrue(matrix[('documents/sale','view')])
        self.assertTrue(matrix[('documents/sale','edit')])
        self.assertFalse(matrix[('documents/sale','delete')])
        self.assertFalse(matrix[('documents/purchase','create')])
        self.assertNotIn(('reports/balance','delete'),matrix)
        self.assertNotIn(('access','edit'),matrix)
        self.assertNotIn(('settings/plan','view'),matrix)

    def test_plan_expiry_inclusive(self):
        today=date(2026,12,19)
        same=subscription_info('pro','2026-12-19',today)
        self.assertEqual((same['plan'],same['status'],same['days_left'],same['expires']),('PRO','active',1,'19/12/2026'))
        expired=subscription_info('pro','2026-12-18',today)
        self.assertEqual((expired['plan'],expired['status'],expired['days_left'],expired['expires']),('FREE','expired',0,'18/12/2026'))
        free=subscription_info('free','',today)
        self.assertEqual((free['plan'],free['status'],free['expires']),('FREE','free',None))
        invalid=subscription_info('pro','invalid',today)
        self.assertEqual(invalid['plan'],'FREE')
        self.assertEqual(invalid['version'],APP_VERSION)
        self.assertEqual(PRO_PRICE_IDR,388000)
        self.assertEqual(PRO_PRICE_LABEL,'Rp388.000')

if __name__=='__main__':
    unittest.main()
