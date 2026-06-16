import logging
from pathlib import Path

from playwright.sync_api import Page

from config import AUTH_STATE_PATH, BRADESCO_SAUDE_URL

logger = logging.getLogger("bradesco_scraper")

# Fragmentos de URL que indicam inequivocamente uma tela de login
# IMPORTANTE: use padrões específicos — "auth" sozinho gera falso positivo
# em URLs como "beneficiariosaude" que contêm "auth" como substring
LOGIN_URL_HINTS = ["/login", "/entrar", "/autenticacao", "/signin", "/logout"]

# URLs que indicam que o usuário está no portal autenticado (não é login)
PORTAL_AUTENTICADO_HINTS = [
    "beneficiariosaude",
    "myportal",
    "wps/myportal",
    "buscaderede",
    "buscareferenciado",
    "sgsd-siteprestador",
]

# Textos que aparecem na página de login — mais específicos para não haver falso positivo
LOGIN_PAGE_HINTS = [
    "entrar com cpf",
    "faça seu login",
    "esqueci minha senha",
    "criar conta",
]


def sessao_existe(auth_path: Path = AUTH_STATE_PATH) -> bool:
    return Path(auth_path).exists()


def salvar_sessao(page: Page, auth_path: Path = AUTH_STATE_PATH) -> Path:
    auth_path = Path(auth_path)
    page.context.storage_state(path=str(auth_path))
    logger.info(f"Sessão salva em: {auth_path}")
    return auth_path


def detectar_login_na_pagina(page: Page) -> bool:
    """
    Retorna True se o usuário foi redirecionado para a tela de login.
    Retorna False se estiver em qualquer URL do portal autenticado.
    """
    url_atual = page.url.lower()

    # Se a URL indica portal autenticado, não é login
    if any(hint in url_atual for hint in PORTAL_AUTENTICADO_HINTS):
        return False

    # Verifica hints de URL de login
    if any(hint in url_atual for hint in LOGIN_URL_HINTS):
        return True

    # Verifica conteúdo da página
    try:
        conteudo = page.content().lower()
        if any(hint in conteudo for hint in LOGIN_PAGE_HINTS):
            return True
    except Exception:
        pass

    return False


def verificar_sessao_ativa(page: Page) -> bool:
    """
    Navega para o portal e verifica se a sessão está ativa.
    Retorna False se caiu na tela de login.
    """
    try:
        page.goto(BRADESCO_SAUDE_URL, wait_until="domcontentloaded", timeout=30_000)
    except Exception as e:
        logger.warning(f"Erro ao acessar portal: {e}")
        return False

    if detectar_login_na_pagina(page):
        logger.warning("Sessão expirada ou inválida — página de login detectada.")
        return False

    logger.info("Sessão ativa verificada.")
    return True
