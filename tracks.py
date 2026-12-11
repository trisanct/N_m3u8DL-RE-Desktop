"""Native RE metadata probing and exact track filters; shared by Qt and Tk."""
from __future__ import annotations
import json, re, tempfile, shutil
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
import core as c

KINDS = ('video','audio','sub')
LABELS = {'video':'视频','audio':'音频','sub':'字幕'}

@dataclass(frozen=True)
class Track:
    index: int
    kind: str
    url: str
    name: str = ''
    lang: str = ''
    resolution: str = ''
    bandwidth: int = 0
    codecs: str = ''
    fps: str = ''
    channels: str = ''
    group: str = ''
    audio_group: str = ''
    sub_group: str = ''
    default: str = ''
    extra: str = ''

    def label(self):
        fields = [f'#{self.index+1:02d}', self.resolution if self.kind=='video' else self.lang,
                  self.name, f'{self.bandwidth/1000:,.0f} kbps' if self.bandwidth else '', self.codecs,
                  f'{self.fps} fps' if self.fps else '', f'{self.channels} ch' if self.channels else '',
                  f'组: {self.group}' if self.group else '',
                  f'音频组: {self.audio_group}' if self.audio_group else '',
                  f'字幕组: {self.sub_group}' if self.sub_group else '', self.extra]
        return '  |  '.join(x for x in fields if x)


def read_metadata(path):
    path=Path(path)
    if path.stat().st_size > 80*1024*1024: raise ValueError('轨道元数据过大。请尝试更短的清单。')
    raw=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(raw,list) or not raw: raise ValueError('没有可用的轨道元数据。')
    result=[]
    for i,item in enumerate(raw):
        if not isinstance(item,dict): raise ValueError('无法识别的轨道元数据格式。')
        d={str(k).lower():v for k,v in item.items()}
        media=d.get('mediatype')
        kind={None:'video','':'video','VIDEO':'video','AUDIO':'audio','SUBTITLES':'sub','SUBTITLE':'sub'}.get(str(media).upper() if media is not None else None)
        if kind is None: raise ValueError(f'不支持的媒体类型：{media}')
        def s(key): return str(d[key]) if d.get(key) is not None else ''
        url=s('url')
        if not url or any(x in url for x in '\r\n\x00'): raise ValueError('有轨道没有有效 URL，无法精确选择。')
        try: bw=int(d.get('bandwidth') or 0)
        except (ValueError,TypeError): bw=0
        result.append(Track(i,kind,url,s('name'),s('language'),s('resolution'),bw,s('codecs'),s('framerate'),s('channels'),s('groupid'),s('audioid'),s('subtitleid'),s('default'),' / '.join(filter(None,[s('videorange'),s('characteristics'),s('role')]))))
    return result


def signature(d, headers):
    # Output directory/name/format can change without invalidating parsed tracks.
    return tuple(d.get(k) for k in ('url','re','ffmpeg','proxy','append','no_config','modern'))+(tuple(c.parse_headers(headers)),)


def probe_task(d, headers):
    src=c.validate_input(d['url'])
    # Native CLI accepts HLS, DASH and ISM. Limit this version's manual mode to HLS
    # (DASH multi-period stream identity may be non-unique); URL extension can be absent.
    suffix=urlsplit(src).path.lower()
    if suffix.endswith(('.mpd','.ism','.isml','/manifest')): raise ValueError('本版手动选择仅针对 HLS / M3U8；MPD/ISM 请用原有规则模式。')
    exe=c.find_executable(d['re'],'N_m3u8DL-RE')
    ff=c.find_executable(d['ffmpeg'],'ffmpeg')
    args=[exe,src,'--ffmpeg-binary-path',ff,'--skip-download','--write-meta-json','true','--auto-select','--no-log','--no-ansi-color','--disable-update-check','--ui-language','zh-CN']
    if d.get('no_config'): args+=['--no-config']
    if d.get('modern'): args+=['--vod-select-parts','false']
    if d.get('append'): args+=['--append-url-params']
    if d.get('proxy','').strip():
        p=d['proxy'].strip()
        if urlsplit(p).scheme.lower() not in ('http','https','socks5','socks4','socks4a') or not urlsplit(p).hostname: raise ValueError('代理地址格式无效。')
        args+=['--custom-proxy',p]
    args+=c.parse_headers(headers)
    root=tempfile.mkdtemp(prefix='re-gui-probe-')
    args+=['--tmp-dir',root,'--save-dir',root,'--save-name','__re_gui_probe']
    return c.Task('解析轨道（不下载媒体分片）',args,root,'probe',d.get('encoding','自动识别'))


def finish_probe(task, code, cancelled):
    try:
        if cancelled: return None
        if code!=0 or task.failure or task.error_log: raise ValueError(c.result_message(code,cancelled,task)+'；请检查日志、URL、请求头及下载器版本。')
        paths=list(Path(task.out).rglob('meta.json'))
        if len(paths)!=1: raise ValueError('未找到唯一的 meta.json；请确认链接是 HLS 清单，且下载器支持 --write-meta-json。')
        # Reject obvious DASH/MSS manifests even when source URL is extensionless.
        root=paths[0].parent
        for p in root.iterdir():
            if p.suffix.lower() in ('.mpd','.ism','.isml'): raise ValueError('当前手动选择只支持 HLS，其他格式请使用规则模式。')
        return read_metadata(paths[0])
    finally:
        shutil.rmtree(task.out,ignore_errors=True)


def default_selection(tracks):
    video=sorted([t for t in tracks if t.kind=='video'],key=lambda x:-x.bandwidth)
    result={video[0].index} if video else set()
    v=video[0] if video else None
    for t in tracks:
        if t.kind=='audio' and (not v or not v.audio_group or t.group==v.audio_group): result.add(t.index)
        if t.kind=='sub' and (not v or not v.sub_group or t.group==v.sub_group): result.add(t.index)
    return result


def exact_regex(value):
    # Literal .NET regex without colon/equals/quote tokens in complex parameter parser.
    # ASCII punctuation that is special to regex or CLI is represented by hex escapes.
    return ''.join(ch if ch.isascii() and (ch.isalnum() or ch in '/_-%~') else (f'\\x{ord(ch):02x}' if ord(ch)<256 else f'\\u{ord(ch):04x}' if ord(ch)<=65535 else ''.join(f'\\u{n:04x}' for n in (0xd800+((ord(ch)-0x10000)>>10),0xdc00+((ord(ch)-0x10000)&1023)))) for ch in value)


def rules(tracks, chosen):
    chosen=set(chosen)
    if not chosen or not chosen.issubset({t.index for t in tracks}): raise ValueError('至少选择一条有效轨道。')
    if sum(t.index in chosen and t.kind=='video' for t in tracks)>1: raise ValueError('视频只能选择一条。')
    result={}
    for kind in KINDS:
        selected=[t for t in tracks if t.kind==kind and t.index in chosen]
        if not selected:
            result[kind]=None; continue
        urls=sorted({t.url for t in selected})
        if any(t.kind==kind and t.index not in chosen and t.url in urls for t in tracks):
            raise ValueError(f'{LABELS[kind]}存在共享同一 URL 的轨道；当前无法独立精确区分，请同时选择共享 URL 的轨道或使用规则模式。')
        result[kind]='url=^('+'|'.join(exact_regex(u) for u in urls)+')$:for=all'
    return result


def apply_selection(d, headers, tracks, chosen, parsed_sig):
    if signature(d,headers)!=parsed_sig: raise ValueError('清单地址、工具或网络参数已修改，请重新解析轨道，或恢复规则选择。')
    result=dict(d)
    result['_manual_rules']=rules(tracks,chosen)
    # Subtitle/audio-only workflows should retain the raw files instead of guessing a container.
    if not result['_manual_rules']['video']:
        result['format']='分别保存各轨道'
    return result


def summary(tracks, chosen):
    return '手动：'+' / '.join(f'{LABELS[k]} {sum(t.kind==k and t.index in chosen for t in tracks)}' for k in KINDS)
