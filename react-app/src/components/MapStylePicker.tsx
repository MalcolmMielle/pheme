import { MAP_STYLES, setMapStyle, useMapStyleId } from "../mapStyle";

/**
 * Basemap style picker — a floating select over the map (in the bottom-right
 * row above the attribution bar, left of the locate button; in the
 * right-hand stack on mobile). "Auto" follows the UI theme; any explicit
 * choice is persisted (see mapStyle.ts). A native select keeps the dropdown
 * OS-rendered, so it never clips against the map overlays or the mobile
 * bottom sheet.
 */
export default function MapStylePicker() {
  const current = useMapStyleId();
  return (
    <select
      className="map-style-picker"
      value={current}
      onChange={(e) => setMapStyle(e.target.value === "auto" ? null : e.target.value)}
      title="Basemap style"
      aria-label="Basemap style"
    >
      <option value="auto">Auto (theme)</option>
      {MAP_STYLES.map((s) => (
        <option key={s.id} value={s.id}>
          {s.label}
        </option>
      ))}
    </select>
  );
}
