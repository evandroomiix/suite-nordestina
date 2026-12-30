import copy
import json
import os
import sys

try:
    from version import __version__, __default_repo__, __author__
except ImportError:
    __version__ = "v1.0.0"
    __default_repo__ = "evandroomiix/suite-nordestina"
    __author__ = "Evandro Magno"

def get_default_github_token():
    """Retorna a credencial corporativa padrão para leitura de releases em novos computadores."""
    base_paths = []
    if getattr(sys, '_MEIPASS', False):
        base_paths.append(sys._MEIPASS)
    base_paths.append(os.path.dirname(os.path.abspath(__file__)))

    for bp in base_paths:
        fpath = os.path.join(bp, "assets", "corporate_credentials.dat")
        if os.path.exists(fpath):
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    return f.read().strip()
            except Exception:
                pass
    return ""

DEFAULT_PROJECTS = [
    {
        "id": "producao",
        "name": "Levantamento Diário de Produção",
        "repo": "evandroomiix/levantamento-diario-producao",
        "description": "Controle e apontamento diário da produção operacional.",
        "category": "Operacional",
        "icon_emoji": "📋",
        "icon_image": "assets/icons/producao.png",
        "keywords": ["producao", "produção", "levantamento"],
        "installed_version": "v1.0.0",
        "fallback_exe": ""
    },
    {
        "id": "inventario",
        "name": "Dashboard de Inventário",
        "repo": "evandroomiix/dashboard-inventario",
        "description": "Monitoramento em tempo real de estoque, insumos e giros.",
        "category": "Logística",
        "icon_emoji": "📦",
        "icon_image": "assets/icons/inventario.png",
        "keywords": ["inventario", "inventário", "estoque"],
        "installed_version": "v1.0.0",
        "fallback_exe": ""
    },
    {
        "id": "financeiro",
        "name": "Dashboard Financeiro",
        "repo": "evandroomiix/dashboard-financeiro",
        "description": "Fluxo de caixa, DRE, conciliações e indicadores de custos.",
        "category": "Controladoria",
        "icon_emoji": "💰",
        "icon_image": "assets/icons/financeiro.png",
        "keywords": ["financeiro", "finanças", "caixa"],
        "installed_version": "v1.0.0",
        "fallback_exe": ""
    },
    {
        "id": "vendas",
        "name": "Dashboard de Vendas",
        "repo": "evandroomiix/dashboard-vendas",
        "description": "Metas, conversões, faturamento e desempenho comercial.",
        "category": "Comercial",
        "icon_emoji": "📈",
        "icon_image": "assets/icons/vendas.png",
        "keywords": ["vendas", "comercial", "faturamento"],
        "installed_version": "v1.0.0",
        "fallback_exe": ""
    },
    {
        "id": "cic",
        "name": "CIC Reformulado",
        "repo": "evandroomiix/cic-reformulado",
        "description": "Consulta de clientes antigos, títulos a receber/quitados e movimentos de pedidos.",
        "category": "Gestão",
        "icon_emoji": "🏢",
        "icon_image": "assets/icons/cic.png",
        "keywords": ["cic reformulado", "reformulado"],
        "installed_version": "v2.1.0",
        "fallback_exe": "D:\\Lojas Nordestina\\SISTEMAS E PROGRAMAS\\CIC\\CIC REFORMULADO\\dist\\CIC\\CIC.exe"
    },
    {
        "id": "mysoft",
        "name": "MYSOFT Reformulado",
        "repo": "evandroomiix/mysoft-reformulado",
        "description": "Sistema de consulta de cadastros de clientes antigos e histórico MYSOFT.",
        "category": "Legado",
        "icon_emoji": "💾",
        "icon_image": "assets/icons/mysoft.png",
        "keywords": ["mysoft", "antigos", "clientes antigos"],
        "installed_version": "v2.0.0",
        "fallback_exe": "D:\\PROGRAMACOES\\ICOMPANY\\MYSOFT_REFORMULADO\\dist\\Clientes Antigos.exe"
    },
    {
        "id": "etiquetas",
        "name": "Gerador de Etiquetas",
        "repo": "evandroomiix/gerador-etiquetas",
        "description": "Gerador de etiquetas promocionais com pré-visualização PDF e integração iCompany.",
        "category": "Operacional",
        "icon_emoji": "🏷️",
        "icon_image": "assets/icons/etiquetas.png",
        "keywords": ["etiquetas", "promocoes", "promoções", "gerador"],
        "installed_version": "v2.1.0",
        "fallback_exe": "D:\\PROGRAMACOES\\ICOMPANY\\GERADOR_ETIQUETAS_PROMOCIONAIS\\dist\\Gerador_Etiquetas.exe"
    },
    {
        "id": "notas",
        "name": "Capturador de Notas e DANFE",
        "repo": "evandroomiix/capturador-notas",
        "description": "Consulta de NF-e de fornecedores/clientes e emissão de DANFE no padrão SEFAZ.",
        "category": "Operacional",
        "icon_emoji": "📄",
        "icon_image": "assets/icons/danfe.png",
        "keywords": ["notas", "danfe", "compras", "nfe"],
        "installed_version": "v2.1.0",
        "fallback_exe": "D:\\PROGRAMACOES\\ICOMPANY\\CAPTURADOR_NOTAS_COMPRAS\\dist\\Capturador_Notas.exe"
    },
    {
        "id": "convites",
        "name": "Análise de Clientes e Convites",
        "repo": "evandroomiix/analise-clientes-convites",
        "description": "Análise de elegibilidade de clientes (iCompany + MySoft) e emissão de convites.",
        "category": "Comercial",
        "icon_emoji": "✉️",
        "icon_image": "assets/icons/clientes.png",
        "keywords": ["convites", "clientes", "mala direta", "campanha"],
        "installed_version": "v2.1.0",
        "fallback_exe": "D:\\PROGRAMACOES\\ANALISE_CLIENTES_CONVITES\\dist\\Analise_Clientes_Convites.exe"
    }
]

DEFAULT_CONFIG = {
    "creator": __author__,
    "launcher_version": __version__,
    "launcher_repo": __default_repo__,
    "view_mode": "cards",  # "cards" ou "table"
    "appearance_mode": "dark",  # "dark" ou "light"
    "admin_password": "admin",  # Senha padrão de administrador para configurações sensíveis
    "github_token": get_default_github_token(),
    "check_interval_minutes": 60,
    "minimize_to_tray": True,
    "projects": DEFAULT_PROJECTS
}

def get_config_path():
    """Retorna o caminho seguro do arquivo de configuração dentro de %LOCALAPPDATA%\\LojasNordestina\\Config."""
    local_app_data = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    config_dir = os.path.join(local_app_data, "LojasNordestina", "Config")
    os.makedirs(config_dir, exist_ok=True)
    new_path = os.path.join(config_dir, "config.json")

    # Migra configuração legada de %APPDATA%\EmpresaHubLauncher\config.json se existir
    if not os.path.exists(new_path):
        app_data = os.environ.get("APPDATA") or os.path.expanduser("~")
        legacy_path = os.path.join(app_data, "EmpresaHubLauncher", "config.json")
        if os.path.exists(legacy_path):
            try:
                import shutil
                shutil.copy2(legacy_path, new_path)
            except Exception:
                pass
    return new_path

def merge_projects(existing_projects, incoming_projects):
    """
    Mescla novos aplicativos na lista de projetos existente,
    preservando as versões instaladas e customizações locais.
    """
    projects_by_id = {p.get("id"): p for p in existing_projects if p.get("id")}
    
    for inc in incoming_projects:
        p_id = inc.get("id")
        if not p_id:
            continue
        if p_id not in projects_by_id:
            existing_projects.append(inc)
            projects_by_id[p_id] = inc
        else:
            # Atualiza metadados informativos (descrição, nome, repositório, keywords, fallback_exe) se estiverem vazios
            curr = projects_by_id[p_id]
            for key in ["name", "description", "category", "icon_emoji", "icon_image", "repo", "fallback_exe", "keywords"]:
                if not curr.get(key) and inc.get(key):
                    curr[key] = inc[key]
    return existing_projects

def load_config():
    """Carrega as configurações do arquivo JSON ou cria o padrão."""
    path = get_config_path()
    if not os.path.exists(path):
        fresh = copy.deepcopy(DEFAULT_CONFIG)
        save_config(fresh)
        return fresh
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        print(f"Erro ao ler configuração: {e}")
        return copy.deepcopy(DEFAULT_CONFIG)

    # Atualiza chaves ausentes com valores do default
    for k, v in DEFAULT_CONFIG.items():
        if k not in data:
            data[k] = copy.deepcopy(v)

    # Garante que o token corporativo esteja atualizado quando vazio ou ao atualizar a versão da Suíte
    default_tok = get_default_github_token()
    versao_mudou = data.get("launcher_version") != __version__
    if default_tok and (not data.get("github_token") or not str(data.get("github_token")).strip() or versao_mudou):
        data["github_token"] = default_tok

    # Sincroniza sempre a versão do executável atual com o arquivo de configuração
    data["launcher_version"] = __version__

    # Migração de repositório antigo para o oficial se aplicável
    if data.get("launcher_repo") == "evandroomiix/hub-launcher" or not str(data.get("launcher_repo", "")).strip():
        data["launcher_repo"] = __default_repo__

    # Garante que novos projetos do código existam na lista
    data["projects"] = merge_projects(data.get("projects", []), copy.deepcopy(DEFAULT_PROJECTS))

    # Salva de volta após fechar o handle de leitura (obrigatório no Windows para os.replace)
    save_config(data)
    return data

def save_config(config_data):
    """Salva as configurações no arquivo JSON de forma atômica."""
    path = get_config_path()
    tmp_path = path + ".tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(config_data, f, indent=4, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
        return True
    except Exception as e:
        print(f"Erro ao salvar configuração: {e}")
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass
        return False
