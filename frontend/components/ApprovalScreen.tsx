"use client";
import { useState } from "react";
import { CheckCircle2, RotateCcw, Loader2, AlertCircle, Zap, Layers, FileText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Textarea } from "@/components/ui/textarea";
import { useStore } from "@/lib/store";
import { api } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";

export default function ApprovalScreen({ projectId }: { projectId: number }) {
  const { planData, setAwaitingApproval, setPipelineStage } = useStore();
  const [revising, setRevising] = useState(false);
  const [revisionNotes, setRevisionNotes] = useState("");
  const [loading, setLoading] = useState<"approve" | "revise" | null>(null);
  const { toast } = useToast();

  const ceo = planData?.ceo;
  const cto = planData?.cto;
  const pm  = planData?.pm;

  const approve = async () => {
    setLoading("approve");
    try {
      await api.approveProject(projectId);
      setAwaitingApproval(false);
      setPipelineStage("building");
    } catch {
      toast({ title: "Could not approve", description: "Please try again.", variant: "destructive" });
    } finally {
      setLoading(null);
    }
  };

  const requestRevision = async () => {
    if (!revisionNotes.trim()) {
      toast({ title: "Please describe what to change.", variant: "destructive" });
      return;
    }
    setLoading("revise");
    try {
      await api.reviseProject(projectId, revisionNotes.trim());
      setRevising(false);
      setRevisionNotes("");
      setPipelineStage("planning");
      toast({ title: "Revision requested", description: "Agents are updating the plan." });
    } catch {
      toast({ title: "Could not request revision", variant: "destructive" });
    } finally {
      setLoading(null);
    }
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      {/* Header */}
      <div className="text-center">
        <div className="inline-flex items-center gap-2 bg-amber-50 text-amber-800 px-4 py-2 rounded-full text-sm font-semibold border border-amber-200 mb-4">
          <AlertCircle className="h-4 w-4" />
          Your review is needed
        </div>
        <h2 className="text-2xl font-bold text-slate-900">The team has finished planning</h2>
        <p className="text-slate-500 mt-1">Review the plan below, then approve to start building — or request changes.</p>
      </div>

      {/* Cards row */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* CEO card */}
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-base">
              <div className="w-5 h-5 rounded bg-purple-600 flex items-center justify-center">
                <Zap className="h-3 w-3 text-white" />
              </div>
              Business Vision
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {ceo ? (
              <>
                <p className="text-slate-700">{ceo.summary}</p>
                {ceo.goals?.length > 0 && (
                  <div>
                    <p className="text-xs font-semibold text-slate-500 mb-1">Goals</p>
                    <ul className="space-y-1">
                      {ceo.goals.map((g, i) => (
                        <li key={i} className="flex items-start gap-1.5 text-xs text-slate-600">
                          <span className="mt-1 w-1.5 h-1.5 rounded-full bg-purple-400 flex-shrink-0" />
                          {g}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                {ceo.complexity && (
                  <Badge variant="secondary" className="text-xs">
                    Complexity: {ceo.complexity}
                  </Badge>
                )}
              </>
            ) : (
              <p className="text-slate-400 text-xs">Loading CEO analysis…</p>
            )}
          </CardContent>
        </Card>

        {/* CTO card */}
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-base">
              <div className="w-5 h-5 rounded bg-teal-600 flex items-center justify-center">
                <Layers className="h-3 w-3 text-white" />
              </div>
              Tech Stack
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {cto ? (
              <>
                <p className="text-slate-700">{cto.summary}</p>
                <div className="space-y-1.5">
                  {[
                    ["Frontend", cto.frontend_tech],
                    ["Backend",  cto.backend_tech],
                    ["Database", cto.database],
                    ["Auth",     cto.auth_approach],
                  ].map(([k, v]) =>
                    v ? (
                      <div key={k} className="flex gap-2 text-xs">
                        <span className="font-semibold text-slate-500 w-16 flex-shrink-0">{k}</span>
                        <span className="text-slate-700">{v}</span>
                      </div>
                    ) : null
                  )}
                </div>
              </>
            ) : (
              <p className="text-slate-400 text-xs">Loading CTO analysis…</p>
            )}
          </CardContent>
        </Card>

        {/* PM card */}
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-base">
              <div className="w-5 h-5 rounded bg-blue-600 flex items-center justify-center">
                <FileText className="h-3 w-3 text-white" />
              </div>
              Product Scope
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {pm ? (
              <>
                <p className="text-slate-700">{pm.summary}</p>
                {pm.features?.length > 0 && (
                  <div>
                    <p className="text-xs font-semibold text-slate-500 mb-1">
                      {pm.features.length} features planned
                    </p>
                    <ul className="space-y-1">
                      {pm.features.slice(0, 5).map((f, i) => (
                        <li key={i} className="flex items-start gap-1.5 text-xs">
                          <Badge
                            variant={f.priority === "High" ? "default" : "secondary"}
                            className="text-[10px] px-1.5 py-0 h-4 flex-shrink-0"
                          >
                            {f.priority}
                          </Badge>
                          <span className="text-slate-700">{f.name}</span>
                        </li>
                      ))}
                      {pm.features.length > 5 && (
                        <li className="text-xs text-slate-400">+{pm.features.length - 5} more…</li>
                      )}
                    </ul>
                  </div>
                )}
              </>
            ) : (
              <p className="text-slate-400 text-xs">Loading PRD…</p>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Revision notes */}
      {revising && (
        <Card>
          <CardContent className="pt-4 space-y-3">
            <p className="text-sm font-semibold text-slate-700">What would you like to change?</p>
            <Textarea
              value={revisionNotes}
              onChange={(e) => setRevisionNotes(e.target.value)}
              placeholder="e.g. Use React instead of Vue, add user authentication, remove the analytics dashboard…"
              className="min-h-[100px]"
            />
          </CardContent>
        </Card>
      )}

      {/* Action buttons */}
      <div className="flex flex-col sm:flex-row gap-3 justify-center">
        <Button
          onClick={approve}
          disabled={loading !== null}
          className="h-12 px-10 text-base font-semibold bg-green-600 hover:bg-green-700 gap-2"
        >
          {loading === "approve" ? (
            <Loader2 className="h-5 w-5 animate-spin" />
          ) : (
            <CheckCircle2 className="h-5 w-5" />
          )}
          Approve — Start Building
        </Button>

        {!revising ? (
          <Button
            variant="outline"
            onClick={() => setRevising(true)}
            disabled={loading !== null}
            className="h-12 px-8 text-base gap-2"
          >
            <RotateCcw className="h-5 w-5" />
            Request Changes
          </Button>
        ) : (
          <div className="flex gap-2">
            <Button
              variant="outline"
              onClick={() => { setRevising(false); setRevisionNotes(""); }}
              disabled={loading !== null}
              className="h-12 px-6"
            >
              Cancel
            </Button>
            <Button
              onClick={requestRevision}
              disabled={loading !== null || !revisionNotes.trim()}
              className="h-12 px-6 gap-2"
            >
              {loading === "revise" ? <Loader2 className="h-4 w-4 animate-spin" /> : <RotateCcw className="h-4 w-4" />}
              Submit Changes
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}
