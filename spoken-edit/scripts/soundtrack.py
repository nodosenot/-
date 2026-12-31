"""Local dialogue, room, food and soundtrack assets. One envelope for player and render."""
from pathlib import Path
import os, wave, shutil, subprocess as sp, tempfile, json, re, uuid
import numpy as np

ROOT=Path.cwd()
LIB=ROOT/'配乐库'
RATE=48000
FPS=30
PROJECT=json.loads((ROOT/'project.json').read_text())
FRAMES=PROJECT['cuts'][-1]['end']
LEN=FRAMES*RATE//FPS
BIN=shutil.which('ffmpeg') or '/Applications/即梦 AI.app/Contents/Resources/agent/tools/ffmpeg/bin/ffmpeg'
STEMS=('voice','room','food')
PRESET=dict(track='off',voice=100,room=100,food=100,bgm=26,duck=True,lift=True,fade=True,protect=True,recut=False)
FORMATS={'wav':'wav','mp3':'mp3','m4a':'mov','aac':'aac','flac':'flac','ogg':'ogg','aif':'aiff','aiff':'aiff'}
def read(file):
 with wave.open(str(file),'rb') as w:
  assert w.getframerate()==RATE and w.getsampwidth()==2
  return np.frombuffer(w.readframes(w.getnframes()),'<i2').reshape(-1,w.getnchannels()).astype('f')/32768
def write(file,a):
 with wave.open(str(file),'wb') as w:
  w.setparams((a.shape[1] if a.ndim>1 else 1,2,RATE,0,'NONE','NONE'))
  w.writeframes(np.rint(np.clip(a,-.999,.999)*32768).astype('<i2').tobytes())
def gate(pairs,edge=.025):
 y=np.zeros(LEN,dtype='f')
 for a,b in pairs:
  start,end=round(a*RATE),round(b*RATE)
  n=min(round(edge*RATE),(end-start)//2)
  if n<=0:continue
  y[start:end]=1
  y[start:start+n]=np.linspace(0,1,n)
  y[end-n:end]=np.linspace(1,0,n)
 return y
def stems():
 LIB.mkdir(exist_ok=True)
 x=read(ROOT/'同期声.wav')[:LEN,0]
 bites=gate(PROJECT.get('food',[]))
 room=gate(PROJECT.get('room',[]))*(1-bites)
 for key,y in zip(STEMS,(x*(1-bites-room),x*room,x*bites)):
  write(LIB/(key+'.wav'),y)
 # Estimate the speech envelope at video frame rate, with 80 ms look-ahead and slow release.
 voiced=read(LIB/'voice.wav')[:,0].reshape(FRAMES,-1)
 active=(np.mean(voiced**2,axis=1)>10**(-35/10)).astype('f')
 active=np.convolve(np.maximum.reduce([np.pad(active,(j,15-j)) for j in range(16)])[3:FRAMES+3],np.ones(min(8,FRAMES))/min(8,FRAMES),'same')
 crunchy=bites.reshape(FRAMES,-1).mean(axis=1)
 env={'speech':active.round(3).tolist(),'crunch':crunchy.round(3).tolist()}
 (LIB/'env.json').write_text(json.dumps(env))
def asset(source,key,name,style):
 fmt=FORMATS[source.suffix.lower().lstrip('.')]
 # Whitelisted audio demuxers only. Ignore attached pictures and do not follow remote streams.
 raw=sp.check_output([BIN,'-nostdin','-v','error','-protocol_whitelist','file','-f',fmt,'-i',str(source),'-map','0:a:0','-t',str(max(1.1,LEN/RATE+.1)),'-ac','2','-ar',str(RATE),'-f','f32le','-'],stderr=sp.DEVNULL,timeout=60)
 a=np.frombuffer(raw,'<f4').reshape(-1,2).copy()
 if len(a)<RATE or not np.isfinite(a).all() or np.max(abs(a))<.0002:raise ValueError('请选择至少 1 秒且有声音的音乐')
 n=len(a)
 if 0<LEN-n<=RATE*.14:a=np.pad(a,((0,LEN-n),(0,0)))
 if len(a)<LEN:
  bridge=min(int(.35*RATE),n//5)
  fade=np.linspace(0,1,bridge)[:,None]
  loop=a.copy();loop[-bridge:]=a[-bridge:]*(1-fade)+a[:bridge]*fade
  a=np.concatenate([loop[:bridge],np.tile(loop[bridge:],(1+LEN//(n-bridge),1))])
 a=a[:LEN]
 energy=np.sqrt(np.mean(a.reshape(FRAMES,-1)**2,axis=1))
 a*=min(.87/max(abs(a).max(),1e-6),.15/max(np.percentile(energy,85),1e-6))
 a[:480]*=np.linspace(0,1,480)[:,None];a[-960:]*=np.linspace(1,0,960)[:,None]
 data=dict(id=key,name=name,style=style,loop=n<LEN-RATE*.14,peaks=[round(float(max(b)/max(energy)),3) for b in np.array_split(energy,min(52,FRAMES))])
 write(LIB/(key+'.wav'),a)
 (LIB/(key+'.json')).write_text(json.dumps(data,ensure_ascii=False))
 return data
def catalog():
 paths=sorted(LIB.glob('local-*.json'),key=lambda p:p.stat().st_mtime,reverse=True)
 return [json.loads(p.read_text()) for p in paths if p.is_file() and p.with_suffix('.wav').is_file()]
def validate(a):
 if a.get('recut') or set(a)!=set(PRESET) or a['track'] not in ['off']+[m['id'] for m in catalog()]:raise ValueError()
 for k,v in PRESET.items():
  if type(a[k])!=type(v):raise ValueError()
  if type(v)==int and not 0<=a[k]<=100:raise ValueError()
def title(s):
 return next((m['name'] for m in catalog() if m['id']==s['track']),'无配乐')
def plan(a):
 return '配乐：'+title(a)+'  '+' / '.join(f"{label} {a[key]}%" for key,label in [('voice','人声'),('bgm','配乐'),('room','环境'),('food','食物声')])+'\n'+' · '.join(s for k,s in [('duck','口播压低'),('lift','空隙提升'),('protect','保留食物声'),('fade','淡入淡出')] if a[k])+'\n保持现有画面切点。'
def music_gain(a):
 env=json.loads((LIB/'env.json').read_text())
 spk=np.array(env['speech'])
 g=np.ones(FRAMES)
 if a['duck']:g*=1-.55*spk
 if a['lift']:g*=1+.32*(1-spk)
 if a['protect']:g*=1-.53*np.array(env['crunch'])
 if a['fade']:g*=np.minimum(1,np.minimum(np.arange(FRAMES)/11,np.arange(FRAMES)[::-1]/42))
 return g*a['bgm']/100
def mix(st,cuts,dest,folder):
 a=st['music'];validate(a)
 folder.mkdir(exist_ok=True)
 global_gain=np.ones(LEN,'f')
 for c,settings in zip(cuts,st['settings']):
  global_gain[1600*c['start']:1600*c['end']]=settings[2]/100
 for c in cuts[1:]:
  f=1600*c['start'];global_gain[f-240:f+240]=np.linspace(global_gain[f-240],global_gain[f+240],480)
 result=np.zeros((LEN,2),'f')
 for k,label in [('voice','01-人声'),('room','02-环境'),('food','03-食物声'),('bgm','04-配乐')]:
  gain=global_gain.copy()
  if k=='bgm':
   gain*=np.interp(np.arange(LEN),np.arange(FRAMES)*1600,music_gain(a))
   audio=read(LIB/(a['track']+'.wav')) if a['track']!='off' else np.zeros_like(result)
  else:
   gain*=a[k]/100
   audio=read(LIB/(k+'.wav'))
  audio*=gain[:,None]
  write(folder/(label+'.wav'),audio)
  result+=audio
 # Smoothly limit occasional peaks from summed tracks.
 hot=abs(result)>.90
 result[hot]=np.sign(result[hot])*(.90+.078*np.tanh((abs(result[hot])-.90)/.078))
 write(dest,result)
 (folder/'配乐设置.txt').write_text(plan(a))
if __name__=='__main__':
 import sys
 op,*args=sys.argv[1:]
 if op=='init':
  stems()
  for i,t in enumerate(PROJECT['tracks']):
   asset(Path(t['file']),'local-'+str(i),t['name'],'项目配乐')
 elif op=='import':
  asset(Path(args[0]),args[1],args[2],'本地导入')
 elif op=='mix':
  config=json.loads(args[0])
  dest=Path(args[1])
  st=dict(music=config,settings=[[100]*3 for c in PROJECT['cuts']])
  mix(st,PROJECT['cuts'],dest/'混音.wav',dest)
  (dest/'设置.json').write_text(json.dumps(config,ensure_ascii=False,indent=2))
