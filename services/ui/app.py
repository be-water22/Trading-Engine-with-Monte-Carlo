from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.staticfiles import StaticFiles

app = FastAPI(title="Trading UI")

# CORS (only if you plan to add proxy endpoints later; harmless to keep)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # restrict to 127.0.0.1:8004 later if needed
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve static SPA
app.mount("/", StaticFiles(directory="services/ui/static", html=True), name="static")