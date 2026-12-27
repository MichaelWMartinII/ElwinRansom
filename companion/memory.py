"""Context assembly pipeline.

Builds the full message list for each LLM call:
  1. System prompt (personality + people + facts)
  2. Retrieved memories (semantic search)
  3. Recent conversation turns
  4. Current user message
"""

from datetime import datetime

from . import alarm, calendar_sync, config, db, recordamur_bridge, embeddings
from .prompts import build_system_prompt


def _estimate_tokens(text: str) -> int:
    return db.estimate_tokens(text)


def _trim_messages(messages: list[dict], budget: int, block: int = 8) -> list[dict]:
    """Keep the most recent messages that fit within the token budget.

    The cut point moves in blocks of `block` messages instead of one message per
    turn. Dropping the oldest message every turn changes the start of the history
    each time, so the model server can never reuse its cached copy and re-reads the
    whole history on every message (minutes on the local Qwen4 brain). With blocks,
    the history start stays put for several turns and stays cached.
    """
    used = 0
    start = len(messages)
    for i in range(len(messages) - 1, -1, -1):
        cost = _estimate_tokens(messages[i]["content"])
        if used + cost > budget:
            break
        used += cost
        start = i
    fit = start
    start = min(len(messages), -(-fit // block) * block)  # round the cut up to a block boundary
    if len(messages) - start < 6:  # never let the rounding leave almost no history
        start = fit
    return messages[start:]


def assemble_context(
    conn,
    session_id: str,
    user_text: str,
) -> list[dict[str, str]]:
    """Build the full prompt message list for the LLM."""

    # 1. System prompt
    people = db.get_all_people(conn)
    # Cap what reaches the prompt: unbounded memory is how the system
    # prompt quietly grows past its budget.
    facts = db.get_active_facts(conn, limit=config.MAX_PROMPT_FACTS)
    events = calendar_sync.all_todays_events(conn)
    todos = db.get_pending_todos(conn)
    system_text = build_system_prompt(
        people, facts, events=events, todos=todos,
        search_enabled=bool(config.BRAVE_SEARCH_API_KEY),
        alarm=alarm.prompt_state(alarm.get_settings(conn)),
        include_clock=False,
    )
    system_tokens = _estimate_tokens(system_text)

    # 2. Semantic memory retrieval
    # Get current session message IDs to exclude from search
    session_msgs = db.get_session_messages(conn, session_id, limit=100)
    session_ids = set()
    for m in session_msgs:
        if "id" in m:
            session_ids.add(m["id"])

    memories = embeddings.search_similar(
        conn, user_text, top_k=config.TOP_K_MEMORIES, exclude_ids=session_ids
    ) if config.TOP_K_MEMORIES > 0 else []

    # Format memories into a single assistant-context block
    memory_lines = []
    memory_tokens = 0
    for mem in memories:
        line = f"[{mem['role']}] {mem['content']}"
        cost = _estimate_tokens(line)
        if memory_tokens + cost > config.MEMORY_TOKEN_BUDGET:
            break
        memory_lines.append(line)
        memory_tokens += cost

    recordamur_context = recordamur_bridge.query(user_text)
    recordamur_tokens = 0
    if recordamur_context:
        recordamur_tokens = min(_estimate_tokens(recordamur_context), config.MEMORY_TOKEN_BUDGET)
        available_chars = max(240, recordamur_tokens * 3)
        recordamur_context = recordamur_context[:available_chars].strip()

    # 3. Recent turns from this session
    remaining_budget = (
        config.PROMPT_BUDGET - system_tokens - memory_tokens - recordamur_tokens
        - _estimate_tokens(user_text) - 50  # safety margin
    )
    recent = _trim_messages(session_msgs, remaining_budget)

    # 4. Assemble
    result: list[dict[str, str]] = []

    # System message: byte-identical every turn, so the model server can reuse
    # its cached copy. Anything that changes per turn (clock, retrieved
    # memories, Recordamur) rides on the current user message instead; on a hybrid
    # model like Qwen4 a single changed byte early on means re-reading
    # everything after it (~15 s on the M1).
    result.append({"role": "system", "content": system_text})
    volatile = [f"Current local date and time: {datetime.now().strftime('%Y-%m-%d %H:%M')}."]
    if memory_lines:
        volatile.append("Relevant past conversations:\n" + "\n".join(memory_lines))
    if recordamur_context:
        volatile.append("Recordamur long-term memory:\n" + recordamur_context)

    # Recent turns
    for msg in recent:
        result.append({"role": msg["role"], "content": msg["content"]})

    # Current user message, followed by the per-turn context note.
    note = "\n\n".join(volatile)
    result.append({"role": "user", "content": f"{user_text}\n\n[Context for this turn, not from the user]\n{note}"})

    return result
