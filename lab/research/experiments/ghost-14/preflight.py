"""No inference. Verify that all Qwen token sequences and headers match the 13D archive."""
import json
from pathlib import Path
import decoder as d
from design import batches,request
from rules import digest
from transformers import AutoTokenizer

d.setup("large",False)
old = AutoTokenizer.from_pretrained("Qwen/Qwen3-4B", revision="1cfa9a7208912126459214e8b04321603b3df60c",local_files_only=True,trust_remote_code=False)
n = 0
for batch,(schema,jobs) in enumerate(batches()):
    data = json.loads(Path(f"baseline/qwen/{batch:03}.json").read_text())
    for chain,(arm,*job) in zip(data["records"],jobs,strict=True):
        h=chain[0]["body"]["header"]
        events,user,t=request(*job)
        assert h["user"]==user and h["schema"]==schema and h["cell"]==job and h["arm"]==arm
        s=d.chat(user)
        assert digest(s)==h["prompt_digest"]
        ids = d.tok.encode(s,add_special_tokens=False)
        assert old.encode(s,add_special_tokens=False)==ids
        assert len(ids)==chain[2]["body"]["event"]["input_tokens"]
        n+=1
assert n==10944
print(n, "identical Qwen input strings, chat digests, token ID sequences and assignments")
