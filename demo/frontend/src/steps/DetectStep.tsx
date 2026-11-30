import { ScanSearch } from "lucide-react";
import { useState } from "react";
import { PhotoInput } from "../components/PhotoInput";
import { ErrorNote, Figure, PhotoWithBox, Spinner, Stat } from "../components/ui";
import { api, type Attempt, type Picked } from "../lib/api";

export function DetectStep({ samplesEnabled, onDone }: { samplesEnabled: boolean; onDone: (a: Attempt) => void }) {
  const [photos, setPhotos] = useState<Picked[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Attempt | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      const a = await api.detect(photos[0]);
      setResult(a);
      onDone(a);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-5">
      <PhotoInput value={photos} onChange={(p) => (setPhotos(p), setResult(null))} samplesEnabled={samplesEnabled} />
      <div>
        <button className="btn-primary" disabled={!photos.length || busy} onClick={run}>
          <ScanSearch size={16} /> Detect the muzzle
        </button>
      </div>
      {busy && <Spinner label="Running YOLOv8s, cropping and enhancing…" />}
      {error && <ErrorNote>{error}</ErrorNote>}

      {result && !result.muzzle_found && (
        <ErrorNote>
          No muzzle found in <strong>{photos[0]?.file.name}</strong>. The detector needs the nose to fill a fair part of the frame; try a
          closer photograph.
        </ErrorNote>
      )}

      {result?.muzzle_found && (
        <div className="grid gap-4 lg:grid-cols-[2fr_1fr_1fr]">
          <figure className="flex flex-col gap-1.5">
            <PhotoWithBox src={result.photo_url!} box={result.box} size={result.image_size} className="aspect-[4/3]" />
            <figcaption className="text-xs text-muted">1 · Photograph and the detected muzzle box</figcaption>
          </figure>
          <Figure src={result.raw_crop_data} caption="2 · Square crop, 10% padding" />
          <Figure src={result.crop_url} caption="3 · CLAHE + unsharp mask, 300 × 300: what the embedder sees" />
          <div className="flex flex-wrap gap-6 lg:col-span-3">
            <Stat label="Detector confidence" value={result.detector_conf?.toFixed(3)} />
            <Stat label="Box (px)" value={result.box?.map((v) => Math.round(v)).join(", ")} />
            <Stat label="Photograph" value={result.image_size?.join(" × ")} />
            <Stat label="Pipeline time" value={`${result.elapsed_ms} ms`} />
          </div>
        </div>
      )}
    </div>
  );
}
