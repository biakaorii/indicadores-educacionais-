import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("api")

CODIGOS = {400: "requisicao_invalida", 404: "nao_encontrado", 405: "metodo_nao_permitido",
           422: "parametro_invalido", 500: "erro_interno",
           503: "servico_indisponivel"}


def _resposta(status: int, mensagem: str, detalhes=None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"erro": {"status": status, "codigo": CODIGOS.get(status, "erro"),
                          "mensagem": mensagem, "detalhes": detalhes}},
    )


def registrar_tratadores(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def erro_http(request: Request, exc: StarletteHTTPException):
        return _resposta(exc.status_code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def erro_validacao(request: Request, exc: RequestValidationError):
        detalhes = [
            {"campo": ".".join(str(p) for p in e["loc"][1:]) or str(e["loc"][0]), "erro": e["msg"]}
            for e in exc.errors()
        ]
        return _resposta(422, "Parâmetros inválidos na requisição", detalhes)

    @app.exception_handler(Exception)
    async def erro_inesperado(request: Request, exc: Exception):
        log.exception("erro inesperado em %s", request.url.path)
        return _resposta(500, "Erro interno no servidor")
