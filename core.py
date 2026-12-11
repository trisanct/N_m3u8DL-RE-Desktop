#!/usr/bin/env python3
"""RE GUI — local desktop frontend for N_m3u8DL-RE and FFmpeg."""
from __future__ import annotations
import json, os, re, shutil, signal, subprocess, sys, threading, queue, shlex, locale
from pathlib import Path
from dataclasses import dataclass
from urllib.parse import urlsplit

APP = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
CONFIG = (Path(os.environ.get('APPDATA', str(Path.home()))) / 'RE-GUI' if os.name == 'nt' else Path.home()/'.config'/'re-gui') / 'settings.json'
BG, PANEL, INK, MUTED, ACCENT = '#eef2f7', '#ffffff', '#18263a', '#60738a', '#245fda'
VIDEO = {'最佳画质':'best','最低画质':'worst','1080p':'res=x1080$:for=best','720p':'res=x720$:for=best','2160p / 4K':'res=x2160$:for=best','自定义规则':None}
AUDIO = {'全部音轨':'all','最佳音轨':'best','不下载':None,'自定义规则':None}
SUBS = {'全部字幕':'all','不下载':None,'自定义规则':None}
FORMATS = {'MKV · 多音轨 / 多字幕':'mkv','MP4 · 通用兼容':'mp4','分别保存各轨道':None}
ENCODINGS = ('自动识别', 'UTF-8', 'GB18030', 'CP932', '系统编码')
ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07]*(?:\x07|\x1b\\)')


def find_executable(value, default):
    value = str(value).strip().strip('"') or default
    p = Path(value).expanduser()
    candidates = [p, APP/p, APP/'bin'/p] if not p.is_absolute() else [p]
    if os.name == 'nt' and p.suffix.lower() != '.exe':
        candidates += [x.with_suffix('.exe') for x in candidates]
    for candidate in candidates:
        if candidate.is_file() and (os.name == 'nt' or os.access(candidate, os.X_OK)):
            return str(candidate.resolve())
    found = shutil.which(value)
    if found:
        return str(Path(found).resolve())
    raise ValueError(f'找不到 {default}。请在「工具设置」选择可执行文件。')


def command_text(args):
    # Display only; execution always uses the argument array and never a shell.
    return subprocess.list2cmdline(args) if os.name == 'nt' else shlex.join(args)


def validate_input(value):
    value = value.strip()
    if not value or '\n' in value or '\r' in value:
        raise ValueError('请输入一条 M3U8 / MPD 链接或选择本地清单。')
    if urlsplit(value).scheme.lower() in ('http','https'):
        if not urlsplit(value).netloc:
            raise ValueError('链接缺少有效的域名。')
        return value
    p = Path(value).expanduser()
    if p.is_file():
        return str(p.resolve())
    raise ValueError('请输入 http(s) 链接或有效的本地清单文件。')


def positive_int(value, field, lo, hi):
    try: n = int(value)
    except (ValueError, TypeError): raise ValueError(f'{field}必须是整数。') from None
    if not lo <= n <= hi: raise ValueError(f'{field}必须在 {lo}–{hi} 之间。')
    return str(n)


def parse_headers(text):
    headers = []
    for line in text.splitlines():
        line = line.strip()
        if not line: continue
        if ':' not in line or not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", line.split(':', 1)[0].strip()):
            raise ValueError('请求头格式应为 Name: Value，每行一条。')
        headers += ['-H', line]
    return headers


def selected_rule(mode, choices, custom):
    if mode not in choices: raise ValueError('轨道选项无效。')
    if mode == '自定义规则':
        if not custom.strip(): raise ValueError('请输入自定义轨道规则。')
        return custom.strip()
    return choices[mode]


def download_args(d, headers='', preview=False):
    exe = (d['re'].strip() or 'N_m3u8DL-RE') if preview else find_executable(d['re'], 'N_m3u8DL-RE')
    ff = (d['ffmpeg'].strip() or 'ffmpeg') if preview else find_executable(d['ffmpeg'], 'ffmpeg')
    src = validate_input(d['url'])
    name = d['name'].strip()
    if name and (name in ('.','..') or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or name.endswith(('.', ' '))):
        raise ValueError('文件名请不要包含路径、特殊字符或末尾的点。')
    if name and re.fullmatch(r'(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?', name, re.I):
        raise ValueError('输出名称不能是系统保留名称。')
    if not d['out'].strip(): raise ValueError('请选择保存目录。')
    out = str(Path(d['out']).expanduser().resolve())
    args = [exe, src, '--save-dir', out, '--thread-count', positive_int(d['threads'],'线程数',1,128), '--download-retry-count', positive_int(d['retries'],'重试次数',0,100), '--ffmpeg-binary-path', ff, '--no-ansi-color', '--no-log', '--disable-update-check', '--write-meta-json', 'false', '--ui-language', 'zh-CN']
    if d.get('no_config'): args += ['--no-config']
    if name: args += ['--save-name', name]
    if d['tmp'].strip(): args += ['--tmp-dir', str(Path(d['tmp']).expanduser().resolve())]
    for mode, choices, custom, select, drop in [(d['video'],VIDEO,d['vrule'],'-sv','-dv'),(d['audio'],AUDIO,d['arule'],'-sa','-da'),(d['sub'],SUBS,d['srule'],'-ss','-ds')]:
        val = d['_manual_rules'][{'-sv':'video','-sa':'audio','-ss':'sub'}[select]] if '_manual_rules' in d else selected_rule(mode, choices, custom)
        args += [select,val] if val else [drop,'all']
    if '_manual_rules' in d: args += ['--auto-select','false']
    args += ['--sub-format',d['subformat']]
    fmt = FORMATS[d['format']]
    if fmt:
        mux_path = ff.replace(':', r'\:')
        args += ['-M', f'format={fmt}:muxer=ffmpeg:keep={str(bool(d["keep"])).lower()}:bin_path={mux_path}']
    if d['concurrent']: args += ['-mt']
    if d['append']: args += ['--append-url-params']
    if d['proxy'].strip():
        proxy=d['proxy'].strip()
        if urlsplit(proxy).scheme.lower() not in ('http','https','socks5','socks4','socks4a') or not urlsplit(proxy).hostname:
            raise ValueError('代理需为有效的 http(s) / socks URL。')
        args += ['--custom-proxy', proxy]
    args += parse_headers(headers)
    if d.get('modern'): args += ['--vod-select-parts','false']
    if os.name=='nt' and len(subprocess.list2cmdline(args))>30000: raise ValueError('选择的轨道 URL 太多或太长，超出 Windows 命令行限制；请减少轨道或使用规则模式。')
    return args


def local_mux_args(ffmpeg, video, audio, subs, output, preview=False):
    exe = (ffmpeg.strip() or 'ffmpeg') if preview else find_executable(ffmpeg,'ffmpeg')
    if not video.strip() or not output.strip(): raise ValueError('请选择视频文件和输出文件。')
    inputs = [str(Path(x).expanduser().resolve()) for x in [video,*audio,*subs]]
    out = str(Path(output).expanduser().resolve())
    if Path(out).suffix.lower() not in ('.mkv','.mp4'): raise ValueError('输出扩展名必须为 .mkv 或 .mp4。')
    if out in inputs: raise ValueError('输出不能覆盖输入文件。')
    if any(not Path(x).is_file() for x in inputs): raise ValueError('有输入文件不存在，请重新选择。')
    if Path(out).exists(): raise ValueError('输出文件已存在，请更换文件名（不自动覆盖）。')
    args = [exe, '-hide_banner','-nostdin','-n']
    for path in inputs: args += ['-i',path]
    args += ['-map','0:v:0']
    if audio:
        for i in range(1,len(audio)+1): args += ['-map',f'{i}:a:0']
    else: args += ['-map','0:a?']
    for i in range(len(audio)+1,len(inputs)): args += ['-map',f'{i}:s:0']
    args += ['-c:v','copy','-c:a','copy']
    if subs: args += ['-c:s','mov_text' if out.lower().endswith('.mp4') else 'srt']
    if out.lower().endswith('.mp4'): args += ['-movflags','+faststart']
    return args + [out]


@dataclass
class Task:
    name: str
    args: list[str]
    out: str
    kind: str = 'download'
    encoding: str = '自动识别'
    failure: str = ''
    error_log: bool = False


def decode_log(data, mode='自动识别'):
    # Decode complete byte records, never individual read chunks of a multibyte character.
    preferred = locale.getpreferredencoding(False)
    if mode != '自动识别':
        return data.decode(preferred if mode=='系统编码' else mode, errors='replace')
    # A permissive Western single-byte codec would swallow CJK bytes as mojibake.
    # Prefer the system codec first only for East Asian locales; allow manual override.
    east_asian = preferred.lower().replace('-', '') in {'cp936','gbk','gb2312','gb18030','cp932','shiftjis','cp950','big5','cp949','euckr'}
    candidates = ('utf-8-sig', preferred, 'gb18030', 'cp932') if east_asian else ('utf-8-sig', 'gb18030', 'cp932', preferred)
    for enc in dict.fromkeys(candidates):
        try: return data.decode(enc, errors='strict')
        except (UnicodeError, LookupError): pass
    return data.decode('utf-8', errors='replace')


# CR progress redraws and LF logs both delimit records. Some RE consoles concatenate rows.
LOG_START = re.compile(r'\d{2}:\d{2}:\d{2}\.\d{3}\s+(?:INFO|WARN|ERROR|FATAL|DEBUG|TRACE)\s*:')
TRACK_START = re.compile(r'(?:Vid|Aud|Sub) (?=.{0,500}?-{3,}\s*\d+/\d+)', re.DOTALL)
PROGRESS = re.compile(r'^((?:Vid|Aud|Sub) .+?)\s*-{3,}\s*(\d+)/(\d+)\s*([\d.]+)%')
ERROR_LOG = re.compile(r'\b(?:ERROR|FATAL)\s*:\s*(.*)', re.I)


def log_records(stream, encoding):
    pending=b''
    while True:
        chunk=stream.read1(8192) if hasattr(stream,'read1') else stream.read(8192)
        if not chunk: break
        parts=re.split(rb'[\r\n]+', pending+chunk)
        pending=parts.pop()
        for raw in parts:
            if raw: yield decode_log(raw,encoding)
        # Bound the buffer even if a tool never emits a newline. Keep the tail for a
        # potential split multibyte character by cutting only at an ASCII space.
        if len(pending)>131072:
            cut=pending.rfind(b' ',0,65536)
            if cut>0:
                yield decode_log(pending[:cut],encoding); pending=pending[cut+1:]
            elif len(pending)>1048576:
                yield decode_log(pending[:65536],encoding); pending=pending[65536:]
    if pending: yield decode_log(pending,encoding)


def split_log(text):
    text=ANSI.sub('',text).replace('\x00','')
    # Split concatenated RE timestamp messages or track progress rows.
    positions=sorted({0,len(text),*(m.start() for m in LOG_START.finditer(text)),*(m.start() for m in TRACK_START.finditer(text))})
    return [text[a:b].strip() for a,b in zip(positions,positions[1:]) if text[a:b].strip()]


def observe_log(task,line):
    if task.kind not in ('download','probe'): return
    error=ERROR_LOG.search(line)
    if not error: return
    task.error_log=True
    message=error.group(1).strip()
    if re.search(r'\bmux(?:ing)?\s+failed\b',message,re.I):
        task.failure='混流失败 · 已下载轨道可尝试本地混流'
    elif not task.failure and re.fullmatch(r'failed[.!]?',message,re.I):
        task.failure='下载器报告任务失败'


def progress_visible(line, seen):
    m=PROGRESS.match(line)
    if not m: return True
    key=m.group(1).strip(); done,total=int(m.group(2)),int(m.group(3))
    bucket=10 if total and done>=total else min(9,int(10*done/max(total,1)))
    if seen.get(key)==bucket: return False
    seen[key]=bucket
    return True


def exit_detail(code):
    status=code & 0xffffffff
    if status==0xc0000135:
        return f'{code} (0xC0000135) · 缺少 DLL；请使用完整静态版 FFmpeg 或补齐依赖'
    return str(code)


def result_message(code,cancelled,task):
    if cancelled: return '任务已停止'
    if task.failure: return f'{task.failure}（退出码 {exit_detail(code)}）'
    if code!=0: return f'执行失败 · {exit_detail(code)}'
    if task.error_log: return '检测到 ERROR 日志 · 任务未确认成功（退出码 0）'
    if task.kind=='mux':
        try:
            output=Path(task.args[-1]); valid=output.is_file() and output.stat().st_size>0
        except (OSError,IndexError): valid=False
        return '本地混流完成 · 输出文件已生成' if valid else '混流失败 · 未生成有效输出文件（退出码 0）'
    return '下载器已退出（退出码 0）· 请确认输出文件'


def tool_version(path,flag,encoding='自动识别'):
    kw={'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {}
    result=subprocess.run([path,flag],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=12,**kw)
    lines=decode_log(result.stdout,encoding).strip().splitlines()
    return result.returncode, (lines[0] if lines else '无版本输出')


def check_ffmpeg(task):
    # Check the configured FFmpeg before downloading GBs of data for an automatic mux.
    if task.kind=='mux': path=task.args[0]
    elif task.kind=='download' and '-M' in task.args and '--ffmpeg-binary-path' in task.args:
        path=task.args[task.args.index('--ffmpeg-binary-path')+1]
    else: return 0,''
    return tool_version(path,'-version',task.encoding)


class Runner:
    """Threaded subprocess, event queue; process group/tree termination."""
    def __init__(self, events):
        self.events = events
        self.proc = None
        self.cancel = threading.Event()
        self.lock = threading.Lock()
        self.thread = None

    def start(self, task):
        if self.thread and self.thread.is_alive(): raise RuntimeError('已有任务正在运行。')
        self.cancel.clear()
        self.thread = threading.Thread(target=self._run, args=(task,), daemon=True)
        self.thread.start()

    def _run(self, task):
        code = -1
        try:
            Path(task.out).mkdir(parents=True,exist_ok=True)
            if self.cancel.is_set(): return
            try:
                check_code, check_text=check_ffmpeg(task)
            except (OSError, subprocess.SubprocessError) as exc:
                task.failure='FFmpeg 启动自检失败'
                self.events.put(('log',f'FFmpeg 启动自检失败：{exc}'))
                return
            if check_code!=0:
                code=check_code; task.failure='FFmpeg 启动自检失败'
                self.events.put(('log',f'FFmpeg 无法启动：{exit_detail(code)}\n{check_text}'))
                return
            if check_text: self.events.put(('log','FFmpeg 自检通过：'+check_text))
            kwargs = {'creationflags': subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name=='nt' else {'start_new_session':True}
            with self.lock:
                if self.cancel.is_set(): return
                self.proc = subprocess.Popen(task.args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=task.out, **kwargs)
                proc = self.proc
            assert proc.stdout is not None
            seen={}
            with proc.stdout:
                for record in log_records(proc.stdout,task.encoding):
                    for line in split_log(record):
                        observe_log(task,line)
                        if progress_visible(line,seen): self.events.put(('log',line))
            code = proc.wait()
        except Exception as exc:
            task.failure='启动 / 执行失败'
            self.events.put(('log',f'启动 / 执行失败：{exc}'))
        finally:
            with self.lock: self.proc = None
            self.events.put(('done',(code,self.cancel.is_set(),task)))

    def stop(self):
        self.cancel.set()
        def terminate():
            with self.lock: proc = self.proc
            if not proc or proc.poll() is not None: return
            try:
                if os.name == 'nt':
                    subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'], stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW, timeout=10)
                    if proc.poll() is None: proc.kill()
                else:
                    os.killpg(proc.pid,signal.SIGTERM)
                    try: proc.wait(timeout=3)
                    except subprocess.TimeoutExpired: os.killpg(proc.pid,signal.SIGKILL)
            except (OSError, subprocess.SubprocessError):
                try: proc.kill()
                except OSError: pass
        threading.Thread(target=terminate,daemon=True).start()


def load_settings():
    try:
        obj=json.loads(CONFIG.read_text(encoding='utf-8'))
        return obj if isinstance(obj,dict) else {}
    except (OSError,ValueError): return {}



DEFAULTS={'re':'N_m3u8DL-RE','ffmpeg':'ffmpeg','url':'','name':'','out':str(Path.home()/'Downloads'),'tmp':'','threads':'16','retries':'7','video':'最佳画质','audio':'全部音轨','sub':'全部字幕','format':next(iter(FORMATS)),'vrule':'','arule':'','srule':'','subformat':'VTT','proxy':'','keep':True,'concurrent':True,'append':False,'no_config':False,'modern':False,'encoding':'自动识别'}
PERSIST=set(DEFAULTS)-{'url','name','proxy','vrule','arule','srule'}

def save_settings(values):
    CONFIG.parent.mkdir(parents=True,exist_ok=True)
    temp=CONFIG.with_suffix('.tmp')
    temp.write_text(json.dumps({k:values[k] for k in PERSIST if k in values},ensure_ascii=False,indent=2),encoding='utf-8')
    temp.replace(CONFIG)
