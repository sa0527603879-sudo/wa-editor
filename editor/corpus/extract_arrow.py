"""Extract the audio file named by a manifest item's "extract" field from its downloaded HebDB .arrow shard.
Usage: python -m editor.corpus.extract_arrow <item_id> [out_path]
HebDB shards are Hugging Face `datasets` Arrow streams with an audio column of {bytes, path} structs."""
import json, sys
from pathlib import Path
import pyarrow as pa

ROOT = Path(__file__).resolve().parents[2]

def extract(item_id: str, out: Path | None = None) -> Path:
    items = json.loads((ROOT / "editor" / "corpus" / "manifest.json").read_text(encoding="utf-8"))
    items = items.get("items", items) if isinstance(items, dict) else items
    item = next(x for x in items if x["id"] == item_id)
    shard = ROOT / "data" / "corpus" / f"{item_id}.arrow"
    out = out or ROOT / "data" / "corpus" / f"{item_id}{Path(item['extract']).suffix}"
    with pa.memory_map(str(shard)) as src:
        try:
            table = pa.ipc.open_stream(src).read_all()
        except pa.ArrowInvalid:
            table = pa.ipc.open_file(src).read_all()
    for col in table.column_names:
        for cell in table.column(col).to_pylist():
            if isinstance(cell, dict) and cell.get("bytes") and Path(cell.get("path") or "").name == item["extract"]:
                out.write_bytes(cell["bytes"]); return out
    names = [c.get("path") for col in table.column_names for c in table.column(col).to_pylist()[:5] if isinstance(c, dict)]
    raise SystemExit(f"{item['extract']} not found in {shard.name}; first paths: {names}")

if __name__ == "__main__":
    print(extract(sys.argv[1], Path(sys.argv[2]) if len(sys.argv) > 2 else None))
