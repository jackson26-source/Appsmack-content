"""Generate a video on Venice.ai and save it into clips/.

Env: VENICE_API_KEY (secret), MODEL (Venice video model id, or "list" to save the model list),
INPUT_JSON (queue body without "model", e.g. {"prompt": "...", "duration": "5s", "aspect_ratio": "9:16"}),
NAME (output file name).
Writes clips/<NAME>.mp4 and clips/<NAME>.json (request, quote, timing).
"""
import json, os, sys, time, pathlib, urllib.request, urllib.error

KEY = os.environ["VENICE_API_KEY"].strip()
MODEL = os.environ["MODEL"].strip()
NAME = "".join(c for c in os.environ["NAME"] if c.isalnum() or c in "-_") or "clip"
BASE = "https://api.venice.ai/api/v1"
H = {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
out = pathlib.Path("clips"); out.mkdir(exist_ok=True)

def req(path, data=None, method="POST", raw=False):
    r = urllib.request.Request(BASE + path, data=json.dumps(data).encode() if data is not None else None, headers=H, method=method)
    try:
        with urllib.request.urlopen(r, timeout=180) as resp:
            body = resp.read(); ctype = resp.headers.get("Content-Type", "")
            if raw: return ctype, body
            return json.loads(body.decode())
    except urllib.error.HTTPError as e:
        print("HTTP", e.code, path, e.read().decode(errors="replace")[:2000]); sys.exit(1)

if MODEL == "list":
    models = req("/models?type=video", method="GET")
    rows = []
    for m in models.get("data", []):
        spec = m.get("model_spec", {}); c = spec.get("constraints", {})
        rows.append({"id": m.get("id"), "name": spec.get("name"), "type": c.get("model_type") or spec.get("type"),
                     "durations": c.get("durations"), "resolutions": c.get("resolutions"),
                     "aspect_ratios": c.get("aspect_ratios"), "audio": c.get("audio")})
    (out / f"{NAME}.json").write_text(json.dumps({"summary": rows, "raw": models}, indent=2))
    print("saved", len(rows), "models"); sys.exit(0)

body = json.loads(os.environ["INPUT_JSON"]); body["model"] = MODEL
qfields = {k: body[k] for k in ("model", "duration", "resolution", "aspect_ratio", "audio") if k in body}
quote = req("/video/quote", qfields).get("quote")
print("quote USD", quote)
q = req("/video/queue", body)
qid = q["queue_id"]; dl = q.get("download_url")
print("queued", qid)
t0 = time.time(); data = None
while time.time() - t0 < 1700:
    ctype, b = req("/video/retrieve", {"model": MODEL, "queue_id": qid}, raw=True)
    if ctype.startswith("video/"):
        data = b; break
    st = json.loads(b.decode())
    if st.get("status") == "COMPLETED" and dl:
        with urllib.request.urlopen(dl, timeout=300) as resp: data = resp.read()
        break
    print("status", st.get("status"), st.get("execution_duration"), "/", st.get("average_execution_time"))
    time.sleep(6)
if not data:
    print("timed out"); sys.exit(1)
(out / f"{NAME}.mp4").write_bytes(data)
(out / f"{NAME}.json").write_text(json.dumps({"provider": "venice", "model": MODEL, "input": body, "quote_usd": quote, "queue_id": qid, "seconds": round(time.time() - t0)}, indent=2))
try: req("/video/complete", {"model": MODEL, "queue_id": qid})
except SystemExit: pass
print("saved", out / f"{NAME}.mp4", len(data), "bytes")
