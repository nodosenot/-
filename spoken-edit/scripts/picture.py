"""Register a separately rendered picture cut against its approved dialogue."""
from pathlib import Path
import json

def current(state):
    if not state.get('version') or state.get('phase',1)<2:return None
    folder=Path(state['version'])/'完整预剪'
    file=folder/'review.json'
    if not file.is_file():return None
    info=json.loads(file.read_text())
    name=info['name']
    if Path(name).name!=name or not (folder/(name+'.mp4')).is_file():return None
    info['changed']=any(info.get(k)!=state.get(k,{} if k=='captionEdits' else None)
                        for k in ('order','approved','captionEdits'))
    return info

def asset(state,key):
    info=current(state)
    if not info:return
    folder=Path(state['version'])/'完整预剪'
    if key in ('/picture.mp4','/picture.srt','/picture.csv'):
        return folder/(info['name']+Path(key).suffix)
    index=key.removeprefix('/shot/')
    if index.isdecimal() and len(index)<7 and int(index)<len(info['shots']):
        return folder/'镜头'/(index+'.jpg')
