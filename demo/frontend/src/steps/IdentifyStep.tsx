import clsx from "clsx";
import { ArrowRight, BadgeCheck, CircleHelp, CircleSlash, Fingerprint, SearchX, TriangleAlert } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { PhotoInput } from "../components/PhotoInput";
import type { SampleFilter } from "../components/SamplePicker";
import { Badge, ErrorNote, Figure, PhotoWithBox, SimilarityMeter, Spinner, Stat } from "../components/ui";
import { api, type Attempt, type Picked } from "../lib/api";

/** What the step is trying to show, so the result can be checked against it. */
export type Expect = "match" | "reject";

export function IdentifyStep({
  expect,
  metrics,
  samplesEnabled,
  sampleFilter,
  hint,
  expectedCow,
  onDone,
  next,
}: {
  expect: Expect;
  /** Open-set rates on the test animals at the deployed threshold, to put a surprise in context. */
  metrics?: { dir: number; fpir: number };
  samplesEnabled: boolean;
  sampleFilter: SampleFilter;
  hint?: string;
  expectedCow?: string;
  onDone: (a: Attempt, photo: Picked) => void;
  next?: (a: Attempt, photo: Picked) => ReactNode;
}) {
  const [photos, setPhotos] = useState<Picked[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Attempt | null>(null);

  useEffect(() => setResult(null), [expectedCow]);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      const a = await api.identify(photos[0]);
      setResult(a);
      onDone(a, photos[0]);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-5">
      <PhotoInput value={photos} onChange={(p) => (setPhotos(p), setResult(null))} samplesEnabled={samplesEnabled} sampleFilter={sampleFilter} hint={hint} />
      <div>
        <button className="btn-primary" disabled={!photos.length || busy} onClick={run}>
          <Fingerprint size={16} /> Identify
        </button>
      </div>
      {busy && <Spinner label="Detecting, embedding and searching the database…" />}
      {error && <ErrorNote>{error}</ErrorNote>}
      {result && <IdentifyResult a={result} expect={expect} metrics={metrics} expectedCow={expectedCow} />}
      {result && next?.(result, photos[0])}
    </div>
  );
}

function Verdict({ a }: { a: Attempt }) {
  const v: Record<Attempt["outcome"], { tone: string; icon: ReactNode; title: ReactNode; text: ReactNode }> = {
    matched: {
      tone: "border-success/40 bg-success-tint text-success",
      icon: <BadgeCheck size={28} />,
      title: <>Identified as cow {a.animal_id}</>,
      text: "The muzzle is closer to this cow's enrolled template than the threshold requires.",
    },
    unknown: {
      tone: "border-warning/40 bg-warning-tint text-warning",
      icon: <SearchX size={28} />,
      title: "Unknown cow: not in the database",
      text: (
        <>
          The closest enrolled cow, {a.best_animal_id}, is below the threshold, so the system declines to name one.
        </>
      ),
    },
    no_muzzle: {
      tone: "border-danger/30 bg-danger-tint text-danger",
      icon: <CircleSlash size={28} />,
      title: "No muzzle found",
      text: "Try a closer photograph with the nose filling more of the frame.",
    },
    empty: {
      tone: "border-danger/30 bg-danger-tint text-danger",
      icon: <CircleHelp size={28} />,
      title: "The database is empty",
      text: "Enroll a cow first.",
    },
    detected: { tone: "", icon: null, title: "", text: "" },
  };
  const s = v[a.outcome];
  return (
    <div className={clsx("flex items-start gap-3 rounded-md border px-4 py-3", s.tone)}>
      {s.icon}
      <div>
        <div className="text-base font-semibold">{s.title}</div>
        <div className="text-sm text-text/80">{s.text}</div>
      </div>
    </div>
  );
}

const pct = (v: number) => `${Math.round(v * 100)}%`;

function ExpectationCheck({ a, expect, metrics }: { a: Attempt; expect: Expect; metrics?: { dir: number; fpir: number } }) {
  if (a.outcome === "no_muzzle" || a.outcome === "empty") return null;
  const accepted = a.outcome === "matched";
  const asIntended = expect === "match" ? accepted : !accepted;
  const truth =
    a.correct === true ? (
      <Badge tone="success">Right answer for cow {a.expected_animal_id}</Badge>
    ) : a.correct === false ? (
      <Badge tone="danger">Wrong answer: the photograph is cow {a.expected_animal_id}</Badge>
    ) : null;
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      {asIntended ? (
        <Badge tone="primary">{expect === "match" ? "Found in the database, as this step shows" : "Rejected, as this step shows"}</Badge>
      ) : (
        <span className="flex items-center gap-1.5 text-warning">
          <TriangleAlert size={15} />
          {expect === "match"
            ? `Not matched. A single photograph of an enrolled cow is not always enough${
                metrics ? ` (on the test animals ${pct(metrics.dir)} were identified at this threshold)` : ""
              }; try another close-up.`
            : `Matched to an enrolled cow. Some unseen cows still pass the threshold${
                metrics ? ` (${pct(metrics.fpir)} on the test animals)` : ""
              }.`}
        </span>
      )}
      {truth}
    </div>
  );
}

function IdentifyResult({
  a,
  expect,
  metrics,
  expectedCow,
}: {
  a: Attempt;
  expect: Expect;
  metrics?: { dir: number; fpir: number };
  expectedCow?: string;
}) {
  return (
    <div className="flex flex-col gap-4">
      <Verdict a={a} />
      <ExpectationCheck a={a} expect={expect} metrics={metrics} />
      {expectedCow && a.animal_id && a.animal_id !== expectedCow && (
        <ErrorNote>This step expects cow {expectedCow}.</ErrorNote>
      )}
      {a.muzzle_found && (
        <div className="grid gap-4 lg:grid-cols-[2fr_1fr_1.4fr]">
          <figure className="flex flex-col gap-1.5">
            <PhotoWithBox src={a.photo_url!} box={a.box} size={a.image_size} className="aspect-[4/3]" />
            <figcaption className="text-xs text-muted">Query photograph and detected muzzle</figcaption>
          </figure>
          <Figure src={a.crop_url} caption="Enhanced crop sent to the embedder" />
          <div className="flex flex-col gap-4">
            {a.similarity !== null && a.threshold !== null && (
              <SimilarityMeter value={a.similarity} threshold={a.threshold} accepted={a.outcome === "matched"} />
            )}
            <div>
              <div className="label mb-2">Closest enrolled cows</div>
              <ol className="flex flex-col gap-2">
                {a.candidates.map((c, i) => (
                  <li key={c.animal_id} className="flex items-center gap-3">
                    {c.crop_url ? (
                      <img src={c.crop_url} alt="" className="h-10 w-10 rounded-sm object-cover" />
                    ) : (
                      <div className="grid h-10 w-10 place-items-center rounded-sm bg-slate-100 text-[10px] text-muted">seed</div>
                    )}
                    <div className="flex-1">
                      <div className="flex justify-between text-sm">
                        <span className={clsx("font-semibold", i === 0 && a.outcome === "matched" && "text-success")}>{c.animal_id}</span>
                        <span className="tabular-nums text-muted">{c.similarity.toFixed(3)}</span>
                      </div>
                      <div className="mt-1 h-1.5 rounded-full bg-slate-100">
                        <div className="h-full rounded-full bg-primary/70" style={{ width: `${Math.max(0, c.similarity) * 100}%` }} />
                      </div>
                    </div>
                  </li>
                ))}
              </ol>
            </div>
            <div className="flex flex-wrap gap-6">
              <Stat label="Detector conf." value={a.detector_conf?.toFixed(3)} />
              <Stat label="Pipeline time" value={`${a.elapsed_ms} ms`} />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export function NextButton({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <div>
      <button className="btn-secondary" onClick={onClick}>
        {children} <ArrowRight size={16} />
      </button>
    </div>
  );
}
