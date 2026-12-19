import { useEffect, useState } from "react";
import { z } from "zod";
import { planInBrowser } from "./pages";

const errors = z.object({
  detail: z.array(
    z.object({
      loc: z.array(z.union([z.string(), z.number()])),
      msg: z.string(),
    }),
  ),
});
export function api<T>(
  path: string,
  data?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  return sendJson<T>(path, JSON.stringify(data), signal);
}

export async function sendJson<T>(
  path: string,
  body: string | undefined,
  signal?: AbortSignal,
): Promise<T> {
  if (import.meta.env.MODE === "pages")
    return planInBrowser<T>(path, body, signal);
  const response = await fetch((import.meta.env.DEV ? "/api" : "") + path, {
    signal,
    method: body === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json" },
    body,
  });
  if (!response.ok) {
    const result = errors.safeParse(
      await response.json().catch(() => undefined),
    );
    throw new Error(
      result.success
        ? result.data.detail
            .slice(0, 4)
            .map((e) => e.loc.slice(1).join(" ") + " " + e.msg)
            .join(". ")
        : "The planner could not complete that request. Check your inputs and try again.",
    );
  }
  return response.json();
}

type Query<T> =
  | { state: "loading" }
  | { state: "error"; message: string }
  | { state: "ready"; value: T };
export function useApi<T>(
  path: string,
  data?: unknown,
  enabled = true,
): Query<T> {
  const payload = JSON.stringify(data);
  const key = path + " " + payload;
  const [result, setResult] = useState<{ key: string; response: Query<T> }>();
  useEffect(() => {
    if (!enabled) return;
    const task = new AbortController();
    sendJson<T>(path, payload, task.signal)
      .then((value) => {
        if (!task.signal.aborted)
          setResult({ key, response: { state: "ready", value } });
      })
      .catch((error) => {
        if (!task.signal.aborted)
          setResult({
            key,
            response: { state: "error", message: error.message },
          });
      });
    return () => task.abort();
  }, [path, payload, key, enabled]);
  return result?.key === key ? result.response : { state: "loading" };
}
