"""FastAPI entry point for Greenhouse Insights."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.concurrency import run_in_threadpool

import analytics
from data_service import DataFileError, get_dataset_status, get_filter_metadata, load_data

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

APP_NAME = "Greenhouse Insights"
PAGE_CONTENT = {
    "about": {
        "title": "Explore the emissions picture",
        "description": "A clearer view of annual greenhouse gas emissions across countries, regional aggregates, industries and gas types.",
    },
    "planet-heater": {
        "title": "Who's heating the planet?",
        "description": "See where emissions are concentrated, how countries, regional aggregates and industries connect, and how their trajectories change over time.",
    },
    "carbon-chronicles": {
        "title": "Carbon chronicles: rise of CO₂",
        "description": "Follow carbon dioxide emissions over time and compare the scale and pace of change across countries, regional aggregates and industries.",
    },
    "greener-faster": {
        "title": "Greener, faster",
        "description": "Compare emissions trajectories to see where reductions are happening and where progress remains uneven.",
    },
}

app = FastAPI(title=APP_NAME, docs_url="/api/docs", redoc_url=None)
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


class FilterRequest(BaseModel):
    regions: list[str] = Field(default_factory=list, max_length=100)
    industries: list[str] = Field(default_factory=list, max_length=100)
    gas_types: list[str] = Field(default_factory=list, max_length=30)
    gas_type: str = Field(default="", max_length=100)


class InsightRequest(FilterRequest):
    page: Literal["planet-heater", "carbon-chronicles", "greener-faster"]


def render_page(request: Request, page: str):
    metadata = PAGE_CONTENT[page]
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "app_name": APP_NAME,
            "active_page": page,
            "page_title": metadata["title"],
            "page_description": metadata["description"],
        },
    )


@app.get("/", include_in_schema=False)
async def about_page(request: Request):
    return render_page(request, "about")


@app.get("/planet-heater", include_in_schema=False)
async def planet_heater_page(request: Request):
    return render_page(request, "planet-heater")


@app.get("/carbon-chronicles", include_in_schema=False)
async def carbon_chronicles_page(request: Request):
    return render_page(request, "carbon-chronicles")


@app.get("/greener-faster", include_in_schema=False)
async def greener_faster_page(request: Request):
    return render_page(request, "greener-faster")


@app.get("/health", tags=["system"])
async def health_check():
    status = get_dataset_status()
    return {"status": "ok", "dataset_ready": status["ready"]}


@app.get("/api/metadata", tags=["data"])
async def metadata():
    try:
        return {"ready": True, "dataset": get_dataset_status(), "filters": get_filter_metadata()}
    except DataFileError as exc:
        return {"ready": False, "message": str(exc), "dataset": {"ready": False}}


@app.post("/api/analytics/{page}", tags=["analytics"])
async def get_analytics(page: str, filters: FilterRequest):
    if page not in {"planet-heater", "carbon-chronicles", "greener-faster"}:
        raise HTTPException(status_code=404, detail="Analytics page not found.")
    try:
        frame = load_data()
    except DataFileError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if page == "planet-heater":
        result = analytics.planet_heater(frame, filters.regions, filters.industries, filters.gas_types)
    elif page == "carbon-chronicles":
        result = analytics.carbon_chronicles(frame, filters.regions, filters.industries)
    else:
        result = analytics.greener_faster(frame, filters.regions, filters.industries, filters.gas_type)
    return result


@app.post("/api/insights", tags=["analytics"])
async def generate_insights(payload: InsightRequest):
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="Policy Assistant is not configured. Add GEMINI_API_KEY to the environment to enable recommendations.",
        )

    try:
        frame = load_data()
        context = analytics.insight_context(
            frame,
            payload.page,
            payload.regions,
            payload.industries,
            payload.gas_types if payload.page != "greener-faster" else [payload.gas_type],
        )
    except DataFileError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    page_focus = {
        "planet-heater": "identify the largest country / regional and industry emissions contributions and practical ways to reduce them",
        "carbon-chronicles": "focus on carbon dioxide trends and feasible measures to reduce CO2 emissions",
        "greener-faster": "focus on the strongest and weakest emissions trajectories and practical ways to accelerate reductions",
    }[payload.page]
    prompt = (
        "You are an environmental policy analyst. Use the following filtered greenhouse gas emissions summary "
        "to produce exactly three practical, evidence-aware recommendations for climate leaders. "
        "Be specific about the selected countries / regional aggregates and industries, distinguish observed data from proposed actions, "
        "avoid claiming causation from descriptive data, and do not invent statistics. "
        "Use concise headings and a short explanation for each recommendation.\n\n"
        f"Analysis focus: {page_focus}.\n"
        f"Filtered data summary: {json.dumps(context, ensure_ascii=False, default=str)}"
    )

    try:
        from google import genai

        client = genai.Client(api_key=api_key)
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        response = await run_in_threadpool(client.models.generate_content, model=model, contents=prompt)
        text = getattr(response, "text", None)
        if not text:
            raise RuntimeError("The model returned an empty response.")
        return {"text": text, "model": model}
    except Exception as exc:  # Keep provider errors out of the browser response.
        raise HTTPException(
            status_code=502,
            detail="The Policy Assistant could not generate recommendations. Check the Gemini API configuration and try again.",
        ) from exc


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404:
        if request.url.path.startswith("/api/") or request.url.path.startswith("/health"):
            return JSONResponse(status_code=404, content={"detail": "Not found."})
        return templates.TemplateResponse(
            request=request,
            name="404.html",
            context={"app_name": APP_NAME, "requested_path": request.url.path},
            status_code=404,
        )
    if request.url.path.startswith("/api/"):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
