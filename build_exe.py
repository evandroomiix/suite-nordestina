import os
import re
import shutil
import subprocess
import sys

try:
    from version import __version__, __app_name__, __company__, __author__
except ImportError:
    __version__ = "v1.0.0"
    __app_name__ = "Nordestina App Suite"
    __company__ = "Lojas Nordestina"
    __author__ = "Evandro Magno"


def _version_tuple(v_str):
    nums = [int(x) for x in re.findall(r"\d+", str(v_str))]
    while len(nums) < 4:
        nums.append(0)
    return tuple(nums[:4])


def write_version_info(base_dir):
    """Gera arquivo de metadados de versão do Windows para embutir no executável."""
    v = _version_tuple(__version__)
    v_str = f"{v[0]}.{v[1]}.{v[2]}.{v[3]}"
    content = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={v},
    prodvers={v},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        u'041604B0',
        [
          StringStruct(u'CompanyName', u'{__company__}'),
          StringStruct(u'FileDescription', u'{__app_name__} - Central de Aplicativos'),
          StringStruct(u'FileVersion', u'{v_str}'),
          StringStruct(u'InternalName', u'NordestinaAppSuite'),
          StringStruct(u'LegalCopyright', u'Copyright (C) {__company__}'),
          StringStruct(u'OriginalFilename', u'NordestinaAppSuite.exe'),
          StringStruct(u'ProductName', u'{__app_name__}'),
          StringStruct(u'ProductVersion', u'{__version__}'),
          StringStruct(u'Comments', u'Desenvolvido por {__author__}')
        ]
      )
    ]),
    VarFileInfo([VarStruct(u'Translation', [1046, 1200])])
  ]
)
"""
    version_file = os.path.join(base_dir, "build", "version_info.txt")
    os.makedirs(os.path.dirname(version_file), exist_ok=True)
    with open(version_file, "w", encoding="utf-8") as f:
        f.write(content)
    return version_file


def build():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    print("==================================================")
    print(f"Gerando executável standalone: {__app_name__} {__version__}")
    print("==================================================")

    cred_path = os.path.join(base_dir, "assets", "corporate_credentials.dat")
    if not os.path.exists(cred_path) or os.path.getsize(cred_path) == 0:
        print("AVISO: assets/corporate_credentials.dat não encontrado ou vazio.")
        print("O executável será gerado sem token corporativo embutido.")

    icon_path = os.path.join(base_dir, "assets", "app_suite.ico")
    if not os.path.exists(icon_path):
        print("ERRO: assets/app_suite.ico não encontrado!")
        sys.exit(1)

    version_file = write_version_info(base_dir)

    dist_exe = os.path.join(base_dir, "dist", "NordestinaAppSuite.exe")
    if os.path.exists(dist_exe):
        try:
            os.remove(dist_exe)
        except Exception as e:
            print(f"ERRO: Não foi possível remover o executável antigo ({e}). Feche o app se estiver aberto.")
            sys.exit(1)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--clean",
        "--noconfirm",
        "--noconsole",
        "--onefile",
        "--noupx",
        "--name=NordestinaAppSuite",
        f"--icon={icon_path}",
        f"--version-file={version_file}",
        "--add-data=assets;assets",
        "--collect-all=customtkinter",
        "--collect-all=winotify",
        "--collect-all=pystray",
        "main.py",
    ]

    print("Executando:", " ".join(cmd))
    res = subprocess.run(cmd, cwd=base_dir)
    if res.returncode == 0 and os.path.exists(dist_exe):
        size_mb = os.path.getsize(dist_exe) / (1024 * 1024)
        print(f"\n✔ SUCESSO! Executável gerado: {dist_exe} ({size_mb:.2f} MB)")
        # Limpa arquivo temporário de spec backup se existir
        bak = os.path.join(base_dir, "NordestinaAppSuite.spec.bak")
        if os.path.exists(bak):
            shutil.rmtree(bak, ignore_errors=True)
    else:
        print("\n❌ Erro durante a geração do executável.")
        sys.exit(res.returncode or 1)


if __name__ == "__main__":
    build()
