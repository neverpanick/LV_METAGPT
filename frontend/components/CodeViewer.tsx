"use client";
import { useState } from "react";
import { Copy, Check, FileCode2, ChevronRight } from "lucide-react";
import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";
import { oneDark } from "react-syntax-highlighter/dist/esm/styles/prism";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { CodeFile } from "@/types";

// Map file extensions to Prism language IDs
function detectLang(path: string, lang?: string): string {
  if (lang) return lang;
  const ext = path.split(".").pop()?.toLowerCase() || "";
  const map: Record<string, string> = {
    ts: "typescript", tsx: "tsx", js: "javascript", jsx: "jsx",
    py: "python", json: "json", css: "css", html: "html",
    md: "markdown", yaml: "yaml", yml: "yaml", sh: "bash",
    txt: "text",
  };
  return map[ext] || "text";
}

function FileTree({
  files,
  selected,
  onSelect,
}: {
  files: CodeFile[];
  selected: number;
  onSelect: (i: number) => void;
}) {
  // Group files by first directory segment
  type FileEntry = { name: string; index: number };
  type DirEntry  = { name: string; files: FileEntry[] };
  const dirs: Record<string, FileEntry[]> = { "": [] };

  files.forEach((f, i) => {
    const parts = f.path.split("/");
    if (parts.length <= 1) {
      dirs[""].push({ name: f.path, index: i });
    } else {
      const dir = parts.slice(0, -1).join("/");
      dirs[dir] = dirs[dir] || [];
      dirs[dir].push({ name: parts[parts.length - 1], index: i });
    }
  });

  return (
    <div className="text-sm">
      {Object.entries(dirs).map(([dir, entries]) => (
        <div key={dir}>
          {dir && (
            <div className="flex items-center gap-1 text-xs text-slate-500 font-medium px-2 py-1 mt-2">
              <ChevronRight className="h-3 w-3" />
              {dir}/
            </div>
          )}
          {entries.map(({ name, index }) => (
            <button
              key={index}
              onClick={() => onSelect(index)}
              className={cn(
                "w-full text-left flex items-center gap-1.5 px-3 py-1.5 text-xs rounded transition-colors",
                selected === index
                  ? "bg-indigo-100 text-indigo-800 font-medium"
                  : "text-slate-600 hover:bg-slate-100"
              )}
            >
              <FileCode2 className="h-3 w-3 flex-shrink-0 text-slate-400" />
              <span className="truncate">{name}</span>
            </button>
          ))}
        </div>
      ))}
    </div>
  );
}

export default function CodeViewer({ files }: { files: CodeFile[] }) {
  const [selected, setSelected] = useState(0);
  const [copied, setCopied] = useState(false);

  if (!files || files.length === 0) {
    return (
      <div className="flex items-center justify-center h-full text-slate-400 text-sm">
        No files generated yet.
      </div>
    );
  }

  const file = files[selected];
  const lang = detectLang(file.path, file.language);

  const copyToClipboard = () => {
    navigator.clipboard.writeText(file.content).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  };

  return (
    <div className="flex h-full border rounded-xl overflow-hidden bg-white shadow-sm">
      {/* File tree sidebar */}
      <div className="w-48 flex-shrink-0 border-r bg-slate-50">
        <div className="px-3 py-2 border-b">
          <p className="text-xs font-semibold text-slate-600">{files.length} files</p>
        </div>
        <ScrollArea className="h-[calc(100%-40px)]">
          <FileTree files={files} selected={selected} onSelect={setSelected} />
        </ScrollArea>
      </div>

      {/* Code panel */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Tab bar */}
        <div className="flex items-center justify-between px-4 py-2 border-b bg-slate-50">
          <span className="text-xs font-mono text-slate-600 truncate">{file.path}</span>
          <Button
            variant="ghost"
            size="sm"
            onClick={copyToClipboard}
            className="h-7 gap-1 text-xs flex-shrink-0"
          >
            {copied ? <Check className="h-3.5 w-3.5 text-green-500" /> : <Copy className="h-3.5 w-3.5" />}
            {copied ? "Copied!" : "Copy"}
          </Button>
        </div>

        {/* Code */}
        <ScrollArea className="flex-1">
          <SyntaxHighlighter
            language={lang}
            style={oneDark}
            customStyle={{
              margin: 0,
              borderRadius: 0,
              fontSize: "12px",
              lineHeight: "1.6",
              background: "#1e1e2e",
              minHeight: "100%",
            }}
            showLineNumbers
            wrapLongLines={false}
          >
            {file.content}
          </SyntaxHighlighter>
        </ScrollArea>
      </div>
    </div>
  );
}
