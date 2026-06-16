# Bradesco Saúde — Scraper da Rede Credenciada

Automação com Playwright para consultar a rede credenciada do Bradesco Saúde e salvar os resultados em CSV. O login é feito **manualmente uma única vez**; a sessão é reutilizada nas buscas seguintes.

---

## Objetivo

Montar uma base local com nomes e dados das clínicas e profissionais credenciados, como primeiro passo para enriquecimento e ranqueamento posterior com agente LLM.

---

## Pré-requisitos

- Python 3.11+
- Conta ativa no portal Bradesco Saúde (www.bradescosaude.com.br)

---

## Instalação

```bash
# 1. Clone e entre no diretório
git clone <url-do-repositorio>
cd bradesco-saude-scraper

# 2. Crie e ative o ambiente virtual
python -m venv .venv
source .venv/bin/activate       # macOS/Linux
# .venv\Scripts\activate        # Windows

# 3. Instale as dependências
pip install -r requirements.txt

# 4. Instale o browser do Playwright
playwright install chromium

# 5. Copie o arquivo de variáveis de ambiente (opcional)
cp .env.example .env
```

---

## Como salvar a sessão (primeira vez)

Execute o script de autenticação:

```bash
python setup_auth.py
```

O que acontece:
1. O Chrome abre em modo visível.
2. Você faz login manualmente com seu CPF e senha.
3. Completa qualquer verificação (SMS, token, etc.).
4. Quando estiver logado, volta ao terminal e pressiona **ENTER**.
5. A sessão é salva em `auth_state.json` (ignorado pelo Git).
6. O browser fecha.

> **Repita este passo** sempre que a sessão expirar. O script avisará quando isso acontecer.

---

## Como rodar a busca

```bash
# Busca básica
python scraper_rede.py --estado "São Paulo" --cidade "São Paulo" --especialidade "Dermatologia"

# Com bairro e tipo de estabelecimento
python scraper_rede.py \
  --estado "SP" \
  --cidade "São Paulo" \
  --especialidade "Cardiologia" \
  --bairro "Pinheiros" \
  --tipo "Clínica"

# Com arquivo de saída específico
python scraper_rede.py \
  --estado "SP" \
  --cidade "São Paulo" \
  --especialidade "Dermatologia" \
  --output "data/dermatologia_sp.csv"

# Modo debug (recomendado na primeira vez)
python scraper_rede.py \
  --estado "São Paulo" \
  --cidade "São Paulo" \
  --especialidade "Dermatologia" \
  --debug \
  --headless false
```

### Todos os argumentos

| Argumento        | Descrição                                     | Padrão       |
|------------------|-----------------------------------------------|--------------|
| `--estado`       | Estado (ex: "São Paulo" ou "SP")              | —            |
| `--cidade`       | Cidade                                        | —            |
| `--especialidade`| Especialidade médica                          | —            |
| `--bairro`       | Bairro (opcional)                             | —            |
| `--plano`        | Plano ou rede (opcional)                      | —            |
| `--tipo`         | Tipo de estabelecimento (ex: "Hospital")      | —            |
| `--output`       | Caminho do CSV de saída                       | auto em data/|
| `--headless`     | `true` ou `false`                             | `true`       |
| `--slowmo`       | Delay em ms entre ações (ex: 500)             | `0`          |
| `--debug`        | Ativa screenshots, HTML e logs detalhados     | desativado   |

---

## Modo debug

O modo `--debug` é essencial para diagnosticar problemas:

```bash
python scraper_rede.py --estado SP --cidade "São Paulo" --especialidade "Dermatologia" \
  --debug --headless false
```

Gera em `data/`:
- `antes_da_busca_HHMMSS.png` — screenshot antes de preencher os filtros
- `depois_da_busca_HHMMSS.png` — screenshot após clicar em buscar
- `debug_result_page.html` — HTML completo da página de resultados

Use o HTML para inspecionar a estrutura e descobrir os seletores CSS corretos.

---

## Como ajustar seletores

A página da Bradesco Saúde pode mudar ou ter componentes que os locators acessíveis do Playwright não detectam. Quando isso acontecer:

**1. Rode com debug e abra o HTML gerado:**

```bash
open data/debug_result_page.html   # macOS
# ou abra no navegador manualmente
```

**2. Use o DevTools do Chromium (F12) com `--headless false` para inspecionar:**
- O seletor do campo "Estado"
- O seletor do botão de buscar
- O seletor dos cards de resultado

**3. Atualize `config.py`:**

```python
# config.py > SELECTORS

SELECTORS = {
    "estado":           "select#selectEstado",          # ajuste aqui
    "cidade":           "select#selectCidade",           # ajuste aqui
    "especialidade":    "select#selectEspecialidade",    # ajuste aqui
    "botao_buscar":     "button.btn-buscar",             # ajuste aqui
    "resultados_container": "div.lista-prestadores",     # ajuste aqui
    "resultado_item":   "div.card-prestador",            # ajuste aqui
    # ...
}
```

**4. Se o formulário estiver em iframe**, a função `detect_iframe_with_search_form()` em `src/search.py` detecta automaticamente. Se não funcionar, adicione o seletor do iframe:

```python
# src/search.py > detect_iframe_with_search_form()
iframe_selectors = [
    "iframe#meuIframeEspecifico",   # adicione aqui
    ...
]
```

**5. Onde fica cada responsabilidade:**

| Arquivo           | O que ajustar                                     |
|-------------------|---------------------------------------------------|
| `config.py`       | URLs, seletores CSS, timeouts                     |
| `src/search.py`   | Lógica de preenchimento de filtros, detecção de iframe, clique no botão |
| `src/extract.py`  | Extração e parsing dos cards de resultado         |
| `src/auth.py`     | Hints de detecção da página de login              |

---

## Onde fica o CSV

Por padrão em `data/` com nome automático:

```
data/rede_credenciada_estado-SP_cidade-São_Paulo_especialidade-Dermatologia_20240615_143022.csv
```

Ou no caminho especificado com `--output`.

O CSV usa encoding `utf-8-sig` para abrir corretamente no Excel.

### Colunas do CSV

| Coluna              | Descrição                                  |
|---------------------|--------------------------------------------|
| `nome`              | Nome do prestador/clínica (se extraído)    |
| `tipo`              | Tipo (clínica, hospital, profissional...)  |
| `endereco`          | Endereço                                   |
| `bairro`            | Bairro                                     |
| `cidade`            | Cidade                                     |
| `estado`            | Estado                                     |
| `telefone`          | Telefone                                   |
| `especialidade`     | Especialidade                              |
| `plano_rede`        | Plano/rede                                 |
| `texto_bruto`       | Texto completo extraído do card            |
| `filtro_*`          | Filtros usados na busca                    |
| `data_coleta`       | Timestamp ISO da coleta                    |
| `url_origem`        | URL da página consultada                   |

---

## Cuidados de segurança

- `auth_state.json` contém cookies de sessão — **nunca versione** este arquivo.
- Não há CPF, senha ou token no código — o login é sempre manual.
- O projeto simula navegação legítima com sua própria conta.
- Não automatize o login com credenciais hardcoded.

---

## Limitações conhecidas

- A sessão expira após algum tempo. Rode `python setup_auth.py` novamente quando isso acontecer.
- Se a Bradesco mudar a estrutura HTML, os seletores precisam ser atualizados manualmente (veja a seção acima).
- Páginas com CAPTCHA ou verificação adicional requerem intervenção manual.
- Resultados paginados: o MVP extrai apenas a primeira página. Paginação pode ser adicionada em `src/search.py`.

---

## Estrutura do projeto

```
bradesco-saude-scraper/
├── README.md
├── requirements.txt
├── .gitignore
├── .env.example
├── setup_auth.py        # Salva a sessão autenticada
├── scraper_rede.py      # Script principal de busca
├── config.py            # URLs, seletores, timeouts
├── src/
│   ├── browser.py       # Criação do browser/context/page
│   ├── auth.py          # Validação de sessão
│   ├── search.py        # Preenchimento de filtros e busca
│   ├── extract.py       # Extração dos cards de resultado
│   ├── models.py        # Dataclasses SearchFilters e ProviderResult
│   └── utils.py         # CSV, screenshots, logs
├── data/                # CSVs, screenshots e HTMLs de debug (ignorados pelo Git)
└── logs/                # Logs de execução (ignorados pelo Git)
```

---

## Próximos passos

- [ ] Paginação automática de resultados
- [ ] Suporte a múltiplas especialidades em sequência
- [ ] Banco de dados SQLite para evitar duplicatas
- [ ] Agente LLM para enriquecer e ranquear os profissionais
- [ ] Busca de avaliações no Google / Doctoralia
- [ ] Exportação para Google Sheets
