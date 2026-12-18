import { z } from "zod";
import { approvalSchema, duplicateProblem } from "./approvals";
import { attemptSchema } from "./recordTypes";
import current from "../../../fixtures/current.json";
import type { components } from "./api.generated";

export type Schema = components["schemas"];
export const branchSchema = z.enum(["general", "ai", "data", "cyber"]);
export const legislative = z.enum([
  "US history",
  "Georgia history",
  "US Constitution",
  "Georgia Constitution",
]);
export const termSchema = z.string().regex(/^(Spring|Summer|Fall) 20[0-9]{2}$/);
export const profileSchema = z
  .strictObject({
    year: z.string().regex(/^20\d\d-20\d\d$/),
    branch: branchSchema,
    as_of: termSchema,
    attempts: z.array(attemptSchema).max(300),
    legislative: z.array(legislative).max(4).default([]),
    approvals: z.array(approvalSchema).max(100).default([]),
    allocation_pins: z.record(z.string(), z.string()).default({}),
  })
  .superRefine((record, ctx) => {
    const message = duplicateProblem(record.approvals, record.attempts);
    if (message) ctx.addIssue({ code: "custom", path: ["approvals"], message });
  });
export type Profile = z.infer<typeof profileSchema>;
export const emptyProfile: Profile = profileSchema.parse({
  year: "2026-2027",
  branch: "general",
  as_of: "Spring 2027",
  attempts: [],
});
export const exampleProfile: Profile = profileSchema.parse(current);
export const seasons = ["Spring", "Summer", "Fall"];
export const calendar = Array.from(
  { length: 30 },
  (_, i) => seasons[(i + 2) % 3] + " " + (2026 + Math.floor((i + 2) / 3)),
);
