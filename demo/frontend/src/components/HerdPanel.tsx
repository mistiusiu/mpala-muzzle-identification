import { Database, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { api, type Cow } from "../lib/api";
import { Badge } from "./ui";

/** The cows the identify step searches. Live enrolments first; the seeded Week 4 gallery below. */
export function HerdPanel({ refresh, onChange }: { refresh: number; onChange: () => void }) {
  const [cows, setCows] = useState<Cow[]>([]);

  useEffect(() => {
    api.cows().then(setCows).catch(() => setCows([]));
  }, [refresh]);

  const live = cows.filter((c) => c.source === "enrolled");
  const seeded = cows.filter((c) => c.source === "seed");

  const remove = async (c: Cow) => {
    if (!window.confirm(`Remove cow ${c.animal_id} and its enrolment photographs?`)) return;
    await api.removeCow(c.animal_id);
    onChange();
  };

  return (
    <aside className="card flex flex-col gap-4 p-4">
      <div className="flex items-center gap-2">
        <Database size={16} className="text-primary" />
        <h2 className="text-base font-semibold">Herd database</h2>
        <span className="ml-auto text-sm font-semibold tabular-nums">{cows.length}</span>
      </div>

      <div className="flex flex-col gap-2">
        <div className="label">Enrolled in this demo</div>
        {live.length === 0 && <p className="text-xs text-muted">None yet. Step 4 adds one.</p>}
        {live.map((c) => (
          <div key={c.animal_id} className="flex items-center gap-3">
            {c.crop_url ? (
              <img src={c.crop_url} alt="" className="h-10 w-10 rounded-sm object-cover" />
            ) : (
              <div className="h-10 w-10 rounded-sm bg-slate-100" />
            )}
            <div className="flex-1 leading-tight">
              <div className="text-sm font-semibold">
                {c.animal_id} {c.name && <span className="font-normal text-muted">· {c.name}</span>}
              </div>
              <div className="text-xs text-muted">{c.photos} photographs</div>
            </div>
            <button className="btn-ghost" onClick={() => remove(c)} aria-label={`Remove ${c.animal_id}`}>
              <Trash2 size={14} />
            </button>
          </div>
        ))}
      </div>

      <div className="flex flex-col gap-2">
        <div className="flex items-center gap-2">
          <span className="label">Week 4 demo gallery</span>
          <Badge>{seeded.length} cows</Badge>
        </div>
        <p className="text-xs text-muted">
          Test animals the notebook enrolled from 3 photographs each. Embeddings only, so no pictures.
        </p>
        <div className="flex max-h-48 flex-wrap gap-1 overflow-y-auto">
          {seeded.map((c) => (
            <span key={c.animal_id} className="rounded-sm bg-slate-100 px-1.5 py-0.5 text-[11px] font-semibold text-muted">
              {c.animal_id}
            </span>
          ))}
        </div>
      </div>
    </aside>
  );
}
