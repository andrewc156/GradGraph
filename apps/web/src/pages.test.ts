import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { closePlanner, planInBrowser } from "./pages";

const workers: TestWorker[] = [];

class TestWorker {
  onmessage!: (event: { data: object }) => void;
  postMessage = vi.fn();
  terminate = vi.fn();
  constructor(readonly url: URL) {
    workers.push(this);
  }
  send(data: object) {
    this.onmessage({ data });
  }
}

beforeEach(() => {
  vi.stubEnv("VITE_ENGINE", "engine-test");
  vi.stubGlobal("Worker", TestWorker);
  vi.stubGlobal("window", globalThis);
  vi.stubGlobal("document", { baseURI: "https://example.org/GradGraph/" });
  vi.stubGlobal("fetch", vi.fn());
});

afterEach(() => {
  closePlanner();
  expect(fetch).not.toHaveBeenCalled();
  workers.length = 0;
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

test("serializes concurrent requests and preserves the original JSON for validation", async () => {
  const body = '{"inputs":1,"inputs":2}';
  const file = planInBrowser("/restore", body);
  const audit = planInBrowser("/audit", "{}");
  const [engine] = workers;
  expect(workers).toHaveLength(1);
  expect(engine.url.href).toBe(
    "https://example.org/GradGraph/engine-test/worker.js",
  );
  expect(engine.postMessage).not.toHaveBeenCalled();
  engine.send({ ready: true });
  expect(engine.postMessage).toHaveBeenCalledExactlyOnceWith({
    path: "/restore",
    body,
  });
  engine.send({ error: "Duplicate JSON field." });
  await expect(file).rejects.toThrow("Duplicate JSON field.");
  expect(engine.postMessage).toHaveBeenLastCalledWith({
    path: "/audit",
    body: "{}",
  });
  engine.send({ value: { applied: 0 } });
  await expect(audit).resolves.toEqual({ applied: 0 });
});

test("a canceled queue entry never reaches the solver", async () => {
  const controller = new AbortController();
  const canceled = planInBrowser("/gpa", "old", controller.signal);
  controller.abort();
  const fresh = planInBrowser("/gpa", "fresh");
  workers[0].send({ ready: true });
  expect(workers[0].postMessage).toHaveBeenCalledExactlyOnceWith({
    path: "/gpa",
    body: "fresh",
  });
  workers[0].send({ value: 3 });
  await expect(canceled).rejects.toMatchObject({ name: "AbortError" });
  await expect(fresh).resolves.toBe(3);
});

test.each(["/plans", "/restore"])(
  "canceling %s starts the next request in a new worker and ignores a late reply",
  async (path) => {
    const controller = new AbortController();
    const old = planInBrowser(path, "old", controller.signal);
    workers[0].send({ ready: true });
    const current = planInBrowser("/plans", "changed");
    controller.abort();
    await expect(old).rejects.toMatchObject({ name: "AbortError" });
    expect(workers[0].terminate).toHaveBeenCalledOnce();
    workers[1].send({ ready: true });
    workers[0].send({ value: "stale" });
    workers[1].send({ value: "checked" });
    await expect(current).resolves.toBe("checked");
  },
);

test("clearing stops active work and drops pending private inputs", async () => {
  const active = planInBrowser("/audit", "record");
  workers[0].send({ ready: true });
  const queued = planInBrowser("/gpa", "record");
  closePlanner();
  expect(workers[0].terminate).toHaveBeenCalledOnce();
  expect(workers[0].postMessage).toHaveBeenCalledTimes(1);
  await expect(active).rejects.toMatchObject({ name: "AbortError" });
  await expect(queued).rejects.toMatchObject({ name: "AbortError" });
});

test.each(["timeout", "unavailable"])(
  "recovers after %s without a server fallback",
  async (mode) => {
    vi.useFakeTimers();
    const waiting = [
      planInBrowser("/catalogs"),
      planInBrowser("/audit", "record"),
    ];
    if (mode === "timeout") vi.runAllTimers();
    else workers[0].send({ unavailable: true });
    for (const request of waiting)
      await expect(request).rejects.toThrow("could not load");
    expect(workers[0].terminate).toHaveBeenCalledOnce();
    const retry = planInBrowser("/catalogs");
    workers[1].send({ ready: true });
    workers[1].send({ value: ["2026-2027"] });
    await expect(retry).resolves.toEqual(["2026-2027"]);
  },
);
