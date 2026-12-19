import { useSyncExternalStore } from "react";

type Response = { value: unknown } | { error: string };
type Job = {
  path: string;
  body?: string;
  reply: (message: Response) => void;
  cancel: () => void;
};
type Sample = { request: object; result: unknown };

const waiting: Job[] = [];
let active: Job | undefined;
let worker: Worker | undefined;
let startup: number | undefined;
const subscribers = new Set<() => void>();

function subscribe(listener: () => void) {
  subscribers.add(listener);
  return () => subscribers.delete(listener);
}

export function useStartingPlanner() {
  return useSyncExternalStore(
    subscribe,
    () => startup !== undefined,
    () => false,
  );
}

function stopStarting() {
  window.clearTimeout(startup);
  startup = undefined;
  for (const listener of subscribers) listener();
}

function stopWorker() {
  worker?.terminate();
  worker = undefined;
  active = undefined;
  stopStarting();
}

export function closePlanner(error?: string) {
  const pending = waiting.splice(0);
  if (active) pending.unshift(active);
  stopWorker();
  for (const job of pending) {
    if (error) job.reply({ error });
    else job.cancel();
  }
}

function pump() {
  if (active || startup !== undefined || !waiting.length) return;
  if (worker) {
    active = waiting.shift()!;
    worker.postMessage({ path: active.path, body: active.body });
    return;
  }

  const unavailable =
    "The planner could not load. Check your connection and try again in a browser with WebAssembly enabled.";
  let engine: Worker;
  try {
    const url = new URL(
      import.meta.env.VITE_ENGINE + "/worker.js",
      document.baseURI,
    );
    engine = new Worker(url, { type: "module" });
  } catch {
    closePlanner(unavailable);
    return;
  }

  worker = engine;
  const fail = () => {
    if (engine === worker) closePlanner(unavailable);
  };
  startup = window.setTimeout(fail, 120000);
  for (const listener of subscribers) listener();
  engine.onerror = engine.onmessageerror = fail;
  engine.onmessage = ({
    data,
  }: MessageEvent<Response | { ready: true } | { unavailable: true }>) => {
    if (engine !== worker) return;
    if ("unavailable" in data) return fail();
    if ("ready" in data) stopStarting();
    else {
      active?.reply(data);
      active = undefined;
    }
    pump();
  };
}

function sample(body: string) {
  const samples: Sample[] = JSON.parse(import.meta.env.VITE_SAMPLES);
  if (body === '{"kind":"sample"}') return samples[0]?.result;
  return samples.find((s) => JSON.stringify(s.request) === body)?.result;
}

export async function planInBrowser<T>(
  path: string,
  body?: string,
  signal?: AbortSignal,
): Promise<T> {
  signal?.throwIfAborted();
  if (path === "/plans" && body?.startsWith('{"kind":"sample"')) {
    const checked = sample(body);
    if (checked) return checked as T;
  }

  return new Promise<T>((resolve, reject) => {
    const job: Job = {
      path,
      body,
      reply(message) {
        signal?.removeEventListener("abort", job.cancel);
        if ("error" in message) reject(new Error(message.error));
        else resolve(message.value as T);
      },
      cancel() {
        signal?.removeEventListener("abort", job.cancel);
        reject(new DOMException("Calculation canceled", "AbortError"));
        const index = waiting.indexOf(job);
        if (index >= 0) waiting.splice(index, 1);
        if (
          job === active &&
          ["/plans", "/compare", "/explain", "/restore"].includes(path)
        ) {
          stopWorker();
          pump();
        }
      },
    };
    signal?.addEventListener("abort", job.cancel, { once: true });
    waiting.push(job);
    pump();
  });
}
