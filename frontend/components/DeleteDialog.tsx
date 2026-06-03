"use client";
import { useState } from "react";
import { Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/button";

interface Props {
  open: boolean;
  projectName: string;
  onConfirm: () => void;
  onCancel: () => void;
  loading?: boolean;
}

export default function DeleteDialog({ open, projectName, onConfirm, onCancel, loading }: Props) {
  const [typed, setTyped] = useState("");
  const match = typed.trim().toLowerCase() === projectName.trim().toLowerCase();

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      <div className="absolute inset-0 bg-black/50 backdrop-blur-sm" onClick={onCancel} />
      <div className="relative bg-white rounded-2xl shadow-2xl p-6 w-full max-w-sm mx-4">
        <button onClick={onCancel} className="absolute top-4 right-4 text-slate-400 hover:text-slate-600">
          <X className="h-5 w-5" />
        </button>
        <div className="flex items-center gap-3 mb-4">
          <div className="w-10 h-10 rounded-full bg-red-100 flex items-center justify-center">
            <Trash2 className="h-5 w-5 text-red-600" />
          </div>
          <div>
            <h2 className="font-semibold text-slate-900">Delete project permanently?</h2>
            <p className="text-xs text-red-500 font-medium">This cannot be undone</p>
          </div>
        </div>
        <p className="text-sm text-slate-600 mb-4">
          This will remove all generated files, the full conversation history, and all data for this project.
        </p>
        <div className="mb-4">
          <label className="text-xs font-medium text-slate-600 mb-1.5 block">
            Type <span className="font-bold text-slate-900">{projectName}</span> to confirm
          </label>
          <input
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            placeholder={projectName}
            className="w-full px-3 py-2 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-red-300"
            autoFocus
          />
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={onCancel} className="flex-1" disabled={loading}>
            Cancel
          </Button>
          <Button
            onClick={onConfirm}
            disabled={!match || loading}
            className="flex-1 bg-red-600 hover:bg-red-700 text-white disabled:opacity-40"
          >
            {loading ? "Deleting…" : "Delete Forever"}
          </Button>
        </div>
      </div>
    </div>
  );
}
