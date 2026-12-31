"""Run with python3 -B -m unittest discover -s tests. Needs ffmpeg and ffprobe."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

scripts = Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0, str(scripts))
import exchange


class TestHandoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        name = '原片 A&B.mp4'
        subprocess.run([exchange.tool('ffmpeg'),'-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=50',
                        '-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t','3','-c:v','libx264',
                        '-c:a','aac',str(cls.root/name)],check=True)
        (cls.root/'project.json').write_text(json.dumps(dict(title='采访 & 口播',root=str(cls.root),
            sources={'A':dict(path=name,proxy=name,fps=50,tc='10:24:12:06',duration=3000,cam='A')},
            rows=[dict(id=k,start=a,end=a+800,source='A',speaker='主持',text='原话',kind='推荐',group='g')
                  for k,a in [('r1',200),('r2',1400)]],
            orders={'精简版':['r2','r1'],'完整版':['r1','r2']},
            captions={'r1':[[200,980,'第一句']],'r2':[[1400,2200,'第二句']]})))
        cls.baseline = cls.root/'baseline'
        cls.run_cli('--exchange',cls.baseline)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def run_cli(cls,*args,ok=True):
        p = subprocess.run([sys.executable,'-B',scripts/'studio.py',cls.root,*args],capture_output=True,text=True)
        if (p.returncode==0)!=ok:
            raise AssertionError(p.stderr or 'unexpected success')
        return p

    def test_editable_xml(self):
        root = ET.parse(self.baseline/'timeline.xml')
        self.assertEqual(root.findtext('sequence/duration'),'48')
        self.assertEqual([x.text for x in root.findall('.//video/track/clipitem/in')],['70','10'])
        self.assertEqual(len(root.findall('.//audio/track/clipitem')),4)
        self.assertIn('%20',root.findtext('.//pathurl'))
        self.assertEqual(root.findtext('.//file/timecode/frame'),str((10*3600+24*60+12)*50+6))
        self.run_cli('--exchange',self.baseline,ok=False)

    def test_separate_clips(self):
        target = self.root/'clips-package'
        self.run_cli('--exchange',target,'--clips','--fps','25','--size','320','180')
        self.assertEqual(len(list((target/'clips').glob('*.mp4'))),2)
        self.assertEqual(ET.parse(target/'timeline.xml').findtext('sequence/duration'),'40')
        self.assertIn('00:00:00,800',(target/'captions.srt').read_text())

    def test_return(self):
        new = self.root/'reordered'
        path = self.root/'edits.xml'
        tree = ET.parse(self.baseline/'timeline.xml')
        for track in tree.findall('.//track'):
            items = track.findall('clipitem')
            for i,item in enumerate(reversed(items)):
                track.remove(item)
                track.append(item)
                item.find('start').text=str(24*i)
                item.find('end').text=str(24*i+24)
        tree.write(path,encoding='utf-8')
        self.run_cli('--return-xml',path,'--baseline',self.baseline,'--fork',new)
        self.assertEqual(json.loads((new/'审稿记录.json').read_text())['order'],['r1','r2'])
        tree.find('.//video/track/clipitem/in').text='5'
        tree.write(path,encoding='utf-8')
        self.run_cli('--return-xml',path,'--baseline',self.baseline,'--fork',self.root/'trimmed',ok=False)
        self.assertFalse((self.root/'trimmed').exists())

    def test_captions(self):
        path = self.root/'external.srt'
        new = self.root/'caption-change'
        original = (self.baseline/'captions.srt').read_text()
        path.write_text(original.replace('第二句','新字幕'))
        self.run_cli('--return-srt',path,'--baseline',self.baseline,'--fork',new)
        self.assertEqual(json.loads((new/'审稿记录.json').read_text())['captionEdits']['r2'],['新字幕'])
        self.assertFalse((self.root/'审稿记录.json').exists())
        path.write_text(original.replace('00:00:00,000','00:00:00,010'))
        self.run_cli('--return-srt',path,'--baseline',self.baseline,'--fork',self.root/'shift',ok=False)

    def test_fractional(self):
        target = self.root/'fraction'
        self.run_cli('--exchange',target,'--fps','30000/1001')
        tree = ET.parse(target/'timeline.xml')
        self.assertEqual(tree.findtext('sequence/rate/ntsc'),'TRUE')
        self.assertEqual(tree.findtext('sequence/duration'),'48')
