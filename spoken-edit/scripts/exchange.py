"""Spoken-edit interchange. Source times are ms from file start, timeline times are frames."""
import csv
import json
import re
import shutil
import subprocess
import tempfile
import wave
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
from urllib.parse import unquote, urlsplit


def require(condition, message):
    if not condition:
        raise ValueError(message)


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def fps(value):
    rate = Fraction(str(value))
    rate = {23.976: Fraction(24000, 1001), 29.97: Fraction(30000, 1001),
            59.94: Fraction(60000, 1001)}.get(float(rate), rate)
    require(0 < rate <= 240 and (rate.denominator == 1 or rate == round(rate)*Fraction(1000, 1001)),
            f'无法用 FCP 7 XML 准确表示帧率 {value}，请按恒定帧率整理素材或使用 --clips')
    return rate


def frames(ms, rate):
    return int(ms*rate/1000 + Fraction(1, 2))


def node(parent, tag, value=None, **attributes):
    child = ET.SubElement(parent, tag, **attributes)
    if value is not None:
        child.text = str(value)
    return child


def rate_tag(parent, rate):
    item = node(parent, 'rate')
    node(item, 'timebase', round(rate))
    node(item, 'ntsc', 'TRUE' if rate.denominator != 1 else 'FALSE')


def timecode(parent, rate, stamp=''):
    stamp = stamp or '00:00:00:00'
    match = re.fullmatch(r'(\d+):(\d\d):(\d\d)[:;](\d+)', stamp)
    require(match, '相机时码格式异常 '+stamp)
    h, m, s, f = map(int, match.groups())
    base = round(rate)
    drop = ';' in stamp
    require(m < 60 and s < 60 and f < base and
            (not drop or (base in (30, 60) and rate.denominator == 1001)), '请核对相机时码 '+stamp)
    count = ((h*60+m)*60+s)*base+f
    if drop:
        count -= (base//15)*(60*h+m-(60*h+m)//10)
    item = node(parent, 'timecode')
    rate_tag(item, rate)
    node(item, 'string', stamp)
    node(item, 'frame', count)
    node(item, 'displayformat', 'DF' if drop else 'NDF')


def dimensions(parent, rate, size):
    fmt = node(parent, 'samplecharacteristics')
    rate_tag(fmt, rate)
    node(fmt, 'width', size[0])
    node(fmt, 'height', size[1])
    node(fmt, 'anamorphic', 'FALSE')
    node(fmt, 'pixelaspectratio', 'square')
    node(fmt, 'fielddominance', 'none')


def write_xml(path, data):
    rate = fps(data['fps'])
    root = ET.Element('xmeml', version='5')
    seq = node(root, 'sequence', id='spoken-sequence')
    node(seq, 'name', data['title'])
    node(seq, 'duration', data['frames'])
    rate_tag(seq, rate)
    timecode(seq, rate)
    media = node(seq, 'media')
    video = node(media, 'video')
    dimensions(node(video, 'format'), rate, data['size'])
    audio = node(media, 'audio')
    tracks = [node(video, 'track')]
    files = {}
    for i, cut in enumerate(data['cuts'], 1):
        src = cut['media']
        sr = fps(src['fps'])
        channels = src['channels']
        while len(tracks) <= channels:
            tracks.append(node(audio, 'track'))
        names = [f'clip-{i}-{k}' for k in range(channels+1)]
        for k, name in enumerate(names):
            item = node(tracks[k], 'clipitem', id=name)
            node(item, 'name', src['name'])
            node(item, 'duration', src['frames'])
            rate_tag(item, sr)
            for tag in ('start', 'end', 'in', 'out'):
                node(item, tag, cut[tag])
            uri = src['uri']
            ref = node(item, 'file', id=files.setdefault(uri, f'file-{i}'))
            if k == 0 and files[uri] == f'file-{i}':
                node(ref, 'name', src['name'])
                node(ref, 'pathurl', uri)
                rate_tag(ref, sr)
                node(ref, 'duration', src['frames'])
                timecode(ref, sr, src['tc'])
                info = node(ref, 'media')
                dimensions(node(info, 'video'), sr, src['size'])
                snd = node(info, 'audio')
                node(node(snd, 'samplecharacteristics'), 'samplerate', src['sampleRate'])
                node(snd, 'channelcount', src['channelCount'])
            if k:
                track = node(item, 'sourcetrack')
                node(track, 'mediatype', 'audio')
                node(track, 'trackindex', src['firstChannel']+k)
            for j, linked in enumerate(names):
                link = node(item, 'link')
                node(link, 'linkclipref', linked)
                node(link, 'mediatype', 'audio' if j else 'video')
                node(link, 'trackindex', j or 1)
                node(link, 'clipindex', i)
            node(node(item, 'logginginfo'), 'lognote', 'spoken-edit '+cut['id'])
    ET.indent(root)
    path.write_bytes(b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n'+ET.tostring(root, encoding='utf-8'))


def tool(name):
    return shutil.which(name) or '/Applications/即梦 AI.app/Contents/Resources/agent/tools/ffmpeg/bin/'+name


def probe(path):
    streams = json.loads(subprocess.check_output([tool('ffprobe'), '-v', 'error', '-protocol_whitelist', 'file',
        '-show_streams', '-of', 'json', str(path)], timeout=60))['streams']
    video = next(x for x in streams if x['codec_type']=='video')
    audio = next(x for x in streams if x['codec_type']=='audio')
    return [video['width'], video['height']], int(audio['channels']), int(audio['sample_rate'])


def render(path, target, start, length, rate, size, channel):
    w, h = size
    duration = float(length/rate)
    vf = (f'fps={rate},scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,'
          f'pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,tpad=stop_mode=clone:stop_duration=0.2,trim=end_frame={length}')
    af = ('' if channel is None else f'pan=mono|c0=c{channel},')+f'aresample=48000,apad,atrim=end_sample={round(48000*length/rate)}'
    subprocess.run([tool('ffmpeg'), '-nostdin', '-v', 'error', '-protocol_whitelist', 'file',
        '-ss', str(start/1000), '-t', str(duration+.25), '-i', str(path), '-map', '0:v:0', '-map', '0:a:0',
        '-vf', vf, '-af', af, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '16', '-pix_fmt', 'yuv420p',
        '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', str(target)], check=True)
    actual = subprocess.check_output([tool('ffprobe'), '-v', 'error', '-select_streams', 'v:0',
        '-show_entries', 'stream=nb_frames', '-of', 'csv=p=0', str(target)])
    require(int(actual)==length, '独立片段帧数异常 '+target.name)


def export(dest, project, state, cuts, subtitles, speed='30', size=None, clips=False, media_root=None):
    require(cuts, '请先选句')
    rate = fps(speed)
    dest = Path(dest).resolve()
    require(not dest.exists(), '请使用新的交接目录')
    root = Path(media_root or project['root']).expanduser().resolve()
    data = dict(schema='spoken-edit/1', title=project['title'], finger=state['finger'], rev=state['rev'],
                fps=str(rate), frames=cuts[-1]['outFrame'], cuts=[], stems=[], warnings=[])
    cache = {}
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)/'package'
        folder.mkdir()
        if clips:
            (folder/'clips').mkdir()
        for i, row in enumerate(cuts, 1):
            src = project['sources'][row['source']]
            path = (root/src['path']).resolve()
            require(path.is_relative_to(root) and path.is_file(), '找不到原素材 '+str(path))
            if path not in cache:
                cache[path] = probe(path)
            native, count, sample = cache[path]
            if size is None:
                size = native
            require(len(size)==2 and all(0<x<=16384 and x%2==0 for x in size), '请指定偶数宽高')
            data['size'] = size
            channel = src.get('channel')
            require(channel is None or type(channel)==int and 0<=channel<count, '声道索引异常')
            a, b = row['inFrame'], row['outFrame']
            if clips:
                relative = Path('clips')/f'{i:04}.mp4'
                render(path, folder/relative, row['start'], b-a, rate, size, channel)
                path, sr, left, right, total, tc = dest/relative, rate, 0, b-a, b-a, ''
                native, count, sample, channel = size, count if channel is None else 1, 48000, None
            else:
                sr = fps(src['fps'])
                left, right, total = (frames(ms, sr) for ms in (row['start'],row['end'],src['duration']))
                tc = src.get('tc', '')
                require(0<=left<right<=total, '源帧范围错误 '+row['id'])
                if sr != rate and not data['warnings']:
                    data['warnings'].append('混合帧率，请核对源入出点与音画同步，或另导出 --clips。')
            media = dict(uri=path.as_uri(), name=path.name, fps=str(sr), tc=tc, frames=total, size=native,
                         channelCount=count, channels=count if channel is None else 1, firstChannel=channel or 0, sampleRate=sample)
            data['cuts'].append(dict(id=row['id'],source=row['source'],path=src['path'],sourceInMs=row['start'],
                sourceOutMs=row['end'],start=a,end=b,media=media,**{'in':left,'out':right}))
        if state.get('approved') and state.get('export'):
            base = (Path(state['version'])/state['export']).resolve()
            require(base.is_relative_to(Path.cwd()), '分轨目录超出项目')
            for name in ['01-人声.wav','02-环境.wav','03-食物声.wav','04-配乐.wav']:
                f = base/name
                if f.is_file() and not f.is_symlink():
                    with wave.open(str(f)) as w:
                        delta = abs(Fraction(w.getnframes(),w.getframerate())-data['frames']/rate)
                    if delta <= 1/rate and rate == 30:
                        shutil.copyfile(f,folder/name)
                        data['stems'].append(name)
                        continue
                data['warnings'].append(name+' 缺失或与当前帧率、长度不匹配，未复制')
        if subtitles:
            (folder/'captions.srt').write_text(subtitles, encoding='utf-8')
        else:
            data['warnings'].append('当前选句无可用字幕')
        with (folder/'cuts.csv').open('w', newline='', encoding='utf-8-sig') as f:
            fields = ['id','source','path','sourceInMs','sourceOutMs','start','end','in','out']
            writer = csv.writer(f)
            writer.writerow(fields+['media','sourceFPS','timelineFPS'])
            for cut in data['cuts']:
                values = [cut[x] for x in fields]+[cut['media']['name'],cut['media']['fps'],str(rate)]
                writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for v in values])
        write_xml(folder/'timeline.xml',data)
        ET.parse(folder/'timeline.xml')
        dump(folder/'timeline.json',data)
        folder.rename(dest)
    return data


def read_order(path, data):
    """Recover only simple complete V1 cuts. Reject guesses on trims, gaps or retimes."""
    raw = path.read_bytes()
    require(len(raw)<=32*1024*1024 and b'<!ENTITY' not in raw.upper(), '请使用普通时间线 XML')
    root = ET.fromstring(raw)
    seqs = root.findall('.//sequence')
    require(root.tag=='xmeml' and len(seqs)==1, '请选择单条 FCP 7 XML 序列')
    seq = seqs[0]
    rate = fps(data['fps'])
    require(int(seq.findtext('rate/timebase'))==round(rate) and
            (seq.findtext('rate/ntsc','FALSE').upper()=='TRUE')==(rate.denominator!=1), '序列帧率已变化')
    tracks = seq.findall('media/video/track')
    require(len(tracks)==1 and all(x.tag not in ('transitionitem','generatoritem') for x in tracks[0]),
            '请单独导出无转场的口播主轨')
    files = {x.get('id'):x.findtext('pathurl') for x in root.iter('file') if x.findtext('pathurl')}
    order = []
    cursor = 0
    for item in tracks[0].findall('clipitem'):
        ref = item.find('file')
        require(ref is not None and item.findtext('enabled','TRUE').upper()!='FALSE' and
                not item.findall('.//filter') and item.find('sequence') is None, '请先移除禁用片段、滤镜、变速或嵌套')
        uri = ref.findtext('pathurl') or files.get(ref.get('id'))
        require(uri, '缺少文件引用')
        a,b,x,y = [int(item.findtext(k)) for k in ('start','end','in','out')]
        require(a==cursor and b>a, '主轨存在空隙、叠化或重叠')
        cursor = b
        candidates = [c for c in data['cuts'] if (x,y,b-a)==(c['in'],c['out'],c['end']-c['start'])
                      and unquote(urlsplit(c['media']['uri']).path)==unquote(urlsplit(uri).path)]
        require(len(candidates)==1 and candidates[0]['id'] not in order, '片段已裁切、重复或路径不匹配，请人工核对')
        order.append(candidates[0]['id'])
    require(order, '未读到主轨剪辑')
    return order


def parse_srt(text):
    result = []
    for block in re.split(r'\n\s*\n', text.replace('\r','').strip()):
        parts = block.splitlines()
        require(len(parts)==3 and parts[0].isdigit(), '回传支持单行字幕改字')
        result.append((parts[1].replace('.',','),parts[2].strip()))
    return result


def read_text_changes(path, original, order, cues):
    before = parse_srt(original)
    after = parse_srt(path.read_text(encoding='utf-8-sig'))
    require([t for t,_ in before]==[t for t,_ in after], '字幕时间或数量已变，请先对齐时间码')
    edits = {}
    slots = [(key,i) for key in order for i,(_,_,t) in enumerate(cues.get(key,[])) if t]
    require(len(slots)==len(after), '字幕与选句未一一对应')
    for (key,i),(_,text) in zip(slots, after):
        edits.setdefault(key,[t for _,_,t in cues[key]])[i] = text
    return edits


def fork_project(target, project, state, order, edits):
    """Create a separate review project without invalidating the previous cut."""
    require(not target.exists(), '回传目标目录已存在')
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        out = Path(temp)/'project'
        out.mkdir()
        for rel in ['project.json','普通话字幕.json']+[s['proxy'] for s in project['sources'].values()]+[t['file'] for t in project.get('tracks',[])]:
            src = Path(rel)
            if str(rel)=='普通话字幕.json' and not src.exists():
                continue
            require(not src.is_absolute() and '..' not in src.parts and src.resolve().is_relative_to(Path.cwd()),'检查素材相对路径')
            (out/src).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(src,out/src)
        updated = dict(state,rev=state['rev']+1,mode='自由编排',order=order,captionEdits=edits,
                       phase=1,version='',approved=None,mix=None,export='')
        dump(out/'审稿记录.json',updated)
        out.rename(target)
