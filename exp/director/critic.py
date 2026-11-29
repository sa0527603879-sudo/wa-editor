import json, sys, os
sys.path.insert(0, os.path.dirname(__file__)); import gemini_call as G
video, out = sys.argv[1], sys.argv[2]
PROMPT = """You are a strict senior video editor reviewing an automatically edited vertical Hebrew talking-head video (18.6s, music + captions + effects). Return ONLY compact JSON:
{"scores":{"rhythm":0-10,"composition":0-10,"color":0-10,"typography":0-10,"transitions":0-10,"overall":0-10},
 "problems":[{"t0":num,"t1":num,"severity":"high|med|low","what":str,"fix":str}],
 "checklist":{"face_covered_by_text":[t],"caption_overlap":[t],"black_or_empty_frames":[t],"caption_cut_off":[t],"abrupt_cuts":[t]},
 "verdict":str}
Be concrete with seconds. Max 8 problems. English. No markdown."""
txt, meta = G.call("critic", video, PROMPT, max_out=2500, fps=2)
open(out, "w").write(txt); print(json.dumps(meta)); print(txt[:3500])
