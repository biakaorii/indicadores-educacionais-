import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.db import pool
from app.erros import registrar_tratadores
from app.rotas import router

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    pool.open()
    yield
    pool.close()


app = FastAPI(
    title="Indicadores Educacionais API",
    description=(
        "Indicadores de fluxo escolar (aprovação, reprovação, abandono e distorção idade-série) "
        "dos municípios brasileiros, com população do IBGE. Fontes: INEP e IBGE.\n\n"
        "Valores agregados usam a **mediana** entre municípios."
    ),
    version="1.0.0",
    lifespan=ciclo_de_vida,
)

origens = os.getenv("CORS_ORIGINS", "*").split(",")
app.add_middleware(CORSMiddleware, allow_origins=origens, allow_methods=["GET"], allow_headers=["*"])

registrar_tratadores(app)
app.include_router(router)


@app.get("/", include_in_schema=False)
def inicio():
    return RedirectResponse("/docs")
