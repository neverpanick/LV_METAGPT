"use client";
import { useCallback, useState } from "react";
import { useDropzone } from "react-dropzone";
import { ImagePlus, X, MoveUp, MoveDown } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface ScreenFile {
  file: File;
  preview: string;
}

interface ScreenUploadProps {
  onChange: (files: File[]) => void;
}

export default function ScreenUpload({ onChange }: ScreenUploadProps) {
  const [screens, setScreens] = useState<ScreenFile[]>([]);

  const onDrop = useCallback(
    (accepted: File[]) => {
      const newScreens = accepted.map((f) => ({
        file: f,
        preview: URL.createObjectURL(f),
      }));
      const updated = [...screens, ...newScreens].slice(0, 10);
      setScreens(updated);
      onChange(updated.map((s) => s.file));
    },
    [screens, onChange]
  );

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { "image/*": [".png", ".jpg", ".jpeg", ".webp", ".gif"] },
    maxFiles: 10,
  });

  const remove = (i: number) => {
    const updated = screens.filter((_, idx) => idx !== i);
    setScreens(updated);
    onChange(updated.map((s) => s.file));
  };

  const move = (i: number, dir: -1 | 1) => {
    const arr = [...screens];
    const j = i + dir;
    if (j < 0 || j >= arr.length) return;
    [arr[i], arr[j]] = [arr[j], arr[i]];
    setScreens(arr);
    onChange(arr.map((s) => s.file));
  };

  return (
    <div className="space-y-3">
      <div
        {...getRootProps()}
        className={cn(
          "border-2 border-dashed rounded-xl p-6 text-center cursor-pointer transition-colors",
          isDragActive ? "border-indigo-400 bg-indigo-50" : "border-slate-200 hover:border-indigo-300 hover:bg-slate-50"
        )}
      >
        <input {...getInputProps()} />
        <ImagePlus className="mx-auto h-8 w-8 text-slate-400 mb-2" />
        <p className="text-sm font-medium text-slate-700">
          {isDragActive ? "Drop your screens here" : "Drag & drop screen designs"}
        </p>
        <p className="text-xs text-slate-400 mt-1">PNG, JPG, WebP — up to 10 screens, in order</p>
      </div>

      {screens.length > 0 && (
        <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
          {screens.map((s, i) => (
            <div key={s.preview} className="relative group rounded-lg overflow-hidden border bg-slate-100 aspect-[9/16]">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={s.preview} alt={`Screen ${i + 1}`} className="w-full h-full object-cover" />

              {/* Overlay */}
              <div className="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 transition-opacity flex flex-col items-center justify-center gap-1">
                <button onClick={() => move(i, -1)} disabled={i === 0} className="p-1 bg-white/80 rounded text-slate-700 disabled:opacity-30">
                  <MoveUp className="h-3 w-3" />
                </button>
                <button onClick={() => remove(i)} className="p-1 bg-red-500 rounded text-white">
                  <X className="h-3 w-3" />
                </button>
                <button onClick={() => move(i, 1)} disabled={i === screens.length - 1} className="p-1 bg-white/80 rounded text-slate-700 disabled:opacity-30">
                  <MoveDown className="h-3 w-3" />
                </button>
              </div>

              {/* Screen number badge */}
              <div className="absolute top-1 left-1 bg-black/60 text-white text-xs rounded px-1.5 py-0.5 font-medium">
                {i + 1}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
