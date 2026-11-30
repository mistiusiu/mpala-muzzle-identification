import clsx from "clsx";
import { ImagePlus, Images, X } from "lucide-react";
import { useRef, useState } from "react";
import { pickFile, type Picked } from "../lib/api";
import { SamplePicker, type SampleFilter } from "./SamplePicker";

/** Drop zone + file chooser + (when the server has one) the sample library. */
export function PhotoInput({
  value,
  onChange,
  max = 1,
  samplesEnabled,
  sampleFilter = "all",
  hint,
}: {
  value: Picked[];
  onChange: (photos: Picked[]) => void;
  max?: number;
  samplesEnabled: boolean;
  sampleFilter?: SampleFilter;
  hint?: string;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const [library, setLibrary] = useState(false);

  const add = (files: Picked[]) => onChange(max === 1 ? files.slice(0, 1) : [...value, ...files].slice(0, max));
  const fromFiles = (list: FileList | null) => list && add(Array.from(list).map(pickFile));

  return (
    <div className="flex flex-col gap-3">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          fromFiles(e.dataTransfer.files);
        }}
        className={clsx(
          "flex flex-col items-center gap-3 rounded-md border-2 border-dashed px-4 py-6 text-center transition-colors",
          drag ? "border-primary bg-primary-tint/40" : "border-line bg-white",
        )}
      >
        <ImagePlus size={28} className="text-primary" />
        <div className="text-sm">
          <strong>Drop {max === 1 ? "a photograph" : `up to ${max} photographs`}</strong> of the muzzle here
          {hint && <div className="text-xs text-muted">{hint}</div>}
        </div>
        <div className="flex flex-wrap justify-center gap-2">
          <button type="button" className="btn-secondary" onClick={() => input.current?.click()}>
            Choose from device
          </button>
          {samplesEnabled && (
            <button type="button" className="btn-secondary" onClick={() => setLibrary(true)}>
              <Images size={16} /> Field photographs
            </button>
          )}
        </div>
        <input
          ref={input}
          type="file"
          accept="image/*,.heic,.heif"
          multiple={max > 1}
          className="hidden"
          onChange={(e) => {
            fromFiles(e.target.files);
            e.target.value = "";
          }}
        />
      </div>

      {value.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {value.map((p, i) => (
            <div key={i} className="group relative h-20 w-20 overflow-hidden rounded-md border border-line bg-slate-100">
              {p.preview ? (
                <img src={p.preview} alt="" className="h-full w-full object-cover" />
              ) : (
                <div className="grid h-full place-items-center p-1 text-center text-[10px] break-all text-muted">{p.file.name}</div>
              )}
              {p.sample && (
                <span className="absolute bottom-0 left-0 right-0 bg-ink/70 px-1 text-center text-[10px] text-white">{p.sample.animalId}</span>
              )}
              <button
                type="button"
                aria-label="Remove"
                className="absolute right-1 top-1 rounded-full bg-white/90 p-0.5 text-text opacity-0 transition-opacity group-hover:opacity-100"
                onClick={() => onChange(value.filter((_, j) => j !== i))}
              >
                <X size={12} />
              </button>
            </div>
          ))}
        </div>
      )}

      {library && (
        <SamplePicker
          max={max - (max === 1 ? 0 : value.length)}
          filter={sampleFilter}
          onClose={() => setLibrary(false)}
          onPick={(picked) => {
            add(picked);
            setLibrary(false);
          }}
        />
      )}
    </div>
  );
}
