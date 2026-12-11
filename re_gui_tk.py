from core import *
import tracks as tr
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, font
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('RE GUI · Tkinter 兼容版')
        self.geometry('1120x850'); self.minsize(960,760); self.configure(bg=BG)
        self.protocol('WM_DELETE_WINDOW',self.close)
        families=set(font.families())
        family=next((x for x in ['Microsoft YaHei UI','PingFang SC','Noto Sans CJK SC','WenQuanYi Zen Hei','Arial'] if x in families),'TkDefaultFont')
        self.family=family
        font.nametofont('TkDefaultFont').configure(family=family,size=10)
        font.nametofont('TkTextFont').configure(family=family,size=10)
        style=ttk.Style(self); style.theme_use('clam')
        style.configure('.',font=(family,10),background=PANEL,foreground=INK)
        style.configure('TFrame',background=PANEL); style.configure('BG.TFrame',background=BG)
        style.configure('TLabel',background=PANEL,foreground=INK); style.configure('Muted.TLabel',foreground=MUTED)
        style.configure('Heading.TLabel',font=(family,12,'bold'))
        style.configure('TButton',padding=(10,6),background='#e9eff8',borderwidth=0)
        style.map('TButton',background=[('active','#d9e5f5'),('disabled','#e8eaf0')])
        style.configure('Accent.TButton',background=ACCENT,foreground='white',font=(family,10,'bold'),padding=(15,7))
        style.map('Accent.TButton',background=[('active','#184ebd'),('disabled','#b3c3e4')],foreground=[('disabled','white')])
        style.configure('TEntry',padding=5,fieldbackground='white'); style.configure('TCombobox',padding=5,fieldbackground='white')
        style.configure('TNotebook',background=BG,borderwidth=0); style.configure('TNotebook.Tab',padding=(16,10),font=(family,10,'bold'),background='#e3e9f2')
        style.map('TNotebook.Tab',background=[('selected',PANEL)],foreground=[('selected',ACCENT)])
        style.configure('Horizontal.TProgressbar',background=ACCENT,troughcolor='#dce5f3',borderwidth=0)
        settings=load_settings()
        defaults={'re':'N_m3u8DL-RE','ffmpeg':'ffmpeg','url':'','name':'','out':str(Path.home()/'Downloads'),'tmp':'','threads':'16','retries':'7','video':'最佳画质','audio':'全部音轨','sub':'全部字幕','format':next(iter(FORMATS)),'vrule':'','arule':'','srule':'','subformat':'VTT','proxy':'','keep':True,'concurrent':True,'append':False,'no_config':False,'encoding':'自动识别'}
        self.persist=set(defaults)-{'url','name','proxy','vrule','arule','srule'}
        self.vars={}
        for k,v in defaults.items():
            saved=settings.get(k,v) if k in self.persist else v
            if isinstance(v,bool): self.vars[k]=tk.BooleanVar(value=saved if isinstance(saved,bool) else v)
            else: self.vars[k]=tk.StringVar(value=saved if isinstance(saved,str) else v)
        for k,choices in [('video',VIDEO),('audio',AUDIO),('sub',SUBS),('format',FORMATS),('subformat',('VTT','SRT')),('encoding',ENCODINGS)]:
            if self.vars[k].get() not in choices or self.vars[k].get() == '自定义规则': self.vars[k].set(defaults[k])
        self.events=queue.Queue(); self.runner=Runner(self.events); self.current=None; self.closing=False
        self.audio_files=[]; self.sub_files=[]; self.local_video=tk.StringVar(); self.local_output=tk.StringVar()
        self.last_out=self.vars['out'].get()
        self.status=tk.StringVar(value='就绪 · 等待任务')
        self.parsed_tracks=[]; self.chosen_tracks=None; self.parsed_sig=None
        self.track_status=tk.StringVar(value='规则模式 · 解析后可手动选择')
        self.build(); self.after(80,self.drain)

    def build(self):
        header=tk.Frame(self,bg='#172942',padx=22,pady=16); header.pack(fill='x')
        tk.Label(header,text='RE  /  STREAM DESK',font=(self.family,19,'bold'),fg='white',bg='#172942').pack(side='left')
        tk.Label(header,text='本地下载  ·  无损混流  ·  v1.3',font=(self.family,10),fg='#c1d2eb',bg='#172942').pack(side='right')
        main=ttk.Frame(self,style='BG.TFrame',padding=(16,12)); main.pack(fill='both',expand=True)
        self.tabs=ttk.Notebook(main); self.tabs.pack(fill='x')
        self.download_tab=ttk.Frame(self.tabs,padding=(18,12)); self.local_tab=ttk.Frame(self.tabs,padding=18); self.advanced_tab=ttk.Frame(self.tabs,padding=18); self.settings_tab=ttk.Frame(self.tabs,padding=18)
        for frame,label in [(self.download_tab,'01  下载任务'),(self.local_tab,'02  本地混流'),(self.advanced_tab,'03  网络与高级'),(self.settings_tab,'04  工具设置')]: self.tabs.add(frame,text=label)
        self.build_download(); self.build_local(); self.build_advanced(); self.build_settings()
        bar=ttk.Frame(main,padding=(12,10)); bar.pack(fill='x',pady=(10,0))
        self.run_btn=ttk.Button(bar,text='开始下载',style='Accent.TButton',command=self.run_current); self.run_btn.pack(side='left')
        self.stop_btn=ttk.Button(bar,text='停止任务',command=self.stop,state='disabled'); self.stop_btn.pack(side='left',padx=(8,0))
        ttk.Button(bar,text='命令预览',command=self.preview).pack(side='left',padx=8)
        ttk.Button(bar,text='打开输出目录',command=self.open_output).pack(side='left')
        ttk.Label(bar,textvariable=self.status,style='Muted.TLabel').pack(side='right',padx=5)
        self.progress=ttk.Progressbar(main,mode='indeterminate'); self.progress.pack(fill='x',pady=(0,8))
        lf=ttk.Frame(main,padding=(12,10)); lf.pack(fill='both',expand=True)
        top=ttk.Frame(lf); top.pack(fill='x',pady=(0,8)); ttk.Label(top,text='运行日志',style='Heading.TLabel').pack(side='left')
        ttk.Button(top,text='清空',command=self.clear_log).pack(side='right'); ttk.Button(top,text='复制日志',command=self.copy_log).pack(side='right',padx=6)
        logframe=ttk.Frame(lf); logframe.pack(fill='both',expand=True)
        self.log=tk.Text(logframe,height=8,wrap='word',bg='#122033',fg='#d9e7f9',insertbackground='white',font=(self.family,10),relief='flat',padx=10,pady=8,state='disabled')
        sb=ttk.Scrollbar(logframe,command=self.log.yview); self.log.configure(yscrollcommand=sb.set); sb.pack(side='right',fill='y'); self.log.pack(side='left',fill='both',expand=True)
        self.append_log('RE GUI 已就绪。请先确认本地 N_m3u8DL-RE 与 FFmpeg 路径。\n默认：最佳视频 / 全部音轨 / 全部字幕 / MKV，保留独立轨道。')
        self.tabs.bind('<<NotebookTabChanged>>',self.tab_changed)

    def field(self,parent,row,label,var,action=None,button='浏览',width=None):
        ttk.Label(parent,text=label).grid(row=row,column=0,sticky='w',pady=5,padx=(0,10))
        e=ttk.Entry(parent,textvariable=var,width=width); e.grid(row=row,column=1,sticky='ew',pady=5)
        if action: ttk.Button(parent,text=button,command=action).grid(row=row,column=2,sticky='ew',padx=(8,0),pady=5)
        parent.columnconfigure(1,weight=1); return e

    def combo(self,parent,row,label,key,choices):
        ttk.Label(parent,text=label).grid(row=row,column=0,sticky='w',padx=(0,10),pady=4)
        c=ttk.Combobox(parent,textvariable=self.vars[key],values=list(choices),state='readonly',width=24); c.grid(row=row,column=1,sticky='ew',pady=4); return c

    def choose_file(self,var,types=None):
        p=filedialog.askopenfilename(filetypes=types or [('所有文件','*')]);
        if p: var.set(p)

    def choose_dir(self,var):
        p=filedialog.askdirectory(initialdir=var.get() if Path(var.get()).is_dir() else str(Path.home()));
        if p: var.set(p)

    def build_download(self):
        f=self.download_tab
        ttk.Label(f,text='下载来源',style='Heading.TLabel').grid(row=0,column=0,columnspan=3,sticky='w')
        self.field(f,1,'清单地址',self.vars['url'],lambda:self.choose_file(self.vars['url'],[('流媒体清单','*.m3u8 *.mpd *.ism *.m3u'),('所有文件','*')]),'本地清单')
        ttk.Label(f,text='从猫抓复制 Master M3U8 / MPD 地址；单轨地址无法自动发现其他轨道。',style='Muted.TLabel').grid(row=2,column=1,columnspan=2,sticky='w')
        self.field(f,3,'保存目录',self.vars['out'],lambda:self.choose_dir(self.vars['out']))
        self.field(f,4,'输出名称',self.vars['name'])
        ttk.Separator(f).grid(row=5,column=0,columnspan=3,sticky='ew',pady=7)
        ttk.Label(f,text='轨道选择与封装',style='Heading.TLabel').grid(row=6,column=0,columnspan=3,sticky='w')
        bar=ttk.Frame(f); bar.grid(row=7,column=0,columnspan=3,sticky='ew',pady=(4,6))
        self.parse_btn=ttk.Button(bar,text='解析轨道',style='Accent.TButton',command=self.probe_tracks); self.parse_btn.pack(side='left')
        self.pick_btn=ttk.Button(bar,text='手动选择',command=self.pick_tracks,state='disabled'); self.pick_btn.pack(side='left',padx=6)
        ttk.Button(bar,text='恢复规则选择',command=self.reset_tracks).pack(side='left')
        ttk.Label(bar,textvariable=self.track_status,style='Muted.TLabel').pack(side='left',padx=10)
        selectors=ttk.Frame(f); selectors.grid(row=8,column=0,columnspan=3,sticky='ew'); selectors.columnconfigure(1,weight=1); selectors.columnconfigure(2,weight=1)
        for i,(label,k,choices,rule) in enumerate([('视频','video',VIDEO,'vrule'),('音频','audio',AUDIO,'arule'),('字幕','sub',SUBS,'srule')]):
            c=self.combo(selectors,i,label,k,choices)
            e=ttk.Entry(selectors,textvariable=self.vars[rule]); e.grid(row=i,column=2,padx=(10,0),sticky='ew'); e.configure(state='normal' if self.vars[k].get()=='自定义规则' else 'disabled')
            c.bind('<<ComboboxSelected>>',lambda ev,ek=e,kk=k:ek.configure(state='normal' if self.vars[kk].get()=='自定义规则' else 'disabled'))
        self.combo(selectors,3,'输出容器','format',FORMATS)
        ttk.Checkbutton(selectors,text='混流后保留独立音 / 视频 / 字幕文件',variable=self.vars['keep']).grid(row=3,column=2,padx=(10,0),sticky='w')
        ttk.Label(f,text='默认 MKV；音视频流复制，不主动重新编码。输出名称可留空。',style='Muted.TLabel').grid(row=9,column=0,columnspan=3,sticky='w',pady=(7,0))

    def reset_tracks(self):
        if self.current: return
        self.parsed_tracks=[]; self.chosen_tracks=None; self.parsed_sig=None
        self.track_status.set('规则模式 · 解析后可手动选择'); self.pick_btn.configure(state='disabled')
    def probe_tracks(self):
        if self.current: return
        d=self.data(); headers=self.headers.get('1.0','end-1c'); task=None
        try:
            sig=tr.signature(d,headers); task=tr.probe_task(d,headers); self.runner.start(task)
        except (ValueError,OSError,RuntimeError) as e:
            if task: shutil.rmtree(task.out,ignore_errors=True)
            messagebox.showerror('无法解析',str(e),parent=self); return
        self.parsed_tracks=[]; self.chosen_tracks=None; self.parsed_sig=sig; self.current=task
        self.track_status.set('正在解析清单…'); self.parse_btn.configure(state='disabled'); self.pick_btn.configure(state='disabled')
        self.run_btn.configure(state='disabled'); self.stop_btn.configure(state='normal'); self.progress.start(12); self.status.set('正在解析轨道'); self.append_log('\n━━ 解析轨道 · 不下载媒体分片 ━━')
    def pick_tracks(self):
        if self.current or not self.parsed_tracks: return
        try:
            if tr.signature(self.data(),self.headers.get('1.0','end-1c'))!=self.parsed_sig: raise ValueError('清单地址或网络设置已更改，请重新解析。')
        except ValueError as e: messagebox.showwarning('需要重新解析',str(e),parent=self); return
        tracks=self.parsed_tracks; chosen=self.chosen_tracks if self.chosen_tracks is not None else tr.default_selection(tracks)
        win=tk.Toplevel(self); win.title(f'手动选择 · {len(tracks)} 条可用轨道'); win.geometry('920x640'); win.minsize(640,480); win.transient(self); win.grab_set()
        outer=ttk.Frame(win,padding=16); outer.pack(fill='both',expand=True)
        ttk.Label(outer,text='选择一个视频、任意数量的音轨与字幕。点击列表行勾选/取消。',style='Muted.TLabel').pack(anchor='w',pady=(0,10))
        ttk.Label(outer,text='视频轨道（单选）',style='Heading.TLabel').pack(anchor='w')
        videos=[t for t in tracks if t.kind=='video']; v=ttk.Combobox(outer,state='readonly',values=['不下载视频']+[t.label() for t in videos]); v.pack(fill='x',pady=6); v.current(next((i+1 for i,t in enumerate(videos) if t.index in chosen),0))
        groups={}
        for kind in ('audio','sub'):
            items=[t for t in tracks if t.kind==kind]; bar=ttk.Frame(outer); bar.pack(fill='x',pady=(8,4)); ttk.Label(bar,text=f'{tr.LABELS[kind]}轨道（{len(items)} 条）',style='Heading.TLabel').pack(side='left')
            frame=ttk.Frame(outer); frame.pack(fill='both',expand=True)
            lst=tk.Listbox(frame,selectmode='multiple',exportselection=False,height=5,font=(self.family,10),bg='#f4f7fb',fg=INK,selectbackground='#245fda',selectforeground='white',relief='flat'); sb=ttk.Scrollbar(frame,command=lst.yview); xs=ttk.Scrollbar(frame,orient='horizontal',command=lst.xview); lst.configure(yscrollcommand=sb.set,xscrollcommand=xs.set); xs.pack(side='bottom',fill='x'); sb.pack(side='right',fill='y'); lst.pack(side='left',fill='both',expand=True)
            for i,t in enumerate(items):
                lst.insert('end',t.label())
                if t.index in chosen: lst.selection_set(i)
            groups[kind]=(lst,items)
            ttk.Button(bar,text='清空',command=lambda l=lst:l.selection_clear(0,'end')).pack(side='right'); ttk.Button(bar,text='全选',command=lambda l=lst:l.selection_set(0,'end')).pack(side='right',padx=5)
        ttk.Label(outer,text='注意：不同音频/字幕组可能不对应所选视频；无视频时分别保存。',style='Muted.TLabel').pack(anchor='w',pady=8)
        footer=ttk.Frame(outer); footer.pack(fill='x')
        def accept():
            ids={videos[v.current()-1].index} if v.current()>0 else set()
            for lst,items in groups.values(): ids.update(items[i].index for i in lst.curselection())
            try: tr.rules(tracks,ids)
            except ValueError as e: messagebox.showwarning('请选择有效轨道',str(e),parent=win); return
            self.chosen_tracks=ids; self.track_status.set(tr.summary(tracks,ids)+' · 覆盖规则')
            if v.current()==0: self.vars['format'].set('分别保存各轨道')
            win.destroy()
        ttk.Button(footer,text='应用选择',style='Accent.TButton',command=accept).pack(side='right'); ttk.Button(footer,text='取消',command=win.destroy).pack(side='right',padx=8)
    def finish_probe(self,code,cancelled,task):
        self.parse_btn.configure(state='normal')
        try:
            data=tr.finish_probe(task,code,cancelled)
            if data is None:
                self.track_status.set('解析已取消 · 恢复规则或重试'); self.status.set('解析已停止'); return
            self.parsed_tracks=data; self.pick_btn.configure(state='normal'); self.track_status.set(f'已解析 {len(data)} 条 · 请应用选择'); self.status.set('解析完成')
            if not self.closing: self.pick_tracks()
        except (ValueError,OSError) as e:
            self.track_status.set('解析失败 · 恢复规则或重试'); self.status.set('解析失败'); self.append_log(str(e))
            if not self.closing: messagebox.showerror('解析失败',str(e),parent=self)
    def build_local(self):
        f=self.local_tab
        ttk.Label(f,text='将已下载的独立轨道封装为一个文件',style='Heading.TLabel').grid(row=0,column=0,columnspan=3,sticky='w',pady=(0,6))
        self.field(f,1,'视频文件',self.local_video,lambda:self.choose_file(self.local_video))
        for row,label,attr in [(2,'音轨文件','audio_files'),(4,'字幕文件','sub_files')]:
            ttk.Label(f,text=label).grid(row=row,column=0,sticky='nw',pady=5,padx=(0,10))
            lst=tk.Listbox(f,height=3,selectmode='extended',font=(self.family,10),bg='#f4f7fb',fg=INK,relief='flat',exportselection=False); lst.grid(row=row,column=1,sticky='ew',pady=5)
            setattr(self,attr+'_list',lst)
            buttons=ttk.Frame(f); buttons.grid(row=row,column=2,sticky='n',padx=(8,0),pady=5)
            ttk.Button(buttons,text='添加文件',command=lambda a=attr:self.add_tracks(a)).pack(fill='x'); ttk.Button(buttons,text='移除选中',command=lambda a=attr:self.remove_tracks(a)).pack(fill='x',pady=(4,0))
        self.field(f,6,'输出文件',self.local_output,self.choose_local_output,'另存为')
        ttk.Label(f,text='支持多个音轨与文本字幕；未添加音轨时保留视频自带音频。MKV 推荐。\n字幕转为 SRT（MKV）或 mov_text（MP4）；原文件不会被删除。',style='Muted.TLabel').grid(row=7,column=0,columnspan=3,sticky='w',pady=10)

    def add_tracks(self,attr):
        files=getattr(self,attr); lst=getattr(self,attr+'_list')
        for path in filedialog.askopenfilenames():
            if path not in files: files.append(path); lst.insert('end',path)
    def remove_tracks(self,attr):
        files=getattr(self,attr); lst=getattr(self,attr+'_list')
        for i in reversed(lst.curselection()): files.pop(i); lst.delete(i)
    def choose_local_output(self):
        p=filedialog.asksaveasfilename(defaultextension='.mkv',filetypes=[('Matroska','*.mkv'),('MP4','*.mp4')],initialdir=self.vars['out'].get(),initialfile=(Path(self.local_video.get()).stem or 'output')+'_merged.mkv')
        if p: self.local_output.set(p)

    def build_advanced(self):
        f=self.advanced_tab
        ttk.Label(f,text='下载性能',style='Heading.TLabel').grid(row=0,column=0,columnspan=3,sticky='w')
        self.field(f,1,'分片线程数',self.vars['threads']); self.field(f,2,'失败重试次数',self.vars['retries']); self.field(f,3,'代理地址',self.vars['proxy'])
        ttk.Checkbutton(f,text='并发下载不同轨道 (-mt)',variable=self.vars['concurrent']).grid(row=4,column=1,sticky='w',pady=3)
        ttk.Checkbutton(f,text='将清单 URL 查询参数追加到分片',variable=self.vars['append']).grid(row=5,column=1,sticky='w',pady=3)
        self.combo(f,6,'独立字幕格式','subformat',['VTT','SRT'])
        ttk.Label(f,text='HTTP 请求头（可选，每行 Name: Value）',style='Heading.TLabel').grid(row=7,column=0,columnspan=3,sticky='w',pady=(8,4))
        self.headers=tk.Text(f,height=4,wrap='none',bg='#f4f7fb',fg=INK,font=(self.family,10),relief='flat',padx=6,pady=6); self.headers.grid(row=8,column=0,columnspan=3,sticky='ew')
        ttk.Label(f,text='例如 Referer 或 User-Agent。只使用有权访问的内容；请求头不写入 GUI 配置。',style='Muted.TLabel').grid(row=9,column=0,columnspan=3,sticky='w',pady=(5,0))

    def build_settings(self):
        f=self.settings_tab
        ttk.Label(f,text='本地程序路径',style='Heading.TLabel').grid(row=0,column=0,columnspan=3,sticky='w',pady=(0,8))
        self.field(f,1,'N_m3u8DL-RE',self.vars['re'],lambda:self.choose_file(self.vars['re']))
        self.field(f,2,'FFmpeg',self.vars['ffmpeg'],lambda:self.choose_file(self.vars['ffmpeg']))
        self.field(f,3,'临时文件目录',self.vars['tmp'],lambda:self.choose_dir(self.vars['tmp']))
        ttk.Checkbutton(f,text='禁用 RE 默认配置（仅新版支持 --no-config）',variable=self.vars['no_config']).grid(row=4,column=1,columnspan=2,sticky='w',pady=6)
        ttk.Button(f,text='检测两个程序版本',command=self.check_tools).grid(row=5,column=1,sticky='w',pady=8)
        ttk.Button(f,text='保存设置',command=lambda:self.save_settings(True)).grid(row=5,column=2,sticky='ew',pady=8)
        ttk.Label(f,text='支持系统 PATH、程序同目录或 bin/ 目录；也可指定任意可执行文件。\n本程序不内置下载器或 FFmpeg，不上传媒体文件，不需要在线 FFmpeg。\n使用官方 Release；主分支特有选项请按实际版本启用。',style='Muted.TLabel').grid(row=6,column=0,columnspan=3,sticky='w',pady=10)

        self.combo(f,7,'日志编码','encoding',ENCODINGS)

    def data(self): return {k:v.get() for k,v in self.vars.items()}
    def save_settings(self,show=False):
        try:
            CONFIG.parent.mkdir(parents=True,exist_ok=True)
            temp=CONFIG.with_suffix('.tmp'); temp.write_text(json.dumps({k:self.vars[k].get() for k in self.persist},ensure_ascii=False,indent=2),encoding='utf-8'); temp.replace(CONFIG)
            if show: messagebox.showinfo('设置','设置已保存。')
        except OSError as exc:
            if show: messagebox.showerror('无法保存',str(exc))

    def tab_changed(self,_=None):
        i=self.tabs.index('current')
        self.run_btn.configure(text='开始混流' if i==1 else '开始下载')
    def make_task(self,preview=False):
        if self.tabs.index('current')==1:
            args=local_mux_args(self.vars['ffmpeg'].get(),self.local_video.get(),self.audio_files,self.sub_files,self.local_output.get(),preview)
            return Task('本地混流',args,str(Path(args[-1]).parent),'mux',self.vars['encoding'].get())
        data=self.data(); headers=self.headers.get('1.0','end-1c')
        if self.parsed_sig is not None:
            if self.chosen_tracks is None: raise ValueError('请先应用解析结果中的轨道选择，或点击恢复规则选择。')
            data=tr.apply_selection(data,headers,self.parsed_tracks,self.chosen_tracks,self.parsed_sig)
        args=download_args(data,headers,preview)
        return Task(data['name'].strip() or '流媒体下载',args,str(Path(data['out']).expanduser().resolve()),encoding=data['encoding'])
    def preview(self):
        try: task=self.make_task(True)
        except (ValueError,OSError) as exc: messagebox.showerror('参数检查',str(exc)); return
        win=tk.Toplevel(self); win.title('命令预览 · 可能包含敏感链接与请求头'); win.geometry('850x280'); win.transient(self)
        ttk.Label(win,text='仅供检查 / 复制。实际执行使用独立参数，不通过 shell。').pack(anchor='w',padx=12,pady=8)
        t=tk.Text(win,wrap='word',font=(self.family,10)); t.pack(fill='both',expand=True,padx=12); t.insert('1.0',command_text(task.args)); t.configure(state='disabled')
        ttk.Button(win,text='复制命令（含全部参数）',command=lambda:self.copy(command_text(task.args))).pack(pady=8)
    def run_current(self):
        if self.current: return
        try:
            task=self.make_task()
            self.current=task; self.last_out=task.out
            self.run_btn.configure(state='disabled'); self.stop_btn.configure(state='normal'); self.status.set('正在运行 · '+task.name); self.progress.start(12)
            self.append_log('\n━━ '+task.name+' ━━\n输出目录：'+task.out+'\n已启动本地程序（命令参数不自动写入日志）。')
            self.runner.start(task); self.save_settings()
        except (ValueError,OSError,RuntimeError) as exc:
            self.current=None; self.run_btn.configure(state='normal'); self.stop_btn.configure(state='disabled'); self.progress.stop(); self.status.set('未启动'); messagebox.showerror('无法启动',str(exc))
    def stop(self):
        if self.current and messagebox.askyesno('停止任务','将终止当前下载或混流，可能留下不完整文件。继续？'):
            self.status.set('正在停止…'); self.stop_btn.configure(state='disabled'); self.runner.stop()
    def drain(self):
        try:
            for _ in range(150):
                kind,val=self.events.get_nowait()
                if kind=='log': self.append_log(val)
                elif kind=='done':
                    code,cancelled,task=val
                    # The worker has enqueued its final result; no UI work on worker thread.
                    self.current=None; self.progress.stop(); self.run_btn.configure(state='normal'); self.stop_btn.configure(state='disabled')
                    if task.kind=='probe':
                        self.finish_probe(code,cancelled,task)
                        if self.closing: self.destroy(); return
                        continue
                    msg=result_message(code,cancelled,task)
                    self.status.set(msg); self.append_log('\n'+msg+'。')
                    if self.closing: self.destroy(); return
                elif kind=='check': self.append_log(val)
        except queue.Empty: pass
        self.after(80,self.drain)
    def check_tools(self):
        d=self.data()
        def check():
            for key,exe,flag in [('re','N_m3u8DL-RE','--version'),('ffmpeg','ffmpeg','-version')]:
                try:
                    path=find_executable(d[key],exe)
                    code,line=tool_version(path,flag,d['encoding'])
                    self.events.put(('check',f'{exe} · '+('自检通过' if code==0 else '自检失败')+f' · 退出码 {exit_detail(code)}\n{path}\n{line}'))
                except Exception as exc: self.events.put(('check',f'{exe} · {exc}'))
        threading.Thread(target=check,daemon=True).start()
    def append_log(self,text):
        self.log.configure(state='normal'); self.log.insert('end',str(text)+'\n'); lines=int(self.log.index('end-1c').split('.')[0]);
        if lines>5000: self.log.delete('1.0',f'{lines-4500}.0')
        self.log.see('end'); self.log.configure(state='disabled')
    def clear_log(self): self.log.configure(state='normal'); self.log.delete('1.0','end'); self.log.configure(state='disabled')
    def copy(self,text): self.clipboard_clear(); self.clipboard_append(text)
    def copy_log(self): self.copy(self.log.get('1.0','end-1c'))
    def open_output(self):
        target=self.last_out if self.current or self.last_out else self.vars['out'].get()
        if self.tabs.index('current')==1 and self.local_output.get() and not self.current: target=str(Path(self.local_output.get()).expanduser().resolve().parent)
        elif not self.current: target=self.vars['out'].get()
        p=Path(target).expanduser()
        if not p.is_dir(): messagebox.showinfo('输出目录','目录尚不存在。开始任务后会自动创建。'); return
        try:
            if os.name=='nt': os.startfile(str(p))
            else: subprocess.Popen(['open' if sys.platform=='darwin' else 'xdg-open',str(p)])
        except OSError as exc: messagebox.showerror('无法打开目录',str(exc))
    def close(self):
        if self.current:
            if not messagebox.askyesno('退出','当前任务仍在运行。终止并退出？'): return
            self.closing=True; self.runner.stop(); self.status.set('正在终止后退出…'); self.save_settings(); return
        self.save_settings(); self.destroy()

if __name__=='__main__':
    App().mainloop()
