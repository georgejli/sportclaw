"""PromptAssembler: composes SQL / analysis system prompts from modular
per-tier, per-query-type files based on the router's RouteDecision."""

from pathlib import Path

from backend.router import RouteDecision

_MODULE_SEPARATOR = (
    "\n\n"
    "============================================================\n"
    "{name}\n"
    "============================================================\n\n"
)


class PromptAssembler:
    def __init__(self, prompts_dir: Path | None = None):
        self.prompts_dir = prompts_dir or (Path(__file__).parent / "prompts")
        self._cache: dict[str, str] = {}

    def _read(self, relative: str) -> str:
        if relative in self._cache:
            return self._cache[relative]
        path = self.prompts_dir / relative
        text = path.read_text()
        self._cache[relative] = text
        return text

    @staticmethod
    def _join(sections: list[tuple[str, str]]) -> str:
        parts = []
        for name, text in sections:
            parts.append(_MODULE_SEPARATOR.format(name=name) + text.strip())
        return "".join(parts).lstrip()

    def build_sql_prompt(self, route: RouteDecision) -> str:
        query_type = route.query_type
        complexity = route.complexity

        sections: list[tuple[str, str]] = [
            ("OUTPUT RULES", self._read("shared/output_rules.txt")),
            ("QUERY PRINCIPLES", self._read("shared/query_principles.txt")),
            ("SAFETY RULES", self._read("shared/safety_rules.txt")),
            ("SCHEMA — CORE", self._read("nfl/schema_core.txt")),
            ("DATA LIMITATIONS", self._read("nfl/data_limitations.txt")),
        ]

        # Play-level schema is required for anything that can reach the plays
        # table: comparisons (close games, EPA head-to-head), scenarios
        # (with/without), trends (season-over-season per-play metrics),
        # editorial (multi-entity synthesis), and anything at moderate+
        # complexity regardless of query_type.
        needs_plays = (
            query_type in {"comparison", "scenario", "trend", "editorial"}
            or complexity in {"moderate", "complex"}
        )
        if needs_plays:
            sections.append(("SCHEMA — PLAYS", self._read("nfl/schema_plays.txt")))

        needs_context = query_type == "scenario" or complexity == "complex"
        if needs_context:
            sections.append(("SCHEMA — CONTEXT", self._read("nfl/schema_context.txt")))

        needs_team = query_type in {"trend", "editorial"}
        if needs_team:
            sections.append(("SCHEMA — TEAM", self._read("nfl/schema_team.txt")))

        # Few-shots — always include the query_type's file. For comparison
        # queries, also include scenario patterns (with/without splits often
        # accompany head-to-head comparisons).
        few_shot_files: list[str] = []
        if query_type in {"lookup", "comparison", "trend", "scenario", "editorial"}:
            few_shot_files.append(f"nfl/few_shots/{query_type}.txt")
        else:
            few_shot_files.append("nfl/few_shots/lookup.txt")

        if query_type == "comparison":
            few_shot_files.append("nfl/few_shots/scenario.txt")

        for fs in few_shot_files:
            label = fs.split("/")[-1].replace(".txt", "").upper()
            sections.append((f"FEW-SHOT — {label}", self._read(fs)))

        return self._join(sections)

    def build_analysis_prompt(self, route: RouteDecision) -> str:
        complexity = route.complexity
        if complexity == "simple":
            tier_file = "analysis/lookup.txt"
        elif complexity == "complex":
            tier_file = "analysis/editorial.txt"
        else:
            tier_file = "analysis/analytical.txt"

        sections = [
            ("BLOCKS & PAYLOAD", self._read("analysis/blocks.txt")),
            ("TIER RULES", self._read(tier_file)),
            ("DATA FIDELITY", self._read("analysis/data_fidelity.txt")),
        ]
        return self._join(sections)
