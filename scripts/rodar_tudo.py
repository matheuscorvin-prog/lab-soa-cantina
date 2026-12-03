#!/usr/bin/env python3
"""Sobe os três serviços da Cantina (duas instâncias do Cardápio e dois consumidores do Avisos).

    python scripts/rodar_tudo.py

Cardápio 8081 e 8091 | Pedidos 8082 | Avisos 8083 e 8084. Ctrl+C encerra tudo.
Para a demonstração (derrubar o Avisos), rode os serviços à mão: veja o README.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PY = sys.executable

PROCESSOS = [
    ("cardapio", "servicos/cardapio/app.py", {"PORTA": "8081"}),
    ("cardapio", "servicos/cardapio/app.py", {"PORTA": "8091"}),
    ("avisos-1", "servicos/avisos/app.py", {"PORTA": "8083", "NOME": "avisos-1"}),
    ("avisos-2", "servicos/avisos/app.py", {"PORTA": "8084", "NOME": "avisos-2"}),
    ("pedidos", "servicos/pedidos/app.py", {
        "PORTA": "8082",
        "CARDAPIO_URL": "http://localhost:8081",
        "ASSINANTES": "http://localhost:8083/eventos,http://localhost:8084/eventos",
        "PEDIDOS_DB": str(RAIZ / ".tmp" / "pedidos.db"),
    }),
]


def main():
    (RAIZ / ".tmp").mkdir(exist_ok=True)
    filhos = []
    try:
        for nome, caminho, ambiente in PROCESSOS:
            filhos.append(subprocess.Popen([PY, str(RAIZ / caminho)], env={**os.environ, **ambiente}))
        print("\nTudo no ar. Teste com:  curl -i http://localhost:8082/saude   (Ctrl+C para encerrar)\n", flush=True)
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for filho in filhos:
            filho.terminate()
        for filho in filhos:
            filho.wait()


if __name__ == "__main__":
    main()
