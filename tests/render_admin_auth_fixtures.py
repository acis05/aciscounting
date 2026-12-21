from pathlib import Path
from jinja2 import Environment,FileSystemLoader,select_autoescape
root=Path(__file__).resolve().parents[1]
env=Environment(loader=FileSystemLoader(root/'app/templates'),autoescape=select_autoescape(['html']))
p=env.get_template('admin_login.html')
for ctx in ({'expired':False,'error':'','email':''},{'expired':True,'error':'','email':''},{'expired':False,'error':'Email admin salah','email':'<unsafe@example.com>'}):
    html=p.render(**ctx,csrf="csrf-fixture",app_version="3.6.2")
    assert 'action="/platform-admin/login"' in html and 'Login Admin Platform' in html
    assert 'content="strict-origin"' in html and 'no-referrer' not in html and 'v3.6.2' in html
    assert 'name="csrf" value="csrf-fixture"' in html
    assert 'name="password" type="password" autocomplete="current-password"' in html
    assert '<unsafe@example.com>' not in html
e=env.get_template('admin_error.html').render(heading='Login administrator diperlukan',message='Sesi telah berakhir',suggestion='Login kembali',target='/platform-admin/login',button='Login Admin',app_version='3.6.2')
assert 'href="/platform-admin/login"' in e and 'COA' not in e and 'v3.6.2' in e
print('Admin login and error templates render correctly.')
