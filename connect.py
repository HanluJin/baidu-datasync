from baidu import *
import tkinter as tk
from tkinter import ttk
import queue
ui=tk.Tk();ui.title('Datasync  ·  百度网盘目录授权');ui.geometry('580x470');ui.resizable(False,False);ui.configure(bg='white')
ui.option_add('*Font','{Microsoft YaHei UI} 10')
def label(t,c='#36485a',size=10):
 l=tk.Label(ui,text=t,font=('Microsoft YaHei UI',size),bg='white',fg=c,justify='left',wraplength=526);l.pack(anchor='w',padx=26,pady=5);return l
label('连接百度网盘','#075d76',18)
label('请先重置已公开的密钥。仅需 AppKey 和新 SecretKey，毋需 SignKey。\n凭据由当前 Windows 用户加密保存，不会写入日志。')
def entry(t):
 label(t);e=ttk.Entry(ui,show='●',width=60);e.pack(anchor='w',padx=26,ipady=3);return e
key=entry('AppKey');sec=entry('SecretKey')
label('浏览器中请选择「指定目录授权」，勾选「来自：本地电脑」。\n若还没有该目录，请等官方首次备份生成后再授权。')
q=queue.Queue()
def go():
 a,b=key.get().strip(),sec.get().strip()
 if not a or not b:msg.config(text='两项都需要填写。');return
 sec.delete(0,'end');btn.config(state='disabled');msg.config(text='等待百度网页确认，5 分钟内有效。')
 def worker():
  try:
   with lock():
    consent(a,b)
    save('config.json',{'enabled':False})
   q.put('授权已保存。请在 Datasync 主窗口验证备份目录。')
  except Exception as e:q.put(safeerr(e))
 threading.Thread(target=worker,daemon=True).start()
btn=ttk.Button(ui,text='打开百度授权页',command=go);btn.pack(anchor='w',padx=26,pady=7,ipady=4)
msg=label('仅接收本机回调  '+CB,'#075d76')
def poll():
 if not q.empty():msg.config(text=q.get());btn.config(state='normal')
 ui.after(200,poll)
poll();ui.mainloop()
