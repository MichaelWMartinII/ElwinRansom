"""Prime the brain's prompt cache after a restart so the first real message is fast.

Warms the two most recently active chat sessions (the brain has 2 slots), each with
Elwin's system prompt plus that session's recent history, exactly as memory.py builds it.
"""
import json, sys, urllib.request
sys.path.insert(0, "/Users/michael/Repo/ElwinRansom")
from companion import db, memory

conn = db._connect()
rows = conn.execute(
    "SELECT session_id FROM messages GROUP BY session_id ORDER BY MAX(created_at) DESC LIMIT 2"
).fetchall()
sessions = [r[0] for r in rows] or ["warmup"]
for slot, sid in enumerate(sessions):
    msgs = memory.assemble_context(conn, sid, "hi")
    body = {"messages": msgs[:-1] + [{"role": "user", "content": "hi"}], "max_tokens": 1,
            "reasoning_effort": "none", "id_slot": slot}  # pin: one session per slot
    urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8092/v1/chat/completions",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}), timeout=900).read()
    print("warm", sid, flush=True)
