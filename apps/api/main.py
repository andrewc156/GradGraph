from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from packages.planner.sample import SampleRequest, SampleResult, solve_sample


class SamplePlan(SampleRequest):
    kind: Literal["sample"]


app = FastAPI(title="GradGraph", version="1.0.0")


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, error: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"detail": [{"loc": list(e["loc"]), "msg": e["msg"]} for e in error.errors()]},
    )


@app.post("/plans")
def plans(request: SamplePlan) -> SampleResult:
    return solve_sample(request)


web = Path(__file__).resolve().parents[1] / "web" / "dist"
if web.is_dir():
    app.mount("/", StaticFiles(directory=web, html=True), name="app")
