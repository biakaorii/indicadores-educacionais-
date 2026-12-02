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
            logging.StreamHandler(),
            logging.FileHandler("logs/etl.log", encoding="utf-8"),
        ],
        force=True,
    )
    return logging.getLogger("etl")
