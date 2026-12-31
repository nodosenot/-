"""Local transcript assembly and review, 1.1.0. Timebase is integer milliseconds."""
from pathlib import Path
import captions,picture,exchange
import argparse,sys,os,subprocess as sp,threading,webbrowser,urllib.parse as url,urllib.request
import csv,io,json,shutil,uuid,re,tempfile,mimetypes,hashlib,datetime
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

A=argparse.ArgumentParser()
A.add_argument('project',type=Path)
A.add_argument('--port',type=int,default=47841)
A.add_argument('--open',action='store_true')
A.add_argument('--tables',action='store_true')
ops=A.add_mutually_exclusive_group()
ops.add_argument('--exchange',type=Path,help='导出选句时间线到新目录')
ops.add_argument('--return-xml',type=Path,help='从单轨 XML 取回选句顺序')
ops.add_argument('--return-srt',type=Path,help='从等时码 SRT 取回字幕改字')
A.add_argument('--baseline',type=Path,help='原始交接目录')
A.add_argument('--fork',type=Path,help='回传的新审稿项目')
A.add_argument('--clips',action='store_true',help='输出按序编号的独立 MP4')
A.add_argument('--fps',default='30',help='交接帧率，如 25 或 30000/1001')
A.add_argument('--size',type=int,nargs=2,help='交接画幅宽 高')
A.add_argument('--media-root',type=Path,help='原素材新根目录')
args=A.parse_args()
for attr in ['exchange','return_xml','return_srt','baseline','fork','media_root']:
 if getattr(args,attr):setattr(args,attr,getattr(args,attr).resolve())
if (args.return_xml or args.return_srt) and not (args.baseline and args.fork):A.error('回传请指定 --baseline 和 --fork')
if not args.exchange and (args.clips or args.size or args.fps!='30' or args.media_root):A.error('导出参数需要 --exchange')
base=Path(__file__).resolve().parent
root=args.project.resolve()
os.chdir(root)
host=f'127.0.0.1:{args.port}'
addr='http://'+host
ff=shutil.which('ffmpeg') or '/Applications/即梦 AI.app/Contents/Resources/agent/tools/ffmpeg/bin/ffmpeg'
P=json.loads(Path('project.json').read_text())
sources=P['sources']
rows={r['id']:r for r in P['rows']}
def check(b,msg='输入有误'):
 if not b:raise ValueError(msg)
def dumps(x):return json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)
def save(path,data):
 path=Path(path)
 tmp=path.with_suffix('.writing')
 tmp.write_text(data if isinstance(data,str) else dumps(data))
 tmp.replace(path)
def local(p):
 f=(root/p).resolve()
 check(f.is_relative_to(root) and f.is_file(),'缺少项目文件 '+str(p))
 return f
def tc(ms):
 s,m=divmod(round(ms),1000)
 return f'{s//3600:02}:{s//60%60:02}:{s%60:02}.{m:03}'
def validate(order):
 check(isinstance(order,list) and len(order)==len(set(order)) and all(k in rows for k in order),'选句编号无效或重复')
 ranges={}
 for i in order:
  r=rows[i];a,b=r['start'],r['end'];s=r['source']
  check(0<=a<b<=sources[s]['duration'] and b-a>=100,'请检查原片范围 '+i)
  check(all(b<=x or a>=y for x,y in ranges.setdefault(s,[])),'选段重叠，请先合并时间码')
  ranges[s].append((a,b))
def timeline(order,rate=30):
 frame=0
 for i in order:
  r=rows[i];end=frame+exchange.frames(r['end']-r['start'],rate)
  yield dict(r,inFrame=frame,outFrame=end)
  frame=end
def subtitled():
 return captions.resolved(cues,S.get('captionEdits',{}))
def srt(order):
 return captions.srt(timeline(order),subtitled(),tc)
def sheet(order,notes=None,seq=True):
 lines=subtitled()
 buf=io.StringIO();w=csv.writer(buf)
 w.writerow((['序号','预剪入点','预剪出点'] if seq else [])+['编号','原片相对路径','机位','原帧率','相机起始时码','原片入点','原片出点','说话人','原声听写','普通话播出字幕','分类','同题组','同步副机位','副机入点','副机出点','修改意见'])
 for n,r in enumerate(timeline(order),1):
  s=sources[r['source']];alt=sources.get(s.get('alt'));offset=s.get('offset',0)
  a=r['start'];b=r['end']
  pair=[alt['path'],tc(max(0,a+offset)),tc(min(alt['duration'],b+offset))] if alt and b+offset>0 and a+offset<alt['duration'] else ['']*3
  values=([n,tc(r['inFrame']*1000/30),tc(r['outFrame']*1000/30)] if seq else [])+[r['id'],s['path'],s['cam'],s['fps'],s['tc'],tc(a),tc(b),r['speaker'],r['text'],' / '.join(t for _,_,t in lines.get(r['id'],[]) if t),r['kind'],r['group'],*pair,(notes or {}).get(r['id'],'')]
  w.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(('=','@','+','-')) else v for v in values])
 return '\ufeff'+buf.getvalue()
check(len(rows)==len(P['rows']))
validate(list(rows))
for order in P['orders'].values():validate(order)
finger=hashlib.sha256(dumps(P).encode()).hexdigest()
file=Path('审稿记录.json')
S=json.loads(file.read_text()) if file.exists() else dict(rev=0,mode='精简版',order=P['orders']['精简版'],notes={},version='',phase=1,comments=[],finger=finger)
check(S['finger']==finger,'清单已变更，请另存新项目或迁移审稿记录')
cues=captions.load_cues(P,rows)
captions.validate_edits(cues,S.get('captionEdits',{}))
def handoff(dest,clips=False,rate='30',size=None,media=None):
 validate(S['order'])
 rate=exchange.fps(rate)
 cuts=list(timeline(S['order'],rate))
 check(all(c['inFrame']<c['outFrame'] for c in cuts),'存在不足一帧的选段')
 return exchange.export(dest,P,S,cuts,captions.srt(cuts,subtitled(),tc,rate),rate,size,clips,media)
if args.exchange:
 info=handoff(args.exchange,args.clips,args.fps,args.size,args.media_root)
 print('已交接',args.exchange,len(info['cuts']),'段',info['frames'],'帧',*info['warnings'])
 sys.exit()
if args.return_xml or args.return_srt:
 baseline=json.loads((args.baseline/'timeline.json').read_text())
 check(baseline['schema']=='spoken-edit/1' and baseline['finger']==finger and baseline['rev']==S['rev']
       and [c['id'] for c in baseline['cuts']]==S['order'],'项目或修订号变化，请核对基准版本')
 edits=S.get('captionEdits',{}).copy()
 order=S['order']
 if args.return_xml:
  order=exchange.read_order(args.return_xml,baseline)
 else:
  rate=exchange.fps(baseline['fps'])
  original=captions.srt(timeline(order,rate),subtitled(),tc,rate)
  check((args.baseline/'captions.srt').read_text(encoding='utf-8-sig')==original,'原字幕基准已变化')
  edits.update(exchange.read_text_changes(args.return_srt,original,order,subtitled()))
 validate(order)
 captions.validate_edits(cues,edits)
 exchange.fork_project(args.fork,P,S,order,edits)
 print('回传已另存',args.fork,len(order),'句')
 sys.exit()
def tables():
 save('原片时间码.csv',sheet(rows,S['notes'],False))
 for name,o in P['orders'].items():
  check(name in ('精简版','完整版'))
  save(name+'.csv',sheet(o))
  if cues:save(name+'-普通话.srt',srt(o))
 save('当前选句.csv',sheet(S['order'],S['notes']))
 if cues:save('当前选句-普通话.srt',srt(S['order']))
if args.tables:
 tables()
 sys.exit()
for s in sources.values():local(s['proxy'])
tables()
lock=threading.RLock()
job=dict(busy=False,message='')
def commit(**kw):
 new=dict(S,**kw);new['rev']+=1
 save(file,new)
 S.update(new)
def run(*args,cwd=None):
 r=sp.run([str(x) for x in args],cwd=cwd,stderr=sp.PIPE)
 if r.returncode:raise RuntimeError(r.stderr.decode(errors='replace')[-350:])
def music(folder,*args):
 run(sys.executable,'-B',base/'soundtrack.py',*args,cwd=folder)
def ffmpeg(*args):run(ff,'-nostdin','-y','-v','error',*args)
def prepare(folder):
 cuts=list(timeline(S['order'])); food=[];room=[]
 for c in cuts:
  for key,dest in [('food',food),('room',room)]:
   for a,b in P.get(key,{}).get(c['source'],[]):
    x=max(a,c['start']);y=min(b,c['end'])
    if x<y:dest.append([c['inFrame']/30+(x-c['start'])/1000,min(c['outFrame']/30,c['inFrame']/30+(y-c['start'])/1000)])
  c.update(src=c['source'],name=c['group'],sourceIn=c['start'],sourceOut=c['end'],start=c['inFrame'],end=c['outFrame'])
 save(folder/'project.json',dict(cuts=cuts,food=food,room=room,tracks=[dict(t,file=str(local(t['file']))) for t in P.get('tracks',[])],syncCuts=[]))
 save(folder/'原片对应.csv',sheet(S['order'],S['notes']))
 save(folder/'确认稿.json',dict(state=S,manifest=P,captions=subtitled()))
 if cues:save(folder/'纯口播.srt',srt(S['order']))
 with tempfile.TemporaryDirectory(dir=folder) as d:
  temp=Path(d);listing=[]
  for i,c in enumerate(cuts):
   job['message']=f'正在剪纯口播  {i+1} / {len(cuts)}'
   n=c['end']-c['start'];dur=n/30
   src=local(sources[c['source']]['proxy'])
   ffmpeg('-ss',c['sourceIn']/1000,'-t',dur+.1,'-i',src,'-vf',f'fps=30,scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,tpad=stop_mode=clone:stop_duration=0.15,trim=end_frame={n},setpts=N/(30*TB)','-af',f'aresample=48000,apad,atrim=end_sample={1600*n},asetpts=N/SR/TB,afade=in:d=0.004,afade=out:st={dur-.005}:d=0.005','-pix_fmt','yuv420p','-c:v','libx264','-preset','veryfast','-crf','18','-bf','0','-c:a','pcm_s16le','-ac','1',temp/f'{i}.mkv')
   listing.append(f'file {i}.mkv\nduration {dur:.9f}\n')
  (temp/'list.txt').write_text(''.join(listing))
  ffmpeg('-f','concat','-safe','1','-i',temp/'list.txt','-c:v','copy','-c:a','aac','-b:a','160k','-movflags','+faststart',folder/'纯口播.mp4','-vn','-af',f"asetpts=N/SR/TB,apad,atrim=end_sample={cuts[-1]['end']*1600}",folder/'同期声.wav')
def catalog(folder):
 return [json.loads(f.read_text()) for f in sorted((folder/'配乐库').glob('local-*.json'))]
def data():
 with lock:
  folder=Path(S['version'])
  return dict(picture=picture.current(S),project=P,captions=cues,state=S.copy(),job=job.copy(),tracks=catalog(folder) if S['phase']>=3 else [])
def uid():return datetime.datetime.now().strftime('%Y%m%d-%H%M%S-')+uuid.uuid4().hex[:4]
def action(op,d):
 check(not job['busy'],'正在处理，请稍候')
 check(d['rev']==S['rev'],'其他页面已有修改，请刷新后再操作')
 version=S['version'];folder=Path(version)
 if op in ('/timeline','/clips'):
  check(S['order'],'请先选句')
  dest=Path('选句交接-'+uid())
  def deliver():
   try:
    info=handoff(dest,op=='/clips')
    msg='已导出 '+str(dest)+' '+' '.join(info['warnings'])
   except Exception as e:msg='处理失败 '+str(e)[:350]
   with lock:job.update(busy=False,message=msg)
  job.update(busy=True,message='正在导出选句时间线…')
  threading.Thread(target=deliver,daemon=True).start()
  return
 if op=='/general':
  text=d.get('text')
  check(isinstance(text,str) and 0<len(text.strip())<=6000,'请填写 1 到 6000 字的总体意见')
  items=list(S.get('general',[]))
  now=datetime.datetime.now().astimezone().isoformat(timespec='seconds')
  if d.get('id'):
   pos=next((j for j,x in enumerate(items) if x['id']==d['id']),None)
   check(pos is not None,'未找到原意见')
   items[pos]=dict(items[pos],text=text.strip(),modified=now)
  else:
   phase=d.get('stage')
   check(phase in (1,2,3,4) and (phase<=S['phase'] or phase==4))
   info=picture.current(S) if phase==4 else None
   if phase==4:check(info and info['name']==d.get('pictureName'),'成片已切换，请复制意见并刷新')
   items.append(dict(id=uid(),created=now,version=version,phase=phase,
                     pictureName=info['name'] if info else '',mode=S['mode'],text=text.strip()))
  commit(general=items)
  save('总体意见.json',items)
  return
 if op=='/edit':
  order=d['order'];validate(order)
  notes=d['notes'];check(isinstance(notes,dict) and all(k in rows and isinstance(v,str) and len(v)<=3000 for k,v in notes.items()))
  check(d['mode'] in ['精简版','完整版','自由编排'])
  reset=order!=S['order']
  edits=d.get('captionEdits',S.get('captionEdits',{}))
  captions.validate_edits(cues,edits)
  commit(mode=d['mode'],order=order,notes=notes,captionEdits=edits,**(dict(phase=1,version='',approved=None,mix=None,export='') if reset else {}))
  tables()
  if S['phase']>=2 and cues:
   save(folder/'纯口播.srt',srt(order))
   save(folder/'原片对应.csv',sheet(order,notes))
  return
 if op=='/note':
  check(S['phase']>=2 and isinstance(d['text'],str) and 0<len(d['text'])<=3000)
  phase=d.get('stage',S['phase'])
  check(phase in (2,3,4))
  info=picture.current(S) if phase==4 else None
  if phase==4:check(info and d.get('pictureName')==info['name'],'成片版本已变更，请刷新')
  limit=round(info['frames']*1000/info['fps']) if info else sum(rows[i]['end']-rows[i]['start']+34 for i in S['order'])
  check(type(d['ms'])==int and 0<=d['ms']<=limit+1)
  note=dict(version=version,phase=phase,time=tc(d['ms']),text=d['text'])
  if info:
   f=min(info['frames']-1,d['ms']*info['fps']//1000)
   shot=next(x for x in info['shots'] if x['start']<=f<x['end'])
   note.update(pictureName=info['name'],shot=shot['name'],source=shot['source'])
  comments=S['comments']+[note]
  commit(comments=comments)
  save(folder/'审片意见.json',[x for x in comments if x['version']==version])
  return
 check(op in ['/assemble','/approve','/mix','/export'])
 if op=='/assemble':
  check(S['order'] and S['phase']==1)
  folder=Path('口播-'+uid());folder.mkdir()
 elif op=='/approve':check(S['phase']==2)
 else:check(S['phase']>=3)
 def worker():
  try:
   updates={}
   if op=='/assemble':
    prepare(folder)
    updates=dict(version=str(folder),phase=2)
   elif op=='/approve':
    music(folder,'init')
    updates=dict(phase=3,mix=None,approved=None)
   else:
    mix=d['mix'];target=folder/('配乐-'+uid() if op=='/export' else '试听')
    target.mkdir(exist_ok=True)
    music(folder,'mix',json.dumps(mix),target.resolve())
    updates=dict(mix=mix)
    ffmpeg('-i',folder/'纯口播.mp4','-i',target/'混音.wav','-map','0:v','-map','1:a','-c:v','copy','-c:a','aac','-b:a','192k','-movflags','+faststart',target/'带配乐口播.mp4')
    if op=='/export':
     shutil.copy(folder/'原片对应.csv',target)
     if cues:save(target/'带配乐口播.srt',srt(S['order']))
     updates.update(approved=mix,export=target.name)
   with lock:
    commit(**updates)
    job.update(busy=False,message='已完成')
  except Exception as e:
   with lock:job.update(busy=False,message='处理失败，请重试  '+str(e)[:350])
 job.update(busy=True,message='正在处理音视频…')
 threading.Thread(target=worker,daemon=True).start()
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def reply(self,obj,status=200):
  body=dumps(obj).encode()
  self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8')
  self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.end_headers()
  if self.command!='HEAD':self.wfile.write(body)
 def do_POST(self):
  if self.headers.get('Host')!=host or self.headers.get('Origin')!=addr or self.headers.get('X-Studio')!='local':return self.reply({},403)
  try:
   n=int(self.headers.get('Content-Length',0))
   with lock:
    if self.path=='/import':
     check(S['phase']==3 and not job['busy'] and int(self.headers['X-Revision'])==S['rev'],'状态已更新，请刷新')
     check(0<n<=200*1024*1024,'文件需在 200 MB 以内')
     name=Path(url.unquote(self.headers['X-Name'])).name
     ext=Path(name).suffix.lower()
     check(ext in ['.mp3','.wav','.m4a','.flac','.aif','.aiff','.ogg','.aac'],'音频格式不支持')
     f=Path(S['version']);key='local-'+uuid.uuid4().hex
     with tempfile.TemporaryDirectory(dir=f) as temp:
      path=Path(temp)/('music'+ext)
      with path.open('wb') as out:
       while n:
        chunk=self.rfile.read(min(n,262144));check(chunk);out.write(chunk);n-=len(chunk)
      music(f,'import',path.resolve(),key,Path(name).stem[:72])
      path.rename(f/'配乐库'/(key+ext+'.original'))
     commit()
    else:
     check(0<n<=8*1024*1024)
     action(self.path,json.loads(self.rfile.read(n)))
    self.reply(data())
  except Exception as e:self.reply(dict(error=str(e)[:350]),400)
 def do_HEAD(self):self.do_GET()
 def do_GET(self):
  if self.headers.get('Host')!=host:return self.reply({},403)
  key=url.urlsplit(self.path).path
  if key=='/data':return self.reply(data())
  if key=='/job':return self.reply(job.copy())
  if key=='/favicon.ico':return self.reply({},204)
  if key=='/identity':return self.reply(dict(project=finger))
  paths={'/':base.parent/'assets/desk.html','/desk.js':base.parent/'assets/desk.js','/desk.css':base.parent/'assets/desk.css','/all.csv':Path('原片时间码.csv'),'/order.csv':Path('当前选句.csv')}
  if key.startswith(('/picture.','/shot/')):
   item=picture.asset(S,key)
   if item and item.resolve().is_relative_to(root):paths[key]=item
  if cues:paths['/order.srt']=Path('当前选句-普通话.srt')
  paths.update({'/media/'+k:local(v['proxy']) for k,v in sources.items()})
  if S['phase']>=2:
   folder=Path(S['version'])
   paths.update({'/rough':folder/'纯口播.mp4','/map.csv':folder/'原片对应.csv','/listen':folder/'试听/带配乐口播.mp4'})
   if S.get('approved'):paths['/final']=folder/S['export']/'带配乐口播.mp4'
   for t in catalog(folder):paths['/track/'+t['id']]=folder/'配乐库'/(t['id']+'.wav')
  if key not in paths or not paths[key].is_file():return self.reply({},404)
  f=paths[key];size=f.stat().st_size;ran=self.headers.get('Range');a,b=0,size-1
  if ran:
   m=re.fullmatch(r'bytes=(\d*)-(\d*)',ran)
   if not m or not any(m.groups()):return self.send_error(416)
   a=int(m[1]) if m[1] else max(0,size-int(m[2]))
   if m[1] and m[2]:b=min(b,int(m[2]))
   if b<a:return self.send_error(416)
  self.send_response(206 if ran else 200)
  if key=='/order.srt':self.send_header('Content-Disposition','attachment; filename=mandarin.srt')
  self.send_header('Content-Type',mimetypes.guess_type(str(f))[0] or 'application/octet-stream')
  self.send_header('Content-Length',str(b-a+1));self.send_header('Accept-Ranges','bytes')
  if ran:self.send_header('Content-Range',f'bytes {a}-{b}/{size}')
  self.send_header('X-Frame-Options','DENY');self.send_header('Cache-Control','no-store')
  self.send_header('Content-Security-Policy',"default-src 'self'; frame-ancestors 'none'; object-src 'none'")
  self.end_headers()
  if self.command=='HEAD':return
  try:
   with f.open('rb') as src:
    src.seek(a)
    while a<=b:
     buf=src.read(min(262144,b+1-a))
     if not buf:break
     self.wfile.write(buf);a+=len(buf)
  except (BrokenPipeError,ConnectionResetError):pass
try:server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
except OSError:
 if json.load(urllib.request.urlopen(addr+'/identity',timeout=2))['project']!=finger:raise
 if args.open:webbrowser.open(addr)
 sys.exit()
print('口播剪辑 1.1  '+addr+'  保持窗口开启。按 Control+C 退出。',flush=True)
if args.open:webbrowser.open(addr)
server.serve_forever()
