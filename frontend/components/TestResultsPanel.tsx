"use client";

import { useEffect, useRef } from "react";
import { CheckCircle2, XCircle, MinusCircle, Hammer, Loader2 } from "lucide-react";

import { useStore } from "@/lib/store";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { TestSuiteResult } from "@/types";

const LEVEL_COLORS: Record<string, string> = {
  fail: "text-red-400",
  error: "text-red-400",
  pass: "text-green-400",
  summary: "text-cyan-300",
  warn: "text-amber-300",
  log: "text-slate-300",
};

function SummaryCard({ label, value, sub, tone }: { label: string; value: string | number; sub?: string; tone: "neutral" | "pass" | "fail" }) {
  const ring =
    tone === "pass" ? "border-green-200 bg-green-50" :
    tone === "fail" ? "border-red-200 bg-red-50" :
    "border-slate-200 bg-white";
  const valColor =
    tone === "pass" ? "text-green-600" :
    tone === "fail" ? "text-red-600" :
    "text-slate-900";
  return (
    <div className={`flex-1 rounded-lg border ${ring} px-4 py-3 text-center`}>
      <div className={`text-2xl font-bold ${valColor}`}>{value}</div>
      <div className="text-xs font-medium text-slate-500">{label}</div>
      {sub && <div className="text-[11px] text-slate-400 mt-0.5">{sub}</div>}
    </div>
  );
}

function SuiteView({ suite, label }: { suite?: TestSuiteResult; label: string }) {
  if (!suite || (suite.total === 0 && suite.failures.length === 0)) {
    return (
      <div className="p-6 text-center text-sm text-slate-400">
        {suite?.skipped_reason || `No ${label.toLowerCase()} tests were run.`}
      </div>
    );
  }
  return (
    <div className="space-y-1.5 p-1">
      <div className="flex items-center gap-3 px-2 py-1 text-xs text-slate-500">
        <span className="text-green-600 font-medium">{suite.passed} passed</span>
        {suite.failed > 0 && <span className="text-red-600 font-medium">{suite.failed} failed</span>}
        {suite.skipped > 0 && <span className="text-slate-400">{suite.skipped} skipped</span>}
        {typeof suite.duration === "number" && suite.duration > 0 && (
          <span className="ml-auto text-slate-400">{suite.duration}s</span>
        )}
      </div>
      {suite.failures.length === 0 ? (
        <div className="flex items-center gap-2 rounded-md bg-green-50 px-3 py-2 text-sm text-green-700">
          <CheckCircle2 className="h-4 w-4" /> All {label.toLowerCase()} tests passing.
        </div>
      ) : (
        suite.failures.map((f, i) => (
          <div key={i} className="rounded-md border border-red-100 bg-red-50/60 px-3 py-2">
            <div className="flex items-center gap-2 text-sm font-medium text-red-700">
              <XCircle className="h-4 w-4 flex-shrink-0" />
              <span className="truncate">{f.test_name}</span>
            </div>
            <div className="mt-0.5 text-xs text-slate-500">
              {f.file}{f.line ? `:${f.line}` : ""}
            </div>
            {f.error && (
              <pre className="mt-1 max-h-28 overflow-auto whitespace-pre-wrap rounded bg-white/70 p-2 text-[11px] text-red-600">
                {f.error}
              </pre>
            )}
          </div>
        ))
      )}
    </div>
  );
}

export default function TestResultsPanel({ live = false }: { live?: boolean }) {
  const { testResults, testOutput } = useStore();
  const logRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [testOutput.length]);

  const overall = testResults?.overall;
  const build = testResults?.build_validation;
  const running = live && !overall;

  return (
    <div className="flex h-full flex-col overflow-hidden bg-slate-50">
      <div className="flex items-center gap-2 border-b bg-white px-4 py-2.5">
        {running ? <Loader2 className="h-4 w-4 animate-spin text-orange-500" /> : <CheckCircle2 className="h-4 w-4 text-orange-500" />}
        <span className="text-sm font-semibold text-slate-800">Test Results</span>
        {overall && (
          <span className="ml-auto text-xs font-medium text-slate-500">
            {overall.passed}/{overall.total} passing · {overall.pass_rate}
          </span>
        )}
      </div>

      {/* Summary cards */}
      {overall && (
        <div className="flex gap-2 px-4 pt-3">
          <SummaryCard label="Total tests" value={overall.total} tone="neutral" />
          <SummaryCard label="Passed" value={overall.passed} sub={overall.pass_rate} tone="pass" />
          <SummaryCard label="Failed" value={overall.failed} tone={overall.failed > 0 ? "fail" : "neutral"} />
        </div>
      )}

      {/* Tabs */}
      {testResults && (
        <div className="px-4 pt-3">
          <Tabs defaultValue="backend">
            <TabsList className="bg-slate-100">
              <TabsTrigger value="backend">Backend</TabsTrigger>
              <TabsTrigger value="frontend">Frontend</TabsTrigger>
              <TabsTrigger value="e2e">E2E</TabsTrigger>
              <TabsTrigger value="build">Build</TabsTrigger>
            </TabsList>
            <div className="mt-2 max-h-56 overflow-auto rounded-lg border bg-white">
              <TabsContent value="backend"><SuiteView suite={testResults.backend_tests} label="Backend" /></TabsContent>
              <TabsContent value="frontend"><SuiteView suite={testResults.frontend_tests} label="Frontend" /></TabsContent>
              <TabsContent value="e2e"><SuiteView suite={testResults.integration_tests} label="Integration" /></TabsContent>
              <TabsContent value="build">
                <div className="p-3">
                  {!build?.ran ? (
                    <div className="flex items-center gap-2 text-sm text-slate-400">
                      <MinusCircle className="h-4 w-4" /> {build?.error || "Build validation not run."}
                    </div>
                  ) : build.success ? (
                    <div className="flex items-center gap-2 text-sm text-green-700">
                      <Hammer className="h-4 w-4" /> Production build succeeded ✓
                    </div>
                  ) : (
                    <div>
                      <div className="flex items-center gap-2 text-sm font-medium text-red-700">
                        <XCircle className="h-4 w-4" /> Build failed
                      </div>
                      <pre className="mt-1 max-h-32 overflow-auto whitespace-pre-wrap rounded bg-red-50 p-2 text-[11px] text-red-600">
                        {build.error}
                      </pre>
                    </div>
                  )}
                </div>
              </TabsContent>
            </div>
          </Tabs>
        </div>
      )}

      {/* Live output log */}
      <div className="flex min-h-0 flex-1 flex-col px-4 pb-4 pt-3">
        <div className="mb-1 text-xs font-medium text-slate-500">Live output</div>
        <div ref={logRef} className="flex-1 overflow-auto rounded-lg bg-slate-900 p-3 font-mono text-[11px] leading-relaxed">
          {testOutput.length === 0 ? (
            <div className="text-slate-500">Waiting for tests to start…</div>
          ) : (
            testOutput.map((l, i) => (
              <div key={i} className={LEVEL_COLORS[l.level] || "text-slate-300"}>
                {l.message}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
