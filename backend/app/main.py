import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import settings

os.makedirs(settings.data_dir, exist_ok=True)

app = FastAPI(
    title="VedaAI Backend",
    description=(
        "Upload a question paper and a student's handwritten answer sheet, "
        "extract the questions and answers, and map each question to the "
        "exact region of the answer sheet where it was answered."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/api/health", tags=["health"])
async def health():
    return {"status": "ok"}
