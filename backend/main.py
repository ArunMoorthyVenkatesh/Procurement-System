# main.py
from fastapi import FastAPI, Response
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
import os

load_dotenv()

APP_NAME = os.getenv("APP_NAME", "HydroLeap / ProcureFlow API")

app = FastAPI(title=APP_NAME)

# ----- CORS -----
# Use BACKEND_CORS_ORIGINS="http://localhost:3000,https://your.domain"
cors_origins_env = os.getenv("BACKEND_CORS_ORIGINS", "*")
if cors_origins_env.strip() == "*" or not cors_origins_env.strip():
    allow_origins = ["*"]
else:
    allow_origins = [o.strip() for o in cors_origins_env.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ----- Static uploads (safe mounts) -----
BASE_DIR = os.path.abspath(os.path.dirname(__file__))  # backend/app/...
PROJECT_ROOT = os.path.abspath(os.path.join(BASE_DIR, ".."))  # backend/

def abs_path(*parts):
    return os.path.abspath(os.path.join(PROJECT_ROOT, *parts))

UPLOAD_PR_DIR = abs_path("uploads", "pr")
UPLOAD_MR_DIR = abs_path("uploads", "mr")

# Optionally create folders so mount doesn't fail
os.makedirs(UPLOAD_PR_DIR, exist_ok=True)
os.makedirs(UPLOAD_MR_DIR, exist_ok=True)

app.mount("/static/pr", StaticFiles(directory=UPLOAD_PR_DIR), name="pr_static")
app.mount("/static/mr", StaticFiles(directory=UPLOAD_MR_DIR), name="mr_static")

# ----- Routers -----
try:
    from app.routes import auth
except ImportError as e:
    print("Auth route file not found or import error:", e)
    auth = None

try:
    from app.routes import protected
except ImportError as e:
    print("Protected route file not found or import error:", e)
    protected = None

try:
    from app.routes import pr
except ImportError as e:
    print("PR route file not found or import error:", e)
    pr = None

try:
    from app.routes import mr
except ImportError as e:
    print("MR route file not found or import error:", e)
    mr = None

if auth:
    app.include_router(auth.router, prefix="/api/auth", tags=["Auth"])
if protected:
    app.include_router(protected.router, prefix="/api", tags=["Protected"])
if pr:
    app.include_router(pr.router, prefix="/api", tags=["PR"])
if mr:
    app.include_router(mr.router, prefix="/api", tags=["MR"])

# ----- Health / Test -----
@app.get("/test")
async def test():
    return {"message": "Backend environment is set up correctly!"}

@app.get("/healthz")
async def healthz():
    return {"status": "ok"}

@app.get("/favicon.ico")
async def favicon():
    favicon_path = abs_path("static", "favicon.ico")
    if os.path.exists(favicon_path):
        return FileResponse(favicon_path)
    return Response(status_code=204)

# ----- Local run (env-configurable host/port) -----
if __name__ == "__main__":
    import uvicorn
    host = os.getenv("BACKEND_HOST", "0.0.0.0")
    port = int(os.getenv("BACKEND_PORT", "8888"))
    reload_flag = os.getenv("BACKEND_RELOAD", "false").lower() == "true"
    uvicorn.run("main:app", host=host, port=port, reload=reload_flag)
