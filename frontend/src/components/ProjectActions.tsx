import { Trash2, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { api } from "@/lib/api";
import type { Project, ProjectDetail } from "@/lib/types";
import { ErrorNote, Spinner } from "./common";
import { Button } from "./ui/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle } from "./ui/dialog";

export function UploadZipButton({ project, onDone, variant = "secondary" }: { project: Project; onDone: (p: ProjectDetail) => void; variant?: "secondary" | "default" | "outline" }) {
  const ref = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  return (
    <>
      <input
        ref={ref}
        type="file"
        accept=".zip,application/zip"
        className="hidden"
        onChange={async (e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (!f) return;
          setBusy(true);
          setErr(null);
          try {
            onDone(await api.upload(project.id, f));
          } catch (x) {
            setErr((x as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      />
      <Button variant={variant} size="sm" onClick={() => ref.current?.click()} disabled={busy} title="Upload a .zip of the repository (a .git folder inside enables branch analysis)">
        {busy ? <Spinner className="size-3.5" /> : <Upload />} {busy ? "Uploading…" : "Upload ZIP"}
      </Button>
      {err && (
        <Dialog open onOpenChange={() => setErr(null)}>
          <DialogContent>
            <DialogTitle>Upload didn't work</DialogTitle>
            <div className="mt-4">
              <ErrorNote>{err}</ErrorNote>
            </div>
          </DialogContent>
        </Dialog>
      )}
    </>
  );
}

export function DeleteProjectButton({ project, onDeleted }: { project: Project; onDeleted: () => void }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button variant="ghost" size="sm" onClick={() => setOpen(true)} title="Delete project" className="hover:bg-direct/10 hover:text-direct">
        <Trash2 />
      </Button>
      <DialogContent>
        <DialogTitle>Delete “{project.name}”?</DialogTitle>
        <DialogDescription>Its stored files, scans and {project.analysis_count} analyses are removed from this machine. This can't be undone.</DialogDescription>
        {err && (
          <div className="mt-4">
            <ErrorNote>{err}</ErrorNote>
          </div>
        )}
        <div className="mt-6 flex justify-end gap-2">
          <DialogClose asChild>
            <Button variant="secondary">Keep it</Button>
          </DialogClose>
          <Button
            variant="danger"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                await api.deleteProject(project.id);
                setOpen(false);
                onDeleted();
              } catch (x) {
                setErr((x as Error).message);
              } finally {
                setBusy(false);
              }
            }}>
            {busy ? "Deleting…" : "Delete project"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
