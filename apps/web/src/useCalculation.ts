import { useEffect, useRef, useState } from "react";
import { api } from "./client";

export function useCalculation<T>(path: string, scope: unknown) {
  const identity = JSON.stringify(scope);
  const current = useRef<AbortController | null>(null);
  const [last, setLast] = useState<{
    identity: string;
    state: "loading" | "error" | "ready";
    value?: T;
    message?: string;
  }>();
  useEffect(() => {
    setLast(undefined);
    return () => current.current?.abort();
  }, [identity]);
  function cancel() {
    current.current?.abort();
    setLast(undefined);
  }
  async function calculate(payload: unknown) {
    const controller = new AbortController();
    current.current?.abort();
    current.current = controller;
    setLast({ identity, state: "loading" });
    try {
      const value = await api<T>(path, payload, controller.signal);
      if (!controller.signal.aborted) {
        setLast({ identity, state: "ready", value });
        return value;
      }
    } catch (error) {
      if (!controller.signal.aborted)
        setLast({
          identity,
          state: "error",
          message:
            error instanceof Error
              ? error.message
              : "The calculation did not complete.",
        });
    }
  }
  return {
    calculate,
    cancel,
    last: last?.identity === identity ? last : undefined,
  };
}
