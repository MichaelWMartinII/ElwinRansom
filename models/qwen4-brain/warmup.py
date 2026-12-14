"""Prime the brain's prompt cache with Elwin's current system prompt (so the first real turn is fast)."""
import json, sys, urllib.request
sys.path.insert(0, "/Users/michael/Repo/ElwinRansom")
from companion import db, memory
msgs = memory.assemble_context(db._connect(), "warmup", "hi")
body = {"messages": [msgs[0], {"role": "user", "content": "hi"}], "max_tokens": 1, "reasoning_effort": "none"}
urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8092/v1/chat/completions",
    data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}), timeout=600).read()
print("warm")
