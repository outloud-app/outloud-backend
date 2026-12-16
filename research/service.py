"""Single-node desktop API with one scheduler and no development endpoints."""
import asyncio
from contextlib import asynccontextmanager
import json
import os
import time
from fastapi import FastAPI, HTTPException, Response

import app
import schedules


async def worker(state):
    while True:
        await asyncio.sleep(30)
        try:
            await asyncio.to_thread(schedules.tick)
            state.last_tick = time.monotonic()
        except Exception as error:
            print(json.dumps(dict(event="tick_failed", error=type(error).__name__)), flush=True)


@asynccontextmanager
async def lifespan(api):
    if any(os.getenv(key) == "1" for key in ("OUTLOUD_LOCAL_TESTING", "OUTLOUD_TEST_LICENSING",
                                             "OUTLOUD_LOCAL_DESKTOP", "OUTLOUD_LIVE_SEARCH")):
        raise RuntimeError("Development access disabled")
    if not os.getenv("OUTLOUD_LICENSE_AUTHORITY","").startswith("https://"):
        raise RuntimeError("Configure the HTTPS licensing service")
    if schedules.enabled() and not os.getenv("OUTLOUD_RESEARCH_SERVICE_SECRET"):
        raise RuntimeError("Missing scheduler authority")
    with app.connect() as db:
        db.execute("PRAGMA journal_mode=WAL")
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise RuntimeError("Storage integrity check failed")
    await asyncio.to_thread(schedules.tick)
    api.state.last_tick = time.monotonic()
    task = asyncio.create_task(worker(api.state))
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


api = FastAPI(lifespan=lifespan, openapi_url=None, docs_url=None, redoc_url=None)


@api.get("/health")
def ready():
    if time.monotonic()-api.state.last_tick > 120:
        raise HTTPException(503, "Worker unavailable")
    return {"ok": True}


@api.middleware("http")
async def log_status(request, call_next):
    started = time.monotonic()
    status = 500
    try:
        if request.headers.get("origin"):
            return Response(status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        status = response.status_code
        return response
    finally:
        print(json.dumps(dict(event="request", status=status, ms=int(1000*(time.monotonic()-started)))),
              flush=True)


api.router.routes.extend(route for route in app.app.routes if route.path.startswith('/desktop/'))
