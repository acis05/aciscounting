"""HTTP registration & admin contact tests; uses isolated SQLite and fake contacts."""
import unittest,uuid,os,re,sqlite3,tempfile,subprocess,sys
from pathlib import Path
from unittest.mock import patch
from test_transactions import TestClient,app,Session,Company
from app.main import User

class ContactsIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app);self.client.__enter__();self.addCleanup(self.client.__exit__,None,None,None)
        self.fields={'name':'PIC Uji','email':uuid.uuid4().hex+'@example.com','password':'TestPassword2026','company':'PT Uji '+uuid.uuid4().hex}
    def admin(self):
        env=patch.dict(os.environ,{'ADMIN_EMAIL':'admin@example.com','ADMIN_PASSWORD':'AdminPassword!2026'})
        env.start();self.addCleanup(env.stop)
        client=TestClient(app);client.__enter__();self.addCleanup(client.__exit__,None,None,None)
        token=re.search(r'name="csrf" value="([^"]+)"',client.get('/platform-admin/login').text).group(1)
        self.assertEqual(client.post('/platform-admin/login',headers={'Origin':'https://app.aciscounting.id','X-Forwarded-Proto':'http','X-Forwarded-Host':'internal.railway'},data={'email':'admin@example.com','password':'AdminPassword!2026','csrf':token},follow_redirects=False).status_code,303)
        return client
    def test_required_whatsapp_and_admin_access(self):
        self.assertIn('name="whatsapp"',self.client.get('/register').text)
        self.assertNotIn('name="whatsapp"',self.client.get('/login').text)
        for bad in ('','123','abc'):
            response=self.client.post('/register',data={**self.fields,'whatsapp':bad},follow_redirects=False)
            self.assertEqual(response.status_code,400,response.text)
            self.assertIn('Isi nomor WhatsApp yang valid',response.text)
            self.assertNotIn(self.fields['password'],response.text)
        with Session() as s:
            self.assertIsNone(s.query(User).filter_by(email=self.fields['email']).first())
            self.assertIsNone(s.query(Company).filter_by(name=self.fields['company']).first())
        r=self.client.post('/register',data={**self.fields,'whatsapp':'0812 3456-7890'},follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)
        with Session() as s:
            u=s.query(User).filter_by(email=self.fields['email']).one();uid=u.id
            self.assertEqual(u.whatsapp,'+6281234567890')
            self.assertEqual(s.get(Company,u.company_id).plan,'free')
        denied=self.client.get('/platform-admin/contacts',follow_redirects=False)
        self.assertEqual(denied.status_code,303)
        self.assertEqual(denied.headers['location'],'/platform-admin/login?expired=1')
        self.assertEqual(self.client.post(f'/platform-admin/user/{uid}/whatsapp',data={'csrf':'x','whatsapp':'081299999999'}).status_code,403)
        self.assertIn('value="+6281234567890"',self.client.get('/settings/upgrade').text)
        admin=self.admin()
        r=admin.get('/platform-admin');self.assertIn('Kontak Pendaftar',r.text);self.assertIn('+6281234567890',r.text)
        r=admin.get('/platform-admin/contacts',params={'q':self.fields['company'],'status':'filled'})
        self.assertEqual(r.status_code,200);self.assertIn(self.fields['email'],r.text);self.assertIn('https://wa.me/6281234567890',r.text)
        self.assertIn('no-store',r.headers['Cache-Control'])
        token=re.search(r'name="csrf" value="([^"]+)"',r.text).group(1)
        path=f'/platform-admin/user/{uid}/whatsapp'
        self.assertEqual(admin.post(path,data={'csrf':'bad','whatsapp':'081299999999'},follow_redirects=False).status_code,403)
        self.assertEqual(admin.post(path,data={'csrf':token,'whatsapp':'x'},follow_redirects=False).status_code,303)
        with Session() as s:self.assertEqual(s.get(User,uid).whatsapp,'+6281234567890')
        self.assertEqual(admin.post(path,data={'csrf':token,'whatsapp':'081299999999'},follow_redirects=False).status_code,303)
        with Session() as s:self.assertEqual(s.get(User,uid).whatsapp,'+6281299999999')
        self.assertIn(self.fields['email'],admin.get('/platform-admin/contacts',params={'q':'081299999999'}).text)
        self.assertNotIn(self.fields['email'],admin.get('/platform-admin/contacts',params={'q':self.fields['company'],'status':'missing'}).text)
    def test_legacy_blank_and_admin_fill(self):
        self.assertEqual(self.client.post('/register',data={**self.fields,'whatsapp':'081234567890'},follow_redirects=False).status_code,303)
        with Session.begin() as s:
            u=s.query(User).filter_by(email=self.fields['email']).one();uid=u.id;u.whatsapp=''
        self.assertEqual(self.client.get('/settings/plan').status_code,200)
        admin=self.admin()
        r=admin.get('/platform-admin/contacts',params={'q':self.fields['company'],'status':'missing'})
        self.assertIn(self.fields['email'],r.text);self.assertIn('Belum diisi',r.text)
        csrf=re.search(r'name="csrf" value="([^"]+)"',r.text).group(1)
        self.assertEqual(admin.post(f'/platform-admin/user/{uid}/whatsapp',data={'csrf':csrf,'whatsapp':'081234567890'},follow_redirects=False).status_code,303)
        with Session() as s:self.assertEqual(s.get(User,uid).whatsapp,'+6281234567890')
    def test_legacy_sqlite_migration_preserves_data(self):
        # Simulate an old users table. Import application twice in isolated DB.
        with tempfile.TemporaryDirectory() as td:
            db=Path(td)/'legacy.db'
            with sqlite3.connect(db) as conn:
                conn.execute('CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(200) NOT NULL UNIQUE, name VARCHAR(120), password VARCHAR(300), company_id INTEGER, suspended BOOLEAN DEFAULT FALSE, must_change_password BOOLEAN DEFAULT FALSE)')
                conn.execute("INSERT INTO users (id,email,name,password,company_id) VALUES (1,'old@example.com','Lama','old-hash',1)")
            env={**os.environ,'DATABASE_URL':'sqlite:///'+str(db)}
            for _ in range(2):
                subprocess.run([sys.executable,'-c','import app.main'],env=env,cwd=Path(__file__).resolve().parents[1],check=True,capture_output=True)
            with sqlite3.connect(db) as conn:
                self.assertEqual(conn.execute('SELECT id,email,password,whatsapp FROM users').fetchone(),(1,'old@example.com','old-hash',''))

if __name__=='__main__':unittest.main()
