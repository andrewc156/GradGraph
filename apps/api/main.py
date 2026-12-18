from functools import cache
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles

from packages.planner.alternatives import ComparedPlans, ScenarioComparison, compare_plans
from packages.planner.archive import PlanFile, Restored, restore
from packages.planner.audit import AuditRequest, AuditResult, audit
from packages.planner.catalog import YEARS, Edition, catalog
from packages.planner.comparison import CatalogComparison, ComparisonResult, compare_catalogs
from packages.planner.course_pages import PageDirectory
from packages.planner.directory import CreditDirectory, credit_directory
from packages.planner.enrollment import Rulebook, rulebook
from packages.planner.explain import ExplainRequest, Explanation, explain
from packages.planner.gpa import GpaRequest, GpaResult, compute_gpa
from packages.planner.import_limits import PLAN_FILE_BYTES, REQUEST_BYTES, decode_json
from packages.planner.library import CatalogSummary, library
from packages.planner.offerings import ImportRequest, import_sections
from packages.planner.outcome import PlanResult
from packages.planner.sample import SampleRequest, SampleResult, solve_sample
from packages.planner.scenario import PlanRequest
from packages.planner.schedule import SectionSnapshot
from packages.planner.semester import CreditComparison, compare_credits
from packages.planner.solve import solve_plan


class PlannerRequest(Request):
    async def json(self):
        raw = await self.body()
        try:
            return decode_json(raw)
        except ValueError as exc:
            raise HTTPException(422, detail=[{"loc": ["body"], "msg": str(exc)}]) from exc


class PlannerRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def parse(request: Request):
            return await handler(PlannerRequest(request.scope, request.receive))

        return parse


class SamplePlan(SampleRequest):
    kind: Literal["sample"]


app = FastAPI(title="GradGraph", version="1.0.0", docs_url=None, redoc_url=None)
api = APIRouter(max_body_size=REQUEST_BYTES, route_class=PlannerRoute)


@app.middleware("http")
async def local_session(request: Request, call_next):
    length = request.headers.get("content-length", "0")
    media = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if not length.isdecimal() or len(length) > 20:
        response = JSONResponse(status_code=400, content={"detail": "Invalid request length"})
    elif request.method == "POST" and media != "application/json":
        response = JSONResponse(status_code=415, content={"detail": "Send JSON"})
    else:
        response = await call_next(request)
    if request.method != "GET":
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; connect-src 'self'; script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data:; "
        "object-src 'none'; base-uri 'none'; form-action 'self'"
    )
    return response


@cache
def public_fields() -> set[str]:
    schemas = app.openapi()["components"]["schemas"].values()
    return {"body"} | {name for schema in schemas for name in schema.get("properties", {})}


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, error: RequestValidationError):
    fields = public_fields()
    messages = []
    for issue in error.errors()[:20]:
        # Unknown properties and arbitrary mapping keys can contain private text.
        path = [k for k in issue["loc"] if isinstance(k, int) or k in fields]
        messages.append({"loc": path, "msg": issue["msg"]})
    return JSONResponse(status_code=422, content={"detail": messages})


@app.exception_handler(ValueError)
async def domain_error(_: Request, error: ValueError):
    return JSONResponse(
        status_code=422, content={"detail": [{"loc": ["request"], "msg": str(error)}]}
    )


@api.get("/catalogs")
def catalogs() -> list[CatalogSummary]:
    return library()


@api.get("/catalogs/{year}")
def edition(year: str) -> Edition:
    try:
        return catalog(year)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(404, "Catalog unavailable") from exc


@api.get("/catalogs/{year}/credit-checks")
def credit_checks(year: str) -> CreditComparison:
    if year not in YEARS:
        raise HTTPException(404, "Unknown catalog edition")
    try:
        return compare_credits(year)
    except (ValueError, OSError) as exc:
        raise HTTPException(503, "Credit comparison unavailable") from exc


@api.get("/course-credits/{year}")
def course_credits(year: str) -> CreditDirectory | PageDirectory | None:
    if year not in YEARS:
        raise HTTPException(404, "Unknown catalog edition")
    return credit_directory(year)


@api.post("/restore", max_body_size=PLAN_FILE_BYTES)
def reload_file(request: PlanFile) -> Restored:
    return restore(request)


@api.post("/audit")
def evaluate(request: AuditRequest) -> AuditResult:
    return audit(request)


@api.post("/compare")
def compare(request: CatalogComparison | ScenarioComparison) -> ComparisonResult | ComparedPlans:
    if isinstance(request, ScenarioComparison):
        return compare_plans(request)
    return compare_catalogs(request)


@api.post("/explain")
def explanation(request: ExplainRequest) -> Explanation:
    return explain(request)


@api.post("/gpa")
def grades(request: GpaRequest) -> GpaResult:
    return compute_gpa(request)


@api.post("/plans")
def plans(request: SamplePlan | PlanRequest) -> SampleResult | PlanResult:
    if isinstance(request, SamplePlan):
        return solve_sample(request)
    return solve_plan(request)


@api.get("/registration")
def enrollment_rules() -> Rulebook:
    return rulebook()


@api.post("/sections/import")
def sections(request: ImportRequest) -> SectionSnapshot:
    return import_sections(request)


app.include_router(api)
web = Path(__file__).resolve().parents[1] / "web" / "dist"
if web.is_dir():
    app.mount("/", StaticFiles(directory=web, html=True), name="app")
