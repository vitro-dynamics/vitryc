"""Anonymous static files only; no inference service or model code."""
import subprocess as sp, json, hashlib, concurrent.futures, re, time
from pathlib import Path
rev="40c069824f4251a91eefaf281ebe4c544efd3e18"
root=Path.home()/".cache/huggingface/hub/models--Qwen--Qwen3-14B/snapshots"/rev
root.mkdir(exist_ok=True, parents=True)
def get(name):
    assert re.fullmatch(r"[a-z0-9._-]+",name)
    url=f"https://huggingface.co/Qwen/Qwen3-14B/resolve/{rev}/{name}"
    cmd=["curl","-qfsS","--retry","3","--max-time","1200","--proto","=https"]
    hdr=sp.check_output(cmd+["-I",url]).decode()
    assert f"x-repo-commit: {rev}" in hdr.lower()
    etag=re.search(r'(?im)^x-linked-etag: "(\w+)"',hdr).group(1)
    path=root/name
    if not path.exists():
        tmp=root/(name+".part")
        sp.run(cmd+["-L",url,"-o",str(tmp)],check=True)
    else:
        tmp=path
    with tmp.open("rb") as f:
        h=hashlib.file_digest(f,"sha256").hexdigest()
    expected=h if len(etag)==64 else hashlib.sha1(b"blob %d\0"%tmp.stat().st_size+tmp.read_bytes()).hexdigest()
    assert etag==expected, name
    tmp.rename(path)
    print(int(time.time()),name,path.stat().st_size,h,flush=True)
    return h+"  "+str(path)+"\n"
index="model.safetensors.index.json"
lines=[get(index)]
d=json.loads((root/index).read_text())
assert d["metadata"]["total_size"]==29536614400
names=sorted(set(d["weight_map"].values()))
assert names==[f"model-{i:05d}-of-00008.safetensors" for i in range(1,9)]
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    lines.extend(pool.map(get,names+["config.json","generation_config.json","tokenizer.json","tokenizer_config.json","merges.txt","vocab.json"]))
Path("weights.sha256").write_text("".join(lines))
