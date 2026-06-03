"use client";
import { useEffect, useRef, useState } from "react";

interface Props {
  code: string;
  className?: string;
}

export default function MermaidDiagram({ code, className }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [rendered, setRendered] = useState(false);

  useEffect(() => {
    if (!ref.current || !code?.trim()) return;
    let mounted = true;
    setError(null);
    setRendered(false);

    const render = async () => {
      try {
        const mermaid = (await import("mermaid")).default;
        mermaid.initialize({
          startOnLoad: false,
          theme: "default",
          securityLevel: "loose",
          flowchart: { curve: "basis" },
        });
        const id = `mermaid-${Math.random().toString(36).slice(2, 9)}`;
        const { svg } = await mermaid.render(id, code);
        if (mounted && ref.current) {
          ref.current.innerHTML = svg;
          setRendered(true);
        }
      } catch (e: unknown) {
        if (mounted) setError(e instanceof Error ? e.message : String(e));
      }
    };

    render();
    return () => { mounted = false; };
  }, [code]);

  if (error) {
    return (
      <div className={`rounded-lg border border-red-200 bg-red-50 p-4 ${className || ""}`}>
        <p className="text-xs font-semibold text-red-600 mb-1">Flowchart render error</p>
        <pre className="text-xs text-red-500 whitespace-pre-wrap">{error}</pre>
      </div>
    );
  }

  return (
    <div
      ref={ref}
      className={`w-full overflow-auto ${className || ""} ${!rendered ? "animate-pulse bg-slate-100 rounded-lg h-48" : ""}`}
    />
  );
}
