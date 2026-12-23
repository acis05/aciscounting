"""Tenant/role regression, run with requirements.txt and httpx."""
import uuid
import unittest
import test_transactions as fixture
from test_transactions import TestClient, app, Session, Document
from app.main import Company
from test_access_integration import AccessIntegrationTests

class UISearchIntegrationTests(unittest.TestCase):
    setUp=fixture.TransactionsTests.setUp
    save=fixture.TransactionsTests.save
    assert_recorded=fixture.TransactionsTests.assert_recorded
    add_sales=AccessIntegrationTests.add_sales
    save_rules=AccessIntegrationTests.save_rules

    def test_number_search_respects_company_role_and_literal_percent(self):
        journal=self.save('journal','UI-FIND-JU',{'account[]':['6000','1000'],'debit[]':['50','0'],'credit[]':['0','50'],'line_party_id[]':['0','0']})
        self.save('cash_in','UI-FIND-KM',{'cash_bank_account':'1000','counter_account[]':'4000','counter_amount[]':'10000'})
        with Session.begin() as s:
            other=Company(name='Other tenant');s.add(other);s.flush()
            s.add(Document(company_id=other.id,kind='journal',status='posted',number='UI-FIND-OTHER',date='2026-12-19',payload='{}'))
        data=self.client.get('/ui/search',params={'q':'ui-find'}).json()['results']
        self.assertEqual({r['label'] for r in data},{'UI-FIND-JU','UI-FIND-KM'})
        self.assertEqual(self.client.get('/ui/search',params={'q':'%%'}).json()['results'],[])
        member,_=self.add_sales()
        self.save_rules(**{'documents/journal_view':'1'})
        data=member.get('/ui/search',params={'q':'ui-find'}).json()['results']
        self.assertEqual([r['label'] for r in data],['UI-FIND-JU'])
        self.assertEqual(data[0]['url'],f'/documents/journal?view=list#doc-{journal}')
        with TestClient(app) as guest:
            self.assertNotEqual(guest.get('/ui/search',params={'q':'ui-find'},follow_redirects=False).status_code,200)

if __name__=='__main__':unittest.main()
