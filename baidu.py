from pathlib import Path
import os,ctypes as C,ctypes.wintypes as W,sys,sqlite3,json,urllib.request as U,urllib.parse as P,urllib.error as UE
import time,webbrowser,http.server,secrets,threading,msvcrt,hashlib,shutil,uuid,csv,re,contextlib,datetime
A=Path(__file__).resolve().parent
BASE='https://pan.baidu.com'
CB='http://127.0.0.1:18746/callback'
ROOT=Path('E:/')
settings=json.loads((A/'folders.json').read_text('utf-8-sig'))
ROOTS=settings['folders']
VOL=settings['volume']
if not ROOTS or any(not isinstance(x,str) or x in ('','.','..') or x.endswith((' ','.')) or any(c in x for c in '/:'+chr(92)) or Path(x).is_reserved() for x in ROOTS):
 raise ValueError('请核对 E 盘一级目录名称')
class Fail(Exception):pass
def require(ok,why):
 if not ok:raise Fail(why)
def safeerr(e):
 if isinstance(e,Fail):return str(e)
 if isinstance(e,UE.HTTPError):return '百度接口 HTTP '+str(e.code)+'，请检查目录权限和网络。'
 return '操作未完成，错误类型 '+type(e).__name__+'。请检查网络、磁盘和权限。'
def stamp():return time.strftime('%Y-%m-%d %H:%M:%S')
def log(s):
 with (A/'回传日志.txt').open('a',encoding='utf8') as f:f.write(stamp()+'  '+s+'\n')
def atomic(name,b):
 f=A/(name+'.new');f.write_bytes(b);os.replace(f,A/name)
def get(name):return json.loads((A/name).read_text('utf8')) if (A/name).exists() else {}
def save(name,d):atomic(name,json.dumps(d,ensure_ascii=False).encode())
@contextlib.contextmanager
def lock():
 with (A/'run.lock').open('a+b') as f:
  try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
  except OSError:raise Fail('正在运行，稍后重试')
  yield
class Blob(C.Structure):
 _fields_=[('size',W.DWORD),('data',C.c_void_p)]
def protect(data,enc):
 buf=C.create_string_buffer(data);b=Blob(len(data),C.addressof(buf));out=Blob()
 fn=C.windll.crypt32.CryptProtectData if enc else C.windll.crypt32.CryptUnprotectData
 require(fn(C.byref(b),None,None,None,None,1,C.byref(out)),'Windows 凭据保护失败')
 try:return C.string_at(out.data,out.size)
 finally:C.windll.kernel32.LocalFree(C.c_void_p(out.data))
def vault(d=None):
 if d is not None:atomic('auth.bin',protect(json.dumps(d).encode(),True));return
 require((A/'auth.bin').exists(),'请先完成百度授权')
 return json.loads(protect((A/'auth.bin').read_bytes(),False))
def domain(url):
 u=P.urlsplit(url)
 return u.scheme=='https' and not u.username and not u.password and u.port in (None,443) and any((u.hostname or '').endswith('.'+s) for s in ['baidu.com','baidupcs.com','bcebos.com'])
class Redirect(U.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,url):
  require(getattr(req,'download',False) and domain(url),'拒绝未确认的重定向')
  r=super().redirect_request(req,fp,code,msg,headers,url);r.download=True;return r
opener=U.build_opener(Redirect())
def parse(d):
 for k in ('errno','error_code','error'):
  if d.get(k) not in (None,'',0,'0'):
   n=str(d[k]);n=n if n.lstrip('-').isdigit() else '授权异常'
   raise Fail('百度返回 '+n+'。'+('触发限流，已保留进度。' if n in ('20012','31034') else '请检查授权目录、应用权限及有效期。'))
 return d
def api(path,params,post=False):
 req=U.Request(BASE+path+(('?' + P.urlencode(params)) if not post else ''),data=json.dumps(params).encode() if post else None,headers={'User-Agent':'pan.baidu.com','Content-Type':'application/json'})
 with opener.open(req,timeout=30) as res:d=parse(json.load(res))
 return parse(d['data']) if isinstance(d.get('data'),dict) else d
def issue(key,secret,extra,old=None):
 d=api('/xpan/oauth/'+('refreshtoken' if old else 'code2token'),dict(client_id=key,client_secret=secret,**extra),True)
 paths=d.get('authorized_paths',(old or {}).get('paths'))
 require(isinstance(paths,list) and all(isinstance(p,str) for p in paths) and paths,'百度未返回可确认的授权目录，请重新授权')
 v=dict(key=key,secret=secret,token=d['access_token'],refresh=d['refresh_token'],paths=paths,expires=time.time()+int(d['expires_in']))
 vault(v);return v
def consent(key,secret):
 require(key and secret,'请填写 AppKey 和新 SecretKey')
 state=secrets.token_urlsafe(28);result={}
 class Callback(http.server.BaseHTTPRequestHandler):
  def log_message(self,*a):pass
  def do_GET(self):
   u=P.urlsplit(self.path);q=P.parse_qs(u.query)
   if u.path!='/callback' or self.headers.get('Host')!='127.0.0.1:18746' or q.get('state')!=[state]:
    self.send_error(400);return
   result.update(code=q.get('code',[''])[0])
   self.send_response(200);self.send_header('Content-Type','text/plain; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer');self.end_headers()
   self.wfile.write('授权结果已送达，请关闭此页并回到 Datasync 查看验证结果。'.encode())
 class Local(http.server.HTTPServer):
  allow_reuse_address=False
  def get_request(self):
   conn,addr=super().get_request();conn.settimeout(4);return conn,addr
  def handle_error(self,*args):pass
 with Local(('127.0.0.1',18746),Callback) as srv:
  srv.timeout=1;end=time.monotonic()+300
  webbrowser.open(BASE+'/union/oauth/authorize?'+P.urlencode(dict(client_id=key,redirect_uri=CB,state=state,show_dir=1)))
  while not result and time.monotonic()<end:srv.handle_request()
 require(result.get('code'),'未收到有效授权，请检查回调地址或稍后重试。')
 return issue(key,secret,dict(code=result['code'],redirect_uri=CB,state=state))
def clean(path):
 require(path.startswith('/') and '//' not in path and '\\' not in path and not any(p in ('..','.') for p in path.split('/')),'云端目录格式异常')
 return path.rstrip('/') or '/'
class Baidu:
 def __init__(self,base):
  v=vault()
  if v['expires']<time.time()+3600:v=issue(v['key'],v['secret'],dict(refresh_token=v['refresh']),v)
  self.base=clean(base);self.token=v['token']
  require(self.base!='/' and any(p=='/' or self.base==p.rstrip('/') or self.base.startswith(p.rstrip('/')+'/') for p in v['paths'] if p.startswith('/')),'目录不在授权范围内。请指定实际授权的备份父目录。')
 def req(self,method,**kw):
  return api('/rest/2.0/xpan/'+('file' if method=='list' else 'multimedia'),dict(method=method,access_token=self.token,**kw))
 def page(self,rel,start):
  path=self.base+('/'+rel if rel else '')
  d=self.req('list',dir=path,start=start,limit=1000,page=1+start//1000,num=1000,order='name')
  rows=d.get('list');require(isinstance(rows,list),'没有收到有效目录列表')
  for row in rows:
   p=row['path'];require(p.rpartition('/')[0]==path,'接口返回越界路径')
   row['name']=p.rsplit('/',1)[1]
  return rows,len(rows)>=1000 or str(d.get('has_more'))=='1'
 def stream(self,k,fid,n):
  rows=self.req('filemetas',fsids=json.dumps([int(fid)]),dlink=1)['list']
  require(len(rows)==1 and rows[0].get('path')==self.base+'/'+k and str(rows[0]['fs_id'])==fid and int(rows[0]['size'])==n,'远端文件已变化，等待重新核查')
  link=rows[0].get('dlink','');require(domain(link),'没有有效的 HTTPS 下载链接，请核实下载权限')
  req=U.Request(link+('&' if '?' in link else '?')+P.urlencode({'access_token':self.token}),headers={'User-Agent':'pan.baidu.com'})
  req.download=True
  return opener.open(req,timeout=90)

