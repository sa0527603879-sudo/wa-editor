import json,sys,urllib.request,urllib.parse
UA={"User-Agent":"wa-editor-test/0.1 (research corpus)"}
def api(**p):
    p["format"]="json"; u="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode(p)
    return json.load(urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=30))
def members(cat,lim=200):
    r=api(action="query",list="categorymembers",cmtitle=cat,cmtype="file|subcat",cmlimit=lim); return r["query"]["categorymembers"]
def info(titles):
    r=api(action="query",titles="|".join(titles),prop="imageinfo",iiprop="url|size|mime|extmetadata|mediatype",iiextmetadatafilter="LicenseShortName|Artist|DateTimeOriginal")
    out=[]
    for p in r["query"]["pages"].values():
        ii=(p.get("imageinfo") or [{}])[0]; m=ii.get("extmetadata",{})
        out.append(dict(title=p["title"],url=ii.get("url"),size=ii.get("size"),mime=ii.get("mime"),lic=m.get("LicenseShortName",{}).get("value"),artist=m.get("Artist",{}).get("value","")[:60],w=ii.get("width"),h=ii.get("height")))
    return out
if __name__=="__main__":
    cat=sys.argv[1]; ms=members(cat)
    print("SUB:",[m["title"] for m in ms if m["ns"]==14][:15])
    f=[m["title"] for m in ms if m["ns"]==6]
    for i in range(0,len(f),40):
        for d in info(f[i:i+40]): print(d["title"][:60],d["lic"],d["size"],d["w"],d["h"],d["mime"])
