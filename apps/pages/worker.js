import { loadPyodide } from "./pyodide.mjs";
import createSolver from "./cp_sat_runtime_asyncify.js";

const folder = new URL("./", import.meta.url);

function solveProto(solver, model, parameters) {
  const buffers = [];
  function copy(value) {
    const bytes = value.toJs();
    const ptr = solver._malloc(bytes.byteLength);
    if (!ptr) throw new Error("No solver memory available");
    buffers.push(ptr);
    solver.HEAPU8.set(bytes, ptr);
    return [ptr, bytes.byteLength];
  }

  let result = 0;
  try {
    const length = solver._malloc(4);
    if (!length) throw new Error("No solver memory available");
    buffers.push(length);
    result = solver._solve_model(...copy(model), ...copy(parameters), length);
    const heap = solver.HEAPU8;
    const size = new DataView(heap.buffer).getUint32(length, true);
    if (!result || !size || result + size > heap.byteLength)
      throw new Error("Solver returned an invalid buffer");
    return new Uint8Array(heap.subarray(result, result + size));
  } finally {
    if (result) solver._free_buffer(result);
    for (const pointer of buffers) solver._free(pointer);
  }
}

async function start() {
  const [python, solver, bundle] = await Promise.all([
    loadPyodide({ indexURL: folder.href, packages: ["pydantic", "protobuf"] }),
    createSolver({ locateFile: (file) => new URL(file, folder).href }),
    fetch(new URL("planner.zip", folder)).then((response) => {
      if (!response.ok) throw new Error("Could not load planner data");
      return response.arrayBuffer();
    }),
  ]);
  python.registerJsModule("gradgraph_wasm", {
    solve_proto: (model, parameters) => solveProto(solver, model, parameters),
  });
  python.unpackArchive(bundle, "zip");
  const dispatch = python.runPython("from dispatch import dispatch\ndispatch");
  self.onmessage = ({ data }) => {
    try {
      self.postMessage(JSON.parse(dispatch(data.path, data.body)));
    } catch {
      self.postMessage({
        error: "The on-device planner could not complete this request.",
      });
    }
  };
  self.postMessage({ ready: true });
}

start().catch(() => {
  self.postMessage({ unavailable: true });
});
