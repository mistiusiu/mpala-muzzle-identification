import clsx from "clsx";
import { ArrowLeft, Check, Database, Search, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { api, pickSample, type Picked, type SampleAnimal } from "../lib/api";
import { Badge, ErrorNote, Spinner } from "./ui";

export type SampleFilter = "all" | "in_database" | "not_in_database";

const FILTER_LABEL: Record<SampleFilter, string> = {
  all: "All cows",
  in_database: "In the database",
  not_in_database: "Not in the database",
};

/** Browse the field photographs mounted on the server (MPALA_SAMPLES_DIR), one folder per cow. */
export function SamplePicker({
  max,
  filter: initialFilter,
  onPick,
  onClose,
}: {
  max: number;
  filter: SampleFilter;
  onPick: (photos: Picked[]) => void;
  onClose: () => void;
}) {
  const [animals, setAnimals] = useState<SampleAnimal[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<SampleFilter>(initialFilter);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<SampleAnimal | null>(null);
  const [chosen, setChosen] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api
      .samples()
      .then((r) => setAnimals(r.animals))
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const shown = useMemo(
    () =>
      (animals ?? []).filter(
        (a) =>
          (filter === "all" || (filter === "in_database") === a.in_database) &&
          a.animal_id.toLowerCase().includes(query.trim().toLowerCase()),
      ),
    [animals, filter, query],
  );

  const toggle = (name: string) =>
    setChosen((c) => (c.includes(name) ? c.filter((n) => n !== name) : max === 1 ? [name] : [...c, name].slice(0, max)));

  const confirm = async () => {
    if (!open || chosen.length === 0) return;
    setLoading(true);
    try {
      onPick(await Promise.all(chosen.map((n) => pickSample(open.animal_id, n))));
    } catch (e) {
      setError((e as Error).message);
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Field photographs"
        className="flex max-h-[88vh] w-full max-w-4xl flex-col overflow-hidden rounded-md bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <header className="flex items-center gap-3 border-b border-line px-5 py-3">
          {open && (
            <button className="btn-ghost" onClick={() => (setOpen(null), setChosen([]))} aria-label="Back to cows">
              <ArrowLeft size={16} />
            </button>
          )}
          <div className="flex-1">
            <h2 className="text-base font-semibold">{open ? `Cow ${open.animal_id}` : "Field photographs"}</h2>
            <p className="text-xs text-muted">
              {open
                ? `Pick ${max === 1 ? "one photograph" : `up to ${max} photographs`}. Close-ups of the muzzle work best.`
                : "Photographs from the Mpala field days, one folder per cow."}
            </p>
          </div>
          <button className="btn-ghost" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </header>

        {error && (
          <div className="p-4">
            <ErrorNote>{error}</ErrorNote>
          </div>
        )}

        {!open && (
          <>
            <div className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-3">
              {(Object.keys(FILTER_LABEL) as SampleFilter[]).map((f) => (
                <button
                  key={f}
                  onClick={() => setFilter(f)}
                  className={clsx("rounded-full border px-3 py-1 text-xs font-semibold", filter === f ? "border-primary bg-primary-tint text-primary-deep" : "border-line text-muted")}
                >
                  {FILTER_LABEL[f]}
                </button>
              ))}
              <label className="ml-auto flex items-center gap-2 rounded-sm border border-line px-2 py-1">
                <Search size={14} className="text-muted" />
                <input className="w-32 text-sm outline-none" placeholder="Cow ID" value={query} onChange={(e) => setQuery(e.target.value)} />
              </label>
            </div>
            <div className="grid flex-1 grid-cols-3 gap-2 overflow-y-auto p-5 sm:grid-cols-5 md:grid-cols-6">
              {!animals && !error && <Spinner label="Loading the library…" />}
              {shown.map((a) => (
                <button
                  key={a.animal_id}
                  onClick={() => setOpen(a)}
                  className="flex flex-col items-start gap-1 rounded-md border border-line p-2 text-left hover:border-primary"
                >
                  <img src={api.sampleUrl(a.animal_id, a.photos[0], true)} alt="" loading="lazy" className="aspect-square w-full rounded-sm object-cover" />
                  <span className="text-sm font-semibold">{a.animal_id}</span>
                  <span className="flex items-center gap-1 text-[11px] text-muted">
                    {a.in_database && <Database size={11} className="text-primary" />}
                    {a.photos.length} photos
                  </span>
                </button>
              ))}
              {animals && shown.length === 0 && <p className="col-span-full text-sm text-muted">No cows match.</p>}
            </div>
          </>
        )}

        {open && (
          <>
            <div className="flex items-center gap-2 px-5 pt-3">
              {open.in_database ? <Badge tone="primary">In the database</Badge> : <Badge tone="warning">Not in the database</Badge>}
            </div>
            <div className="grid flex-1 grid-cols-3 gap-2 overflow-y-auto p-5 sm:grid-cols-4 md:grid-cols-6">
              {open.photos.map((name) => {
                const on = chosen.includes(name);
                return (
                  <button
                    key={name}
                    onClick={() => toggle(name)}
                    className={clsx("relative overflow-hidden rounded-md border-2", on ? "border-primary" : "border-transparent hover:border-line")}
                    title={name}
                  >
                    <img src={api.sampleUrl(open.animal_id, name, true)} alt={name} loading="lazy" className="aspect-square w-full object-cover" />
                    {on && (
                      <span className="absolute right-1 top-1 rounded-full bg-primary p-0.5 text-white">
                        <Check size={12} />
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
            <footer className="flex items-center justify-end gap-2 border-t border-line px-5 py-3">
              <span className="mr-auto text-xs text-muted">{chosen.length} selected</span>
              <button className="btn-secondary" onClick={onClose}>
                Cancel
              </button>
              <button className="btn-primary" disabled={chosen.length === 0 || loading} onClick={confirm}>
                {loading ? "Loading…" : "Use selected"}
              </button>
            </footer>
          </>
        )}
      </div>
    </div>
  );
}
