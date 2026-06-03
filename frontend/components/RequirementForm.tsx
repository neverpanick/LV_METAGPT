"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { Sparkles, Loader2, ChevronDown, ChevronUp } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardContent } from "@/components/ui/card";
import ScreenUpload from "./ScreenUpload";
import { api } from "@/lib/api";
import { useToast } from "@/hooks/use-toast";

const EXAMPLES = [
  "A task management app where teams can create projects, assign tasks, set deadlines, and track progress with a Kanban board view.",
  "An expense tracker for freelancers with invoice generation, category tagging, monthly reports, and CSV export.",
  "A recipe-sharing platform where users can post recipes, rate them, save favourites, and filter by dietary requirements.",
];

export default function RequirementForm() {
  const [requirement, setRequirement] = useState("");
  const [screens, setScreens] = useState<File[]>([]);
  const [showScreens, setShowScreens] = useState(false);
  const [loading, setLoading] = useState(false);
  const router = useRouter();
  const { toast } = useToast();

  const handleSubmit = async () => {
    if (!requirement.trim()) {
      toast({ title: "Please describe your app first.", variant: "destructive" });
      return;
    }
    setLoading(true);
    try {
      const fd = new FormData();
      fd.append("requirement", requirement.trim());
      screens.forEach((f) => fd.append("screens", f));
      const project = await api.createProject(fd);
      router.push(`/project/${project.id}`);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Something went wrong. Please try again.";
      toast({ title: "Could not start the build", description: msg, variant: "destructive" });
      setLoading(false);
    }
  };

  return (
    <Card className="shadow-lg border-slate-200">
      <CardContent className="p-6 space-y-5">
        {/* Main textarea */}
        <div>
          <label className="text-sm font-semibold text-slate-700 mb-2 block">
            What do you want to build?
          </label>
          <Textarea
            value={requirement}
            onChange={(e) => setRequirement(e.target.value)}
            placeholder="Describe your app idea in plain English. The more detail you give, the better the result — e.g. 'A task manager for small teams with Kanban boards, user accounts, and email notifications.'"
            className="min-h-[140px] text-base resize-none focus:ring-indigo-500"
            disabled={loading}
          />
          <p className="text-xs text-slate-400 mt-1.5">{requirement.length} characters</p>
        </div>

        {/* Example suggestions */}
        <div>
          <p className="text-xs font-medium text-slate-500 mb-2">Need inspiration? Try one of these:</p>
          <div className="flex flex-col gap-1.5">
            {EXAMPLES.map((ex, i) => (
              <button
                key={i}
                onClick={() => setRequirement(ex)}
                className="text-left text-xs text-indigo-700 bg-indigo-50 hover:bg-indigo-100 rounded-lg px-3 py-2 transition-colors"
                disabled={loading}
              >
                {ex}
              </button>
            ))}
          </div>
        </div>

        {/* Screen upload toggle */}
        <div>
          <button
            type="button"
            onClick={() => setShowScreens(!showScreens)}
            className="flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900 transition-colors"
            disabled={loading}
          >
            {showScreens ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
            {screens.length > 0
              ? `${screens.length} screen design${screens.length > 1 ? "s" : ""} uploaded`
              : "Upload screen designs (optional)"}
          </button>
          {showScreens && (
            <div className="mt-3">
              <ScreenUpload onChange={setScreens} />
            </div>
          )}
        </div>

        {/* Submit */}
        <Button
          onClick={handleSubmit}
          disabled={loading || !requirement.trim()}
          className="w-full h-12 text-base font-semibold bg-indigo-600 hover:bg-indigo-700 gap-2"
        >
          {loading ? (
            <>
              <Loader2 className="h-5 w-5 animate-spin" />
              Starting your build…
            </>
          ) : (
            <>
              <Sparkles className="h-5 w-5" />
              Start Building
            </>
          )}
        </Button>
      </CardContent>
    </Card>
  );
}
