import unittest, tempfile, sys, shutil, subprocess, json, queue, time, os
from pathlib import Path
import core as c

class CoreTests(unittest.TestCase):
    def settings(self): return {**c.DEFAULTS,'url':'https://example.com/master.m3u8?token=a&b=c','out':str(Path.home()/'Downloads'),'name':'中文 test'}
    def test_default_mux(self):
        a=c.download_args(self.settings(),preview=True)
        for flag,val in [('-sv','best'),('-sa','all'),('-ss','all'),('--save-name','中文 test'),('--sub-format','VTT')]: self.assertEqual(a[a.index(flag)+1],val)
        self.assertIn('format=mkv:muxer=ffmpeg:keep=true',a[a.index('-M')+1])
    def test_separate_tracks(self):
        d=self.settings(); d.update(format='分别保存各轨道',audio='不下载',sub='不下载')
        a=c.download_args(d,preview=True); self.assertNotIn('-M',a); self.assertEqual(a[a.index('-da')+1],'all'); self.assertEqual(a[a.index('-ds')+1],'all')
    def test_headers_safe(self):
        a=c.download_args(self.settings(),'Referer: https://example.com/?x=1&y=2\nUser-Agent: A B',True)
        self.assertIn('Referer: https://example.com/?x=1&y=2',a); self.assertIn('User-Agent: A B',a)
        with self.assertRaises(ValueError): c.parse_headers('Bad line')
    def test_invalid_parameters(self):
        for k,v in [('threads','0'),('name','../evil'),('name','CON'),('url','file:///tmp/manifest'),('proxy','not a URL')]:
            d=self.settings(); d[k]=v
            with self.assertRaises(ValueError): c.download_args(d,preview=True)
    def test_windows_colon_in_mux(self):
        d=self.settings(); d['ffmpeg']=r'C:\Program Files\FFmpeg\ffmpeg.exe'; a=c.download_args(d,preview=True)
        self.assertIn(r'bin_path=C\:\Program Files\FFmpeg\ffmpeg.exe',a[a.index('-M')+1])
    def wait_done(self,ev):
        end=time.monotonic()+10
        while time.monotonic()<end:
            kind,value=ev.get(timeout=max(.1,end-time.monotonic()))
            if kind=='done': return value
        self.fail('process timed out')
    def test_runner(self):
        with tempfile.TemporaryDirectory() as td:
            ev=queue.Queue(); r=c.Runner(ev); r.start(c.Task('test',[sys.executable,'-c','print("hello")'],td)); self.assertEqual(ev.get(timeout=10),('log','hello')); self.assertEqual(self.wait_done(ev)[:2],(0,False)); r.thread.join(2)
    def test_stop(self):
        with tempfile.TemporaryDirectory() as td:
            ev=queue.Queue(); r=c.Runner(ev); r.start(c.Task('test',[sys.executable,'-u','-c','import time; print("ready"); time.sleep(30)'],td)); self.assertEqual(ev.get(timeout=10),('log','ready')); r.stop(); result=self.wait_done(ev); self.assertTrue(result[1]); self.assertNotEqual(result[0],0); r.thread.join(2)
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg tools unavailable')
    def test_real_three_tracks(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); video=root/'视频.ts'; audio=root/'audio.ts'; sub=root/'subtitle.vtt'
            ff=shutil.which('ffmpeg'); fp=shutil.which('ffprobe')
            def run(args): subprocess.run([ff,'-v','error','-y',*args],check=True,capture_output=True,timeout=15)
            run(['-f','lavfi','-i','color=c=black:s=160x90:r=10:d=2','-c:v','libx264','-an','-f','mpegts',str(video)])
            run(['-f','lavfi','-i','sine=frequency=440:duration=2','-c:a','aac','-f','mpegts',str(audio)])
            sub.write_text('WEBVTT\n\n00:00:00.000 --> 00:00:01.500\nTest subtitle\n',encoding='utf-8')
            for ext,codec in [('mkv','subrip'),('mp4','mov_text')]:
                out=root/('result.'+ext); args=c.local_mux_args(ff,str(video),[str(audio)],[str(sub)],str(out)); subprocess.run(args,check=True,capture_output=True,timeout=15)
                j=json.loads(subprocess.check_output([fp,'-v','error','-show_streams','-of','json',str(out)],timeout=10)); self.assertEqual([s['codec_type'] for s in j['streams']],['video','audio','subtitle']); self.assertEqual([s['codec_name'] for s in j['streams']],['h264','aac',codec]); self.assertTrue(all(x.exists() for x in [video,audio,sub]));
                with self.assertRaises(ValueError): c.local_mux_args(ff,str(video),[str(audio)],[str(sub)],str(out))

if __name__=='__main__': unittest.main(verbosity=2)
