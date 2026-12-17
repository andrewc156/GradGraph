from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from packages.planner.audit import AuditRequest, AuditResult, audit
from packages.planner.catalog import Edition, catalog
from packages.planner.comparison import CatalogComparison, ComparisonResult, compare_catalogs
from packages.planner.gpa import GpaRequest, GpaResult, compute_gpa
from packages.planner.library import CatalogSummary, library
from packages.planner.sample import SampleRequest, SampleResult, solve_sample


class SamplePlan(SampleRequest):
    kind: Literal["sample"]


app = FastAPI(title="GradGraph", version="1.0.0")


@app.middleware("http")
async def local_session(request: Request, call_next):
    if request.method == "POST":
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return JSONResponse(status_code=415, content={"detail": "Send JSON"})
        if int(request.headers.get("content-length", "0")) > 2_000_000:
            return JSONResponse(status_code=413, content={"detail": "Request too large"})
    response = await call_next(request)
    if request.method != "GET":
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, error: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"detail": [{"loc": list(e["loc"]), "msg": e["msg"]} for e in error.errors()]},
    )


@app.exception_handler(ValueError)
async def domain_error(_: Request, error: ValueError):
    return JSONResponse(
        status_code=422, content={"detail": [{"loc": ["request"], "msg": str(error)}]}
    )


@app.get("/catalogs")
def catalogs() -> list[CatalogSummary]:
    return library()


@app.get("/catalogs/{year}")
def edition(year: str) -> Edition:
    try:
        return catalog(year)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(404, "Catalog unavailable") from exc


@app.post("/audit")
def evaluate(request: AuditRequest) -> AuditResult:
    return audit(request)


@app.post("/compare")
def compare(request: CatalogComparison) -> ComparisonResult:
    return compare_catalogs(request)


@app.post("/gpa")
def grades(request: GpaRequest) -> GpaResult:
    return compute_gpa(request)


@app.post("/plans")
def plans(request: SamplePlan) -> SampleResult:
    return solve_sample(request)


web = Path(__file__).resolve().parents[1] / "web" / "dist"
if web.is_dir():
    app.mount("/", StaticFiles(directory=web, html=True), name="app")
