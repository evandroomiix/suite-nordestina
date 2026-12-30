import os
import re
import sys
import json
import zipfile
import shutil
import tempfile
import subprocess

CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def _sanitize_filename(name):
    """Remove caracteres inválidos para nomes de arquivo no Windows."""
    cleaned = re.sub(r'[<>:"/\\|?*]', '_', str(name).strip())
    return cleaned.rstrip('. ') or "app"


def _ps_quote(value):
    """Escapa uma string para uso seguro entre aspas simples no PowerShell."""
    return "'" + str(value).replace("'", "''") + "'"


def _get_real_windows_desktop():
    """Retorna o caminho real da Área de Trabalho do Windows (respeita OneDrive)."""
    if sys.platform != "win32":
        return None
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=CREATE_NO_WINDOW,
        )
        p = res.stdout.strip()
        if p and os.path.isdir(p):
            return p
    except Exception:
        pass
    return None


def get_desktop_paths():
    """Retorna os possíveis caminhos da Área de Trabalho (real do Shell, padrão e OneDrive)."""
    paths = []
    real_desktop = _get_real_windows_desktop()
    if real_desktop:
        paths.append(real_desktop)

    user_profile = os.environ.get("USERPROFILE", "")
    if user_profile:
        for rel in (
            ("Desktop",),
            ("OneDrive", "Desktop"),
            ("OneDrive", "Área de Trabalho"),
            ("Área de Trabalho",),
        ):
            p = os.path.join(user_profile, *rel)
            if os.path.exists(p) and p not in paths:
                paths.append(p)
    public_desktop = os.environ.get("PUBLIC", "")
    if public_desktop:
        p5 = os.path.join(public_desktop, "Desktop")
        if os.path.exists(p5) and p5 not in paths:
            paths.append(p5)
    return paths

def get_lojas_root_dir():
    """Diretório raiz centralizado em %LOCALAPPDATA%\\LojasNordestina."""
    local_app_data = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    root_dir = os.path.join(local_app_data, "LojasNordestina")
    os.makedirs(root_dir, exist_ok=True)
    return root_dir

def get_suite_install_dir():
    """Diretório fixo onde o executável da Suíte fica instalado."""
    suite_dir = os.path.join(get_lojas_root_dir(), "Suite")
    os.makedirs(suite_dir, exist_ok=True)
    return suite_dir

def get_apps_root_dir():
    """Diretório central onde os projetos completos ficam instalados (%LOCALAPPDATA%\\LojasNordestina\\Apps)."""
    root_dir = os.path.join(get_lojas_root_dir(), "Apps")
    os.makedirs(root_dir, exist_ok=True)

    # Migra apps legados de %LOCALAPPDATA%\EmpresaApps se existirem
    local_app_data = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    legacy_dir = os.path.join(local_app_data, "EmpresaApps")
    if os.path.exists(legacy_dir):
        try:
            for item in os.listdir(legacy_dir):
                src = os.path.join(legacy_dir, item)
                dst = os.path.join(root_dir, item)
                if os.path.isdir(src) and not os.path.exists(dst):
                    shutil.copytree(src, dst)
        except Exception:
            pass
    return root_dir

def get_project_install_dir(project_id):
    """Caminho da pasta de instalação do projeto específico."""
    return os.path.join(get_apps_root_dir(), project_id)

def get_version_file_path(project_id):
    return os.path.join(get_project_install_dir(project_id), "version.json")

def read_installed_version(project_id):
    """Lê a versão registrada na pasta de instalação."""
    v_file = get_version_file_path(project_id)
    if os.path.exists(v_file):
        try:
            with open(v_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("version")
        except Exception:
            pass
    return None

STATIC_DB_APPS = {
    "cic": {
        "subdir": "banco",
        "marker_file": os.path.join("banco", "cic_consultas.db"),
    },
    "mysoft": {
        "subdir": "DATA",
        "marker_file": os.path.join("DATA", "A_CLIENT.pkl"),
    },
}


def has_local_static_db(project_id):
    """Retorna True se o banco estático local (CIC ou MySoft) já existir no disco."""
    cfg = STATIC_DB_APPS.get(project_id)
    if not cfg:
        return True
    install_dir = get_project_install_dir(project_id)
    marker = os.path.join(install_dir, cfg["marker_file"])
    return os.path.exists(marker) and os.path.getsize(marker) > 0


def install_compressed_db(project_id, archive_path, db_version=""):
    """
    Descompacta o banco estático (.db.xz, .tar.xz, .xz ou .zip) na pasta persistente do app.
    Protege contra path traversal.
    """
    cfg = STATIC_DB_APPS.get(project_id)
    if not cfg:
        return False, "Este aplicativo não utiliza banco estático separado."

    import lzma
    import tarfile

    install_dir = get_project_install_dir(project_id)
    target_dir = os.path.abspath(os.path.join(install_dir, cfg["subdir"]))
    os.makedirs(target_dir, exist_ok=True)
    name_l = os.path.basename(archive_path).lower()

    try:
        if name_l.endswith(".tar.xz"):
            with tarfile.open(archive_path, mode="r:xz") as tar:
                for member in tar.getmembers():
                    dest = os.path.abspath(os.path.join(target_dir, member.name))
                    if os.path.commonpath([target_dir, dest]) != target_dir:
                        return False, f"Pacote de banco inválido (caminho inseguro: {member.name})."
                tar.extractall(target_dir)
        elif name_l.endswith(".db.xz") or name_l.endswith(".sqlite.xz"):
            out_file = os.path.join(install_dir, cfg["marker_file"])
            os.makedirs(os.path.dirname(out_file), exist_ok=True)
            with lzma.open(archive_path, "rb") as src, open(out_file, "wb") as dst:
                shutil.copyfileobj(src, dst, length=1024 * 1024)
        elif name_l.endswith(".zip"):
            with zipfile.ZipFile(archive_path, "r") as zf:
                for member in zf.infolist():
                    dest = os.path.abspath(os.path.join(target_dir, member.filename))
                    if os.path.commonpath([target_dir, dest]) != target_dir:
                        return False, f"Pacote de banco inválido (caminho inseguro: {member.filename})."
                zf.extractall(target_dir)
        else:
            return False, f"Formato de banco compactado não suportado: {name_l}"

        # Registra metadados da versão do banco no version.json
        v_file = get_version_file_path(project_id)
        meta = {}
        if os.path.exists(v_file):
            try:
                with open(v_file, "r", encoding="utf-8") as f:
                    meta = json.load(f)
            except Exception:
                meta = {}
        meta["db_installed"] = True
        if db_version:
            meta["db_version"] = db_version
        with open(v_file, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=4)

        return True, target_dir
    except Exception as e:
        return False, f"Falha ao descompactar banco de dados: {e}"


def write_installed_version(project_id, version_str, exe_path=""):
    """Grava a versão instalada e o caminho do executável preservando metadados do banco estático."""
    install_dir = get_project_install_dir(project_id)
    os.makedirs(install_dir, exist_ok=True)
    v_file = get_version_file_path(project_id)
    data = {}
    if os.path.exists(v_file):
        try:
            with open(v_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {}
    data["version"] = version_str
    data["exe_path"] = exe_path
    try:
        with open(v_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
    except Exception as e:
        print(f"Erro ao salvar versão instalada: {e}")

def find_desktop_shortcut(project_name, keywords=None):
    """
    Verifica se o programa possui atalho ou executável na Área de Trabalho com priorização:
    1. Nome do arquivo idêntico ao nome do projeto (ex: 'CIC Reformulado.lnk' == 'CIC Reformulado')
    2. Nome do projeto completo contido no arquivo
    3. Palavras-chave específicas, descartando versões opostas (ex: ignorar 'antigo'/'original' para 'reformulado')
    """
    if keywords is None:
        keywords = []
    
    clean_target = project_name.lower().strip()
    desktops = get_desktop_paths()

    # 1. Correspondência exata do nome base
    for d_path in desktops:
        try:
            for fname in os.listdir(d_path):
                if fname.lower().endswith((".lnk", ".exe")):
                    base = os.path.splitext(fname)[0].strip().lower()
                    if base == clean_target:
                        return os.path.join(d_path, fname)
        except Exception:
            pass

    # 2. Nome completo do projeto contido no nome do arquivo
    for d_path in desktops:
        try:
            for fname in os.listdir(d_path):
                if fname.lower().endswith((".lnk", ".exe")):
                    base = os.path.splitext(fname)[0].strip().lower()
                    if clean_target in base:
                        return os.path.join(d_path, fname)
        except Exception:
            pass

    # 3. Palavras-chave com exclusão de falsos positivos
    negatives = []
    if "reformulado" in clean_target or "novo" in clean_target:
        negatives = ["antigo", "original", "velho", "legacy"]

    for d_path in desktops:
        try:
            for fname in os.listdir(d_path):
                if fname.lower().endswith((".lnk", ".exe")):
                    fname_lower = fname.lower()
                    if any(neg in fname_lower for neg in negatives):
                        continue
                    for kw in keywords:
                        kw_lower = kw.strip().lower()
                        if kw_lower and kw_lower in fname_lower:
                            return os.path.join(d_path, fname)
        except Exception:
            pass

    return None

def is_project_installed(project_id, project_name, keywords=None, fallback_exe=None):
    r"""
    Determina se o projeto está instalado no computador:
    0. Se o executável de fallback direto existir no disco.
    1. Se existe na pasta central %LOCALAPPDATA%\EmpresaApps\{project_id}
    2. Ou se existe atalho/executável na Área de Trabalho.
    """
    if fallback_exe and os.path.exists(fallback_exe):
        return True

    if project_id == "producao":
        # Para 'producao', ignora instalações antigas corrompidas que só têm o INSTALAR.exe
        app_sub_exe = os.path.join(get_project_install_dir(project_id), "app", "LEVANTAMENTO_DIARIO.exe")
        legacy_exe = _get_producao_installed_exe()
        return os.path.exists(app_sub_exe) or os.path.exists(legacy_exe)

    install_dir = get_project_install_dir(project_id)
    v_file = get_version_file_path(project_id)
    if os.path.exists(install_dir) and os.path.exists(v_file):
        try:
            with open(v_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                exe_path = data.get("exe_path", "")
                if exe_path and os.path.exists(exe_path):
                    return True
        except Exception:
            pass
        # Se o exe_path salvo não existir mais, verifica se há algum .exe na pasta
        try:
            for root, _, files in os.walk(install_dir):
                for fn in files:
                    if fn.lower().endswith(".exe") and not fn.lower().startswith("uninstall"):
                        return True
        except Exception:
            pass

    # Verifica na área de trabalho
    shortcut = find_desktop_shortcut(project_name, keywords)
    if shortcut:
        return True

    return False

def refresh_windows_icon_cache():
    """Força o Windows Explorer a recarregar o cache de ícones após atualizar executáveis/atalhos."""
    if sys.platform != "win32":
        return
    try:
        subprocess.run(
            ["ie4uinit.exe", "-show"],
            capture_output=True,
            timeout=5,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        pass


def create_desktop_shortcut(target_exe_path, shortcut_name, arguments="", icon_path="", working_dir=""):
    """
    Cria ou atualiza um atalho (.lnk) na Área de Trabalho usando PowerShell nativo.
    Quando icon_path não é informado, força o ícone embutido no próprio executável (,0)
    para sobrescrever eventuais caminhos de ícones antigos salvos no atalho.
    """
    desktops = get_desktop_paths()
    if not desktops:
        return None
    desktop = desktops[0]
    safe_name = _sanitize_filename(shortcut_name)
    shortcut_path = os.path.join(desktop, f"{safe_name}.lnk")

    work_dir = working_dir if working_dir else os.path.dirname(target_exe_path)
    effective_icon = icon_path if icon_path else f"{target_exe_path},0"
    icon_line = f"$Shortcut.IconLocation = {_ps_quote(effective_icon)}"

    ps_script = f"""
    $WshShell = New-Object -comObject WScript.Shell
    $Shortcut = $WshShell.CreateShortcut({_ps_quote(shortcut_path)})
    $Shortcut.TargetPath = {_ps_quote(target_exe_path)}
    $Shortcut.WorkingDirectory = {_ps_quote(work_dir)}
    $Shortcut.Arguments = {_ps_quote(arguments)}
    {icon_line}
    $Shortcut.Save()
    """
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            check=True,
            capture_output=True,
            creationflags=CREATE_NO_WINDOW
        )
        return shortcut_path
    except Exception as e:
        print(f"Erro ao criar atalho na área de trabalho: {e}")
        return None

def _sync_suite_icon(suite_dir):
    """Garante que o ícone oficial esteja salvo na pasta da Suíte para o atalho nunca perder o ícone."""
    dst_icon = os.path.join(suite_dir, "app_icon.ico")
    base_dir = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    src_icon = os.path.join(base_dir, "assets", "app_icon.ico")
    if os.path.exists(src_icon):
        try:
            shutil.copy2(src_icon, dst_icon)
        except Exception:
            pass
    return dst_icon if os.path.exists(dst_icon) else ""

def ensure_suite_installed():
    """
    Se o executável compilado for aberto fora de %LOCALAPPDATA%\\LojasNordestina\\Suite,
    instala-se automaticamente lá, cria o atalho apontando para a pasta fixa e reinicia de lá.
    Retorna True se o processo atual deve encerrar (pois já relançou da pasta fixa).
    """
    if not getattr(sys, 'frozen', False):
        return False

    suite_dir = get_suite_install_dir()
    target_exe = os.path.join(suite_dir, "NordestinaAppSuite.exe")
    current_exe = os.path.abspath(sys.executable)

    # Encerra eventual .old em execução antes de remover/substituir
    old_exe = target_exe + ".old"
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/F", "/IM", "NordestinaAppSuite.exe.old"],
            creationflags=0x08000000,
            capture_output=True,
        )
    if os.path.exists(old_exe):
        try:
            os.remove(old_exe)
        except Exception:
            pass

    if os.path.normcase(current_exe) == os.path.normcase(os.path.abspath(target_exe)):
        _sync_suite_icon(suite_dir)
        return False

    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/F", "/FI", f"PID ne {os.getpid()}", "/IM", "NordestinaAppSuite.exe"],
            creationflags=0x08000000,
            capture_output=True,
        )

    try:
        if os.path.exists(target_exe):
            try:
                shutil.copy2(current_exe, target_exe)
            except PermissionError:
                # Se houver outra instância rodando, renomeia o .exe antigo (permitido no Windows)
                try:
                    os.replace(target_exe, old_exe)
                except Exception:
                    pass
                shutil.copy2(current_exe, target_exe)
        else:
            shutil.copy2(current_exe, target_exe)

        icon_path = _sync_suite_icon(suite_dir)
        create_desktop_shortcut(
            target_exe_path=target_exe,
            shortcut_name="NORDESTINA APP SUITE",
            arguments="",
            icon_path=icon_path,
            working_dir=suite_dir
        )
        subprocess.Popen([target_exe], cwd=suite_dir)
        return True
    except Exception as e:
        print(f"Erro na auto-instalação da Suíte: {e}")
        return False

def install_launcher_desktop_shortcut():
    """
    Cria ou atualiza o atalho do Launcher na Área de Trabalho com o nome 'NORDESTINA APP SUITE'
    apontando sempre para a pasta fixa em %LOCALAPPDATA%\\LojasNordestina\\Suite.
    """
    base_dir = os.path.dirname(os.path.abspath(__file__))

    # 1. Se estiver rodando como executável compilado (.exe), aponta sempre para a pasta fixa
    if getattr(sys, 'frozen', False):
        suite_dir = get_suite_install_dir()
        target = os.path.join(suite_dir, "NordestinaAppSuite.exe")
        if not os.path.exists(target):
            target = sys.executable
        icon_path = _sync_suite_icon(suite_dir)
        return create_desktop_shortcut(
            target_exe_path=target,
            shortcut_name="NORDESTINA APP SUITE",
            arguments="",
            icon_path=icon_path,
            working_dir=suite_dir
        )

    icon_path = os.path.join(base_dir, "assets", "app_icon.ico")
    # 2. Se existe o executável standalone compilado em dist
    standalone_exe = os.path.join(base_dir, "dist", "NordestinaAppSuite.exe")
    if os.path.exists(standalone_exe):
        target = standalone_exe
        arguments = ""
    else:
        # 3. Rodando via interpretador python
        alias_pythonw = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WindowsApps", "pythonw.exe")
        if os.path.exists(alias_pythonw):
            target = alias_pythonw
        elif shutil.which("pyw.exe"):
            target = shutil.which("pyw.exe")
        elif shutil.which("pythonw.exe"):
            target = shutil.which("pythonw.exe")
        else:
            target = sys.executable
        main_file = os.path.join(base_dir, "main.py")
        arguments = f'"{main_file}"'

    return create_desktop_shortcut(
        target_exe_path=target,
        shortcut_name="NORDESTINA APP SUITE",
        arguments=arguments,
        icon_path=icon_path if os.path.exists(icon_path) else "",
        working_dir=base_dir
    )

def _get_producao_installed_exe():
    """Caminho padrão do executável real do Levantamento Diário de Produção."""
    return os.path.join(
        os.environ.get("LOCALAPPDATA", ""),
        "LojasNordestina",
        "LevantamentoDiario",
        "LEVANTAMENTO_DIARIO.exe",
    )


def _run_producao_installer(installer_exe, work_dir):
    """
    Executa o instalador de console do Levantamento Diário de Produção de forma silenciosa,
    enviando ENTER para encerrar o prompt final 'Pressione ENTER para fechar...'.
    """
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/IM", "LEVANTAMENTO_DIARIO.exe"],
                capture_output=True,
                creationflags=CREATE_NO_WINDOW,
            )
        subprocess.run(
            [installer_exe],
            input="\n",
            text=True,
            capture_output=True,
            timeout=180,
            cwd=work_dir,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception as e:
        print(f"Aviso ao executar instalador de produção: {e}")


def _get_clean_env_for_relaunch():
    """
    Remove variáveis internas do PyInstaller (_MEIPASS2, _PYI_*, etc.),
    remove entradas _MEI* do PATH e define PYINSTALLER_RESET_ENVIRONMENT=1
    para evitar o erro 'Failed to load Python DLL' ao reiniciar após atualização.
    """
    env = os.environ.copy()
    for k in list(env.keys()):
        if k.upper().startswith(("_MEIPASS", "_PYI_")) or k.upper() in ("PYTHONHOME", "PYTHONPATH", "TCL_LIBRARY", "TK_LIBRARY"):
            env.pop(k, None)
    # Remove qualquer pasta temporária _MEI* que o bootloader possa ter adicionado ao PATH
    path_val = env.get("PATH", "")
    if path_val:
        clean_parts = [p for p in path_val.split(os.pathsep) if "_mei" not in p.lower()]
        env["PATH"] = os.pathsep.join(clean_parts)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def _find_existing_desktop_lnk(project_name, keywords=None):
    """Retorna o caminho do atalho .lnk existente na Área de Trabalho, ou None se não existir."""
    found = find_desktop_shortcut(project_name, keywords)
    if found and found.lower().endswith(".lnk"):
        return found
    return None


def install_or_update_package(project_id, project_name, downloaded_file_path, version_tag, create_shortcut=None, keywords=None):
    r"""
    Instala ou atualiza o pacote automaticamente:
    - Descompacta o .zip dentro de %LOCALAPPDATA%\EmpresaApps\{project_id}
    - Encontra o executável principal
    - Cria/atualiza o atalho na Área de Trabalho
    - Salva o arquivo de versão local
    """
    install_dir = get_project_install_dir(project_id)
    os.makedirs(install_dir, exist_ok=True)

    # Coleta nomes de processos para encerrar antes de sobrescrever
    proc_names = {
        f"{project_id}.exe",
        f"{_sanitize_filename(project_name)}.exe",
        "dashboard_inventario.exe",
        "levantamento_diario.exe",
        "LEVANTAMENTO_DIARIO.exe",
        "dashboard_financeiro.exe",
        "dashboard_vendas.exe",
    }
    v_file = get_version_file_path(project_id)
    if os.path.exists(v_file):
        try:
            with open(v_file, "r", encoding="utf-8") as f:
                prev_exe = json.load(f).get("exe_path", "")
                if prev_exe:
                    proc_names.add(os.path.basename(prev_exe))
        except Exception:
            pass

    if sys.platform == "win32":
        for proc_name in proc_names:
            try:
                subprocess.run(
                    ["taskkill", "/F", "/IM", proc_name],
                    capture_output=True,
                    creationflags=CREATE_NO_WINDOW,
                )
            except Exception:
                pass

    main_exe = None

    try:
        if downloaded_file_path.lower().endswith(".zip"):
            install_dir_abs = os.path.abspath(install_dir)
            with zipfile.ZipFile(downloaded_file_path, 'r') as zip_ref:
                # Valida contra Zip Slip (path traversal)
                for member in zip_ref.infolist():
                    target_path = os.path.abspath(os.path.join(install_dir_abs, member.filename))
                    if os.path.commonpath([install_dir_abs, target_path]) != install_dir_abs:
                        return False, f"Arquivo compactado inválido (caminho inseguro: {member.filename})."
                zip_ref.extractall(install_dir_abs)

            # Procura o executável principal na pasta (ignorando instaladores/desinstaladores)
            exe_files = []
            for root, _, files in os.walk(install_dir_abs):
                for f in files:
                    fl = f.lower()
                    if fl.endswith(".exe") and not any(
                        bad in fl for bad in ("uninstall", "instalar", "instalador", "setup")
                    ):
                        exe_files.append(os.path.join(root, f))

            if exe_files:
                # Prefere o executável principal dentro de app/ (ex: LevantamentoDiario_v2.2.zip) ou o maior .exe
                exe_files.sort(
                    key=lambda x: (
                        os.path.basename(x).lower() == "levantamento_diario.exe",
                        os.path.getsize(x),
                    ),
                    reverse=True,
                )
                main_exe = exe_files[0]
            else:
                return False, "Nenhum executável (.exe) foi encontrado dentro do pacote .zip."

            # Remove eventual cópia antiga do INSTALAR.exe que possa ter sido salva por versões anteriores
            if project_id == "producao":
                old_inst_copy = os.path.join(install_dir_abs, f"{_sanitize_filename(project_name)}.exe")
                if os.path.exists(old_inst_copy) and os.path.abspath(old_inst_copy) != os.path.abspath(main_exe):
                    try:
                        os.remove(old_inst_copy)
                    except Exception:
                        pass
        elif downloaded_file_path.lower().endswith(".exe"):
            safe_exe_name = f"{_sanitize_filename(project_name)}.exe"
            dest_exe = os.path.join(install_dir, safe_exe_name)
            shutil.copy2(downloaded_file_path, dest_exe)
            main_exe = dest_exe
            if project_id == "producao" and "instalar" in os.path.basename(downloaded_file_path).lower():
                installed_app = _get_producao_installed_exe()
                legacy_app = os.path.join(install_dir, "levantamento_diario.exe")
                # Somente executa instalador silencioso quando o asset for realmente o INSTALAR.exe
                _run_producao_installer(dest_exe, install_dir)
                if os.path.exists(installed_app):
                    main_exe = installed_app
                elif os.path.exists(legacy_app):
                    main_exe = legacy_app
        else:
            return False, f"Formato de pacote não suportado: {os.path.basename(downloaded_file_path)}"
    except Exception as e:
        return False, f"Erro ao instalar pacote: {e}"

    # Atualiza o arquivo de versão
    write_installed_version(project_id, version_tag, main_exe or "")

    # Gerenciamento inteligente de atalho na Área de Trabalho:
    # - create_shortcut=True  -> primeira instalação, usuário aceitou criar o atalho
    # - create_shortcut=False -> primeira instalação, usuário recusou criar o atalho
    # - create_shortcut=None  -> atualização: só atualiza se já existir .lnk; nunca cria novo
    shortcut_status = "none"
    if main_exe:
        if create_shortcut is True:
            create_desktop_shortcut(main_exe, project_name)
            refresh_windows_icon_cache()
            shortcut_status = "created"
        elif create_shortcut is None:
            existing_lnk = _find_existing_desktop_lnk(project_name, keywords)
            if existing_lnk:
                lnk_name = os.path.splitext(os.path.basename(existing_lnk))[0]
                create_desktop_shortcut(main_exe, lnk_name)
                refresh_windows_icon_cache()
                shortcut_status = "updated"

    return True, main_exe

def launch_project(project_id, project_name, keywords=None, fallback_exe=None):
    r"""
    Executa o programa:
    1. Para 'producao', prioriza o executável real se já estiver instalado
    2. Tenta o atalho da Área de Trabalho
    3. Tenta o executável registrado em %LOCALAPPDATA%\EmpresaApps\{project_id}
    4. Tenta o fallback_exe se configurado.
    """
    if project_id == "producao":
        # Prioriza o executável real extraído do pacote oficial (Apps/producao/app/LEVANTAMENTO_DIARIO.exe)
        app_sub_exe = os.path.join(get_project_install_dir(project_id), "app", "LEVANTAMENTO_DIARIO.exe")
        if os.path.exists(app_sub_exe):
            try:
                subprocess.Popen([app_sub_exe], cwd=os.path.dirname(app_sub_exe), shell=False)
                return True, f"Iniciando: {app_sub_exe}"
            except Exception as e:
                print(f"Erro ao abrir executável de produção: {e}")

        installed_app = _get_producao_installed_exe()
        if os.path.exists(installed_app):
            try:
                subprocess.Popen([installed_app], cwd=os.path.dirname(installed_app), shell=False)
                return True, f"Iniciando: {installed_app}"
            except Exception as e:
                print(f"Erro ao abrir executável de produção: {e}")

        return False, "O Levantamento Diário de Produção precisa ser reinstalado para baixar o pacote completo (zip)."

    # 1. Checa atalho na Área de Trabalho
    shortcut = find_desktop_shortcut(project_name, keywords)
    if shortcut and os.path.exists(shortcut):
        try:
            os.startfile(shortcut)
            return True, f"Iniciando via atalho: {shortcut}"
        except Exception as e:
            print(f"Erro ao abrir atalho: {e}")

    # 2. Checa no version.json da pasta de instalação
    v_file = get_version_file_path(project_id)
    if os.path.exists(v_file):
        try:
            with open(v_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                exe = data.get("exe_path")
                if exe and os.path.exists(exe):
                    subprocess.Popen([exe], cwd=os.path.dirname(exe), shell=False)
                    return True, f"Iniciando: {exe}"
        except Exception as e:
            print(f"Erro ao abrir via version.json: {e}")

    # 3. Fallback configurado
    if fallback_exe and os.path.exists(fallback_exe):
        try:
            subprocess.Popen([fallback_exe], cwd=os.path.dirname(fallback_exe), shell=False)
            return True, f"Iniciando fallback: {fallback_exe}"
        except Exception as e:
            return False, f"Falha ao iniciar: {e}"

    return False, "Executável ou atalho não encontrado. Instale o projeto primeiro."

def apply_launcher_update(downloaded_file_path, version_tag):
    """
    Substitui o executável atual do Launcher pelo novo arquivo baixado da release
    e reinicia a aplicação de forma limpa e transparente.
    """
    base_dir = os.path.dirname(os.path.abspath(__file__))
    is_frozen = getattr(sys, 'frozen', False)

    # 1. Extrai o executável se o arquivo baixado for .zip
    new_exe_path = None
    temp_extract = None
    if downloaded_file_path.lower().endswith(".zip"):
        temp_extract = tempfile.mkdtemp(prefix="nordestina_upd_")
        try:
            with zipfile.ZipFile(downloaded_file_path, 'r') as zip_ref:
                for member in zip_ref.infolist():
                    target_path = os.path.abspath(os.path.join(temp_extract, member.filename))
                    if os.path.commonpath([os.path.abspath(temp_extract), target_path]) != os.path.abspath(temp_extract):
                        shutil.rmtree(temp_extract, ignore_errors=True)
                        return False, "Pacote .zip inválido (caminho inseguro)."
                zip_ref.extractall(temp_extract)
        except Exception as e:
            shutil.rmtree(temp_extract, ignore_errors=True)
            return False, f"Erro ao descompactar atualização: {e}"

        candidates = []
        for root, _, files in os.walk(temp_extract):
            for f in files:
                if f.lower().endswith(".exe"):
                    candidates.append(os.path.join(root, f))
        
        if candidates:
            # Prefere arquivo com nome Nordestina (não setup) ou o maior .exe
            candidates.sort(
                key=lambda x: (
                    ("nordestina" in os.path.basename(x).lower()),
                    ("setup" not in os.path.basename(x).lower()),
                    os.path.getsize(x),
                ),
                reverse=True,
            )
            new_exe_path = candidates[0]
    elif downloaded_file_path.lower().endswith(".exe"):
        new_exe_path = downloaded_file_path

    if not new_exe_path or not os.path.exists(new_exe_path) or os.path.getsize(new_exe_path) == 0:
        if temp_extract:
            shutil.rmtree(temp_extract, ignore_errors=True)
        return False, "Nenhum executável válido foi encontrado no pacote baixado."

    # 2. Se estiver rodando como executável compilado (.exe)
    if is_frozen:
        current_exe = sys.executable
        pid = os.getpid()
        updater_bat = os.path.join(tempfile.gettempdir(), f"updater_suite_{pid}.bat")
        cleanup_line = f'rmdir /s /q "{temp_extract}" > nul 2>&1' if temp_extract else ''
        
        # Script em lote desacoplado e silencioso: força encerramento da instância atual, sobrescreve e relança
        bat_script = f"""@echo off
chcp 65001 > nul

set "TARGET_EXE={current_exe}"
set "NEW_EXE={new_exe_path}"
set "APP_PID={pid}"
set "LOG_FILE=%TEMP%\\nordestina_update.log"

echo [%DATE% %TIME%] Iniciando atualizacao para {version_tag} >> "%LOG_FILE%"
ping -n 3 127.0.0.1 > nul
taskkill /F /PID %APP_PID% > nul 2>&1
taskkill /F /IM NordestinaAppSuite.exe.old > nul 2>&1
taskkill /F /IM NordestinaAppSuite.exe > nul 2>&1

set /a TENT=0
:REPLACE_LOOP
set /a TENT+=1
copy /y "%NEW_EXE%" "%TARGET_EXE%" > nul 2>&1
if errorlevel 1 (
    if %TENT% GEQ 15 (
        echo [%DATE% %TIME%] ERRO: falha ao copiar novo executavel apos 15 tentativas >> "%LOG_FILE%"
        goto END_UPD
    )
    ping -n 2 127.0.0.1 > nul
    goto REPLACE_LOOP
)

echo [%DATE% %TIME%] Atualizacao aplicada com sucesso >> "%LOG_FILE%"
del /f /q "%NEW_EXE%" > nul 2>&1
{cleanup_line}

REM Limpa variáveis do PyInstaller e força reset completo do ambiente _MEI
set "_MEIPASS="
set "_MEIPASS2="
set "_PYI_APPLICATION_HOME_DIR="
set "_PYI_ARCHIVE_FILE="
set "_PYI_PARENT_PROCESS_LEVEL="
set "_PYI_SPLASH_IPC="
set "PYTHONHOME="
set "PYTHONPATH="
set "TCL_LIBRARY="
set "TK_LIBRARY="
set "PYINSTALLER_RESET_ENVIRONMENT=1"
ping -n 3 127.0.0.1 > nul

REM Relança via Explorer para que o novo executável herde um ambiente limpo (sem _MEI antigo no PATH)
start "" explorer.exe "%TARGET_EXE%"

:END_UPD
(goto) 2>nul & del "%~f0"
"""
        try:
            with open(updater_bat, "w", encoding="utf-8", newline="\r\n") as f:
                f.write(bat_script)

            detached_flags = CREATE_NO_WINDOW
            if sys.platform == "win32":
                detached_flags |= getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)

            subprocess.Popen(
                ["cmd.exe", "/c", updater_bat],
                env=_get_clean_env_for_relaunch(),
                creationflags=detached_flags,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
            )
            # Encerramento imediato do processo atual
            os._exit(0)
        except Exception as e:
            return False, f"Falha ao iniciar processo de atualização automática: {e}"

    else:
        # 3. Rodando em modo script/desenvolvimento: atualiza dist/NordestinaAppSuite.exe
        dist_dir = os.path.join(base_dir, "dist")
        os.makedirs(dist_dir, exist_ok=True)
        target_dist_exe = os.path.join(dist_dir, "NordestinaAppSuite.exe")
        try:
            shutil.copy2(new_exe_path, target_dist_exe)
            if temp_extract:
                shutil.rmtree(temp_extract, ignore_errors=True)
            install_launcher_desktop_shortcut()
            return True, f"Executável compilado em '{target_dist_exe}' atualizado para {version_tag} com sucesso!"
        except Exception as e:
            return False, f"Erro ao copiar executável para a pasta dist: {e}"

