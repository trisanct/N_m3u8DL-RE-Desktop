"""Regressions for GBK output, concatenated progress, nonzero status and FFmpeg startup."""
import io, queue, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import core as c

class RegressionTests(unittest.TestCase):
    def test_reported_gbk_mojibake(self):
        raw='日本語'.encode('gbk')
        self.assertEqual(raw.decode('utf8','replace'),'�ձ��Z')
        self.assertEqual(c.decode_log(raw,'GB18030'),'日本語')
        with patch('core.locale.getpreferredencoding',return_value='cp936'):
            self.assertEqual(c.decode_log(raw),'日本語')
        with patch('core.locale.getpreferredencoding',return_value='cp1252'):
            self.assertEqual(c.decode_log(raw),'日本語')

    def test_utf8_and_japanese_override(self):
        s='日本語 — 中文'
        self.assertEqual(c.decode_log(s.encode('utf-8')),s)
        self.assertEqual(c.decode_log('日本語'.encode('cp932'),'CP932'),'日本語')

    def test_multibyte_split_and_cr(self):
        class ShortReads(io.BytesIO):
            def read1(self,n): return self.read(1)
        s='日本語\r正在合并\r\n完成\n'
        self.assertEqual(list(c.log_records(ShortReads(s.encode('gbk')),'GB18030')),['日本語','正在合并','完成'])

    def test_concatenated_progress(self):
        sample='Vid 1920x1080 | 3402 Kbps | 29.97 ------------------------------463/463 100.00%1.03GB - 00:00:00Aud demo-audio | und ------------------------------463/463 100.00%53.65MB - 00:00:00Sub ja | 日本語 ------------------------------90/90 100.00%48.09KB - 00:00:0014:50:31.192 ERROR: Mux failed14:50:31.192 ERROR: Failed'
        lines=c.split_log(sample)
        self.assertEqual(len(lines),5)
        self.assertTrue(lines[3].startswith('14:50:31.192 ERROR: Mux failed'))
        seen={}; self.assertEqual([c.progress_visible(x,seen) for x in lines[:3]],[True]*3)
        self.assertEqual([c.progress_visible(x,seen) for x in lines[:3]],[False]*3)
        task=c.Task('download',[],'')
        for line in lines: c.observe_log(task,line)
        self.assertIn('混流失败',c.result_message(0,False,task))
        self.assertNotIn('完成',c.result_message(0,False,task))

    def test_zero_exit_error_child(self):
        raw='Sub ja | 日本語 --- 90/90 100.00%\r14:50:31.192 ERROR: Mux failed\n14:50:31.192 ERROR: Failed\n'.encode('gbk')
        with tempfile.TemporaryDirectory() as td:
            events=queue.Queue(); runner=c.Runner(events)
            task=c.Task('fake RE',[sys.executable,'-c',f'import sys;sys.stdout.buffer.write({raw!r});sys.exit(0)'],td,encoding='GB18030')
            runner.start(task); runner.thread.join(10); self.assertFalse(runner.thread.is_alive())
            items=list(events.queue); self.assertTrue(any('日本語' in x[1] for x in items if x[0]=='log'))
            code,cancelled,finished=items[-1][1]; self.assertEqual(code,0); self.assertIn('混流失败',c.result_message(code,cancelled,finished))

    def test_other_error_and_cancel(self):
        t=c.Task('download',[],''); c.observe_log(t,'12:00:00.000 ERROR: network error')
        self.assertIn('未确认成功',c.result_message(0,False,t))
        self.assertEqual(c.result_message(0,True,t),'任务已停止')

    def test_dll_code(self):
        for n in (3221225781,-1073741515):
            self.assertIn('0xC0000135',c.exit_detail(n)); self.assertIn('缺少 DLL',c.exit_detail(n))

    def test_ffmpeg_preflight_prevents_download(self):
        with tempfile.TemporaryDirectory() as td:
            task=c.Task('download',['RE','-M','format=mkv','--ffmpeg-binary-path','ffmpeg.exe'],td)
            events=queue.Queue(); runner=c.Runner(events)
            with patch('core.tool_version',return_value=(3221225781,'无版本输出')) as probe,patch('core.subprocess.Popen') as popen:
                runner.start(task); runner.thread.join(10); self.assertFalse(runner.thread.is_alive())
                probe.assert_called_once_with('ffmpeg.exe','-version','自动识别'); popen.assert_not_called()
            code,cancelled,finished=list(events.queue)[-1][1]; self.assertIn('FFmpeg 启动自检失败',c.result_message(code,cancelled,finished)); self.assertIn('0xC0000135',c.result_message(code,cancelled,finished))

    def test_mux_output_verified(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/'result.mkv'; t=c.Task('mux',['ffmpeg',str(out)],td,kind='mux')
            self.assertIn('混流失败',c.result_message(0,False,t)); out.touch(); self.assertIn('混流失败',c.result_message(0,False,t)); out.write_bytes(b'test'); self.assertIn('输出文件已生成',c.result_message(0,False,t))
