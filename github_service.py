import re
import os
import requests

def parse_version(v_str):
    """
    Extrai números de versão em tuplas (ex: 'v1.2.3' -> (1, 2, 3)).
    Permite comparação correta de versões semânticas.
    """
    if not v_str:
        return (0, 0, 0)
    cleaned = re.sub(r'^[^\d]*', '', str(v_str).strip())
    parts = re.split(r'[-+.]', cleaned)
    nums = []
    for p in parts:
        if p.isdigit():
            nums.append(int(p))
        else:
            break
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums)

def is_newer_version(latest_str, current_str):
    """Retorna True se latest_str for estritamente mais recente que current_str."""
    return parse_version(latest_str) > parse_version(current_str)

def get_latest_release(repo, token=None):
    """
    Consulta a API do GitHub para obter a última release do repositório.
    Funciona tanto para repos públicos quanto PRIVADOS se o token for fornecido.
    """
    if not repo:
        return {"success": False, "error": "Repositório não informado."}

    url = f"https://api.github.com/repos/{repo}/releases/latest"
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Nordestina-App-Suite"
    }
    if token and str(token).strip():
        headers["Authorization"] = f"Bearer {str(token).strip()}"

    try:
        response = requests.get(url, headers=headers, timeout=10)
        
        if response.status_code == 200:
            data = response.json()
            body_text = data.get("body", "")
            if not body_text or not body_text.strip():
                body_text = "Melhorias gerais de desempenho, estabilidade e novas funcionalidades."

            return {
                "success": True,
                "tag_name": data.get("tag_name", "v0.0.0"),
                "name": data.get("name") or data.get("tag_name", ""),
                "body": body_text.strip(),
                "html_url": data.get("html_url", ""),
                "published_at": data.get("published_at", ""),
                "assets": data.get("assets", []),
                "error": None
            }
        elif response.status_code == 404:
            return {
                "success": False,
                "error": "Nenhuma release encontrada ou repositório privado requer Token.",
                "status_code": 404
            }
        elif response.status_code == 401:
            return {
                "success": False,
                "error": "Token do GitHub inválido ou sem permissão para repositório privado.",
                "status_code": 401
            }
        elif response.status_code == 403:
            return {
                "success": False,
                "error": "Acesso negado ou limite de requisições da API do GitHub atingido (HTTP 403).",
                "status_code": 403
            }
        else:
            return {
                "success": False,
                "error": f"Erro na API do GitHub (HTTP {response.status_code}).",
                "status_code": response.status_code
            }
    except requests.exceptions.RequestException as e:
        return {
            "success": False,
            "error": f"Falha de conexão: {str(e)}",
            "status_code": None
        }

def find_asset_for_download(assets, preferred_name=None, exclude_setup=False):
    """
    Identifica o melhor asset para download (.exe ou .zip).
    Prioriza correspondência de nome ou extensões executáveis.
    Quando exclude_setup=True, evita selecionar instaladores (*setup*, *instalador*).
    """
    if not assets:
        return None

    def _is_setup(name_lower):
        return any(k in name_lower for k in ("setup", "instalador", "installer", "instalar"))

    pool = assets
    if exclude_setup:
        non_setup = [a for a in assets if not _is_setup(a.get("name", "").lower())]
        if non_setup:
            pool = non_setup

    # 1. Procura por nome preferido (prioriza correspondência exata antes de substring)
    if preferred_name:
        pref = preferred_name.lower().replace(" ", "").replace("-", "").replace("_", "")
        for a in pool:
            a_name = a.get("name", "").lower().replace(" ", "").replace("-", "").replace("_", "")
            base_name = os.path.splitext(a_name)[0]
            if base_name == pref and a_name.endswith((".exe", ".zip")):
                return a
        for a in pool:
            a_name = a.get("name", "").lower().replace(" ", "").replace("-", "").replace("_", "")
            if pref in a_name and a_name.endswith((".exe", ".zip")):
                return a

    # 2. Prioriza .exe
    for a in pool:
        if a.get("name", "").lower().endswith(".exe"):
            return a

    # 3. Prioriza .zip
    for a in pool:
        if a.get("name", "").lower().endswith(".zip"):
            return a

    # 4. Retorna o primeiro asset disponível
    return pool[0] if pool else None

def find_split_assets(assets, preferred_name=None, exclude_setup=True):
    """
    Separa os assets de uma release entre:
    - 'app': pacote leve de código/executável (sem banco estático)
    - 'db': pacote compactado do banco de dados estático (.db.xz, .tar.xz, *_db_*.zip)
    Usado por CIC e MySoft para baixar o banco apenas na primeira instalação.
    """
    if not assets:
        return {"app": None, "db": None}

    def _is_db_asset(name_lower):
        return (
            name_lower.endswith((".db.xz", ".tar.xz", ".sqlite.xz", ".xz"))
            or ("_db_" in name_lower)
            or ("_data_" in name_lower)
            or ("banco" in name_lower and name_lower.endswith(".zip"))
        )

    db_assets = [a for a in assets if _is_db_asset(a.get("name", "").lower())]
    app_assets = [a for a in assets if not _is_db_asset(a.get("name", "").lower())]

    db_asset = db_assets[0] if db_assets else None
    app_asset = find_asset_for_download(
        app_assets,
        preferred_name=preferred_name,
        exclude_setup=exclude_setup,
    ) if app_assets else None

    return {"app": app_asset, "db": db_asset}


def download_release_asset(asset_url, destination_path, token=None, progress_callback=None):
    """
    Baixa um asset (arquivo .exe ou .zip) de uma Release do GitHub.
    Suporta repositórios públicos e privados (com tratamento de redirect seguro).
    Remove o arquivo parcial em caso de falha para evitar executáveis corrompidos.
    """
    if not asset_url:
        return False, "URL de download inválida."

    headers = {
        "Accept": "application/octet-stream",
        "User-Agent": "Nordestina-App-Suite"
    }
    if token and str(token).strip():
        headers["Authorization"] = f"Bearer {str(token).strip()}"

    part_path = destination_path + ".part"
    try:
        dest_dir = os.path.dirname(destination_path)
        if dest_dir:
            os.makedirs(dest_dir, exist_ok=True)

        with requests.Session() as session:
            with session.get(asset_url, headers=headers, stream=True, timeout=90, allow_redirects=True) as response:
                response.raise_for_status()

                total_size = int(response.headers.get("content-length", 0))
                downloaded = 0

                with open(part_path, "wb") as f:
                    for chunk in response.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)
                            downloaded += len(chunk)
                            if progress_callback and total_size > 0:
                                fraction = min(1.0, downloaded / total_size)
                                try:
                                    progress_callback(fraction, downloaded, total_size)
                                except TypeError:
                                    progress_callback(fraction)
                            elif progress_callback:
                                try:
                                    progress_callback(0.5, downloaded, 0)
                                except TypeError:
                                    progress_callback(0.5)

        if downloaded == 0:
            raise ValueError("O arquivo baixado está vazio (0 bytes).")

        os.replace(part_path, destination_path)
        return True, "Download concluído com sucesso."
    except Exception as e:
        try:
            if os.path.exists(part_path):
                os.remove(part_path)
        except Exception:
            pass
        return False, f"Erro ao baixar arquivo: {e}"

def fetch_remote_catalog(repo, token=None):
    """
    Consulta o arquivo 'apps_catalog.json' diretamente do repositório da Suite no GitHub.
    Permite adicionar novos aplicativos dinamicamente a todos os usuários da empresa.
    """
    if not repo:
        return None

    url = f"https://api.github.com/repos/{repo}/contents/apps_catalog.json"
    headers = {
        "Accept": "application/vnd.github.raw+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Nordestina-App-Suite"
    }
    if token and str(token).strip():
        headers["Authorization"] = f"Bearer {str(token).strip()}"

    try:
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            catalog_data = response.json()
            if isinstance(catalog_data, list):
                return catalog_data
    except Exception:
        pass
    return None
