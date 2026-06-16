import csv
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import List

import pandas as pd

from config import DATA_DIR, LOGS_DIR


def setup_logging(debug: bool = False) -> logging.Logger:
    level = logging.DEBUG if debug else logging.INFO
    log_file = LOGS_DIR / f"scraper_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_file, encoding="utf-8"),
        ],
    )
    return logging.getLogger("bradesco_scraper")


def garantir_pastas():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)


def salvar_csv(registros: List[dict], caminho: Path) -> Path:
    if not registros:
        raise ValueError("Nenhum registro para salvar.")

    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)

    df = pd.DataFrame(registros)
    df.to_csv(caminho, index=False, encoding="utf-8-sig")
    return caminho


def salvar_screenshot(page, nome: str = "screenshot") -> Path:
    caminho = DATA_DIR / f"{nome}_{datetime.now().strftime('%H%M%S')}.png"
    page.screenshot(path=str(caminho), full_page=True)
    return caminho


def salvar_html(page, nome: str = "debug_result_page") -> Path:
    caminho = DATA_DIR / f"{nome}.html"
    caminho.write_text(page.content(), encoding="utf-8")
    return caminho


def gerar_nome_csv(filtros_desc: str) -> Path:
    sanitizado = (
        filtros_desc.replace(" ", "_")
        .replace("|", "")
        .replace("=", "-")
        .replace("/", "-")
        .strip("_")
    )
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return DATA_DIR / f"rede_credenciada_{sanitizado}_{timestamp}.csv"
