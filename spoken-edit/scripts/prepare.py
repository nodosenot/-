"""Create a new studio from a checked, timed transcript. Does not assemble any clips."""
from pathlib import Path
import argparse,subprocess as sp,sys,json,shutil,csv,re
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('manifest',type=Path)
parser.add_argument('output',type=Path)
args=parser.parse_args()
source=args.manifest.resolve()
out=args.output.resolve()
if out.exists() and any(out.iterdir()):sys.exit('输出目录须为空。已有项目请直接启动 studio.py。')
p=json.loads(source.read_text())
media=Path(p['root']).expanduser().resolve()
p['root']=str(media)
out.mkdir(exist_ok=True,parents=True)
assets=out/'素材'
assets.mkdir()
def tool(name):return shutil.which(name) or '/Applications/即梦 AI.app/Contents/Resources/agent/tools/ffmpeg/bin/'+name
for key,s in p['sources'].items():
 if not re.fullmatch('[a-zA-Z0-9_-]+',key):sys.exit('源文件编号应使用英文字母、数字、横线或下划线')
 file=(media/s['path']).resolve()
 if not file.is_relative_to(media) or not file.is_file():sys.exit('找不到原片 '+str(file))
 meta=json.loads(sp.check_output([tool('ffprobe'),'-v','error','-show_streams','-show_format','-of','json',str(file)]))
 video=next(x for x in meta['streams'] if x['codec_type']=='video')
 if not any(x['codec_type']=='audio' for x in meta['streams']):sys.exit('请先为无声机位同步主收音 '+key)
 proxy=assets/(key+'.mp4')
 s.update(fps=video['avg_frame_rate'],tc=video.get('tags',{}).get('timecode',''),duration=round(float(video.get('duration') or meta['format']['duration'])*1000),proxy=str(proxy.relative_to(out)))
 channel=s.get('channel')
 audio=[] if channel is None else ['-af','pan=mono|c0=c'+str(int(channel))]
 print('转代理',key,flush=True)
 sp.run([tool('ffmpeg'),'-nostdin','-v','error','-i',str(file),'-map','0:v:0','-map','0:a:0','-vf','fps=30,scale=1280:720:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1','-c:v','libx264','-pix_fmt','yuv420p','-preset','veryfast','-crf','19','-g','30',*audio,'-ar','48000','-c:a','aac','-b:a','144k','-movflags','+faststart',str(proxy)],check=True)
for i,t in enumerate(p.get('tracks',[])):
 f=(source.parent/t['file']).resolve()
 if f.suffix.lower() not in ['.wav','.mp3','.flac','.aac','.m4a','.ogg','.aif','.aiff']:sys.exit('请检查曲目格式')
 target=assets/('music-'+str(i)+f.suffix.lower())
 shutil.copyfile(f,target);t['file']=str(target.relative_to(out))
(out/'project.json').write_text(json.dumps(p,ensure_ascii=False,indent=2))
sp.run([sys.executable,'-B',str(Path(__file__).with_name('studio.py')),str(out),'--tables'],check=True)
print('审稿项目已就绪',out)
