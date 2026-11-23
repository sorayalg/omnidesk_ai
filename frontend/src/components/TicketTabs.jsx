import { useRef } from "react";

export default function TicketTabs({ label, items, value, onChange, prefix }) {
  const refs = useRef([]);
  function navigate(event, index) {
    let next;
    if (event.key === "ArrowRight") next = (index + 1) % items.length;
    else if (event.key === "ArrowLeft")
      next = (index - 1 + items.length) % items.length;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = items.length - 1;
    else return;
    event.preventDefault();
    onChange(items[next].value);
    refs.current[next]?.focus();
  }
  return (
    <div
      role="tablist"
      aria-label={label}
      className="flex gap-1 overflow-x-auto border-b border-slate-200"
    >
      {items.map((item, index) => (
        <button
          key={item.value}
          type="button"
          role="tab"
          id={`${prefix}-${item.value}`}
          aria-label={item.label}
          aria-description={
            item.count != null ? `${item.count} tickets` : undefined
          }
          aria-selected={value === item.value}
          aria-controls={`${prefix}-panel`}
          tabIndex={value === item.value ? 0 : -1}
          ref={(node) => {
            refs.current[index] = node;
          }}
          onClick={() => onChange(item.value)}
          onKeyDown={(event) => navigate(event, index)}
          className={`relative shrink-0 border-b-2 px-4 py-3 text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-offset-[-4px] focus-visible:outline-sky-500 ${value === item.value ? "border-sky-600 text-sky-700" : "border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-800"}`}
        >
          <span className="block">{item.label}</span>
          {item.count !== undefined && (
            <span className="mt-1 block text-xs font-normal tabular-nums opacity-75">
              {item.count == null ? "?" : item.count}
            </span>
          )}
        </button>
      ))}
    </div>
  );
}
