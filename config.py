import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent

# Arquivos de sessão e saída
AUTH_STATE_PATH = Path(os.getenv("AUTH_STATE_PATH", BASE_DIR / "auth_state.json"))
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"

# URLs do portal Bradesco Saúde
BRADESCO_SAUDE_URL = os.getenv("BRADESCO_SAUDE_URL", "https://www.bradescosaude.com.br")
BRADESCO_SEGUROS_URL = "https://www.bradescoseguros.com.br"

# Portal autenticado do beneficiário (requer sessão salva via setup_auth.py)
PORTAL_BENEFICIARIO_URL = "https://wwws.bradescosaude.com.br/wps/myportal/beneficiariosaude/"

# URL da busca de rede referenciada no portal autenticado do beneficiário
# O fragmento !ut/p/z1/... é dinâmico (IBM WebSphere Portal) — usar caminho base
REDE_REFERENCIADA_URL = (
    "https://wwws.bradescosaude.com.br/wps/myportal/beneficiariosaude/"
    "s/inicio/buscaderede/"
)

# NOTA: O SGSD (wwws.bradescoseguros.com.br/SGSD-SitePrestador) é o portal de LOGIN
# de prestadores de serviço (oficinas, reguladoras, etc.) — NÃO é a busca do beneficiário.
SGSD_PRESTADOR_URL = "https://wwws.bradescoseguros.com.br/SGSD-SitePrestador/index.do"

# Timeouts (em milissegundos)
DEFAULT_TIMEOUT = int(os.getenv("DEFAULT_TIMEOUT", "30000"))
NAVIGATION_TIMEOUT = 60_000
RESULTS_TIMEOUT = 45_000

# Configurações de browser padrão
DEFAULT_VIEWPORT = {"width": 1280, "height": 900}
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

# Seletores CSS de fallback para a página de busca
# Ajuste aqui quando a página mudar ou os seletores acessíveis não funcionarem
SELECTORS = {
    # Selects/inputs de filtro — tente por label antes de usar estes
    "estado": "select[name*='estado'], select[id*='estado'], select[id*='uf']",
    "cidade": "select[name*='cidade'], select[id*='cidade'], input[name*='cidade']",
    "especialidade": (
        "select[name*='especialidade'], select[id*='especialidade'], "
        "input[name*='especialidade']"
    ),
    "bairro": "select[name*='bairro'], select[id*='bairro'], input[name*='bairro']",
    "plano": "select[name*='plano'], select[id*='plano'], select[name*='rede']",
    "tipo_estabelecimento": (
        "select[name*='tipo'], select[id*='tipo'], "
        "select[name*='estabelecimento']"
    ),
    # Botão de busca
    "botao_buscar": (
        "button:has-text('Buscar'), button:has-text('Pesquisar'), "
        "button:has-text('Consultar'), button[type='submit']"
    ),
    # Contêiner de resultados
    "resultados_container": (
        ".resultado, .card-result, .provider-card, "
        ".lista-resultado, #resultados, .search-results"
    ),
    # Cards/linhas individuais de resultado
    "resultado_item": (
        ".resultado-item, .card-prestador, .provider-item, "
        "li.resultado, tr.resultado, .list-group-item"
    ),
}
