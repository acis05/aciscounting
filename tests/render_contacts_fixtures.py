from pathlib import Path
from types import SimpleNamespace as NS
from jinja2 import Environment,FileSystemLoader,select_autoescape
from decimal import Decimal
from app.validation import format_quantity
import json
root=Path(__file__).resolve().parents[1]
env=Environment(loader=FileSystemLoader(root/'app/templates'),autoescape=select_autoescape(['html']))
env.filters.update(from_json=lambda v:json.loads(v or '{}'),qtyfmt=format_quantity,decimal_amount=lambda v:Decimal(str(v)))
app=env.get_template('app.html')
base=dict(user=None,company=None,can=lambda *a:False,request=NS(url=NS(path='/register'),query_params={}))
reg=app.render(**base,title='Daftar')
assert 'name="whatsapp"' in reg and 'type="tel"' in reg and 'aria-describedby="register-wa-help"' in reg
assert 'name="whatsapp"' not in app.render(**base,title='Login')
retry=app.render(**base,title='Daftar',registration_error='Nomor tidak valid!',registration_values={'name':'<script>Nama</script>','company':'PT Contoh','email':'test@example.com','whatsapp':'08'})
assert 'Nomor tidak valid!' in retry and '&lt;script&gt;Nama&lt;/script&gt;' in retry
assert 'value="PT Contoh"' in retry and 'value="test@example.com"' in retry and 'name="password" value=' not in retry
tpl=env.get_template('admin_contacts.html')
row=dict(id=1,name='PIC Contoh',email='test@example.com',company='PT Contoh',phone='+6281234567890',link='https://wa.me/6281234567890',plan='FREE',account_type='Owner',registered='20/12/2026 08:00 WIB',suspended=False)
legacy=dict(row,id=2,name='Pengguna Lama',email='old@example.com',phone='',link='',account_type='Owner',suspended=True)
out=tpl.render(rows=[row,legacy],q='0812',status='all',total=2,filled=1,csrf='csrf-test',notice='Nomor berhasil disimpan')
for value in ('Kontak Pendaftar','+6281234567890','https://wa.me/6281234567890','/platform-admin/user/1/whatsapp','Isi nomor','Belum diisi','csrf-test','value="0812"','PT Contoh','Suspend','Nomor berhasil disimpan','belum diverifikasi melalui OTP'):
    assert value in out,value
assert out.count('href="https://wa.me/')==1
assert 'Tidak ada pengguna' in tpl.render(rows=[],q='',status='missing',total=2,filled=2,csrf='csrf-test',notice='')
print('Registration, invalid form, login and contact admin templates rendered successfully.')
