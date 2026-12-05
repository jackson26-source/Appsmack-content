"""Submit a job to fal's queue, wait for it, download the result into clips/.

Env: FAL_KEY (secret), MODEL (fal model id), INPUT_JSON (model input), NAME (file name).
Writes clips/<NAME>.<ext> and clips/<NAME>.json (request, cost-relevant metadata, response).
"""
import json, os, sys, time, urllib.request, urllib.error, pathlib

KEY = os.environ["FAL_KEY"]
MODEL = os.environ["MODEL"].strip().strip("/")
NAME = "".join(c for c in os.environ["NAME"] if c.isalnum() or c in "-_") or "clip"
payload = json.loads(os.environ["INPUT_JSON"])
H = {"Authorization": f"Key {KEY}", "Content-Type": "application/json"}

def call(url, data=None, method=None):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None, headers=H, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        print("HTTP", e.code, e.read().decode()[:2000]); raise

sub = call(f"https://queue.fal.run/{MODEL}", payload, "POST")
print("submitted", sub.get("request_id"))
status_url, response_url = sub["status_url"], sub["response_url"]
t0 = time.time()
while True:
    st = call(status_url + "?logs=0")
    s = st.get("status")
    if s == "COMPLETED": break
    if s not in ("IN_QUEUE", "IN_PROGRESS"):
        print("unexpected status", st); sys.exit(1)
    if time.time() - t0 > 1500:
        print("timed out"); sys.exit(1)
    time.sleep(6)
res = call(response_url)

def find_url(o):
    if isinstance(o, dict):
        for k in ("video", "image", "audio"):
            if isinstance(o.get(k), dict) and o[k].get("url"): return o[k]["url"]
        if o.get("url") and isinstance(o["url"], str): return o["url"]
        for v in o.values():
            u = find_url(v)
            if u: return u
    if isinstance(o, list):
        for v in o:
            u = find_url(v)
            if u: return u
    return None

url = find_url(res)
if not url:
    print(json.dumps(res)[:3000]); sys.exit(1)
ext = pathlib.Path(url.split("?")[0]).suffix or ".mp4"
out = pathlib.Path("clips"); out.mkdir(exist_ok=True)
urllib.request.urlretrieve(url, out / f"{NAME}{ext}")
(out / f"{NAME}.json").write_text(json.dumps({"model": MODEL, "input": payload, "seconds": round(time.time() - t0), "result": res}, indent=2))
print("saved", out / f"{NAME}{ext}")
