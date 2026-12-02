"""Quick diagnostic tool to check if Anno5.exe is running and accessible."""

from __future__ import annotations

import sys


def main() -> int:
    try:
        import pymem
        import pymem.exception
    except ImportError:
        print("Erro: pymem não está instalado. Ative a .venv primeiro.")
        return 1

    try:
        pm = pymem.Pymem("Anno5.exe")
        base = pm.process_base
        print(f"[OK] Anno5.exe encontrado! PID={pm.process_id}, Base=0x{base.lpBaseOfDll:08X}")
        return 0
    except pymem.exception.ProcessNotFound:
        print("[INFO] Anno5.exe não está em execução no momento.")
        return 2
    except Exception as exc:
        print(
            f"[AVISO] Falha ao abrir Anno5.exe ({exc}). "
            "Tente executar o terminal como Administrador."
        )
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
