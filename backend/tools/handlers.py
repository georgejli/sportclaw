"""Parse tool_use blocks from Anthropic API responses."""


def _iter_tool_use_blocks(response) -> list:
    """Return every tool_use content block from a response, in order."""
    blocks = []
    content = getattr(response, "content", None)
    if content is None:
        return blocks
    for block in content:
        btype = getattr(block, "type", None) or (
            block.get("type") if isinstance(block, dict) else None
        )
        if btype == "tool_use":
            blocks.append(block)
    return blocks


def _block_name(block) -> str | None:
    return getattr(block, "name", None) or (
        block.get("name") if isinstance(block, dict) else None
    )


def _block_input(block) -> dict:
    raw = getattr(block, "input", None)
    if raw is None and isinstance(block, dict):
        raw = block.get("input")
    if isinstance(raw, dict):
        return raw
    return {}


def parse_sql_tool_use(response) -> tuple | None:
    """Parse the first tool_use block from an SQL-generation response.

    Returns one of:
      ("sql", sql_text)
      ("clarification", question, options)
      ("limitation", explanation, alternative)
      None — no tool_use block found, caller must use text fallback.
    """
    for block in _iter_tool_use_blocks(response):
        name = _block_name(block)
        payload = _block_input(block)
        if name == "generate_sql":
            sql = payload.get("sql")
            if isinstance(sql, str) and sql.strip():
                return ("sql", sql.strip())
            return None
        if name == "ask_clarification":
            question = payload.get("question")
            if not isinstance(question, str) or not question.strip():
                return None
            options = payload.get("options")
            if not isinstance(options, list):
                options = []
            options = [o for o in options if isinstance(o, str)]
            return ("clarification", question.strip(), options)
        if name == "report_limitation":
            explanation = payload.get("explanation")
            if not isinstance(explanation, str) or not explanation.strip():
                return None
            alternative = payload.get("alternative")
            if not isinstance(alternative, str) or not alternative.strip():
                alternative = None
            else:
                alternative = alternative.strip()
            return ("limitation", explanation.strip(), alternative)
    return None


def parse_analysis_tool_use(response) -> tuple | None:
    """Parse the emit_response tool call from an analysis response.

    Returns (tier, blocks, self_check, concern_reason, explorations) or None.
    """
    for block in _iter_tool_use_blocks(response):
        if _block_name(block) != "emit_response":
            continue
        payload = _block_input(block)
        tier = payload.get("tier")
        if tier not in ("lookup", "analytical", "editorial"):
            return None
        blocks = payload.get("blocks")
        if not isinstance(blocks, list) or not blocks:
            return None
        cleaned_blocks: list[dict] = []
        for b in blocks:
            if isinstance(b, dict) and isinstance(b.get("type"), str):
                cleaned_blocks.append(b)
        if not cleaned_blocks:
            return None
        self_check_raw = payload.get("self_check")
        if self_check_raw == "concern":
            concern_reason = payload.get("concern_reason")
            if isinstance(concern_reason, str) and concern_reason.strip():
                concern_reason = concern_reason.strip()
            else:
                concern_reason = "unspecified concern"
            self_check = "concern"
        else:
            self_check = "ok"
            concern_reason = None
        explorations_raw = payload.get("explorations")
        explorations: list[dict] = []
        if isinstance(explorations_raw, list):
            for exp in explorations_raw:
                if not isinstance(exp, dict):
                    continue
                question = exp.get("question")
                reason = exp.get("reason")
                if not isinstance(question, str) or not question.strip():
                    continue
                if not isinstance(reason, str) or not reason.strip():
                    continue
                explorations.append({
                    "question": question.strip(),
                    "reason": reason.strip(),
                })
        return (tier, cleaned_blocks, self_check, concern_reason, explorations)
    return None
