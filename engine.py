from baidu import *
def verifyvolume():
 b=C.create_unicode_buffer(128)
 require(C.windll.kernel32.GetVolumeNameForVolumeMountPointW('E:\\',b,128) and b.value.lower()==VOL.lower(),'E 盘卷标识不符，暂停回传。')
def valid(k):
 parts=k.split('/')
 return parts[0] in ROOTS and all(v and v[-1] not in '. ' and not re.search(r'[\x00-\x1f<>:"\\|?*]',v) and not Path(v).is_reserved() for v in parts)
def target(k,mkdir=False):
 require(valid(k) and '/' in k,'非法文件路径')
 p=ROOT
 for i,v in enumerate(k.split('/')[:-1]):
  p=p/v
  if i and mkdir:p.mkdir(exist_ok=True)
  if not i:require(p.is_dir(),'目标资料目录不存在')
  if os.path.lexists(p):require(not p.lstat().st_file_attributes&1024 and p.is_dir(),'目录链接或同名文件，拒绝写入')
 return ROOT/k
def database():
 db=sqlite3.connect(A/'index.sqlite')
 db.executescript("""
 create table if not exists local(k text primary key);
 create table if not exists known(k text primary key);
 create table if not exists dirs(k text primary key,pos integer default 0,done integer default 0);
 create table if not exists item(k text primary key,fid text,n integer,md text,status text);
 create table if not exists prop(k text primary key,v text);
 """)
 return db
def prop(db,k,v=None):
 if v is not None:db.execute('insert or replace into prop values(?,?)',(k,v))
 r=db.execute('select v from prop where k=?',(k,)).fetchone()
 return r[0] if r else ''
def localindex(db):
 verifyvolume()
 seen=set()
 for root in ROOTS:
  todo=[ROOT/root]
  while todo:
   p=todo.pop();require(not p.lstat().st_file_attributes&1024,'源根目录是链接')
   for f in os.scandir(p):
    k=Path(f.path).relative_to(ROOT).as_posix()
    seen.add((k.casefold(),))
    if not f.stat(follow_symlinks=False).st_file_attributes&1024 and f.is_dir():todo.append(Path(f.path))
 audit=A.parent/'EBaiduBackup'
 for f in (audit/'报告').glob('*.csv'):
  with f.open(encoding='utf-8-sig',newline='') as t:
   for row in csv.reader(t):
    if len(row)>=2 and row[0]=='移除或改名' and valid(row[1]):seen.add((row[1].casefold(),))
 if (audit/'清单.json').exists():
  for k in json.loads((audit/'清单.json').read_text('utf8'))['files']:
   if valid(k):seen.add((k.casefold(),))
 db.executemany('insert or ignore into local values(?)',seen);db.commit()
 return len(seen)
def prepare(db,client):
 rows,more=client.page('',0)
 require(not more,'父目录含大量文件，请选择已配置的目录的直接上级。')
 found={x['name'] for x in rows if int(x['isdir'])==1}
 missing=set(ROOTS)-found
 require(not missing,'云端缺少 '+ '、'.join(sorted(missing))+'。请核实备份父目录和首次上传进度。')
 require(client.base=='/来自：本地电脑','仅允许连接「来自：本地电脑」')
 require(prop(db,'base') in ('',client.base),'云端路径已绑定，请勿切换账号或目录。')
 prop(db,'base',client.base)
 db.executemany('insert or ignore into dirs(k) values(?)',[(x,) for x in ROOTS]);db.commit()
def crawl(db,c,limit=40):
 pages=0
 while pages<limit:
  row=db.execute('select k,pos from dirs where done=0 order by rowid limit 1').fetchone()
  if not row:
   if not db.execute('select 1 from known limit 1').fetchone():
    db.execute('update dirs set done=0,pos=0')
    db.commit()
    return False
   db.execute("update item set status='已失效' where status in ('待回传','首次待核') and k not in (select k from known)")
   prop(db,'baseline','1');prop(db,'last',stamp())
   db.execute('delete from known');db.execute('delete from dirs')
   db.executemany('insert into dirs(k) values(?)',[(r,) for r in ROOTS]);db.commit();return True
  k,pos=row
  if pages and isinstance(c,Baidu):time.sleep(.65)
  rows,more=c.page(k,pos);pages+=1
  require(not more or rows,'分页结果无进度')
  with db:
   for x in rows:
    name=x['name'];rel=k+'/'+name
    if '/' in name or not valid(rel):
     log('已跳过不兼容的 Windows 路径，父目录 '+k);continue
    if int(x['isdir']):
     db.execute('insert or ignore into dirs(k) values(?)',(rel,));continue
    fid=str(x['fs_id']);n=int(x['size']);md=str(x.get('md5','')).lower()
    db.execute('insert or ignore into known values(?)',(rel,))
    known=db.execute('select fid,n,md,status from item where k=?',(rel,)).fetchone()
    if known and known[:3]==(fid,n,md):continue
    if known and known[3] in ('首次待核','待回传') and known[0]==fid and known[1]==n and not known[2]:status=known[3]
    elif known:status='云端变更'
    elif db.execute('select 1 from local where k=?',(rel.casefold(),)).fetchone():status='已知路径'
    elif name.startswith(('~$','.')) or name.lower().endswith(('.tmp','.lnk','.url','.exe','.scr','.cmd','.bat','.ps1','.js','.vbs','.dll','.msi','.com','.hta','.pif','.reg','.cpl','.sys','.jar','.py','.pyw','.sh','.wsf','.chm','.scf','.xlsm','.docm')):status='手动处理'
    else:status='待回传' if prop(db,'baseline') else '首次待核'
    db.execute('insert or replace into item values(?,?,?,?,?)',(rel,fid,n,md,status))
   db.execute('update dirs set pos=?,done=? where k=?',(pos+len(rows),int(not more),k))
 return False
def receive(db,c,k,manual=False):
 verifyvolume()
 row=db.execute('select fid,n,md,status from item where k=?',(k,)).fetchone()
 require(row and (row[3]=='待回传' or manual and row[3]=='首次待核'),'不是新增候选')
 fid,n,md,_=row
 require(not db.execute('select 1 from local where k=?',(k.casefold(),)).fetchone(),'本地曾存在，不回填')
 p=target(k,True);require(not os.path.lexists(p),'本地已有同名项，不覆盖')
 require(n>=0 and shutil.disk_usage(ROOT).free>n+5*1024**3,'E 盘空间不足，保留 5 GiB')
 tmp=p.parent/('.datasync-'+uuid.uuid4().hex+'.tmp')
 try:
  size=0;h=hashlib.md5(usedforsecurity=False)
  with c.stream(k,fid,n) as src,tmp.open('xb') as out:
   if hasattr(src,'headers'):
    require(src.headers.get_content_type() not in ('text/html','application/json') or re.fullmatch('[a-f0-9]{32}',md),'需人工核实下载响应')
   while block:=src.read(1024*1024):
    size+=len(block);require(size<=n,'文件大小不匹配');h.update(block);out.write(block)
   out.flush();os.fsync(out.fileno())
  require(size==n,'下载不完整')
  if re.fullmatch('[0-9a-f]{32}',md):require(h.hexdigest()==md,'文件校验未通过，未写入目标路径')
  verifyvolume();target(k)
  with open(str(tmp)+':Zone.Identifier','w') as z:z.write('[ZoneTransfer]\nZoneId=3\n')
  os.rename(tmp,p) # Windows refuses to replace an existing destination
  with db:
   db.execute("update item set status='已回传' where k=?",(k,))
   db.execute('insert or ignore into local values(?)',(k.casefold(),))
  log('新增回传完成 '+k)
 finally:tmp.unlink(missing_ok=True)
def summary(db):
 return '已索引 %d 个文件  ·  本轮剩余 %d 个目录  ·  %s'%(db.execute('select count(*) from item').fetchone()[0],db.execute('select count(*) from dirs where done=0').fetchone()[0],('上轮完成 '+prop(db,'last')) if prop(db,'baseline') else '首次仅建清单')
def validate_download(db,c,cfg):
 # Only the specifically invited test file may be written before the first baseline.
 test=ROOTS[0]+'/Datasync测试.txt'
 rows,_=c.page(ROOTS[0],0)
 for r in rows:
  if not int(r['isdir']) and r['name'].casefold()=='datasync测试.txt' and 0<int(r['size'])<=1024:
   k=ROOTS[0]+'/'+r['name']
   if not os.path.lexists(target(k)) and not db.execute('select 1 from local where k=?',(k.casefold(),)).fetchone():
    with db:db.execute("insert or ignore into item values(?,?,?,?,'首次待核')",(k,str(r['fs_id']),int(r['size']),str(r.get('md5','')).lower()))
    receive(db,c,k,True)
    cfg['tested']=True
    save('config.json',cfg);log('指定测试文件已完成回传，下载接口验证通过。')
    return
 # Otherwise verify an already backed up small file byte for byte without writing it.
 for k,fid,n in db.execute("select k,fid,n from item where status='已知路径' and n between 1 and 524288 order by n limit 50"):
  if not k.lower().endswith(('.xlsx','.docx','.doc','.txt','.pdf','.csv','.pptx','.jpg','.png','.ris','.md')):continue
  dest=target(k)
  if not os.path.lexists(dest) or dest.lstat().st_file_attributes&1024 or not dest.is_file() or dest.stat().st_size!=n:continue
  with c.stream(k,fid,n) as src:data=src.read(n+1)
  with dest.open('rb') as f:
   if len(data)==n and data==f.read(n+1):
    cfg['tested']=True;save('config.json',cfg);log('已用一个小型现有文件完成内存比对，下载权限验证通过。')
    return
  log('测试文件与本地字节不同，未改动本地文件。')
  return

def task(op,base='',selected=()):
 with lock(),contextlib.closing(database()) as db:
  cfg=get('config.json')
  if op=='auto' and not cfg.get('watch'):return '未启用自动回传'
  if op=='pause':
   cfg['pending']=cfg['watch']=cfg['enabled']=False;save('config.json',cfg);return '已暂停自动回传'
  if op=='local':return '本地保护记录 %d 条'%localindex(db)
  localindex(db)
  require(op=='test' or cfg.get('base'),'请先验证目录')
  if op=='test':require(base.strip()=='/来自：本地电脑','仅允许验证「来自：本地电脑」')
  c=Baidu(base.strip() if op=='test' else cfg.get('base',''))
  if op=='test':
   prepare(db,c);save('config.json',dict(base=c.base,enabled=False,watch=True))
   return '已配置的目录可读，已开启每日 01:00 只读扫描。首次清单完成后再启用回传。'
  require(prop(db,'base')==c.base,'请先验证目录')
  if op=='get':
   for k in selected:receive(db,c,k,True)
   return '已回传 %d 个文件'%len(selected)
  if op=='enable':
   require(prop(db,'baseline'),'首次扫描尚未完成，请先继续扫描')
   if not cfg.get('tested'):validate_download(db,c,cfg)
   require(cfg.get('tested'),'尚无可验证文件，暂不启用自动回传。')
   cfg['pending']=False;cfg['watch']=cfg['enabled']=True;save('config.json',cfg);return '已启用，每天 01:00 检查一次。'
  done=crawl(db,c,200 if op=='auto' else 80)
  if op=='auto' and cfg.get('pending'):
   if not cfg.get('tested'):validate_download(db,c,cfg)
   if prop(db,'baseline') and cfg.get('tested'):
    cfg.update(enabled=True,pending=False);save('config.json',cfg);log('初始清单及下载验证完成，已启用自动回传。')
  if op=='auto' and done and get('config.json').get('enabled'):
   problems=[]
   for k, in db.execute("select k from item where status='待回传' limit 20").fetchall():
    try:receive(db,c,k)
    except Exception as e:
     reason=safeerr(e);log('回传未完成 '+k+' '+reason);problems.append(reason)
     if '限流' in reason or isinstance(e,UE.HTTPError):break
     if isinstance(e,Fail) and ('不覆盖' in reason or '不回填' in reason or '目录链接' in reason):
      with db:db.execute("update item set status='手动处理' where k=?",(k,))
   if problems:raise Fail('回传遇到异常，请查看日志。'+problems[0])
  return summary(db)

