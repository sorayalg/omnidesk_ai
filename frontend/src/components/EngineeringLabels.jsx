import { useEffect, useId, useState } from "react";
export function labelTextColor(color) {
  const hex = /^#[0-9a-f]{6}$/i.test(color || "") ? color : "#0f766e";
  const rgb = [1, 3, 5]
    .map((index) => parseInt(hex.slice(index, index + 2), 16) / 255)
    .map((value) =>
      value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4,
    );
  const luminance = rgb[0] * 0.2126 + rgb[1] * 0.7152 + rgb[2] * 0.0722;
  return (luminance + 0.05) / 0.05 >= 1.05 / (luminance + 0.05)
    ? "#000000"
    : "#ffffff";
}
export function LabelChips({ labels = [] }) {
  return (
    <span className="flex flex-wrap gap-1">
      {labels.map((label) => (
        <span
          key={label.id}
          title={label.name}
          className="max-w-full rounded px-2 py-1 text-[11px] font-semibold leading-4 wrap-anywhere"
          style={{
            backgroundColor: /^#[0-9a-f]{6}$/i.test(label.color)
              ? label.color
              : "#0f766e",
            color: labelTextColor(label.color),
          }}
        >
          {label.name}
        </span>
      ))}
    </span>
  );
}
const palette = [
  "#0f766e",
  "#2563eb",
  "#7c3aed",
  "#db2777",
  "#dc2626",
  "#ea580c",
  "#facc15",
  "#16a34a",
  "#475569",
];
export default function EngineeringLabels({ api, ticket, onChanged }) {
  const [labels, setLabels] = useState([]),
    [chosen, setChosen] = useState(
      ticket?.labels?.map((label) => label.id) || [],
    );
  const [name, setName] = useState(""),
    [color, setColor] = useState(palette[0]),
    [editing, setEditing] = useState(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [loaded, setLoaded] = useState(false);
  const id = useId();
  useEffect(
    () => setChosen(ticket?.labels?.map((label) => label.id) || []),
    [ticket?.labels],
  );
  async function load() {
    try {
      const data = await api.engineeringLabels();
      setLabels(data.results);
      setLoaded(true);
    } catch {
      setError("Labels could not be loaded.");
    }
  }
  async function toggle(label, selected) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const data = await api.selectEngineeringLabel(
        ticket.id,
        label.id,
        selected,
      );
      setChosen(data.labels.map((item) => item.id));
      onChanged?.();
    } catch {
      setError("Could not change the label. Please retry.");
    } finally {
      setBusy(false);
    }
  }
  async function save(event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const saved = editing
        ? await api.editEngineeringLabel(editing, { name, color })
        : await api.createEngineeringLabel({ name, color });
      if (ticket && !editing) {
        const data = await api.selectEngineeringLabel(
          ticket.id,
          saved.id,
          true,
        );
        setChosen(data.labels.map((item) => item.id));
      }
      setName("");
      setEditing(null);
      await load();
      onChanged?.();
    } catch {
      setError(
        "Could not save the label. Use a unique name (up to 40 characters) and a valid color.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <details
      className="rounded-lg border border-slate-200 bg-white p-2"
      onToggle={(event) => {
        if (event.currentTarget.open && !loaded) load();
      }}
    >
      <summary className="cursor-pointer px-1 py-1 text-xs font-medium text-slate-700">
        {ticket ? "Labels" : "Manage labels"}
      </summary>
      <div className="mt-2 space-y-3 border-t border-slate-100 pt-3">
        {labels.length > 0 && (
          <ul className="space-y-2">
            {labels.map((label) => (
              <li key={label.id} className="flex min-w-0 items-center gap-2">
                {ticket && (
                  <input
                    type="checkbox"
                    aria-label={`Select label ${label.name}`}
                    checked={chosen.includes(label.id)}
                    disabled={busy}
                    onChange={(e) => toggle(label, e.target.checked)}
                  />
                )}
                <span className="min-w-0 flex-1">
                  <LabelChips labels={[label]} />
                </span>
                <button
                  type="button"
                  className="shrink-0 text-[10px] text-slate-500 hover:text-sky-800"
                  aria-label={`Edit label ${label.name}`}
                  onClick={() => {
                    setEditing(label.id);
                    setName(label.name);
                    setColor(label.color);
                  }}
                >
                  Edit
                </button>
              </li>
            ))}
          </ul>
        )}
        {!loaded && !error && (
          <p className="text-xs text-slate-500">Loading labels...</p>
        )}
        <form
          onSubmit={save}
          className="space-y-2 border-t border-slate-100 pt-3"
        >
          <label
            htmlFor={`${id}-name`}
            className="block text-xs font-semibold text-slate-600"
          >
            {editing ? "Edit label" : "New label"}
          </label>
          <input
            id={`${id}-name`}
            aria-label="Label name"
            className="w-full min-w-0 rounded border border-slate-200 px-2 py-2 text-xs"
            maxLength={40}
            required
            placeholder="e.g. Bug, Billing, Needs review"
            value={name}
            disabled={busy}
            onChange={(e) => setName(e.target.value)}
          />
          <div
            className="flex flex-wrap gap-1"
            aria-label="Label color palette"
          >
            {palette.map((value) => (
              <button
                type="button"
                key={value}
                aria-label={`Use color ${value}`}
                aria-pressed={color === value}
                className={`size-6 rounded border ${color === value ? "ring-2 ring-slate-500 ring-offset-1" : "border-slate-200"}`}
                style={{ backgroundColor: value }}
                onClick={() => setColor(value)}
                disabled={busy}
              />
            ))}
          </div>
          <label className="flex items-center justify-between gap-2 text-xs text-slate-600">
            Custom color
            <input
              aria-label="Label color"
              type="color"
              value={color}
              disabled={busy}
              onChange={(e) => setColor(e.target.value)}
              className="h-8 w-10 cursor-pointer rounded border border-slate-200"
            />
          </label>
          <LabelChips
            labels={[{ id: "preview", name: name || "Preview", color }]}
          />
          <div className="flex gap-2">
            <button
              className="rounded bg-slate-800 px-3 py-2 text-xs font-medium text-white disabled:opacity-40"
              disabled={busy || !name.trim()}
            >
              {editing ? "Save label" : "Create label"}
            </button>
            {editing && (
              <button
                type="button"
                className="text-xs text-slate-500"
                onClick={() => {
                  setEditing(null);
                  setName("");
                }}
              >
                Cancel
              </button>
            )}
          </div>
        </form>
        {error && (
          <p role="alert" className="text-xs leading-5 text-red-800">
            {error}
          </p>
        )}
      </div>
    </details>
  );
}
