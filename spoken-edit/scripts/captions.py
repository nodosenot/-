"""Mandarin delivery cues, independent of verbatim source text. All times in ms."""
import json
from pathlib import Path

def load_cues(project,rows):
    file=Path('普通话字幕.json')
    cues=json.loads(file.read_text()) if file.exists() else project.get('captions',{})
    for key,items in cues.items():
        row=rows[key]
        prev=row['start']
        for a,b,t in items:
            if not (type(a)==type(b)==int and prev<=a<b<=row['end'] and valid(t)):
                raise ValueError('请检查普通话字幕时码与文字 '+key)
            prev=b
    return cues

def valid(text):
    return isinstance(text,str) and len(text)<=120 and not any(c in text for c in '\r\n<>\0')

def validate_edits(cues,edits):
    if not isinstance(edits,dict):raise ValueError('请检查字幕记录')
    for key,lines in edits.items():
        if not (key in cues and isinstance(lines,list) and len(lines)==len(cues[key]) and all(map(valid,lines))):
            raise ValueError('字幕已更新，请刷新审稿台 '+str(key))

def resolved(cues,edits):
    return {k:[[a,b,(edits[k][i] if k in edits else text).strip()] for i,(a,b,text) in enumerate(lines)] for k,lines in cues.items()}

def srt(cuts,cues,tc,rate=30):
    result=[]
    for row in cuts:
        base=round(row['inFrame']*1000/rate)
        end=round(row['outFrame']*1000/rate)
        for a,b,t in cues.get(row['id'],[]):
            x=base+a-row['start']
            y=min(end,base+b-row['start'])
            if not t or y<=x:continue
            stamp=(tc(x)+' --> '+tc(y)).replace('.',',')
            result.append(f'{len(result)+1}\n{stamp}\n{t}\n\n')
    return ''.join(result)
