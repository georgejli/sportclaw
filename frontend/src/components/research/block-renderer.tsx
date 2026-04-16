"use client";

import { Block, ChartDescriptor, QueryResponse } from "@/types/query";
import AnswerBlock from "./blocks/answer-block";
import HeadingBlock from "./blocks/heading-block";
import DekBlock from "./blocks/dek-block";
import ParagraphBlock from "./blocks/paragraph-block";
import ChartBlock from "./blocks/chart-block";
import StatCalloutBlock from "./blocks/stat-callout-block";
import ComparisonTableBlock from "./blocks/comparison-table-block";
import CaseStudiesBlock from "./blocks/case-studies-block";
import PullquoteBlock from "./blocks/pullquote-block";
import TableBlock from "./blocks/table-block";

interface BlockRendererProps {
  blocks?: Block[];
  response: QueryResponse;
}

const VISUAL_TYPES = new Set<Block["type"]>(["chart", "stat_callout"]);

function isVisual(block: Block): boolean {
  return VISUAL_TYPES.has(block.type);
}

/**
 * Walk the block list and produce ordered render groups. Consecutive
 * visual blocks (`chart`, `stat_callout`) are wrapped in a responsive
 * bento grid. Everything else renders as a single-block group.
 */
function groupBlocks(blocks: Block[]): Block[][] {
  const groups: Block[][] = [];
  let i = 0;
  while (i < blocks.length) {
    const b = blocks[i];
    if (isVisual(b)) {
      const run: Block[] = [b];
      let j = i + 1;
      while (j < blocks.length && isVisual(blocks[j])) {
        run.push(blocks[j]);
        j += 1;
      }
      if (run.length >= 2) {
        groups.push(run);
        i = j;
        continue;
      }
    }
    groups.push([b]);
    i += 1;
  }
  return groups;
}

/**
 * Backwards-compat fallback for cached /q/[slug] responses that predate
 * the block model. Synthesize paragraphs from `response.analysis` and
 * chart blocks from `response.charts`.
 */
function synthesizeFallbackBlocks(response: QueryResponse): Block[] {
  const out: Block[] = [];
  if (response.analysis) {
    const paragraphs = response.analysis
      .split(/\n\n+/)
      .map((p) => p.trim())
      .filter(Boolean);
    for (const text of paragraphs) {
      out.push({ type: "paragraph", text });
    }
  }
  if (Array.isArray(response.charts) && response.charts.length > 0) {
    for (const chart of response.charts as ChartDescriptor[]) {
      out.push({ type: "chart", chart });
    }
  }
  if (response.columns.length > 0 && response.rows.length > 0) {
    out.push({ type: "table" });
  }
  return out;
}

function renderBlock(
  block: Block,
  key: string,
  response: QueryResponse,
  adjacency: "lead" | "side" | "solo",
) {
  switch (block.type) {
    case "answer":
      return <AnswerBlock key={key} text={block.text} />;
    case "heading":
      return <HeadingBlock key={key} text={block.text} />;
    case "dek":
      return <DekBlock key={key} text={block.text} />;
    case "paragraph":
      return <ParagraphBlock key={key} text={block.text} />;
    case "chart":
      return (
        <ChartBlock
          key={key}
          chart={block.chart}
          caption={block.caption}
          columns={response.columns}
          rows={response.rows}
          adjacency={adjacency}
        />
      );
    case "stat_callout":
      return (
        <StatCalloutBlock
          key={key}
          label={block.label}
          title={block.title}
          before={block.before}
          after={block.after}
          caption={block.caption}
          adjacency={adjacency}
        />
      );
    case "comparison_table":
      return (
        <ComparisonTableBlock
          key={key}
          label={block.label}
          title={block.title}
          rows={block.rows}
          warning={block.warning}
        />
      );
    case "case_studies":
      return (
        <CaseStudiesBlock
          key={key}
          label={block.label}
          title={block.title}
          intro={block.intro}
          cases={block.cases}
        />
      );
    case "pullquote":
      return <PullquoteBlock key={key} text={block.text} />;
    case "table":
      return (
        <TableBlock
          key={key}
          columns={response.columns}
          rows={response.rows}
          highlightRowsWhere={block.highlightRowsWhere}
        />
      );
    default:
      return null;
  }
}

export default function BlockRenderer({ blocks, response }: BlockRendererProps) {
  const effective =
    blocks && blocks.length > 0 ? blocks : synthesizeFallbackBlocks(response);
  if (effective.length === 0) return null;

  const groups = groupBlocks(effective);

  return (
    <div className="space-y-6 md:space-y-8">
      {groups.map((group, gi) => {
        if (group.length === 1) {
          return renderBlock(group[0], `g${gi}-0`, response, "solo");
        }
        // Bento row — first block gets 2/3 width, subsequent blocks 1/3.
        return (
          <div
            key={`g${gi}`}
            className="grid grid-cols-1 md:grid-cols-3 gap-6"
          >
            {group.map((block, bi) => (
              <div
                key={`g${gi}-${bi}`}
                className={bi === 0 ? "md:col-span-2" : "md:col-span-1"}
              >
                {renderBlock(
                  block,
                  `g${gi}-${bi}`,
                  response,
                  bi === 0 ? "lead" : "side",
                )}
              </div>
            ))}
          </div>
        );
      })}
    </div>
  );
}
