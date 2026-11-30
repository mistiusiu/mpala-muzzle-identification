import clsx from "clsx";
import { Check, ExternalLink, Fingerprint, LoaderCircle } from "lucide-react";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { HerdPanel } from "./components/HerdPanel";
import { Badge, ErrorNote } from "./components/ui";
import { api, type Attempt, type EnrolResponse, type Picked, type Status } from "./lib/api";
import { DetectStep } from "./steps/DetectStep";
import { EnrollStep } from "./steps/EnrollStep";
import { IdentifyStep, NextButton } from "./steps/IdentifyStep";

type StepId = "detect" | "known" | "unknown" | "enrol" | "recheck";

const STEPS: { id: StepId; title: string; blurb: string }[] = [
  {
    id: "detect",
    title: "Detect the muzzle",
    blurb: "YOLOv8s finds the muzzle in the photograph. The square crop around it is enhanced with CLAHE and an unsharp mask to bring out the bead-and-ridge pattern.",
  },
  {
    id: "known",
    title: "Find a cow in the database",
    blurb: "Photograph a cow that is already enrolled. The ResNet50 embedder maps the crop to a 128-d vector, and the closest cow template is accepted if it clears the threshold.",
  },
  {
    id: "unknown",
    title: "Reject a cow not in the database",
    blurb: "A cow nobody has enrolled must come back as unknown, not as its nearest look-alike. This is the open-set decision the threshold exists for.",
  },
  {
    id: "enrol",
    title: "Enroll a new cow",
    blurb: "Three photographs become one template (the mean of their embeddings). The cow is searchable immediately; nothing is retrained.",
  },
  {
    id: "recheck",
    title: "Identify the newly enrolled cow",
    blurb: "Use a further photograph of the cow you just enrolled, one that was not used for enrolment. It should now be found.",
  },
];

function stepBadge(id: StepId, r: Results): ReactNode {
  if (id === "detect" && r.detect) return r.detect.muzzle_found ? <Badge tone="success">muzzle found</Badge> : <Badge tone="danger">no muzzle</Badge>;
  if (id === "enrol" && r.enrol?.cow) return <Badge tone="success">{r.enrol.cow.animal_id} enrolled</Badge>;
  const a = r[id as "known" | "unknown" | "recheck"];
  if (!a) return null;
  if (a.outcome === "matched") return <Badge tone="success">{a.animal_id}</Badge>;
  if (a.outcome === "unknown") return <Badge tone="warning">unknown</Badge>;
  return <Badge tone="danger">{a.outcome_label}</Badge>;
}

interface Results {
  detect?: Attempt;
  known?: Attempt;
  unknown?: Attempt;
  enrol?: EnrolResponse;
  recheck?: Attempt;
}

export default function App() {
  const [status, setStatus] = useState<Status | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [step, setStep] = useState<StepId>("detect");
  const [results, setResults] = useState<Results>({});
  const [herdVersion, setHerdVersion] = useState(0);
  const [enrolPrefill, setEnrolPrefill] = useState<{ animalId?: string; photos: Picked[] }>();

  const refreshStatus = useCallback(() => {
    api
      .status()
      .then((s) => (setStatus(s), setStatusError(null)))
      .catch((e: Error) => setStatusError(e.message));
  }, []);

  useEffect(refreshStatus, [refreshStatus, herdVersion]);
  useEffect(() => {
    if (status && !status.ready) {
      const t = setTimeout(refreshStatus, 3000);
      return () => clearTimeout(t);
    }
  }, [status, refreshStatus]);

  const herdChanged = () => setHerdVersion((v) => v + 1);
  const samples = Boolean(status?.samples);
  const recommended = status?.enroll_images ?? 3;
  const metrics =
    status?.threshold_mode === "strict" && status.test_metrics?.open_set
      ? { dir: status.test_metrics.open_set.DIR, fpir: status.test_metrics.open_set.FPIR }
      : undefined;
  const newCow = results.enrol?.cow?.animal_id;
  const idx = STEPS.findIndex((s) => s.id === step);
  const current = STEPS[idx];

  return (
    <div className="min-h-screen">
      <header className="bg-ink text-white">
        <div className="mx-auto flex max-w-[1400px] flex-wrap items-center gap-4 px-6 py-4">
          <div className="grid h-9 w-9 place-items-center rounded-md bg-primary">
            <Fingerprint size={20} />
          </div>
          <div className="leading-tight">
            <div className="text-base font-semibold">MPALA Muzzle ID</div>
            <div className="text-xs text-ink-muted">Muzzle Pattern Analysis &amp; Livestock Authentication · live demo</div>
          </div>
          <div className="ml-auto flex flex-wrap items-center gap-2 text-xs">
            {status?.ready ? (
              <>
                <span className="rounded-full bg-white/10 px-2.5 py-1">{status.embedder} embedder</span>
                <span className="rounded-full bg-white/10 px-2.5 py-1" title={status.threshold_rule}>
                  threshold {status.threshold?.toFixed(3)} ({status.threshold_mode})
                </span>
                <span className="rounded-full bg-white/10 px-2.5 py-1">{status.cows} cows</span>
              </>
            ) : (
              <span className="flex items-center gap-1.5 rounded-full bg-white/10 px-2.5 py-1">
                <LoaderCircle size={12} className="animate-spin" /> loading the model…
              </span>
            )}
            <a href="/admin/" className="flex items-center gap-1 rounded-full border border-white/20 px-2.5 py-1 text-white hover:bg-white/10">
              Admin console <ExternalLink size={12} />
            </a>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-[1400px] gap-6 px-6 py-6 lg:grid-cols-[260px_1fr_280px]">
        <nav aria-label="Demo steps" className="flex flex-col gap-1">
          <div className="label mb-1 px-2">Live demo</div>
          {STEPS.map((s, i) => {
            const done = Boolean(results[s.id as keyof Results]);
            return (
              <button
                key={s.id}
                onClick={() => setStep(s.id)}
                className={clsx(
                  "flex items-start gap-3 rounded-md px-2 py-2 text-left transition-colors",
                  s.id === step ? "bg-white shadow-sm ring-1 ring-line" : "hover:bg-white/70",
                )}
              >
                <span
                  className={clsx(
                    "mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full text-xs font-semibold",
                    done ? "bg-primary text-white" : s.id === step ? "bg-ink text-white" : "bg-line text-muted",
                  )}
                >
                  {done ? <Check size={13} /> : i + 1}
                </span>
                <span className="flex flex-col gap-1">
                  <span className={clsx("text-sm", s.id === step ? "font-semibold" : "text-text")}>{s.title}</span>
                  {stepBadge(s.id, results)}
                </span>
              </button>
            );
          })}
        </nav>

        <section className="card flex flex-col gap-5 p-6">
          <div>
            <div className="label">
              Step {idx + 1} of {STEPS.length}
            </div>
            <h1 className="mt-1 text-xl font-semibold">{current.title}</h1>
            <p className="mt-1 max-w-3xl text-sm text-muted">{current.blurb}</p>
          </div>
          {statusError && <ErrorNote>Cannot reach the server: {statusError}</ErrorNote>}
          {status && !status.ready && (
            <ErrorNote>The model weights are not loaded yet. The server fetches them at start-up; this page retries every few seconds.</ErrorNote>
          )}

          {/* Every step stays mounted so its result survives moving back and forth. */}
          <div hidden={step !== "detect"}>
            <DetectStep samplesEnabled={samples} onDone={(a) => setResults((r) => ({ ...r, detect: a }))} />
          </div>
          <div hidden={step !== "known"}>
            <IdentifyStep
              expect="match"
              metrics={metrics}
              samplesEnabled={samples}
              sampleFilter="in_database"
              hint="Pick a cow that is in the herd database (the panel on the right)."
              onDone={(a) => setResults((r) => ({ ...r, known: a }))}
              next={() => <NextButton onClick={() => setStep("unknown")}>Now try a cow that is not enrolled</NextButton>}
            />
          </div>
          <div hidden={step !== "unknown"}>
            <IdentifyStep
              expect="reject"
              metrics={metrics}
              samplesEnabled={samples}
              sampleFilter="not_in_database"
              hint="Pick a cow that is not in the herd database."
              onDone={(a) => setResults((r) => ({ ...r, unknown: a }))}
              next={(a, photo) =>
                a.outcome === "unknown" && (
                  <NextButton
                    onClick={() => {
                      setEnrolPrefill({ animalId: photo.sample?.animalId, photos: [photo] });
                      setStep("enrol");
                    }}
                  >
                    Enroll this cow{photo.sample ? ` (${photo.sample.animalId})` : ""}
                  </NextButton>
                )
              }
            />
          </div>
          <div hidden={step !== "enrol"}>
            <EnrollStep
              samplesEnabled={samples}
              recommended={recommended}
              prefill={enrolPrefill}
              onDone={(r) => {
                setResults((prev) => ({ ...prev, enrol: r, recheck: undefined }));
                herdChanged();
              }}
              next={(r) => <NextButton onClick={() => setStep("recheck")}>Identify {r.cow?.animal_id} from a new photograph</NextButton>}
            />
          </div>
          <div hidden={step !== "recheck"}>
            {newCow ? (
              <IdentifyStep
                expect="match"
                metrics={metrics}
                expectedCow={newCow}
                samplesEnabled={samples}
                sampleFilter="in_database"
                hint={`A photograph of ${newCow} that was not used for enrolment.`}
                onDone={(a) => setResults((r) => ({ ...r, recheck: a }))}
              />
            ) : (
              <p className="text-sm text-muted">Enroll a cow in step 4 first.</p>
            )}
          </div>
        </section>

        <HerdPanel refresh={herdVersion} onChange={herdChanged} />
      </main>

      <footer className="mx-auto max-w-[1400px] px-6 pb-8 text-xs text-muted">
        DSA4050 Deep Learning for Computer Vision · Misati Nyambane &amp; Mitchel Makena · YOLOv8s detector + ResNet50 (SimCLR → Triplet)
        embedder, served with ONNX Runtime
      </footer>
    </div>
  );
}
