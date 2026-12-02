"""Configuração dos logs do ETL.

Os logs aparecem no terminal e também ficam salvos em logs/etl.log,
para poder consultar depois o que aconteceu em cada execução.
"""

import logging
from pathlib import Path


def configurar_logs() -> logging.Logger:
    Path("logs").mkdir(exist_ok=True)
    formato = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
    logging.basicConfig(
        level=logging.INFO,
        format=formato,
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[
            logging.StreamHandler(),                                  # terminal
            logging.FileHandler("logs/etl.log", encoding="utf-8"),    # arquivo
        ],
        force=True,
    )
    return logging.getLogger("etl")
