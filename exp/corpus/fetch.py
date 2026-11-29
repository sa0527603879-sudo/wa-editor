import json,subprocess,urllib.request,sys
from cm import info,UA
sel=[ # (title, split, kind, ss)
("File:A Demonstration of Disabled People July 2018.webm","dev","vertical street/crowd, Hebrew speech",20),
("File:WIKITONGUES- Amir speaking Russian and Hebrew.webm","dev","talking head, Hebrew+Russian",10),
("File:Channel 2 - Tel Aviv.webm","dev","TV explainer, Hebrew voiceover, 4:3",15),
("File:Jerusalem 08.08.2011 14-44-42.ogv","dev","street footage, ambient audio, CC0",0),
("File:דף המשתמש.ת + כתוביות.webm","dev","screen recording tutorial, Hebrew",20),
("File:Western Wall Tunnels.webm","held","vertical travel footage",10),
("File:Channel2 - Dead Sea.webm","held","TV explainer, Hebrew voiceover, 4:3",15),
("File:Jerusalem 08.08.2011 14-49-52.ogv","held","street footage, CC0",0),
("File:AI and drones fly together at IBM Research - Haifa.webm","held","product/tech footage 1080p",20),
("File:Channel 2 - Hanukkah.webm","held","TV explainer, Hebrew voiceover",15),
("File:Asaf Bartov on Wikidata Queries.webm","held","talk/screen+speaker, long lecture",300),
("File:סרגל העריכה + כתוביות.webm","held","screen recording tutorial, Hebrew",20),
]
inf={d["title"]:d for d in info([s[0] for s in sel])}
import urllib.parse as UP
man=[]
for i,(t,split,kind,ss) in enumerate(sel):
    import os
    if os.environ.get("ONLY") and int(os.environ["ONLY"])!=i: continue
    d=inf.get(t)
    if not d or not d.get("url"): print("MISSING",t); continue
    ext=UP.urlparse(d["url"]).path.rsplit(".",1)[-1]; sp=f"src/{split}{i:02d}.{ext}"
    # ranged download to avoid huge files: first 40MB is enough for ss+25s in most; fetch whole if <70MB
    import os
    if os.path.exists(f"clips/{split}{i:02d}.mp4"): continue
    if d["size"]>25e6:
        ss=min(ss,8)
        req=urllib.request.Request(d["url"],headers={**UA,"Range":"bytes=0-18000000"}); open(sp,"wb").write(urllib.request.urlopen(req,timeout=40).read())
    else:
        urllib.request.urlretrieve  # noqa
        open(sp,"wb").write(urllib.request.urlopen(urllib.request.Request(d["url"],headers=UA),timeout=40).read())
    out=f"clips/{split}{i:02d}.mp4"
    vf="scale='min(1280,iw)':-2"
    r=subprocess.run(["ffmpeg","-v","error","-y","-ss",str(ss),"-i",sp,"-t","22","-vf",vf,"-c:v","libx264","-crf","22","-preset","veryfast","-c:a","aac","-b:a","128k",out],capture_output=True,text=True)
    man.append(dict(clip=out,split=split,kind=kind,title=t,url=d["url"],page="https://commons.wikimedia.org/wiki/"+t.replace(" ","_"),license=d["lic"],author=d["artist"],ok=r.returncode==0,err=r.stderr[:100]))
    json.dump(man,open(f"man_{i:02d}.json","w"),ensure_ascii=False)
    print(out,d["lic"],r.returncode,r.stderr[:80],flush=True)
