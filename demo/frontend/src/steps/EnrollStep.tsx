import { CheckCircle2, TriangleAlert, UserPlus, XCircle } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { PhotoInput } from "../components/PhotoInput";
import { ErrorNote, PhotoWithBox, Spinner } from "../components/ui";
import { api, type EnrolResponse, type Picked } from "../lib/api";

export function EnrollStep({
  samplesEnabled,
  recommended,
  prefill,
  onDone,
  next,
}: {
  samplesEnabled: boolean;
  recommended: number;
  prefill?: { animalId?: string; photos: Picked[] };
  onDone: (r: EnrolResponse) => void;
  next?: (r: EnrolResponse) => ReactNode;
}) {
  const [animalId, setAnimalId] = useState("");
  const [name, setName] = useState("");
  const [photos, setPhotos] = useState<Picked[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<EnrolResponse | null>(null);

  useEffect(() => {
    if (!prefill) return;
    if (prefill.animalId) setAnimalId(prefill.animalId);
    setPhotos(prefill.photos);
    setResult(null);
  }, [prefill]);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await api.enrol(animalId.trim(), name.trim(), photos);
      setResult(r);
      if (r.cow) onDone(r);
      else setError(r.error ?? "Enrolment failed.");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const found = result?.results.filter((r) => r.muzzle_found).length ?? 0;

  return (
    <div className="flex flex-col gap-5">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1">
          <span className="label">Cow ID (ear tag)</span>
          <input className="field" value={animalId} onChange={(e) => setAnimalId(e.target.value)} placeholder="e.g. L36" maxLength={40} />
        </label>
        <label className="flex flex-col gap-1">
          <span className="label">Name (optional)</span>
          <input className="field" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Nyota" maxLength={80} />
        </label>
      </div>
      <PhotoInput
        value={photos}
        onChange={(p) => (setPhotos(p), setResult(null))}
        max={5}
        samplesEnabled={samplesEnabled}
        sampleFilter="not_in_database"
        hint={`${recommended} photographs, as in the notebook; the template is the mean of their embeddings.`}
      />
      <div className="flex items-center gap-3">
        <button className="btn-primary" disabled={!animalId.trim() || !photos.length || busy} onClick={run}>
          <UserPlus size={16} /> Enroll {animalId.trim() || "the cow"}
        </button>
        {photos.length > 0 && photos.length < recommended && (
          <span className="text-xs text-warning">
            {photos.length} of {recommended} recommended photographs
          </span>
        )}
      </div>
      {busy && <Spinner label={`Processing ${photos.length} photograph${photos.length === 1 ? "" : "s"}…`} />}
      {error && <ErrorNote>{error}</ErrorNote>}

      {result?.cow && (
        <div className="flex items-start gap-3 rounded-md border border-success/40 bg-success-tint px-4 py-3 text-success">
          <CheckCircle2 size={26} />
          <div>
            <div className="text-base font-semibold">
              Cow {result.cow.animal_id} {result.created ? "enrolled" : "updated"}
            </div>
            <div className="text-sm text-text/80">
              {found} of {result.results.length} photographs contained a muzzle. The cow now has {result.cow.photos} enrolment
              embeddings; no model was retrained.
            </div>
          </div>
        </div>
      )}
      {result?.lookalike && (
        <div className="flex items-start gap-2 rounded-md border border-warning/40 bg-warning-tint px-4 py-3 text-sm text-warning">
          <TriangleAlert size={18} className="mt-0.5 shrink-0" />
          <div>
            These photographs already match cow <strong>{result.lookalike.animal_id}</strong> (similarity{" "}
            {result.lookalike.similarity.toFixed(3)} ≥ {result.lookalike.threshold.toFixed(3)}). It may be the same animal under a
            second ID.
          </div>
        </div>
      )}
      {result && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {result.results.map((r, i) => (
            <div key={i} className="flex flex-col gap-1.5">
              {r.muzzle_found && r.photo_url ? (
                <PhotoWithBox src={r.photo_url} box={r.box} size={r.image_size} className="aspect-square" />
              ) : (
                <div className="grid aspect-square place-items-center rounded-md border border-dashed border-danger/40 text-xs text-danger">
                  no muzzle
                </div>
              )}
              {r.crop_url && <img src={r.crop_url} alt="" className="aspect-square w-full rounded-md object-cover" />}
              <div className="flex items-center gap-1 text-xs text-muted">
                {r.muzzle_found ? <CheckCircle2 size={12} className="text-success" /> : <XCircle size={12} className="text-danger" />}
                <span className="truncate">{r.filename}</span>
              </div>
            </div>
          ))}
        </div>
      )}
      {result?.cow && next?.(result)}
    </div>
  );
}
