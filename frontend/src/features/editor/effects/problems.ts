import type { Draft, FieldProblem } from "../../../api/client";
import { isObject } from "../../effects/model";

/** A path into a format-2 record's feature (`data.homebrew.features.<index>…`): the record lists the features by level. */
const RECORD_FEATURE = /^data\.homebrew\.features\.(\d+)(\..*)?$/;

const featuresOf = (draft: Draft): unknown[] => (Array.isArray(draft.features) ? draft.features : []);

/**
 * The publish's problems at the draft's paths: a problem the contract names at a record feature
 * (`data.homebrew.features.<k>…`, the features by level) goes to the draft's feature it was built from
 * (`features.<i>…`), so the feature's own fields show it. The server already does this for the features' effects; the
 * other problems of a feature may still come at the record's path.
 */
export function inDraftPaths(problems: FieldProblem[], draft: Draft): FieldProblem[] {
  const features = featuresOf(draft);
  const level = (index: number) => {
    const feature = features[index];
    return isObject(feature) && typeof feature.level === "number" ? feature.level : 0;
  };
  // The builder sorts the features by level (a stable sort): record index → draft index.
  const order = features.map((_, index) => index).sort((a, b) => level(a) - level(b));
  return problems.map((problem) => {
    const match = RECORD_FEATURE.exec(problem.path);
    if (!match || Number(match[1]) >= order.length) return problem;
    return { ...problem, path: `features.${order[Number(match[1])]}${match[2] ?? ""}` };
  });
}

/** Whether a feature's effects block shows a problem at `path` (`features.<i>.effects…`): the feature is there and has
 * a block. */
export function shownInFeatures(draft: Draft, path: string): boolean {
  const match = /^features\.(\d+)\.effects(\.|$)/.exec(path);
  if (!match) return false;
  const feature = featuresOf(draft)[Number(match[1])];
  return isObject(feature) && isObject(feature.effects);
}
