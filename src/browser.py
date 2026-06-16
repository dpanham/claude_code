import logging
from pathlib import Path
from typing import Optional

from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

from config import AUTH_STATE_PATH, DEFAULT_VIEWPORT, NAVIGATION_TIMEOUT, USER_AGENT

logger = logging.getLogger("bradesco_scraper")


def criar_browser(
    playwright: Playwright,
    headless: bool = True,
    slow_mo: int = 0,
) -> Browser:
    return playwright.chromium.launch(
        headless=headless,
        slow_mo=slow_mo,
        args=["--disable-blink-features=AutomationControlled"],
    )


def criar_context_novo(browser: Browser) -> BrowserContext:
    """Contexto limpo para setup_auth — sem sessão salva."""
    return browser.new_context(
        viewport=DEFAULT_VIEWPORT,
        user_agent=USER_AGENT,
        locale="pt-BR",
        timezone_id="America/Sao_Paulo",
    )


def criar_context_autenticado(
    browser: Browser,
    auth_state: Optional[Path] = None,
) -> BrowserContext:
    """Contexto carregando sessão salva em auth_state.json."""
    auth_path = auth_state or AUTH_STATE_PATH

    if not Path(auth_path).exists():
        raise FileNotFoundError(
            f"Arquivo de sessão não encontrado: {auth_path}\n"
            "Execute primeiro: python setup_auth.py"
        )

    logger.debug(f"Carregando sessão de: {auth_path}")
    return browser.new_context(
        storage_state=str(auth_path),
        viewport=DEFAULT_VIEWPORT,
        user_agent=USER_AGENT,
        locale="pt-BR",
        timezone_id="America/Sao_Paulo",
    )


def nova_page(context: BrowserContext, timeout: int = NAVIGATION_TIMEOUT) -> Page:
    page = context.new_page()
    page.set_default_navigation_timeout(timeout)
    page.set_default_timeout(timeout)
    return page


class BrowserSession:
    """Gerenciador de contexto para abrir/fechar browser com segurança."""

    def __init__(
        self,
        headless: bool = True,
        slow_mo: int = 0,
        autenticado: bool = True,
        auth_state: Optional[Path] = None,
    ):
        self.headless = headless
        self.slow_mo = slow_mo
        self.autenticado = autenticado
        self.auth_state = auth_state
        self._playwright = None
        self._browser = None
        self._context = None
        self.page: Optional[Page] = None

    def __enter__(self) -> "BrowserSession":
        self._playwright = sync_playwright().start()
        self._browser = criar_browser(
            self._playwright, headless=self.headless, slow_mo=self.slow_mo
        )
        if self.autenticado:
            self._context = criar_context_autenticado(self._browser, self.auth_state)
        else:
            self._context = criar_context_novo(self._browser)
        self.page = nova_page(self._context)
        return self

    def __exit__(self, *args):
        try:
            if self._context:
                self._context.close()
            if self._browser:
                self._browser.close()
        finally:
            if self._playwright:
                self._playwright.stop()
