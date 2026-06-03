"use client";

import { useMemo, useState } from "react";
import { Copy, FileText, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useToast } from "@/hooks/use-toast";
import { cn } from "@/lib/utils";
import type { CodeFile } from "@/types";

interface Props {
  docs: CodeFile[];
  onClose: () => void;
}

export default function DocsViewer({ docs, onClose }: Props) {
  const markdownDocs = useMemo(() => docs.filter((d) => d.path.endsWith(".md")), [docs]);
  const indexHtml = useMemo(() => docs.find((d) => d.path === "docs/index.html"), [docs]);
  const [activePath, setActivePath] = useState<string>(markdownDocs[0]?.path || "");
  const active = docs.find((d) => d.path === activePath);
  const { toast } = useToast();

  const headings = useMemo(() => {
    if (!active) return [];
    return active.content
      .split("\n")
      .map((line, i) => {
        const m = /^(#{1,4})\s+(.+)$/.exec(line);
        return m ? { level: m[1].length, text: m[2], idx: i } : null;
      })
      .filter(Boolean) as Array<{ level: number; text: string; idx: number }>;
  }, [active]);

  return (
    <div className="fixed inset-0 z-40 flex bg-black/30">
      <div className="ml-auto bg-white shadow-2xl w-full max-w-5xl h-full flex flex-col">
        {/* Header */}
        <div className="bg-indigo-50 border-b px-4 py-3 flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-indigo-600 flex items-center justify-center text-white font-bold text-xs">
            DC
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-semibold text-slate-900">Documentation</p>
            <p className="text-xs text-slate-500">{markdownDocs.length} document{markdownDocs.length === 1 ? "" : "s"} ready</p>
          </div>
          {indexHtml && (
            <Button
              variant="outline"
              size="sm"
              className="h-8 text-xs gap-1.5"
              onClick={() => {
                const blob = new Blob([indexHtml.content], { type: "text/html" });
                const url = URL.createObjectURL(blob);
                window.open(url, "_blank");
              }}
            >
              <FileText className="h-3.5 w-3.5" />
              Open index.html
            </Button>
          )}
          <button onClick={onClose} className="text-slate-400 hover:text-slate-700">
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 flex overflow-hidden">
          {/* File list + TOC */}
          <aside className="w-60 border-r overflow-y-auto bg-slate-50">
            <div className="p-3">
              <p className="text-[10px] font-semibold text-slate-500 uppercase tracking-wider mb-2 px-2">Files</p>
              {markdownDocs.map((d) => (
                <button
                  key={d.path}
                  onClick={() => setActivePath(d.path)}
                  className={cn(
                    "w-full text-left px-3 py-2 rounded-lg text-xs font-medium mb-0.5 transition-colors",
                    activePath === d.path ? "bg-indigo-100 text-indigo-700" : "text-slate-600 hover:bg-slate-100"
                  )}
                >
                  {d.path.split("/").pop()}
                </button>
              ))}
            </div>
            {headings.length > 0 && (
              <div className="p-3 border-t">
                <p className="text-[10px] font-semibold text-slate-500 uppercase tracking-wider mb-2 px-2">Contents</p>
                <ul className="space-y-0.5">
                  {headings.slice(0, 60).map((h, i) => (
                    <li key={i} style={{ paddingLeft: (h.level - 1) * 8 }}>
                      <a
                        href={`#h-${h.idx}`}
                        className="block text-[11px] text-slate-500 hover:text-indigo-600 py-0.5 truncate"
                      >
                        {h.text}
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </aside>

          {/* Content */}
          <div className="flex-1 overflow-y-auto bg-white">
            {active ? (
              <Markdown content={active.content} onCopy={(t) => { navigator.clipboard.writeText(t); toast({ title: "Copied" }); }} />
            ) : (
              <div className="p-8 text-center text-sm text-slate-400">Select a document on the left.</div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

// ── minimal markdown renderer ────────────────────────────────────────────────

function Markdown({ content, onCopy }: { content: string; onCopy: (text: string) => void }) {
  const lines = content.split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;
  let key = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Code fence
    if (line.startsWith("```")) {
      const lang = line.slice(3).trim();
      const buf: string[] = [];
      i++;
      while (i < lines.length && !lines[i].startsWith("```")) {
        buf.push(lines[i]);
        i++;
      }
      i++; // skip closing fence
      const code = buf.join("\n");
      blocks.push(
        <div key={`c-${key++}`} className="relative my-3 group">
          <pre className="bg-slate-900 text-slate-100 text-xs font-mono p-3 rounded-lg overflow-x-auto">
            <code>{code}</code>
          </pre>
          {lang && (
            <span className="absolute top-2 left-3 text-[10px] uppercase text-slate-400 font-semibold tracking-wider">{lang}</span>
          )}
          <button
            onClick={() => onCopy(code)}
            className="absolute top-2 right-2 bg-slate-700 hover:bg-slate-600 text-slate-200 rounded-md p-1 opacity-0 group-hover:opacity-100 transition-opacity"
            aria-label="Copy code"
          >
            <Copy className="h-3 w-3" />
          </button>
        </div>
      );
      continue;
    }

    // Headings
    const headingMatch = /^(#{1,4})\s+(.+)$/.exec(line);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const text = headingMatch[2];
      const sizes: Record<number, string> = {
        1: "text-2xl font-bold mt-6 mb-3 text-slate-900",
        2: "text-xl font-semibold mt-5 mb-2 text-slate-900",
        3: "text-lg font-semibold mt-4 mb-2 text-slate-800",
        4: "text-base font-semibold mt-3 mb-1 text-slate-800",
      };
      const Tag = (`h${level}` as unknown) as keyof JSX.IntrinsicElements;
      blocks.push(
        <Tag key={`h-${key++}`} id={`h-${i}`} className={sizes[level]}>
          {renderInline(text)}
        </Tag>
      );
      i++;
      continue;
    }

    // Blockquote
    if (line.startsWith("> ")) {
      blocks.push(
        <blockquote key={`q-${key++}`} className="border-l-4 border-indigo-200 pl-3 my-2 text-slate-600 text-sm italic">
          {renderInline(line.slice(2))}
        </blockquote>
      );
      i++;
      continue;
    }

    // Table
    if (line.includes("|") && i + 1 < lines.length && /^\s*\|?\s*[-:]/.test(lines[i + 1])) {
      const rows: string[] = [];
      while (i < lines.length && lines[i].includes("|")) {
        rows.push(lines[i]);
        i++;
      }
      if (rows.length >= 2) {
        const cells = (row: string) => row.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
        const head = cells(rows[0]);
        const body = rows.slice(2).map(cells);
        blocks.push(
          <div key={`t-${key++}`} className="my-3 overflow-x-auto">
            <table className="text-xs border border-slate-200 rounded-lg overflow-hidden w-full">
              <thead className="bg-slate-50">
                <tr>{head.map((h, j) => <th key={j} className="px-3 py-2 text-left font-semibold text-slate-700 border-b">{renderInline(h)}</th>)}</tr>
              </thead>
              <tbody>
                {body.map((r, j) => (
                  <tr key={j} className="border-b last:border-0">
                    {r.map((c, k) => <td key={k} className="px-3 py-1.5 text-slate-600">{renderInline(c)}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
        continue;
      }
    }

    // Unordered list
    if (/^[-*]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^[-*]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^[-*]\s+/, ""));
        i++;
      }
      blocks.push(
        <ul key={`ul-${key++}`} className="list-disc list-inside text-sm text-slate-700 my-2 space-y-1">
          {items.map((it, j) => <li key={j}>{renderInline(it)}</li>)}
        </ul>
      );
      continue;
    }

    // Ordered list
    if (/^\d+\.\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\d+\.\s+/, ""));
        i++;
      }
      blocks.push(
        <ol key={`ol-${key++}`} className="list-decimal list-inside text-sm text-slate-700 my-2 space-y-1">
          {items.map((it, j) => <li key={j}>{renderInline(it)}</li>)}
        </ol>
      );
      continue;
    }

    // Empty line
    if (!line.trim()) {
      i++;
      continue;
    }

    // Paragraph
    const para: string[] = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|```|>\s|[-*]\s|\d+\.\s)/.test(lines[i]) && !lines[i].includes("|")) {
      para.push(lines[i]);
      i++;
    }
    blocks.push(
      <p key={`p-${key++}`} className="text-sm text-slate-700 leading-relaxed my-2">
        {renderInline(para.join(" "))}
      </p>
    );
  }

  return <div className="px-6 py-4 max-w-3xl mx-auto">{blocks}</div>;
}

function renderInline(text: string): React.ReactNode {
  // Order matters: code first (so its content isn't further processed)
  const parts: React.ReactNode[] = [];
  let rest = text;
  let key = 0;

  const consume = (pattern: RegExp, wrap: (m: RegExpExecArray) => React.ReactNode) => {
    while (true) {
      const m = pattern.exec(rest);
      if (!m) break;
      parts.push(rest.slice(0, m.index));
      parts.push(<span key={key++}>{wrap(m)}</span>);
      rest = rest.slice(m.index + m[0].length);
    }
  };

  // We'll do a simpler approach: tokenize linearly.
  const out: React.ReactNode[] = [];
  let buf = "";
  let j = 0;
  while (j < rest.length) {
    const ch = rest[j];
    if (ch === "`") {
      const close = rest.indexOf("`", j + 1);
      if (close !== -1) {
        if (buf) { out.push(buf); buf = ""; }
        out.push(<code key={`ic-${key++}`} className="bg-slate-100 text-slate-800 px-1 py-0.5 rounded text-[12px] font-mono">{rest.slice(j + 1, close)}</code>);
        j = close + 1;
        continue;
      }
    }
    if (ch === "*" && rest[j + 1] === "*") {
      const close = rest.indexOf("**", j + 2);
      if (close !== -1) {
        if (buf) { out.push(buf); buf = ""; }
        out.push(<strong key={`b-${key++}`} className="font-semibold text-slate-900">{rest.slice(j + 2, close)}</strong>);
        j = close + 2;
        continue;
      }
    }
    if (ch === "[") {
      const close = rest.indexOf("](", j);
      const end = close === -1 ? -1 : rest.indexOf(")", close);
      if (close !== -1 && end !== -1) {
        if (buf) { out.push(buf); buf = ""; }
        const label = rest.slice(j + 1, close);
        const href = rest.slice(close + 2, end);
        out.push(<a key={`a-${key++}`} href={href} target="_blank" rel="noreferrer" className="text-indigo-600 hover:text-indigo-800 underline">{label}</a>);
        j = end + 1;
        continue;
      }
    }
    buf += ch;
    j++;
  }
  if (buf) out.push(buf);
  return out;
}
