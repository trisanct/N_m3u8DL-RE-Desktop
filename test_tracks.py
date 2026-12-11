import json, tempfile, unittest, re, sys, os, queue, shutil
from pathlib import Path
import core as c
import tracks as tr

FIXTURE=[
 {'Url':'https://example.test/v/1080.m3u8?token=x+y:1&foo=a.b','Resolution':'1920x1080','Bandwidth':6200000,'Codecs':'avc1.640028','FrameRate':29.97,'AudioId':'a1','SubtitleId':'s1'},
 {'Url':'https://example.test/v/720.m3u8?token=x','Resolution':'1280x720','Bandwidth':2800000,'Codecs':'avc1','AudioId':'a2','SubtitleId':'s1'},
 {'MediaType':'AUDIO','Url':'https://example.test/a/jp.m3u8','Name':'日本語','Language':'ja','GroupId':'a1','Channels':'2'},
 {'MediaType':'AUDIO','Url':'https://example.test/a/en.m3u8','Name':'English','Language':'en','GroupId':'a1','Channels':'6'},
 {'MediaType':'AUDIO','Url':'https://example.test/a/jp2.m3u8','Name':'日本語','Language':'ja','GroupId':'a2','Channels':'2'},
 {'MediaType':'SUBTITLES','Url':'https://example.test/s/zh.m3u8','Name':'简体中文','Language':'zh-Hans','GroupId':'s1'},
 {'MediaType':'SUBTITLES','Url':'https://example.test/s/en.m3u8','Name':'English','Language':'en','GroupId':'s1'}]

class TrackTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup); self.root=Path(self.temp.name)
        self.meta=self.root/'meta.json'; self.meta.write_text(json.dumps(FIXTURE),encoding='utf8'); self.tracks=tr.read_metadata(self.meta)
        self.d={**c.DEFAULTS,'url':'https://example.test/master.m3u8','out':str(self.root)}
    def test_meta(self):
        self.assertEqual([sum(t.kind==k for t in self.tracks) for k in tr.KINDS],[2,3,2]); self.assertEqual(self.tracks[0].bandwidth,6200000); self.assertIn('1920x1080',self.tracks[0].label()); self.assertIn('6 ch',self.tracks[3].label())
    def test_defaults_linked_group(self): self.assertEqual(tr.default_selection(self.tracks),{0,2,3,5,6})
    def test_exact_url_rules(self):
        selected={0,2,3,5}; rules=tr.rules(self.tracks,selected)
        for kind,rule in rules.items():
            regex=rule[len('url='):-len(':for=all')]; self.assertNotIn(':',regex)
            self.assertEqual({t.index for t in self.tracks if t.kind==kind and re.fullmatch(regex,t.url)}, {t.index for t in self.tracks if t.kind==kind and t.index in selected})
        self.assertNotRegex('https://example.test/v/1080Xm3u8?token=x+y:1&foo=a.b',rules['video'][4:-8])
    def test_manual_args(self):
        d=tr.apply_selection(self.d,'',self.tracks,{1,4,5},tr.signature(self.d,'')); a=c.download_args(d,preview=True)
        self.assertEqual(a[a.index('-sv')+1],tr.rules(self.tracks,{1,4,5})['video']); self.assertEqual(a[a.index('-sa')+1],tr.rules(self.tracks,{1,4,5})['audio']); self.assertEqual(a[a.index('--auto-select')+1],'false'); self.assertIn('-M',a)
    def test_none_and_audio_only(self):
        with self.assertRaises(ValueError): tr.rules(self.tracks,set())
        with self.assertRaises(ValueError): tr.rules(self.tracks,{0,1})
        d=tr.apply_selection(self.d,'',self.tracks,{2,3},tr.signature(self.d,'')); a=c.download_args(d,preview=True); self.assertNotIn('-M',a); self.assertIn('-dv',a); self.assertIn('-ds',a)
    def test_stale_and_output_changes(self):
        sig=tr.signature(self.d,'Referer: https://example.test')
        for d,headers in [({**self.d,'url':'https://example.test/new.m3u8'},'Referer: https://example.test'),(self.d,'Referer: https://other.test'),({**self.d,'append':True},'Referer: https://example.test')]:
            with self.assertRaises(ValueError): tr.apply_selection(d,headers,self.tracks,{0},sig)
        self.assertIn('_manual_rules',tr.apply_selection({**self.d,'name':'new'},'Referer: https://example.test',self.tracks,{0},sig))
    def test_duplicate_url(self):
        from dataclasses import replace
        tracks=self.tracks+[replace(self.tracks[2],index=7,name='duplicate')]
        with self.assertRaises(ValueError): tr.rules(tracks,{0,2})
        self.assertIn('audio',tr.rules(tracks,{0,2,7}))
    def test_bad_metadata(self):
        self.meta.write_text('{}'); self.assertRaises(ValueError,tr.read_metadata,self.meta)
        self.meta.write_text('[{"MediaType":"BOGUS","Url":"x"}]'); self.assertRaises(ValueError,tr.read_metadata,self.meta)
    @unittest.skipIf(os.name=='nt','POSIX fake executable')
    def test_probe_fake_engine(self):
        fake=self.root/'fake-re'; fake.write_text('#!'+sys.executable+'\nimport sys,json,pathlib\na=sys.argv\nassert "--skip-download" in a\nassert a[a.index("--write-meta-json")+1]=="true"\np=pathlib.Path(a[a.index("--tmp-dir")+1])/a[a.index("--save-name")+1]\np.mkdir(parents=True)\n(p/"meta.json").write_text('+repr(json.dumps(FIXTURE))+')\nprint("mock probe complete")\n'); fake.chmod(0o755)
        task=tr.probe_task({**self.d,'re':str(fake),'ffmpeg':sys.executable},'Referer: https://example.test'); self.addCleanup(shutil.rmtree,task.out,True); self.assertIn('Referer: https://example.test',task.args)
        ev=queue.Queue(); runner=c.Runner(ev); runner.start(task)
        while True:
            kind,value=ev.get(timeout=10)
            if kind=='done': break
        runner.thread.join(2); self.assertEqual(value[:2],(0,False)); result=tr.finish_probe(task,*value[:2]); self.assertEqual(len(result),7); self.assertFalse(Path(task.out).exists())
    def test_cleanup_on_failure(self):
        p=tempfile.mkdtemp(); task=c.Task('probe',[],p,'probe')
        with self.assertRaises(ValueError): tr.finish_probe(task,1,False)
        self.assertFalse(Path(p).exists())

if __name__=='__main__': unittest.main(verbosity=2)
