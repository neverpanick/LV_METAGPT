"use client";
import { useEffect, useState } from "react";
import { CheckCircle2, ChevronDown, ChevronUp, Loader2, Pencil, Save, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";
import { AppUnderstanding } from "@/types";
import { cn } from "@/lib/utils";

// ── Section renderer ──────────────────────────────────────────────────────────

interface SectionProps {
  number: number;
  title: string;
  children: React.ReactNode;
  onEdit?: () => void;
}

function Section({ number, title, children, onEdit }: SectionProps) {
  const [open, setOpen] = useState(true);
  return (
    <div className="border rounded-xl overflow-hidden">
      <button
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center gap-3 px-4 py-3 bg-slate-50 hover:bg-slate-100 transition-colors text-left"
      >
        <span className="w-6 h-6 rounded-full bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center flex-shrink-0">
          {number}
        </span>
        <span className="flex-1 text-sm font-semibold text-slate-800">{title}</span>
        {onEdit && (
          <span
            onClick={(e) => { e.stopPropagation(); onEdit(); }}
            className="text-slate-400 hover:text-indigo-500 mr-2"
          >
            <Pencil className="h-3.5 w-3.5" />
          </span>
        )}
        {open ? <ChevronUp className="h-4 w-4 text-slate-400" /> : <ChevronDown className="h-4 w-4 text-slate-400" />}
      </button>
      {open && <div className="px-4 py-4 text-sm text-slate-700">{children}</div>}
    </div>
  );
}

function BulletList({ items }: { items?: string[] }) {
  if (!items?.length) return <p className="text-slate-400 text-xs italic">None identified</p>;
  return (
    <ul className="space-y-1">
      {items.map((item, i) => (
        <li key={i} className="flex items-start gap-2">
          <span className="mt-1.5 w-1.5 h-1.5 rounded-full bg-indigo-400 flex-shrink-0" />
          {item}
        </li>
      ))}
    </ul>
  );
}

// ── Main component ────────────────────────────────────────────────────────────

interface Props {
  projectId: number;
  onConfirmed: () => void;
}

export default function AppUnderstandingView({ projectId, onConfirmed }: Props) {
  const { toast } = useToast();
  const [loading, setLoading] = useState(true);
  const [doc, setDoc] = useState<AppUnderstanding>({});
  const [questions, setQuestions] = useState<Array<{ id: string; question: string }>>([]);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [confirming, setConfirming] = useState(false);
  const [editSection, setEditSection] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.getAppUnderstanding(projectId)
      .then((data) => {
        setDoc(data.document);
        setQuestions(data.questions || []);
        setAnswers(data.answers || {});
      })
      .catch(() => toast({ title: "Could not load app understanding", variant: "destructive" }))
      .finally(() => setLoading(false));
  }, [projectId]);

  const handleEditSection = (key: string) => {
    const val = (doc as Record<string, unknown>)[key];
    setEditSection(key);
    setEditText(JSON.stringify(val, null, 2));
  };

  const handleSaveSection = async () => {
    if (!editSection) return;
    setSaving(true);
    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}/projects/${projectId}/screens/update-section`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ section: editSection, content: editText }),
      });
      const data = await res.json();
      if (data.document) setDoc(data.document);
      setEditSection(null);
      toast({ title: "Section updated" });
    } catch {
      toast({ title: "Could not save section", variant: "destructive" });
    } finally {
      setSaving(false);
    }
  };

  const handleConfirm = async () => {
    // Save answers first
    setConfirming(true);
    try {
      if (Object.keys(answers).length > 0) {
        await api.answerQuestions(projectId, answers);
      }
      await api.confirmUnderstanding(projectId);
      onConfirmed();
    } catch {
      toast({ title: "Could not confirm understanding", variant: "destructive" });
    } finally {
      setConfirming(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 className="h-8 w-8 animate-spin text-slate-400" />
      </div>
    );
  }

  const ov = doc.app_overview;

  return (
    <div className="flex flex-col h-full bg-slate-50 overflow-hidden">
      {/* Header */}
      <div className="bg-white border-b px-6 py-4 flex-shrink-0">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-full bg-indigo-600 flex items-center justify-center text-white text-sm font-bold">M</div>
          <div>
            <h2 className="font-bold text-slate-900">Complete App Understanding</h2>
            <p className="text-xs text-slate-500">Generated by Manager Agent — review and confirm before building</p>
          </div>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-6 py-4 space-y-3">
        {/* Edit modal */}
        {editSection && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
            <div className="bg-white rounded-2xl shadow-2xl p-6 w-full max-w-2xl mx-4">
              <div className="flex items-center justify-between mb-3">
                <h3 className="font-semibold text-slate-900 capitalize">{editSection.replace(/_/g, " ")}</h3>
                <button onClick={() => setEditSection(null)}><X className="h-5 w-5 text-slate-400" /></button>
              </div>
              <textarea
                value={editText}
                onChange={(e) => setEditText(e.target.value)}
                className="w-full h-64 px-3 py-2 text-xs font-mono border rounded-lg resize-none focus:outline-none focus:ring-2 focus:ring-indigo-300"
              />
              <p className="text-xs text-slate-400 mt-1">Edit as JSON</p>
              <div className="flex gap-2 mt-3">
                <Button variant="outline" onClick={() => setEditSection(null)} className="flex-1">Cancel</Button>
                <Button onClick={handleSaveSection} disabled={saving} className="flex-1 bg-indigo-600 hover:bg-indigo-700 gap-1.5">
                  <Save className="h-4 w-4" />{saving ? "Saving…" : "Save"}
                </Button>
              </div>
            </div>
          </div>
        )}

        {/* Sections */}
        <Section number={1} title="App Overview" onEdit={() => handleEditSection("app_overview")}>
          {ov ? (
            <div className="space-y-2">
              <p>{ov.description}</p>
              <p><strong>Users:</strong> {ov.target_users}</p>
              <p><strong>Problem:</strong> {ov.problem_solved}</p>
            </div>
          ) : <p className="text-slate-400 italic">Not generated</p>}
        </Section>

        <Section number={2} title="User Journey" onEdit={() => handleEditSection("user_journey")}>
          {doc.user_journey?.length ? (
            <ol className="space-y-1.5">
              {doc.user_journey.map((step) => (
                <li key={step.step} className="flex items-start gap-2">
                  <span className="w-5 h-5 rounded-full bg-blue-100 text-blue-700 text-xs font-bold flex items-center justify-center flex-shrink-0 mt-0.5">{step.step}</span>
                  <div>
                    <span className="font-medium text-slate-800">{step.screen}</span>
                    <span className="text-slate-500"> — {step.action}</span>
                    {step.result && <span className="text-indigo-600"> → {step.result}</span>}
                  </div>
                </li>
              ))}
            </ol>
          ) : <p className="text-slate-400 italic">Not generated</p>}
        </Section>

        <Section number={3} title="Screen Inventory" onEdit={() => handleEditSection("screen_inventory")}>
          {doc.screen_inventory?.length ? (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead><tr className="border-b text-slate-500 text-left">
                  <th className="pb-1 pr-3">#</th><th className="pb-1 pr-3">Name</th>
                  <th className="pb-1 pr-3">Purpose</th><th className="pb-1 pr-3">Entry from</th><th className="pb-1">Exits to</th>
                </tr></thead>
                <tbody>
                  {doc.screen_inventory.map((s) => (
                    <tr key={s.number} className="border-b last:border-0">
                      <td className="py-1 pr-3 font-mono">{s.number}</td>
                      <td className="py-1 pr-3 font-medium">{s.name}</td>
                      <td className="py-1 pr-3 text-slate-600">{s.purpose}</td>
                      <td className="py-1 pr-3 text-slate-500">{s.entry_from}</td>
                      <td className="py-1 text-slate-500">{s.exits_to?.join(", ")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="text-slate-400 italic">Not generated</p>}
        </Section>

        <Section number={4} title="Component Inventory" onEdit={() => handleEditSection("component_inventory")}>
          {doc.component_inventory ? (
            <div className="space-y-2">
              <div><strong>Shared ({doc.component_inventory.shared?.length || 0}):</strong> <BulletList items={doc.component_inventory.shared} /></div>
              <p className="text-slate-500">Estimated total: <strong>{doc.component_inventory.total_estimate}</strong> components</p>
            </div>
          ) : <p className="text-slate-400 italic">Not generated</p>}
        </Section>

        <Section number={5} title="Data Inventory" onEdit={() => handleEditSection("data_inventory")}>
          {doc.data_inventory ? (
            <div className="space-y-2">
              <div><strong>User data:</strong> <BulletList items={doc.data_inventory.user_data} /></div>
              <div><strong>App data:</strong> <BulletList items={doc.data_inventory.app_data} /></div>
            </div>
          ) : <p className="text-slate-400 italic">Not generated</p>}
        </Section>

        <Section number={6} title="API Inventory" onEdit={() => handleEditSection("api_inventory")}>
          {doc.api_inventory?.length ? (
            <div className="space-y-3">
              {doc.api_inventory.map((cat, i) => (
                <div key={i}>
                  <p className="font-semibold text-slate-700 mb-1">{cat.category}</p>
                  <BulletList items={cat.endpoints} />
                </div>
              ))}
            </div>
          ) : <p className="text-slate-400 italic">Not generated</p>}
        </Section>

        <Section number={7} title="Navigation Map" onEdit={() => handleEditSection("navigation_map")}>
          {doc.navigation_map?.length ? (
            <div className="space-y-1">
              {doc.navigation_map.map((n, i) => (
                <div key={i} className="flex items-center gap-2 text-sm">
                  <span className="font-medium text-slate-700">{n.from}</span>
                  <span className="text-indigo-500">→</span>
                  <span className="font-medium text-slate-700">{n.to}</span>
                  <span className="text-slate-400 text-xs">via {n.via}</span>
                </div>
              ))}
            </div>
          ) : <p className="text-slate-400 italic">Not generated</p>}
        </Section>

        <Section number={8} title="Potential Challenges" onEdit={() => handleEditSection("potential_challenges")}>
          <BulletList items={doc.potential_challenges} />
        </Section>

        {/* Questions with answer inputs */}
        {questions.length > 0 && (
          <Section number={9} title={`Questions for You (${questions.length})`}>
            <p className="text-xs text-slate-500 mb-3">Please answer these questions before confirming — they help agents build exactly what you need.</p>
            <div className="space-y-4">
              {questions.map((q) => (
                <div key={q.id}>
                  <p className="text-sm font-medium text-slate-800 mb-1.5">{q.question}</p>
                  <textarea
                    value={answers[q.id] || ""}
                    onChange={(e) => setAnswers((a) => ({ ...a, [q.id]: e.target.value }))}
                    placeholder="Your answer..."
                    className="w-full px-3 py-2 text-sm border rounded-lg resize-none focus:outline-none focus:ring-2 focus:ring-indigo-300"
                    rows={2}
                  />
                </div>
              ))}
            </div>
          </Section>
        )}

        <Section number={questions.length > 0 ? 10 : 9} title="Readiness Checklist">
          {doc.checklist?.length ? (
            <ul className="space-y-1.5">
              {doc.checklist.map((item, i) => (
                <li key={i} className="flex items-center gap-2 text-sm">
                  <CheckCircle2 className={cn("h-4 w-4 flex-shrink-0", item.done ? "text-green-500" : "text-slate-300")} />
                  {item.item}
                </li>
              ))}
            </ul>
          ) : <p className="text-slate-400 italic">Checklist generating...</p>}
        </Section>
      </div>

      {/* Footer actions */}
      <div className="border-t bg-white px-6 py-4 flex-shrink-0">
        <p className="text-sm font-medium text-slate-700 mb-3 text-center">Does this correctly represent your app?</p>
        <div className="flex gap-3">
          <Button
            onClick={handleConfirm}
            disabled={confirming}
            className="flex-1 bg-green-600 hover:bg-green-700 text-white h-11 text-sm font-semibold gap-2"
          >
            {confirming ? <Loader2 className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />}
            {confirming ? "Confirming…" : "Yes — Generate Flowchart"}
          </Button>
        </div>
      </div>
    </div>
  );
}
