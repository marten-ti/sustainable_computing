"""Build the manuscript from PAPER.md with the optional typst 0.15.2 Python wheel."""
import json
from pathlib import Path
import re
import sys
import typst

repo=Path(__file__).resolve().parents[2]
url='https://github.com/marten-ti/sustainable_computing/blob/codex/daytime-replication-2026-12-18/'
quote=lambda s:json.dumps(s,ensure_ascii=False)
style=r"""
#set page(paper:"a4",margin:(x:20mm,top:21mm,bottom:21mm),
  header:context {set text(8.5pt,fill:rgb("356576"),font:"Libertinus Serif")
  [SUSTAINABLE COMPUTING #h(1fr) ENERGY REGRESSION TESTING #v(3pt)
  #line(length:100%,stroke:.55pt+rgb("a4bfca"))]},
  footer:context {set text(8.5pt,fill:rgb("356576"))
  [#line(length:100%,stroke:.55pt+rgb("a4bfca")) #v(3pt)
  18 DECEMBER 2026 #h(1fr) #counter(page).display("1 / 1",both:true)]})
#set text(font:"Libertinus Serif",size:12pt,fill:rgb("1b3444"),lang:"en")
#set par(leading:.63em,justify:false)
#set block(spacing:10pt)
#set heading(numbering:none)
#show heading.where(level:1):it=>block(above:10pt,below:12pt,text(size:29pt,weight:"bold",fill:rgb("173e59"),it.body))
#show heading.where(level:2):it=>block(above:10pt,below:10pt,text(size:21pt,weight:"bold",fill:rgb("173e59"),it.body))
#show heading.where(level:3):it=>block(above:10pt,below:6pt,text(size:14pt,weight:"bold",fill:rgb("007565"),it.body))
#show link:set text(fill:rgb("007364"))
#show strong:set text(fill:rgb("143d57"))
"""
def inline(line):
    tokens=re.split(r'(\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\)|\x60[^\x60]+\x60)',line)
    text=[]
    for token in tokens:
        if not token:
            continue
        if token.startswith('**'):
            text.append('#strong(text('+quote(token[2:-2])+'))')
        elif token.startswith('[') and '](' in token:
            label,target=token[1:-1].split('](',1)
            if not target.startswith('http'):
                target=url+target
                if target.endswith('/'):
                    target=target.replace('/blob/','/tree/')
            text.append('#link('+quote(target)+',text('+quote(label)+'))')
        elif token[0]==chr(96):
            text.append('#text(size:9pt,'+quote(token[1:-1])+')')
        else:
            text.append('#text('+quote(token)+')')
    return ''.join(text)


def make_table(lines):
    rows=[[x.strip() for x in line.strip('|').split('|')] for line in lines]
    del rows[1]
    cols=len(rows[0])
    sizes={3:'(1.0fr,2.4fr,2.1fr)',5:'(.75fr,1fr,2.15fr,1.3fr,1.3fr)',
        6:'(.6fr,.7fr,1.2fr,1.05fr,1.05fr,1.95fr)',7:'(.6fr,.7fr,.85fr,.85fr,.85fr,1.2fr,1.3fr)'}[cols]
    if rows[0][0]=='Allocation of calibration cost':
        sizes='(2.2fr,1.3fr,1.3fr)'
    if rows[0][1]=='K':
        sizes='(.7fr,.6fr,2.4fr,.8fr,1.45fr)'
    cells=',\n'.join('[#text(size:9.6pt,weight:"%s",fill:rgb("%s"),%s)]'%(
           'bold' if i==0 else 'regular','ffffff' if i==0 else '17394e',quote(value))
           for i,row in enumerate(rows) for value in row)
    return ('#table(columns:'+sizes+',align:left+horizon,stroke:none,inset:(x:4pt,y:5pt),'
            'fill:(x,y)=>if y==0 {rgb("24516b")} else if calc.odd(y){rgb("edf4f6")} else {rgb("f8fafb")},'
            +cells+')')


def render(source):
    chunks=[style]
    for part in source.strip().split('\n\n'):
        if part.startswith('## ') and part!='## Abstract':
            chunks.append('#pagebreak()')
        if part.startswith('#'):
            level,body=part.split(' ',1)
            chunks.append('#heading(level:'+str(len(level))+')['+inline(body)+']')
        elif part.startswith('|'):
            chunks.append(make_table(part.splitlines()))
        elif part.startswith('!['):
            path=part.split('](')[1][:-1]
            chunks.append('#align(center,image('+quote(path)+',width:98%))')
        elif part.startswith('*Figure'):
            chunks.append('#text(size:9.5pt,style:"italic",fill:rgb("445f6b"),'+quote(part[1:-1])+')')
        elif part.startswith('1. '):
            chunks.extend(inline(p) for p in part.splitlines())
        else:
            chunks.append(inline(part))
    return '\n\n'.join(chunks)


if __name__=='__main__':
    source=render((repo/'PAPER.md').read_text())
    target=Path(sys.argv[1]) if len(sys.argv)>1 else repo/'PAPER.pdf'
    typst.compile(source.encode(),root=str(repo),output=str(target),timestamp=1797606400)
