"""Generic media probe (no video-specific logic): geometry, scene cuts, face track, loudness, speech ratio, beats, exposure.
Output is the 'media profile' the Director consumes. Usage: probe.py clip.mp4 out.json"""
import json, subprocess, sys, re, numpy as np, cv2, soundfile as sf, pyloudnorm as pl, librosa, tempfile, os
clip, out = sys.argv[1], sys.argv[2]
def sh(*a): return subprocess.run(a, capture_output=True, text=True)
pr = json.loads(sh("ffprobe","-v","error","-show_streams","-show_format","-of","json",clip).stdout)
v = next(s for s in pr["streams"] if s["codec_type"]=="video"); a = next((s for s in pr["streams"] if s["codec_type"]=="audio"), None)
dur = float(pr["format"]["duration"]); W,H = v["width"],v["height"]
P = dict(clip=clip, duration=round(dur,2), width=W, height=H, orientation="portrait" if H>W else "landscape" if W>H else "square", has_audio=a is not None)
# scene cuts
r = sh("ffmpeg","-v","info","-i",clip,"-vf","select='gt(scene,0.35)',showinfo","-an","-f","null","-")
P["scene_cuts"] = [round(float(x),2) for x in re.findall(r"pts_time:([\d.]+)", r.stderr)]
# faces + exposure sampled at 2 fps
cap = cv2.VideoCapture(clip); fps = cap.get(cv2.CAP_PROP_FPS) or 25; casc = cv2.CascadeClassifier(cv2.data.haarcascades+"haarcascade_frontalface_default.xml")
boxes=[]; lum=[]; n=0; t=0.0
while t < dur:
    cap.set(cv2.CAP_PROP_POS_MSEC, t*1000); ok, f = cap.read()
    if not ok: break
    g = cv2.cvtColor(cv2.resize(f,(480,int(480*H/W))), cv2.COLOR_BGR2GRAY); lum.append(float(g.mean()))
    fs = casc.detectMultiScale(g, 1.1, 6, minSize=(40,40)); sc = W/480
    if len(fs): x,y,w,h = max(fs, key=lambda b:b[2]*b[3]); boxes.append(dict(t=round(t,2),x=round(x*sc/W,3),y=round(y*sc/H,3),w=round(w*sc/W,3),h=round(h*sc/H,3)))
    n+=1; t+=0.5
P["face"] = dict(frames_sampled=n, with_face=len(boxes), ratio=round(len(boxes)/max(n,1),2), track=boxes)
P["exposure"] = dict(mean_luma=round(float(np.mean(lum)),1), min=round(min(lum),1), max=round(max(lum),1))
# audio
if a:
    wav = tempfile.mktemp(suffix=".wav"); sh("ffmpeg","-v","error","-y","-i",clip,"-ac","1","-ar","22050",wav)
    y, sr = sf.read(wav); os.remove(wav)
    if len(y) > sr:
        P["loudness_lufs"] = round(float(pl.Meter(sr).integrated_loudness(y)),1)
        rms = librosa.feature.rms(y=y.astype(np.float32), hop_length=512)[0]; db = 20*np.log10(rms+1e-6); thr = np.percentile(db,90)-25
        P["voice_activity_ratio"] = round(float((db>thr).mean()),2)
        tempo, bt = librosa.beat.beat_track(y=y.astype(np.float32), sr=sr); P["audio_tempo_bpm"] = round(float(np.atleast_1d(tempo)[0]),1)
        P["peak_dbfs"] = round(float(20*np.log10(np.abs(y).max()+1e-9)),1)
json.dump(P, open(out,"w"), ensure_ascii=False, indent=1)
print(clip, P["orientation"], f'{W}x{H}', dur, "faces", P["face"]["ratio"], "cuts", len(P["scene_cuts"]), "lufs", P.get("loudness_lufs"), "vad", P.get("voice_activity_ratio"))
