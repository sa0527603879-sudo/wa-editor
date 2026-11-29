import json, sys, os
sys.path.insert(0, os.path.dirname(__file__)); import gemini_call as G
asr = json.load(open(sys.argv[2])); video = sys.argv[1]; out = sys.argv[3]
tr = " ".join(f"[{w['s']:.2f}]{w['w']}" for w in asr)
PROMPT = f"""You are a film editor's assistant. Watch this vertical talking-head video (Hebrew speech) closely and return ONLY JSON.
Word-level transcript with start seconds (from a verified ASR, trust it for timing): {tr}
JSON schema: {{
 "summary": str, "story": {{"hook": str, "body": str, "ending": str, "purpose": str, "tone": str}},
 "speaker": {{"energy_over_time": [{{"t0":num,"t1":num,"energy":"low|medium|high","note":str}}], "emotion": str, "delivery": str}},
 "shots": [{{"t0":num,"t1":num,"shot_size":str,"camera":str,"framing":str,"subject_box_pct":{{"x":num,"y":num,"w":num,"h":num}},"lighting":str,"issues":[str]}}],
 "key_moments": [{{"t":num,"why":str}}], "pauses": [{{"t0":num,"t1":num}}],
 "visual_quality": {{"sharpness":str,"exposure":str,"color":str,"background":str,"problems":[str]}},
 "edit_suggestions": [str], "color_direction": str, "typography_notes": str
}}
Be concrete with seconds (0-18.6). subject_box_pct is the face/head box as percent of frame. No markdown."""
txt, meta = G.call("analysis", video, PROMPT, max_out=5000, fps=2)
open(out, "w").write(txt); print(json.dumps(meta)); print(txt[:1500])
