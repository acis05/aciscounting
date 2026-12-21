import unittest,sqlite3
from app.contacts import contact_phone, wa_link, contact_matches, USER_WHATSAPP_COLUMN_SQLITE

class ContactsTests(unittest.TestCase):
    def test_registration_formats_and_link(self):
        for value in ('0812 3456-7890','6281234567890','+62 812-3456-7890'):
            self.assertEqual(contact_phone(value),'+6281234567890')
            self.assertEqual(wa_link(value),'https://wa.me/6281234567890')
        for value in ('','123','<script>bad</script>','+00000000000000',None):
            self.assertEqual(contact_phone(value),'')
            self.assertEqual(wa_link(value),'')
    def test_search_contact(self):
        data=('Dina Test','dina@example.com','PT Usaha Contoh','+6281234567890')
        for q in ('','DINA','EXAMPLE.COM','usaha','0812','0812 3456','+62 812','6281234','7890'):
            self.assertTrue(contact_matches(q,*data),q)
        for q in ('tidak ada','0856','0812abc','++','081234567890999'):
            self.assertFalse(contact_matches(q,*data),q)
    def test_additive_migration_sql(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT NOT NULL, password TEXT NOT NULL)')
        db.execute("INSERT INTO users VALUES (1,'old@example.com','hash-old')")
        db.execute(USER_WHATSAPP_COLUMN_SQLITE)
        self.assertEqual(db.execute('SELECT id,email,password,whatsapp FROM users').fetchone(),(1,'old@example.com','hash-old',''))
        db.execute("INSERT INTO users (id,email,password) VALUES (2,'team@example.com','hash-team')")
        self.assertEqual(db.execute('SELECT whatsapp FROM users WHERE id=2').fetchone(),('',))
    def test_missing_contact(self):
        self.assertTrue(contact_matches('PT Lama','Nama','lama@example.com','PT Lama',''))
        self.assertFalse(contact_matches('0812','Nama','lama@example.com','PT Lama',''))

if __name__=='__main__':unittest.main()
