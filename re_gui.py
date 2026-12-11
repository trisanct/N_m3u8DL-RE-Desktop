#!/usr/bin/env python3
"""RE Stream Desk — Qt 6 desktop frontend. No media upload service."""
from __future__ import annotations
import sys, queue, threading, subprocess, os
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QPalette, QColor
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QLineEdit, QPushButton, QComboBox, QCheckBox, QSpinBox, QPlainTextEdit,
    QTabWidget, QFileDialog, QListWidget, QAbstractItemView, QProgressBar, QMessageBox, QDialog,
    QScrollArea, QFrame, QSplitter, QListWidgetItem, QDialogButtonBox)
import core as c
import tracks as tr
import shutil

STYLE = '''
QWidget { font-size: 13px; color: #243247; }
QMainWindow, QWidget#central { background: #edf1f6; }
QFrame#hero { background: #172b46; border-radius: 12px; }
QLabel#brand { color: white; font-size: 24px; font-weight: 700; }
QLabel#heroSub { color: #c3d6f0; font-size: 12px; }
QLabel[role="muted"] { color: #65768a; font-size: 12px; }
QLabel[role="section"] { font-size: 15px; font-weight: 700; color: #172b46; }
QTabWidget::pane { background: white; border: 1px solid #d8e1ec; border-radius: 8px; }
QTabBar::tab { background: #e0e7f0; color: #50647d; padding: 10px 20px; margin-right: 4px; border-top-left-radius: 7px; border-top-right-radius: 7px; }
QTabBar::tab:selected { background: white; color: #245fda; font-weight: 700; }
QLineEdit, QComboBox, QSpinBox, QListWidget, QPlainTextEdit { background: #f7f9fc; border: 1px solid #d1dce9; border-radius: 6px; padding: 6px; selection-background-color: #3474de; selection-color: white; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus, QListWidget:focus { border: 1px solid #3474de; }
QLineEdit:disabled { background: #eef1f5; color: #8b98a8; }
QPushButton { background: #e7edf6; border: 1px solid #d9e1ec; border-radius: 6px; padding: 7px 12px; }
QPushButton:hover { background: #d8e5f7; }
QPushButton:disabled { background: #e8ebf0; color: #97a2b2; }
QPushButton#primary { background: #245fda; color: white; font-weight: 700; border: 0; padding: 9px 20px; }
QPushButton#primary:hover { background: #184bb4; }
QPushButton#primary:disabled { background: #a9bbd8; }
QPushButton#stop { color: #a62d36; }
QProgressBar { background: #dfe6f0; border: none; border-radius: 3px; height: 6px; }
QProgressBar::chunk { background: #3474de; border-radius: 3px; }
QPlainTextEdit#log { background: #132237; color: #dce7f6; border: 0; font-family: monospace; }
QFrame#controls { background: white; border-radius: 8px; }
'''

class Desk(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('RE Stream Desk · 本地流媒体工作台')
        self.resize(1120, 870); self.setMinimumSize(850, 650)
        self.events=queue.Queue(); self.runner=c.Runner(self.events)
        self.current=None; self.closing=False; self.last_out=None
        self.fields={}; self.settings=c.load_settings()
        self.parsed_tracks=[]; self.chosen_tracks=None; self.parsed_sig=None
        self._build()
        self.timer=QTimer(self); self.timer.timeout.connect(self.drain); self.timer.start(75)
        self.append('本地工作台已就绪。默认最佳视频 / 全部音轨 / 全部字幕 / MKV。')
        self.append('首次使用请在「工具设置」指定 N_m3u8DL-RE 和 FFmpeg。')

    def value(self,key):
        default=c.DEFAULTS[key]; v=self.settings.get(key,default) if key in c.PERSIST else default
        return v if type(v) is type(default) else default
    def line(self,key,placeholder=''):
        w=QLineEdit(self.value(key)); w.setPlaceholderText(placeholder); w.setClearButtonEnabled(True); self.fields[key]=w; return w
    def check(self,key,label):
        w=QCheckBox(label); w.setChecked(self.value(key)); self.fields[key]=w; return w
    def combo(self,key,options):
        w=QComboBox(); w.addItems(list(options)); val=self.value(key)
        if val in options and val!='自定义规则': w.setCurrentText(val)
        self.fields[key]=w; return w
    def spin(self,key,lo,hi):
        w=QSpinBox(); w.setRange(lo,hi)
        try: w.setValue(int(self.value(key)))
        except ValueError: w.setValue(int(c.DEFAULTS[key]))
        self.fields[key]=w; return w
    def label(self,text,role=None):
        w=QLabel(text); w.setWordWrap(True)
        if role: w.setProperty('role',role)
        return w
    def button(self,text,callback,object_name=None):
        w=QPushButton(text); w.clicked.connect(lambda checked=False: callback())
        if object_name: w.setObjectName(object_name)
        return w
    def path_picker(self,w,directory=False,filter='所有文件 (*)'):
        initial=w.text().strip()
        if directory: path=QFileDialog.getExistingDirectory(self,'选择目录',initial or str(Path.home()))
        else: path=QFileDialog.getOpenFileName(self,'选择文件',initial if Path(initial).exists() else str(Path.home()),filter)[0]
        if path: w.setText(path)
    def row(self,grid,i,label,w,*extras):
        grid.addWidget(self.label(label),i,0); grid.addWidget(w,i,1)
        for j,x in enumerate(extras,2): grid.addWidget(x,i,j)
    def tab(self,name):
        scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame)
        page=QWidget(); page.setStyleSheet('QWidget#page { background: white; }'); page.setObjectName('page'); scroll.setWidget(page)
        grid=QGridLayout(page); grid.setContentsMargins(20,16,20,16); grid.setHorizontalSpacing(12); grid.setVerticalSpacing(9); grid.setColumnStretch(1,1)
        self.tabs.addTab(scroll,name); return grid
    def heading(self,g,i,title): g.addWidget(self.label(title,'section'),i,0,1,4)
    def note(self,g,i,text): g.addWidget(self.label(text,'muted'),i,0,1,4)
    def _build(self):
        central=QWidget(); central.setObjectName('central'); self.setCentralWidget(central)
        outer=QVBoxLayout(central); outer.setContentsMargins(18,18,18,15); outer.setSpacing(12)
        hero=QFrame(); hero.setObjectName('hero'); h=QHBoxLayout(hero); h.setContentsMargins(20,16,20,16)
        brand=QLabel('RE  /  STREAM DESK'); brand.setObjectName('brand'); h.addWidget(brand); h.addStretch()
        sub=QLabel('本地下载 · 无损封装 · v1.3'); sub.setObjectName('heroSub'); h.addWidget(sub); outer.addWidget(hero)
        split=QSplitter(Qt.Orientation.Vertical); split.setChildrenCollapsible(False); outer.addWidget(split,1)
        self.tabs=QTabWidget(); split.addWidget(self.tabs)
        self.build_download(); self.build_mux(); self.build_advanced(); self.build_tools()
        lower=QFrame(); lower.setObjectName('controls'); ll=QVBoxLayout(lower); ll.setContentsMargins(12,12,12,12); ll.setSpacing(8); split.addWidget(lower)
        actions=QHBoxLayout(); self.run_btn=self.button('开始下载',self.run,'primary'); self.stop_btn=self.button('停止',self.stop,'stop'); self.stop_btn.setEnabled(False)
        actions.addWidget(self.run_btn); actions.addWidget(self.stop_btn); actions.addWidget(self.button('命令预览',self.preview)); actions.addWidget(self.button('输出目录',self.open_folder)); actions.addStretch()
        self.status=self.label('就绪','muted'); actions.addWidget(self.status); ll.addLayout(actions)
        self.progress=QProgressBar(); self.progress.setRange(0,1); self.progress.setValue(0); self.progress.setTextVisible(False); self.progress.setFixedHeight(6); ll.addWidget(self.progress)
        lr=QHBoxLayout(); lr.addWidget(self.label('实时日志','section')); lr.addStretch(); lr.addWidget(self.button('复制日志',lambda:QApplication.clipboard().setText(self.log.toPlainText()))); lr.addWidget(self.button('清空',lambda:self.log.clear())); ll.addLayout(lr)
        self.log=QPlainTextEdit(); self.log.setObjectName('log'); self.log.setReadOnly(True); self.log.document().setMaximumBlockCount(6000); ll.addWidget(self.log,1)
        split.setSizes([485,275]); self.tabs.currentChanged.connect(self.tab_changed)
    def build_download(self):
        g=self.tab('01  下载任务'); self.heading(g,0,'下载来源')
        url=self.line('url','粘贴 Master M3U8 / MPD / ISM 地址')
        self.row(g,1,'清单地址',url,self.button('粘贴',lambda:url.setText(QApplication.clipboard().text().strip())),self.button('本地清单',lambda:self.path_picker(url,filter='清单 (*.m3u8 *.m3u *.mpd *.ism);;所有文件 (*)')))
        self.note(g,2,'猫抓：优先复制包含视频、音频和字幕的 Master M3U8。单轨地址不会自动发现其他轨道。')
        out=self.line('out'); self.row(g,3,'保存目录',out,self.button('浏览',lambda:self.path_picker(out,True)))
        self.row(g,4,'输出名称',self.line('name','留空使用下载器自动命名（不含扩展名）'))
        self.heading(g,5,'轨道选择')
        self.track_status=self.label('规则模式 · 可点击解析轨道后手动选择','muted')
        g.addWidget(self.track_status,6,0,1,4)
        buttons=QWidget(); br=QHBoxLayout(buttons); br.setContentsMargins(0,0,0,0)
        self.parse_btn=self.button('解析轨道',self.probe_tracks,'primary'); self.pick_btn=self.button('手动选择',self.pick_tracks); self.pick_btn.setEnabled(False)
        br.addWidget(self.parse_btn); br.addWidget(self.pick_btn); br.addWidget(self.button('恢复规则选择',self.reset_tracks)); br.addStretch(); g.addWidget(buttons,7,0,1,4)
        for i,(title,k,opts,rule,ph) in enumerate([('视频','video',c.VIDEO,'vrule','例：res=^1920x:for=best'),('音频','audio',c.AUDIO,'arule','例：lang=ja|en:for=best'),('字幕','sub',c.SUBS,'srule','例：lang=zh:for=all')],8):
            chooser=self.combo(k,opts); edit=self.line(rule,ph); edit.setEnabled(chooser.currentText()=='自定义规则'); chooser.currentTextChanged.connect(lambda text,e=edit:e.setEnabled(text=='自定义规则')); self.row(g,i,title,chooser,edit)
        self.heading(g,11,'输出与封装'); self.row(g,12,'容器',self.combo('format',c.FORMATS),self.check('keep','混流后保留独立轨道'))
        self.note(g,13,'MKV 适合多音轨和多字幕；MP4 兼容性取决于源编码。仅封装，不主动重新编码音视频。')
        g.setRowStretch(14,1)
    def reset_tracks(self):
        if self.current: return
        self.parsed_tracks=[]; self.chosen_tracks=None; self.parsed_sig=None
        self.track_status.setText('规则模式 · 可点击解析轨道后手动选择'); self.pick_btn.setEnabled(False)
    def probe_tracks(self):
        if self.current: return
        d=self.data(); headers=self.headers.toPlainText()
        task=None
        try:
            sig=tr.signature(d,headers); task=tr.probe_task(d,headers); self.runner.start(task)
        except (ValueError,OSError,RuntimeError) as e:
            if task: shutil.rmtree(task.out,ignore_errors=True)
            QMessageBox.warning(self,'无法解析',str(e)); return
        self.parsed_tracks=[]; self.chosen_tracks=None; self.parsed_sig=sig
        self.track_status.setText('正在解析清单…'); self.current=task
        self.parse_btn.setEnabled(False); self.pick_btn.setEnabled(False); self.run_btn.setEnabled(False); self.stop_btn.setEnabled(True)
        self.progress.setRange(0,0); self.status.setText('正在解析轨道'); self.append('\n━━ 解析轨道 · 不下载媒体分片 ━━')
    def pick_tracks(self):
        if self.current or not self.parsed_tracks: return
        try:
            if tr.signature(self.data(),self.headers.toPlainText())!=self.parsed_sig: raise ValueError('清单地址或网络设置已更改，请重新解析。')
        except ValueError as e: QMessageBox.warning(self,'需要重新解析',str(e)); return
        tracks=self.parsed_tracks; chosen=self.chosen_tracks if self.chosen_tracks is not None else tr.default_selection(tracks)
        dialog=QDialog(self); dialog.setWindowTitle('手动选择 · '+str(len(tracks))+' 条可用轨道'); dialog.resize(880,620)
        lay=QVBoxLayout(dialog); lay.addWidget(self.label('选择一个视频、任意数量的音轨与字幕。列表字段来自清单；缺失字段不推测。','muted'))
        video=QComboBox(); video.addItem('不下载视频',None)
        for t in tracks:
            if t.kind=='video': video.addItem(t.label(),t.index)
        for i in range(video.count()):
            if video.itemData(i) in chosen: video.setCurrentIndex(i); break
        lay.addWidget(self.label('视频轨道（单选）','section')); lay.addWidget(video)
        lists={}
        for kind in ('audio','sub'):
            header=QHBoxLayout(); items=[t for t in tracks if t.kind==kind]; header.addWidget(self.label(f'{tr.LABELS[kind]}轨道（{len(items)} 条）','section')); header.addStretch()
            lst=QListWidget(); lists[kind]=lst
            for t in items:
                item=QListWidgetItem(t.label()); item.setData(Qt.ItemDataRole.UserRole,t.index); item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable); item.setCheckState(Qt.CheckState.Checked if t.index in chosen else Qt.CheckState.Unchecked); lst.addItem(item)
            def toggle(l,state):
                for i in range(l.count()): l.item(i).setCheckState(state)
            header.addWidget(self.button('全选',lambda l=lst:toggle(l,Qt.CheckState.Checked))); header.addWidget(self.button('清空',lambda l=lst:toggle(l,Qt.CheckState.Unchecked))); lay.addLayout(header); lay.addWidget(lst,1)
        info=self.label('提示：不同音频/字幕组可能不对应所选视频；无视频时分别保存。','muted'); lay.addWidget(info)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel); buttons.button(QDialogButtonBox.StandardButton.Ok).setText('应用选择'); buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('取消')
        def accept():
            ids={video.currentData()} if video.currentData() is not None else set()
            for l in lists.values():
                for i in range(l.count()):
                    if l.item(i).checkState()==Qt.CheckState.Checked: ids.add(l.item(i).data(Qt.ItemDataRole.UserRole))
            try: tr.rules(tracks,ids)
            except ValueError as e: QMessageBox.warning(dialog,'请选择有效轨道',str(e)); return
            self.chosen_tracks=ids; self.track_status.setText(tr.summary(tracks,ids)+' · 覆盖下方规则；点击恢复可取消手动模式')
            if video.currentData() is None: self.fields['format'].setCurrentText('分别保存各轨道')
            dialog.accept()
        buttons.accepted.connect(accept); buttons.rejected.connect(dialog.reject); lay.addWidget(buttons); dialog.exec()
    def finish_probe(self,code,cancelled,task):
        self.parse_btn.setEnabled(True)
        try:
            data=tr.finish_probe(task,code,cancelled)
            if data is None:
                self.track_status.setText('解析已取消 · 恢复规则或重试'); self.status.setText('解析已停止'); return
            self.parsed_tracks=data; self.pick_btn.setEnabled(True)
            self.track_status.setText(f'已解析 {len(data)} 条轨道 · 请应用手动选择（否则不使用解析结果）'); self.status.setText('解析完成')
            if not self.closing: self.pick_tracks()
        except (OSError,ValueError) as e:
            self.track_status.setText('解析失败 · 请重试或恢复规则'); self.status.setText('解析失败'); self.append(str(e))
            if not self.closing: QMessageBox.warning(self,'解析失败',str(e))
    def build_mux(self):
        g=self.tab('02  本地混流'); self.heading(g,0,'合并已下载的 TS / MP4 / VTT / SRT')
        self.video=QLineEdit(); self.video.setPlaceholderText('选择视频文件'); self.row(g,1,'视频',self.video,self.button('浏览',lambda:self.path_picker(self.video)))
        for i,title,attr in [(2,'音频','audio'),(3,'字幕','subs')]:
            lst=QListWidget(); lst.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection); lst.setMaximumHeight(85); setattr(self,attr,lst)
            buttons=QWidget(); layout=QVBoxLayout(buttons); layout.setContentsMargins(0,0,0,0); layout.addWidget(self.button('添加文件',lambda l=lst:self.add_files(l))); layout.addWidget(self.button('移除选中',lambda l=lst:self.remove_files(l))); layout.addStretch(); self.row(g,i,title,lst,buttons)
        self.output=QLineEdit(); self.output.setPlaceholderText('例如 output.mkv'); self.row(g,4,'输出文件',self.output,self.button('另存为',self.pick_output))
        self.note(g,5,'可添加多条独立音轨及文本字幕。未添加音轨时保留视频自带音频；添加后使用所选音轨。原文件不会删除。')
        self.note(g,6,'字幕封装为 SRT（MKV）或 mov_text（MP4），可能丢失样式。不会自动修复复杂时间轴。'); g.setRowStretch(7,1)
    def add_files(self,lst):
        files=QFileDialog.getOpenFileNames(self,'添加轨道',str(Path.home()),'所有文件 (*)')[0]; existing=set(self.items(lst))
        for f in files:
            if f not in existing: lst.addItem(f); existing.add(f)
    @staticmethod
    def items(lst): return [lst.item(i).text() for i in range(lst.count())]
    @staticmethod
    def remove_files(lst):
        for i in sorted([lst.row(x) for x in lst.selectedItems()],reverse=True): lst.takeItem(i)
    def pick_output(self):
        initial=str(Path(self.fields['out'].text())/((Path(self.video.text()).stem or 'output')+'_merged.mkv'))
        p,fmt=QFileDialog.getSaveFileName(self,'保存混流文件',initial,'Matroska (*.mkv);;MP4 (*.mp4)')
        if p: self.output.setText(p if Path(p).suffix else p+('.mp4' if fmt.startswith('MP4') else '.mkv'))
    def build_advanced(self):
        g=self.tab('03  高级选项'); self.heading(g,0,'下载与网络')
        self.row(g,1,'分片线程数',self.spin('threads',1,128),self.check('concurrent','并行下载不同轨道'))
        self.row(g,2,'失败重试次数',self.spin('retries',0,100),self.check('append','追加 URL 查询参数'))
        self.row(g,3,'代理地址',self.line('proxy','可选，例如 http://127.0.0.1:7890'))
        self.row(g,4,'独立字幕格式',self.combo('subformat',['VTT','SRT']))
        self.heading(g,5,'HTTP 请求头（每行 Name: Value）'); self.headers=QPlainTextEdit(); self.headers.setPlaceholderText('Referer: https://example.com/\nUser-Agent: ...'); self.headers.setMinimumHeight(110); g.addWidget(self.headers,6,0,1,4)
        self.note(g,7,'URL、请求头与代理不写入 GUI 配置。底层程序日志仍可能含敏感信息，请勿随意分享。'); g.setRowStretch(8,1)
    def build_tools(self):
        g=self.tab('04  工具设置'); self.heading(g,0,'本地程序路径')
        for i,key,title in [(1,'re','N_m3u8DL-RE'),(2,'ffmpeg','FFmpeg'),(3,'tmp','临时目录')]:
            w=self.line(key); self.row(g,i,title,w,self.button('浏览',lambda x=w,d=key=='tmp':self.path_picker(x,d)))
        g.addWidget(self.check('no_config','不加载 RE 的默认配置（新版 --no-config）'),4,1,1,3)
        g.addWidget(self.check('modern','新版兼容：明确关闭点播交互选段'),5,1,1,3)
        g.addWidget(self.button('检测工具版本',self.check_tools),6,1); g.addWidget(self.button('保存设置',lambda:self.save(True)),6,2)
        self.note(g,7,'可执行文件可位于 bin/、程序目录、系统 PATH 或手动指定路径。下载引擎及 FFmpeg 不随本项目分发。')
        self.note(g,8,'建议使用官方发行版。仅当所用版本支持对应命令行参数时，开启上面的新版选项。'); self.row(g,9,'日志编码',self.combo('encoding',c.ENCODINGS)); g.setRowStretch(10,1)
    def data(self):
        result={}
        for k,w in self.fields.items():
            if isinstance(w,QCheckBox): result[k]=w.isChecked()
            elif isinstance(w,QComboBox): result[k]=w.currentText()
            elif isinstance(w,QSpinBox): result[k]=str(w.value())
            else: result[k]=w.text()
        return result
    def save(self,show=False):
        try: c.save_settings(self.data())
        except OSError as e:
            if show: QMessageBox.warning(self,'保存失败',str(e))
            else: self.append('设置保存失败：'+str(e))
        else:
            if show: QMessageBox.information(self,'工具设置','设置已保存。')
    def task(self,preview=False):
        d=self.data()
        if self.tabs.currentIndex()==1:
            args=c.local_mux_args(d['ffmpeg'],self.video.text(),self.items(self.audio),self.items(self.subs),self.output.text(),preview); return c.Task('本地混流',args,str(Path(args[-1]).parent),'mux',d['encoding'])
        if self.parsed_sig is not None:
            if self.chosen_tracks is None: raise ValueError('请先应用解析结果中的轨道选择，或点击恢复规则选择。')
            d=tr.apply_selection(d,self.headers.toPlainText(),self.parsed_tracks,self.chosen_tracks,self.parsed_sig)
        return c.Task(d['name'].strip() or '下载任务',c.download_args(d,self.headers.toPlainText(),preview),str(Path(d['out']).expanduser().resolve()),encoding=d['encoding'])
    def tab_changed(self,i): self.run_btn.setText('开始混流' if i==1 else '开始下载')
    def run(self):
        if self.current: return
        try: task=self.task(); self.runner.start(task)
        except (ValueError,OSError,RuntimeError) as e: QMessageBox.warning(self,'无法启动',str(e)); return
        self.current=task; self.last_out=task.out; self.run_btn.setEnabled(False); self.stop_btn.setEnabled(True); self.progress.setRange(0,0); self.status.setText('正在运行'); self.append(f'\n[{datetime.now():%H:%M:%S}] {task.name}\n输出目录：{task.out}'); self.save()
    def stop(self):
        if self.current and QMessageBox.question(self,'停止任务','终止当前任务可能留下不完整文件。确定停止？')==QMessageBox.StandardButton.Yes:
            self.stop_btn.setEnabled(False); self.status.setText('正在停止'); self.runner.stop()
    def preview(self):
        try: cmd=c.command_text(self.task(True).args)
        except (ValueError,OSError) as e: QMessageBox.warning(self,'参数检查',str(e)); return
        dialog=QDialog(self); dialog.setWindowTitle('命令预览（可能包含敏感信息）'); dialog.resize(820,290); lay=QVBoxLayout(dialog); lay.addWidget(self.label('仅供检查。实际执行使用参数数组，不通过 shell。','muted')); text=QPlainTextEdit(cmd); text.setReadOnly(True); lay.addWidget(text); lay.addWidget(self.button('复制完整命令',lambda:QApplication.clipboard().setText(cmd))); dialog.exec()
    def append(self,line): self.log.appendPlainText(str(line))
    def drain(self):
        for _ in range(300):
            try: kind,data=self.events.get_nowait()
            except queue.Empty: break
            if kind in ('log','check'): self.append(data)
            elif kind=='done':
                code,cancelled,task=data; self.current=None; self.run_btn.setEnabled(True); self.stop_btn.setEnabled(False); self.progress.setRange(0,1); self.progress.setValue(0)
                if task.kind=='probe':
                    self.finish_probe(code,cancelled,task)
                    if self.closing: self.close(); return
                    continue
                msg=c.result_message(code,cancelled,task)
                self.status.setText(msg); self.append(msg)
                if self.closing: self.close(); return
    def check_tools(self):
        d=self.data()
        def worker():
            for k,default,flag in [('re','N_m3u8DL-RE','--version'),('ffmpeg','ffmpeg','-version')]:
                try:
                    path=c.find_executable(d[k],default); code,line=c.tool_version(path,flag,d['encoding']); msg=f'{default} · '+('自检通过' if code==0 else '自检失败')+f' · 退出码 {c.exit_detail(code)}\n{path}\n{line}'
                except Exception as e: msg=f'{default} · {e}'
                self.events.put(('check',msg))
        threading.Thread(target=worker,daemon=True).start()
    def open_folder(self):
        path=self.last_out if self.current else (str(Path(self.output.text()).expanduser().resolve().parent) if self.tabs.currentIndex()==1 and self.output.text() else self.fields['out'].text()); p=Path(path or '.').expanduser().resolve()
        if not p.is_dir(): QMessageBox.information(self,'输出目录','目录尚不存在。启动任务后将创建。'); return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))): QMessageBox.warning(self,'打开失败',str(p))
    def closeEvent(self,event):
        if self.current:
            event.ignore()
            if not self.closing and QMessageBox.question(self,'退出','当前任务仍在运行。终止后退出？')==QMessageBox.StandardButton.Yes:
                self.closing=True; self.runner.stop(); self.status.setText('正在停止后退出'); self.stop_btn.setEnabled(False)
            return
        self.save(); event.accept()

def main():
    app=QApplication(sys.argv); app.setStyle('Fusion'); app.setStyleSheet(STYLE); app.setApplicationName('RE Stream Desk')
    window=Desk(); window.show(); return app.exec()

if __name__=='__main__': sys.exit(main())
