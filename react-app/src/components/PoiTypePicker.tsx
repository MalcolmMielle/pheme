import { useMemo, useState } from "react";

import type { PoiType } from "../types";

interface PoiTypePickerProps {
  catalog: PoiType[];
  enabled: Set<string>;
  /** True when the subset is saved to the user's account (logged in). */
  synced: boolean;
  onToggle: (id: string) => void;
  onShowAll: () => void;
  onHideAll: () => void;
}

/**
 * POI type picker — a floating button over the map (left of the basemap
 * style picker) opening a grouped checkbox panel of the catalog types.
 * Only enabled types are drawn; the same catalog drives which places are
 * reviewable, so what you see is what you can click.
 */
export default function PoiTypePicker({
  catalog,
  enabled,
  synced,
  onToggle,
  onShowAll,
  onHideAll,
}: PoiTypePickerProps) {
  const [open, setOpen] = useState(false);

  const groups = useMemo(() => {
    const byGroup = new Map<string, PoiType[]>();
    for (const t of catalog) {
      const list = byGroup.get(t.group) ?? [];
      list.push(t);
      byGroup.set(t.group, list);
    }
    return [...byGroup.entries()];
  }, [catalog]);

  return (
    <div className="poi-types">
      <button
        type="button"
        className="poi-types-btn"
        title="Choose which place types are shown on the map"
        aria-expanded={open}
        aria-label="Place types shown on the map"
        onClick={() => setOpen((o) => !o)}
      >
        POI types
        <span className="poi-types-count">
          {enabled.size}/{catalog.length}
        </span>
      </button>
      {open && (
        <div className="poi-types-panel" role="dialog" aria-label="Place types">
          <div className="poi-types-actions">
            <button
              type="button"
              className="btn btn-sm btn-secondary"
              onClick={onShowAll}
            >
              All
            </button>
            <button
              type="button"
              className="btn btn-sm btn-secondary"
              onClick={onHideAll}
            >
              None
            </button>
            <button
              type="button"
              className="poi-types-close"
              onClick={() => setOpen(false)}
            >
              Close
            </button>
          </div>
          <div className="poi-types-groups">
            {groups.map(([group, types]) => (
              <div className="poi-types-group" key={group}>
                <h4>{group}</h4>
                {types.map((t) => (
                  <label key={t.id} className="poi-types-item">
                    <input
                      type="checkbox"
                      checked={enabled.has(t.id)}
                      onChange={() => onToggle(t.id)}
                    />
                    {t.label}
                  </label>
                ))}
              </div>
            ))}
          </div>
          <p className="poi-types-hint">
            {synced
              ? "Saved to your account — follows you across devices."
              : "Saved in this browser only. Log in to sync across devices."}
          </p>
        </div>
      )}
    </div>
  );
}
