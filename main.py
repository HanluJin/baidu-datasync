from engine import *
import tkinter as tk
from tkinter import ttk,messagebox
import queue
if 'notice' in sys.argv:
 p=A/'异常.txt'
 if p.exists():ct.windll.user32.MessageBoxW(0,p.read_text('utf8')+'\n请在桌面 Datasync 查看。','Datasync 回传异常',0x40030)
 sys.exit()
if 'auto' in sys.argv:
 if not get('config.json').get('watch'):sys.exit()
 try:
  result=task('auto');log(result)
  (A/'异常.txt').unlink(missing_ok=True)
 except Exception as e:
  msg=safeerr(e)
  if '正在运行' in msg:sys.exit()
  log(msg);p=A/'异常.txt'
  if not p.exists() or p.read_text('utf8')!=msg:
   p.write_text(msg,encoding='utf8')
   sp.Popen([sys.executable,str(A/'main.py'),'notice'],creationflags=0x8000000)
 sys.exit()
win=tk.Tk();win.title('Datasync   /   E 盘新增回传');win.geometry('940x665');win.minsize(850,600)
win.configure(bg='#f2f5f8');win.option_add('*Font','{Microsoft YaHei UI} 10')
style=ttk.Style();style.theme_use('clam')
style.configure('TButton',padding=(10,7),borderwidth=0,background='#e2eaf2',foreground='#17364b',font=('Microsoft YaHei UI',10))
style.configure('Main.TButton',background='#006e68',foreground='white')
style.map('Main.TButton',background=[('active','#075650')])
style.configure('Treeview',rowheight=30,background='white',fieldbackground='white',borderwidth=0,font=('Microsoft YaHei UI',10))
style.configure('Treeview.Heading',background='#e2eaf2',foreground='#143951',padding=6,font=('Microsoft YaHei UI',10))
def box(bg='#f2f5f8',pad=0,expand=False):
 f=tk.Frame(win,bg=bg);f.pack(fill='both' if expand else 'x',expand=expand,padx=pad,pady=5 if pad else 0);return f
def label(f,t,size=10,color='#375064'):
 l=tk.Label(f,text=t,bg=f.cget('bg'),fg=color,font=('Microsoft YaHei UI',size),justify='left',anchor='w');l.pack(side='left',padx=5,pady=4);return l
def btn(f,t,fn,main=False):
 b=ttk.Button(f,text=t,command=fn,style='Main.TButton' if main else 'TButton');b.pack(side='left',padx=4,pady=4);return b
head=box('#123448');head.configure(padx=17,pady=12)
label(head,'Datasync',19,'white');label(head,'云端新增文件回传   /   E 盘',11,'#c0e5ec')
state=label(head,'',10,'#8de7cc')
bar=box(pad=18)
def auth():
 sp.Popen([sys.executable,str(A/'connect.py')],cwd=A)
btn(bar,'百度授权',auth)
path=tk.StringVar(value=get('config.json').get('base','/来自：本地电脑'))
entry=ttk.Entry(bar,textvariable=path,width=35);entry.configure(state='readonly');entry.pack(side='left',fill='x',expand=True,ipady=6,padx=7)
btn(bar,'验证目录',lambda:go('test'),True);btn(bar,'扫描下一批',lambda:go('scan'))
btn(bar,'刷新',lambda:refresh(True))
label(box(pad=18),'选择含 7 个资料文件夹的云端父目录。首次仅建清单，已有或曾删除的本地路径不会自动回填。')
stats=label(box(pad=18),'',11,'#086356')
view=box('white',18,True)
tree=ttk.Treeview(view,columns=['status','path','n'],show='headings')
for field,title,width in zip(tree['columns'],['处理状态','E 盘相对路径','文件大小'],[110,580,105]):
 tree.heading(field,text=title,anchor='w');tree.column(field,width=width,stretch=field=='path')
scroll=ttk.Scrollbar(view,command=tree.yview);scroll.pack(side='right',fill='y');tree.config(yscrollcommand=scroll.set);tree.pack(fill='both',expand=True)
text=tk.StringVar()
tk.Label(win,textvariable=text,bg='#f2f5f8',fg='#9c4c1c',anchor='w',wraplength=865,justify='left').pack(fill='x',padx=24,pady=6)
bar=box(pad=18)
btn(bar,'回传所选新增',lambda:go('get'),True);btn(bar,'启用自动回传',lambda:go('enable'));btn(bar,'暂停',lambda:go('pause'))
def openlog():
 p=A/'回传日志.txt';p.touch(exist_ok=True);os.startfile(p)
btn(bar,'查看日志',openlog);btn(bar,'打开目标目录',lambda:os.startfile(ROOT))
label(box(pad=18),'只读访问网盘   ·   不上传、不删除、不覆盖   ·   自动扫描每天 01:00，单次最多 200 页，遇到限流保留进度',9)
def refresh(hint=False):
 cfg=get('config.json');connected=(A/'auth.bin').is_file()
 state.config(text='    '+('自动回传已启用' if cfg.get('enabled') else '等待验证' if cfg.get('pending') else '仅扫描' if cfg.get('watch') else '已授权，回传暂停' if connected else '待授权'))
 if hint:
  if not connected:text.set('先完成百度授权。回调地址   '+CB)
  else:
   paths=[p for p in vault()['paths'] if p!='/' and not p.startswith('/apps/')]
   if '/' in vault()['paths']:paths=['百度返回全盘授权；程序只读「来自：本地电脑」中的已配置的资料目录。']
   text.set(('验证通过后自动启用。' if cfg.get('pending') else '')+'授权范围   '+('、'.join(paths) or '请核实授权是否覆盖备份目录')[:180])
 with contextlib.closing(database()) as db:
  stats.config(text=summary(db))
  tree.delete(*tree.get_children())
  for k,n,s in db.execute("select k,n,status from item where status not in ('已知路径','已失效') order by case status when '待回传' then 1 when '首次待核' then 2 else 3 end,k"):
   tree.insert('','end',values=(s,k,format(n,',')+' B'))
q=queue.Queue();busy=False
def go(op):
 global busy
 if busy:text.set('当前操作进行中，请等待本批结束。');return
 if op in ('scan','enable','get') and path.get().strip()!=get('config.json').get('base'):text.set('请先验证目录。');return
 if op!='pause' and not (A/'auth.bin').exists():text.set('请先完成百度授权。');return
 k=[tree.item(i,'values')[1] for i in tree.selection()]
 if op=='get' and (not k or not messagebox.askyesno('确认回传','将所选的 %d 个候选文件下载到 E 盘原路径？'%len(k))):return
 if op=='test' and get('config.json').get('watch') and not messagebox.askyesno('重新验证','重新验证目录会将任务改为仅扫描，需再手动启用回传。继续吗？'):return
 if op=='enable' and not messagebox.askyesno('启用回传','仅自动下载首次清单之后的新增路径，已有文件不会覆盖。确认启用？'):return
 base=path.get();text.set('正在处理，扫描较大的目录可能需要几分钟。请勿关闭窗口。');busy=True
 def worker():
  try:r=task(op,base,k)
  except Exception as e:r=safeerr(e)
  log(r);q.put(r)
 threading.Thread(target=worker,daemon=True).start()
def poll():
 global busy
 if not q.empty():
  text.set(q.get());busy=False;refresh()
 elif not busy and '待授权' in state.cget('text') and (A/'auth.bin').exists():refresh(True)
 win.after(300,poll)
win.protocol('WM_DELETE_WINDOW',lambda:win.destroy() if not busy or messagebox.askyesno('中断操作','正在处理，仍要关闭吗？') else None)
refresh(True);poll();win.mainloop()
