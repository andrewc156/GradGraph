import { useEffect, useState } from "react";
import { api } from "./client";
import type { Inputs, LoadState, Plan, Solution } from "./planModel";

export function usePlan(inputs: Inputs, enabled: boolean) {
  const payload = JSON.stringify(inputs);
  const [generation, refresh] = useState(0);
  const key = generation + " " + payload;
  const [last, setLast] = useState<{ key: string; response: LoadState }>();
  const [baseline, setBaseline] = useState<Solution>();
  const [original, setOriginal] = useState(false);
  const [stopped, setStopped] = useState<string>();
  const response: LoadState =
    last?.key === key
      ? last.response
      : !enabled || stopped === key
        ? { state: "idle" }
        : { state: "loading" };
  const needed = enabled && last?.key !== key && stopped !== key;
  useEffect(() => {
    if (!needed) return;
    const task = new AbortController();
    const timer = window.setTimeout(() => {
      api<Plan>("/plans", JSON.parse(payload), task.signal)
        .then((value) => {
          if (!task.signal.aborted)
            setLast({ key, response: { state: "ready", value } });
        })
        .catch((err: unknown) => {
          if (!task.signal.aborted)
            setLast({
              key,
              response: {
                state: "error",
                message:
                  err instanceof Error
                    ? err.message
                    : "Review the settings and retry.",
              },
            });
        });
    }, 220);
    return () => {
      window.clearTimeout(timer);
      task.abort();
    };
  }, [key, payload, needed]);
  const result = response.state === "ready" ? response.value : undefined;
  function freeze() {
    setOriginal(false);
    if (result?.validated && !baseline) setBaseline({ inputs, result });
  }
  function reset() {
    setBaseline(undefined);
    setOriginal(false);
  }
  function load(solution?: Solution, previous?: Solution) {
    setBaseline(previous);
    setOriginal(false);
    setLast(
      solution
        ? {
            key: generation + " " + JSON.stringify(solution.inputs),
            response: { state: "ready", value: solution.result },
          }
        : undefined,
    );
    setStopped(undefined);
  }
  return {
    response,
    result,
    baseline,
    original: original && !!baseline,
    setOriginal,
    freeze,
    reset,
    load,
    retry: () => {
      refresh((x) => x + 1);
      setStopped(undefined);
    },
    cancel: () => setStopped(key),
  };
}
export type PlanState = ReturnType<typeof usePlan>;
