"""Tool schemas for Claude's native tool_use API."""

GENERATE_SQL_TOOL = {
    "name": "generate_sql",
    "description": (
        "Emit a PostgreSQL SELECT or WITH query that answers the user's question. "
        "Use this tool for every answerable question — only fall back to "
        "ask_clarification or report_limitation when the question is genuinely "
        "unanswerable with the current data."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "sql": {
                "type": "string",
                "description": (
                    "A single PostgreSQL SELECT or WITH statement. Must start with "
                    "SELECT or WITH, must include a LIMIT clause, must not contain "
                    "DELETE / UPDATE / INSERT / DROP / ALTER / CREATE / TRUNCATE / "
                    "GRANT / REVOKE. Default to season_type = 'REG' unless the user "
                    "asked about playoffs."
                ),
            },
            "explanation": {
                "type": "string",
                "description": "One-sentence plain-English summary of what this SQL computes.",
            },
            "confidence": {
                "type": "string",
                "enum": ["low", "medium", "high"],
                "description": "Your confidence that this SQL correctly answers the question.",
            },
        },
        "required": ["sql"],
    },
}

ASK_CLARIFICATION_TOOL = {
    "name": "ask_clarification",
    "description": (
        "Use when the user's question is genuinely ambiguous and conversation "
        "history does not resolve it (e.g., 'compare them' with no prior subject, "
        "'what's the usual amount' with no stat specified). Do NOT use if history "
        "provides enough context."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "question": {
                "type": "string",
                "description": "The clarifying question to ask the user.",
            },
            "options": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Optional list of candidate answers the user can click as chips. "
                    "Omit or leave empty if a free-text follow-up makes more sense."
                ),
            },
        },
        "required": ["question"],
    },
}

REPORT_LIMITATION_TOOL = {
    "name": "report_limitation",
    "description": (
        "Use when the question requires data from empty tables (standings, "
        "news_items, contracts, trades, etc.) or unavailable columns. Explain "
        "what's missing and offer the closest alternative we CAN provide."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "explanation": {
                "type": "string",
                "description": "Plain-English description of what data is unavailable and why.",
            },
            "alternative": {
                "type": "string",
                "description": (
                    "What we CAN offer instead — a specific alternative query or "
                    "reframing the user could try. Omit if no alternative applies."
                ),
            },
        },
        "required": ["explanation"],
    },
}

SQL_TOOLS = [GENERATE_SQL_TOOL, ASK_CLARIFICATION_TOOL, REPORT_LIMITATION_TOOL]


CLASSIFY_QUERY_TOOL = {
    "name": "classify_query",
    "description": (
        "Classify an incoming user question so the pipeline can route it to the "
        "right model tier, pick a statement_timeout, and decide whether to use "
        "extended thinking. Always call this tool — never return free text."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query_type": {
                "type": "string",
                "enum": ["lookup", "comparison", "trend", "scenario", "editorial"],
                "description": (
                    "lookup: single entity + single stat. "
                    "comparison: 2+ entities or side-by-side. "
                    "trend: stat over time / across seasons. "
                    "scenario: with/without, splits, conditional filters. "
                    "editorial: broad synthesis or narrative question."
                ),
            },
            "sport": {
                "type": "string",
                "enum": ["nfl"],
                "description": "Sport domain. Currently always 'nfl'.",
            },
            "entities": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "type": {
                            "type": "string",
                            "enum": ["player", "team", "position", "metric"],
                        },
                    },
                    "required": ["name", "type"],
                },
                "description": "Named entities extracted from the question.",
            },
            "timeframe": {
                "type": "object",
                "properties": {
                    "seasons": {
                        "type": "array",
                        "items": {"type": "integer"},
                    },
                    "weeks": {
                        "type": "array",
                        "items": {"type": "integer"},
                    },
                    "relative": {
                        "type": "string",
                        "description": "Relative phrases like 'this season', 'last 5 years', 'career'.",
                    },
                },
                "description": "Timeframe hints. All fields optional.",
            },
            "complexity": {
                "type": "string",
                "enum": ["simple", "moderate", "complex"],
                "description": (
                    "simple: single entity, single season, basic counting stats "
                    "(Haiku handles this). "
                    "moderate: multi-entity OR trend analysis OR position-relative "
                    "benchmarks (Sonnet). "
                    "complex: plays-table queries (EPA by dropback, score_differential, "
                    "WPA, CPOE), multi-player comparisons on play-level data, "
                    "with/without scenarios on snap_counts, injury-comeback analysis "
                    "(Sonnet + extended thinking)."
                ),
            },
            "model_recommendation": {
                "type": "string",
                "enum": ["haiku", "sonnet", "opus"],
                "description": (
                    "Which model tier to use. simple -> haiku. moderate -> sonnet. "
                    "complex -> sonnet (opus reserved for future escalation)."
                ),
            },
            "needs_web_search": {
                "type": "boolean",
                "description": (
                    "True only when the question asks about current news, injuries "
                    "past 2024, contract signings, trades, or anything outside the "
                    "nflverse dataset. False for pure stats questions."
                ),
            },
        },
        "required": [
            "query_type",
            "sport",
            "entities",
            "timeframe",
            "complexity",
            "model_recommendation",
            "needs_web_search",
        ],
    },
}

ROUTER_TOOLS = [CLASSIFY_QUERY_TOOL]


_CHART_DESCRIPTOR = {
    "type": "object",
    "properties": {
        "type": {
            "type": "string",
            "enum": ["bar", "stacked_bar", "line", "pie", "scatter"],
        },
        "title": {"type": "string"},
        "labelColumn": {"type": "string"},
        "valueColumns": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": ["type", "labelColumn", "valueColumns"],
}

_BEFORE_AFTER_VALUE = {
    "type": "object",
    "properties": {
        "label": {"type": "string"},
        "value": {"type": "string"},
    },
    "required": ["label", "value"],
}

_BLOCK_SCHEMA = {
    "type": "object",
    "properties": {
        "type": {
            "type": "string",
            "enum": [
                "answer",
                "heading",
                "dek",
                "paragraph",
                "chart",
                "stat_callout",
                "comparison_table",
                "case_studies",
                "pullquote",
                "table",
            ],
        },
        "text": {"type": "string"},
        "chart": _CHART_DESCRIPTOR,
        "caption": {"type": "string"},
        "label": {"type": "string"},
        "title": {"type": "string"},
        "before": _BEFORE_AFTER_VALUE,
        "after": _BEFORE_AFTER_VALUE,
        "rows": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "before": {"type": "string"},
                    "after": {"type": "string"},
                    "direction": {"type": "string", "enum": ["up", "down", "flat"]},
                },
                "required": ["name"],
            },
        },
        "warning": {
            "type": "object",
            "properties": {
                "label": {"type": "string"},
                "text": {"type": "string"},
            },
        },
        "intro": {"type": "string"},
        "cases": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "tag": {"type": "string"},
                    "name": {"type": "string"},
                    "meta": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["name", "body"],
            },
        },
        "highlightRowsWhere": {"type": "object"},
    },
    "required": ["type"],
}

EMIT_RESPONSE_TOOL = {
    "name": "emit_response",
    "description": (
        "Emit the analysis response as a structured payload: a tier plus an "
        "ordered list of content blocks. The frontend renders blocks in order."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "tier": {
                "type": "string",
                "enum": ["lookup", "analytical", "editorial"],
                "description": (
                    "lookup: 1-3 blocks, direct factual answer. "
                    "analytical: 4-7 blocks, single-subject analysis with visuals. "
                    "editorial: 6-12 blocks, multi-subject synthesis / broad analysis."
                ),
            },
            "blocks": {
                "type": "array",
                "items": _BLOCK_SCHEMA,
                "description": (
                    "Ordered list of content blocks. Block types: answer, heading, "
                    "dek, paragraph, chart, stat_callout, comparison_table, "
                    "case_studies, pullquote, table. Tier-specific block rules apply."
                ),
            },
            "self_check": {
                "type": "string",
                "enum": ["ok", "concern"],
                "description": (
                    "'ok' if the response correctly answers the question and all "
                    "numeric values come from the SQL rows. 'concern' if row count, "
                    "columns, or values look inconsistent with the question."
                ),
            },
            "concern_reason": {
                "type": "string",
                "description": (
                    "Required when self_check='concern'. Brief description of the "
                    "inconsistency (e.g., 'asked about 2 players, got 15 rows')."
                ),
            },
            "explorations": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "question": {
                            "type": "string",
                            "description": "A natural-language follow-up question.",
                        },
                        "reason": {
                            "type": "string",
                            "description": "One-sentence rationale for why this follow-up is interesting.",
                        },
                    },
                    "required": ["question", "reason"],
                },
                "description": (
                    "2-3 follow-up questions the user might want to ask next, "
                    "rendered as clickable chips below the response."
                ),
            },
        },
        "required": ["tier", "blocks", "self_check"],
    },
}

ANALYSIS_TOOLS = [EMIT_RESPONSE_TOOL]
