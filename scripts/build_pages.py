"""Build a self-contained static site with the Python planner and WebAssembly CP-SAT."""

import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
from shutil import copyfile, copytree
from subprocess import run
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import networkx
import ortools
from ortools.sat import cp_model_pb2, sat_parameters_pb2

from packages.planner.sample import SampleRequest, solve_sample

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "apps/pages"
MODULES = PAGES / "node_modules"
PYODIDE = MODULES / "pyodide"
SOLVER = MODULES / "cp-sat-wasm"
CACHE = ROOT / ".cache/pages-wheels"


def version(package: Path) -> str:
    return json.loads((package / "package.json").read_bytes())["version"]


def download(name: str, url: str, sha256: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / name
    if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == sha256:
        return path
    with TemporaryDirectory(dir=CACHE) as folder:
        target = Path(folder) / name
        run(["curl", "-fsSL", "--retry", "3", "--max-time", "90", "-o", target, url], check=True)
        if hashlib.sha256(target.read_bytes()).hexdigest() != sha256:
            raise ValueError(f"Unexpected digest for {name}")
        target.replace(path)
    return path


def notices(folder: Path, python: str):
    for name, source, digest in [
        (
            "python",
            f"python/cpython/v{python}",
            "78b12c3a81360b357002334f0e70ea0e92eebf7a9b358805c03c48484945f3bb",
        ),
        (
            "pyodide",
            f"pyodide/pyodide/{version(PYODIDE)}",
            "1f256ecad192880510e84ad60474eab7589218784b9a50bc7ceee34c2b91f1d5",
        ),
    ]:
        license_file = download(
            f"{name}-LICENSE.txt", f"https://raw.githubusercontent.com/{source}/LICENSE", digest
        )
        copyfile(license_file, folder / license_file.name)
    copyfile(SOLVER / "LICENSE", folder / "cp-sat-wasm-LICENSE.txt")
    for name in ("networkx", "ortools"):
        package = importlib.metadata.distribution(name)
        (license_file,) = [f for f in package.files if f.name in {"LICENSE", "LICENSE.txt"}]
        copyfile(license_file.locate(), folder / f"{name}-LICENSE.txt")
    (folder / "SOURCES.txt").write_text(
        f"Pyodide (unmodified, MPL 2.0) https://github.com/pyodide/pyodide/tree/{version(PYODIDE)}\n"
        f"Python https://github.com/python/cpython/tree/v{python}\n"
        f"CP-SAT WebAssembly {version(SOLVER)} https://github.com/Axelwickm/or-tools-wasm\n"
        f"OR-Tools https://github.com/google/or-tools/tree/v{'.'.join(ortools.__version__.split('.')[:2])}\n"
        f"NetworkX https://github.com/networkx/networkx/tree/networkx-{networkx.__version__}\n"
        "Bundled Python packages include license information in their wheel files.\n"
    )


def runtime(folder: Path):
    for name in ("pyodide.mjs", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip"):
        copyfile(PYODIDE / name, folder / name)
    lock = json.loads((PYODIDE / "pyodide-lock.json").read_bytes())
    needed = {}
    pending = ["pydantic", "protobuf"]
    while pending:
        name = pending.pop().replace("_", "-")
        if name in needed:
            continue
        entry = lock["packages"][name]
        filename = entry["file_name"]
        url = f"https://cdn.jsdelivr.net/pyodide/v{version(PYODIDE)}/full/{filename}"
        path = download(filename, url, entry["sha256"])
        copyfile(path, folder / path.name)
        needed[name] = entry
        pending.extend(entry["depends"])
    (folder / "pyodide-lock.json").write_text(json.dumps({**lock, "packages": needed}))
    for suffix in ("wasm", "js"):
        name = f"cp_sat_runtime_asyncify.{suffix}"
        copyfile(SOLVER / "build/javascript/wasm" / name, folder / name)
    copyfile(PAGES / "worker.js", folder / "worker.js")
    notices(folder, lock["info"]["python"])


def sources():
    tracked = run(
        [
            "git",
            "ls-files",
            "-z",
            "--",
            "packages/planner/*.py",
            "data/*.json",
            "data/*.csv",
            "GradGraph_KSU_Catalogs.json",
            "fixtures/sample.json",
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    for name in tracked.stdout.decode().split("\0"):
        if name:
            path = ROOT / name
            if path.is_symlink():
                raise ValueError(f"Unexpected symlink: {name}")
            yield name, path.read_bytes()
    package = Path(networkx.__file__).parent
    for file in sorted(package.rglob("*.py")):
        if "tests" not in file.relative_to(package).parts and file.name != "conftest.py":
            yield file.relative_to(package.parent).as_posix(), file.read_bytes()
    for schema in (cp_model_pb2, sat_parameters_pb2):
        yield schema.DESCRIPTOR.name, schema.DESCRIPTOR.serialized_pb
    yield "ortools/sat/python/cp_model.py", (PAGES / "cp_model.py").read_bytes()
    yield "ortools/sat/__init__.py", (PAGES / "bindings.py").read_bytes()
    yield "dispatch.py", (PAGES / "dispatch.py").read_bytes()


def planner(folder: Path):
    with ZipFile(folder / "planner.zip", "w") as archive:
        for name, data in sources():
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
        revision = hashlib.sha256()
        for file in ("bindings.py", "cp_model.py", "worker.js"):
            revision.update((PAGES / file).read_bytes())
        solver = f"{ortools.__version__} schema · WebAssembly {version(SOLVER)} · {revision.hexdigest()[:12]}"
        archive.writestr(ZipInfo("ortools/__init__.py"), f"__version__ = {solver!r}\n")


def samples() -> str:
    results = []
    for pins in ({}, {"CS 3305": 1}):
        request = SampleRequest(pins=pins)
        response = solve_sample(request)
        if not response.validated or response.status != "optimal":
            raise ValueError("The sample needs a checked optimum")
        results.append(
            {"request": {"kind": "sample", **request.model_dump()}, "result": response.model_dump()}
        )
    if results[-1]["result"] != json.loads((ROOT / "fixtures/move.response.json").read_bytes()):
        raise ValueError("The published example differs from the tested result")
    return json.dumps(results, separators=(",", ":"))


def restrict_requests(index: Path):
    policy = (
        "default-src 'self'; connect-src 'self'; worker-src 'self'; "
        "script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; "
        "font-src 'self' data:; img-src 'self' data:; "
        "object-src 'none'; base-uri 'none'; form-action 'none'"
    )
    page = index.read_text()
    if page.count("<head>") != 1:
        raise ValueError("Expected a single HTML head")
    index.write_text(
        page.replace(
            "<head>",
            f"""<head>
    <meta name="referrer" content="no-referrer">
    <meta http-equiv="Content-Security-Policy" content="{policy}">""",
        )
    )


def build():
    site = PAGES / "dist"
    with TemporaryDirectory() as stage:
        folder = Path(stage)
        runtime(folder)
        planner(folder)
        digest = hashlib.sha256()
        for path in sorted(folder.iterdir()):
            digest.update(path.name.encode())
            digest.update(path.read_bytes())
        engine = "engine-" + digest.hexdigest()[:16]
        run(
            [
                "npm",
                "run",
                "build",
                "--",
                "--mode",
                "pages",
                "--base",
                "./",
                "--outDir",
                site,
                "--emptyOutDir",
            ],
            cwd=ROOT / "apps/web",
            env={**os.environ, "VITE_ENGINE": engine, "VITE_SAMPLES": samples()},
            check=True,
        )
        restrict_requests(site / "index.html")
        copytree(folder, site / engine)
    print(f"Built {site} with {engine}")


if __name__ == "__main__":
    build()
