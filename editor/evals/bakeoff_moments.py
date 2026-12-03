"""Round 1 bake-off: moment mining. Same index, several models + the heuristic baseline; then a blind judge
scores every candidate on a fixed rubric without knowing which miner produced it.
Usage: python3 -m editor.evals.bakeoff_moments <index.json> <lang> <out.json> <cap_usd>"""
import json, random, sys
from pathlib import Path
from pydantic import BaseModel, Field
from editor.llm import client
from editor.podcast import moments_llm, moments_heuristic

MINERS = ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"]
JUDGE = "claude-opus-5-5"

class Score(BaseModel):
    id: str
    hook: int = Field(description="1-5: would the opening line stop a scrolling stranger")
    standalone: int = Field(description="1-5: understandable with no context")
    payoff: int = Field(description="1-5: ends on a resolution/insight, not mid-thought")
    interest: int = Field(description="1-5: is the content itself worth 30-60 seconds")
    title: int = Field(description="1-5: is the on-screen hook title accurate and compelling (3 if none)")
    note: str = Field(description="max 15 words")

class Scores(BaseModel):
    scores: list[Score]

JUDGE_SYSTEM = """You are a strict head of short-form video at a media company. Score candidate reel clips cut from one talk.
You see each clip's full verbatim text and its proposed on-screen hook title. Be harsh and use the full 1-5 range;
a 5 is a clip you would publish today. Judge only what is written. Return one score object per candidate id."""

def main(index_path, lang, out_path, cap):
    cap = float(cap); idx = json.loads(Path(index_path).read_text()); runs = {}
    base = moments_heuristic.mine(idx, lang, n=6)
    runs["heuristic"] = dict(model="heuristic", moments=base, meta=dict(cost_usd=0.0))
    for m in MINERS:
        try:
            runs[m] = moments_llm.mine(idx, lang, m, cap, n=6, label=f"moments:{m}")
        except Exception as e:
            runs[m] = dict(model=m, moments=[], error=str(e)[:200], meta={})
        print(m, len(runs[m]["moments"]), "moments", runs[m].get("meta", {}).get("cost_usd"), runs[m].get("error", ""), flush=True)
    cands = []
    for miner, r in runs.items():
        for k, mo in enumerate(r["moments"]):
            cands.append(dict(miner=miner, k=k, dur=round(mo["e"] - mo["s"], 1), title=mo.get("hook_text") if mo.get("hook_authored") else None, text=mo["text"]))
    rnd = random.Random(7); rnd.shuffle(cands)
    for i, c in enumerate(cands): c["id"] = f"c{i:02d}"
    block = "\n\n".join(f"### {c['id']} ({c['dur']} s)\nHook title: {c['title'] or '(none)'}\nText: {c['text']}" for c in cands)
    try:
        parsed, meta = client.call("judge", JUDGE, JUDGE_SYSTEM, f"Language: {lang}\n\nCANDIDATES:\n\n{block}", Scores, cap, max_tokens=8000)
        by = {s.id: s for s in parsed.scores}
        for c in cands:
            s = by.get(c["id"])
            if s: c["score"] = dict(hook=s.hook, standalone=s.standalone, payoff=s.payoff, interest=s.interest, title=s.title, note=s.note,
                                    total=s.hook + s.standalone + s.payoff + s.interest)
    except Exception as e:
        meta = dict(error=str(e)[:200])
    table = {}
    for miner in runs:
        sc = [c["score"] for c in cands if c["miner"] == miner and "score" in c]
        if sc:
            table[miner] = dict(n=len(sc), mean_total_of_20=round(sum(s["total"] for s in sc) / len(sc), 2),
                                best=max(s["total"] for s in sc), publishable=sum(1 for s in sc if s["total"] >= 16),
                                title=round(sum(s["title"] for s in sc) / len(sc), 2), cost_usd=runs[miner].get("meta", {}).get("cost_usd", 0.0))
    Path(out_path).write_text(json.dumps(dict(runs=runs, candidates=cands, judge=meta, table=table, spent_total_usd=client.spent()), ensure_ascii=False, indent=1))
    print(json.dumps(table, indent=1)); print("spent total $", client.spent())

if __name__ == "__main__":
    from editor import env
    env.load()   # ANTHROPIC_API_KEY from the git-ignored .env on the owner's computer
    main(*sys.argv[1:5])
