import { z } from "zod";
import { sendJson } from "./client";
import type { Inputs, Plan, Solution } from "./planModel";
import { profileSchema, type Schema } from "./profile";
import { settingsSchema } from "./settings";
import { timelineSchema, type Timeline } from "./timeline";

export const storageKey = "gradgraph.plan.v1";
export const maxBytes = 12_000_000;
type Experiment = Schema["Experiment"];
export type Saved = {
  inputs: Inputs;
  result?: Plan;
  timeline: Timeline;
  baseline?: Solution;
  experiments: Experiment[];
};

export function encode({
  inputs,
  result,
  timeline,
  baseline,
  experiments,
}: Saved) {
  const file = {
    format: "gradgraph.plan",
    revision: 1,
    inputs,
    timeline,
    baseline: baseline?.result.validated ? baseline : null,
    result: result?.validated ? result : null,
    experiments,
  } satisfies Schema["PlanFile"];
  const text = JSON.stringify(file);
  if (new Blob([text]).size > maxBytes)
    throw new Error(
      "Plan exceeds 12 MB. Reduce the imported schedule before saving.",
    );
  return text;
}

const envelope = z.object({
  format: z.literal("gradgraph.plan"),
  revision: z.literal(1),
  inputs: z.object({
    kind: z.literal("degree"),
    record: profileSchema,
    settings: settingsSchema,
  }),
  timeline: timelineSchema,
});
export function preview(text: string) {
  if (!text || new Blob([text]).size > maxBytes)
    throw new Error("Choose a GradGraph file up to 12 MB.");
  const parsed: unknown = JSON.parse(text);
  const result = envelope.safeParse(parsed);
  if (!result.success)
    throw new Error("Use an unmodified GradGraph plan file, revision 1.");
  return { text, info: result.data.inputs };
}

function readInputs(v: Schema["PlanRequest"]): Inputs {
  return {
    kind: "degree",
    record: profileSchema.parse(v.record),
    settings: settingsSchema.parse(v.settings),
    snapshot: v.snapshot ?? null,
  };
}

export async function readFile(text: string, signal: AbortSignal) {
  // The server needs the original JSON to detect duplicate fields.
  const restored = await sendJson<Schema["Restored"]>("/restore", text, signal);
  const f = restored.document;
  const loaded: Saved = {
    inputs: readInputs(f.inputs),
    timeline: timelineSchema.parse(f.timeline),
    result: f.result ?? undefined,
    baseline: f.baseline?.result?.validated
      ? { inputs: readInputs(f.baseline.inputs), result: f.baseline.result }
      : undefined,
    experiments: f.experiments ?? [],
  };
  return { loaded, notices: restored.notices };
}
