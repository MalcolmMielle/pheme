/**
 * POI display filtering — pure helpers for restricting the map's `poi`
 * source-layers to the user's enabled catalog types (see poiTypes.ts and
 * docs/poi-types.md). Kept free of MapLibre imports so it can be unit-
 * tested in plain Node (node --experimental-strip-types).
 */

import type { PoiTypeMatch } from "./types";

/** A filter that matches no feature (used when no type is enabled). */
const MATCH_NOTHING: unknown[] = ["==", ["get", "class"], "__pheme_no_such_class__"];

/** The MapLibre expression matching one catalog match alternative:
 *  class equality, narrowed by subclass when the class is a broad group. */
export function matchCondition(m: PoiTypeMatch): unknown[] {
  return m.subclass !== undefined
    ? [
        "all",
        ["==", ["get", "class"], m.class],
        ["==", ["get", "subclass"], m.subclass],
      ]
    : ["==", ["get", "class"], m.class];
}

/** The condition "this feature belongs to one of the enabled types" —
 *  any of the enabled entries' match alternatives, or a match-nothing
 *  filter when the user enabled no type at all. */
export function enabledCondition(matches: PoiTypeMatch[]): unknown[] {
  const conds = matches.map(matchCondition);
  if (conds.length === 0) return MATCH_NOTHING;
  if (conds.length === 1) return conds[0];
  return ["any", ...conds];
}

/** Compose a layer's original filter with the enabled-types condition,
 *  so the style's own constraints (rank, zoom, geometry) keep applying. */
export function composePoiFilter(
  original: unknown,
  matches: PoiTypeMatch[],
): unknown[] {
  const cond = enabledCondition(matches);
  if (original === undefined || original === null) return cond;
  return ["all", normalizeFilter(original), cond];
}

/**
 * Normalize a legacy (pre-expression) filter to expression syntax.
 * The Tuiles en Liberté remote styles still use legacy filters
 * (["==", "$type", "Point"], [">=", "rank", 20], ["in", "class", "bus"],
 * ["!has", "level"], ["none", ...]) — composing those raw inside an
 * expression "all" is not portable, so convert first. Expression-syntax
 * filters pass through unchanged (recursing into all/any/none).
 */
export function normalizeFilter(filter: unknown): unknown {
  if (!Array.isArray(filter)) return filter;
  const [op, ...rest] = filter as [string, ...unknown[]];
  switch (op) {
    case "all":
    case "any":
      return [op, ...rest.map(normalizeFilter)];
    case "none":
      return ["!", ["any", ...rest.map(normalizeFilter)]];
    case "==":
    case "!=":
    case "<":
    case "<=":
    case ">":
    case ">=": {
      const key = rest[0];
      if (typeof key !== "string") return filter; // already an expression
      if (key === "$type") return [op, ["geometry-type"], rest[1]];
      if (key === "$id") return [op, ["id"], rest[1]];
      return [op, ["get", key], rest[1]];
    }
    case "in": {
      const key = rest[0];
      // Legacy: ["in", key, v1, v2, ...] with bare literal values.
      // Expression: ["in", needle, haystack] — the haystack is an array.
      if (typeof key === "string" && rest.length > 1 && !Array.isArray(rest[1])) {
        const subject =
          key === "$type"
            ? ["geometry-type"]
            : key === "$id"
              ? ["id"]
              : ["get", key];
        return ["in", subject, ["literal", rest.slice(1)]];
      }
      return filter;
    }
    case "!in": {
      const key = rest[0];
      if (typeof key === "string") {
        return ["!", ["in", ["get", key], ["literal", rest.slice(1)]]];
      }
      return filter;
    }
    case "!has":
      return ["!", ["has", rest[0]]];
    default:
      // "has" has the same shape in both syntaxes; expressions pass through.
      return filter;
  }
}
