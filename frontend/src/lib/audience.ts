import type { Audience } from "./types";

/** Who the conversation is for. Fixed once the first question is sent. */
export const AUDIENCES: { value: Audience; label: string; short: string }[] = [
  { value: null, label: "Chung", short: "Chung" },
  { value: "worker", label: "Người lao động", short: "Người lao động" },
  { value: "employer", label: "Doanh nghiệp / HR", short: "Doanh nghiệp" },
];

export function audienceLabel(a: Audience | undefined): string {
  return AUDIENCES.find((x) => x.value === (a ?? null))!.label;
}
