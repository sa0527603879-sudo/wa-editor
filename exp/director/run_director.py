import json, os, sys, re
HERE = os.path.dirname(__file__); sys.path.insert(0, HERE)
import claude_call as C, validate, prompts
EXP = os.path.join(HERE, "..")
analysis = json.load(open(sys.argv[1])); asr = json.load(open(sys.argv[2])); out = sys.argv[3]; model = sys.argv[4]
extra = sys.argv[5] if len(sys.argv) > 5 else ""
beats = json.load(open(os.path.join(HERE, "beats.json")))
dur = 18.6
tr = " ".join(f"#{i}[{w['s']:.2f}-{w['e']:.2f}]{w['w']}" for i, w in enumerate(asr))
user = f"""D = {dur}
GEMINI VISION ANALYSIS OF THE RAW CLIP (JSON): {json.dumps(analysis, ensure_ascii=False)}
WORD TRANSCRIPT (verified ASR, [start-end]word): {tr}
MUSIC media/music.mp3: {beats['bpm']:.0f} BPM; beat times (s): {beats['beats']}
BRIEF FROM THE CLIENT: a Hebrew talking-head about an automatic Telegram video editor. Make it feel like a human professional editor made it: confident rhythm
 on the beat, intentional camera moves, a clear typographic identity, unified cinematic colour, tasteful sound design. Level target: a polished short-form
 promo (like a CapCut-template montage with masks, collage and kinetic text) but story-driven, not random effects.
{extra}"""
text, meta = C.call("director", model, prompts.SPEC, user, max_tokens=12000)
open(out + ".raw.txt", "w").write(text)
m = re.search(r"\{.*\}", text, re.S); obj = json.loads(m.group(0))
json.dump(obj, open(out + ".plan.json", "w"), ensure_ascii=False, indent=1)
T = obj["timeline"]
import expand; T = expand.apply(T, obj, asr)
try: T = validate.check(T, dur); status = "valid"
except ValueError as e: status = "INVALID: " + str(e)
json.dump(T, open(out, "w"), ensure_ascii=False, indent=1)
print(json.dumps(meta), status); print("\n".join(obj.get("rationale", []))[:1500])
