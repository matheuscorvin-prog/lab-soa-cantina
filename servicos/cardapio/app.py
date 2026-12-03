"""Serviço Cardápio: informa o que há para vender.

Segue o contrato contratos/cardapio.yaml.
- Autonomia: os dados são só deste serviço (nenhum outro serviço acessa a lista direto).
- Ausência de estado: nada sobre quem chamou fica na memória; a lista é dado de referência,
  igual em todas as instâncias.
- Configuração por variável de ambiente: PORTA (nenhuma porta fixa no código).
"""
import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ITENS = [
    {"id": 1, "nome": "Coxinha", "precoCentavos": 800, "disponivel": True},
    {"id": 2, "nome": "Pão de queijo", "precoCentavos": 600, "disponivel": True},
    {"id": 3, "nome": "Suco de laranja", "precoCentavos": 900, "disponivel": True},
    {"id": 4, "nome": "Bolo de cenoura", "precoCentavos": 750, "disponivel": False},
]


def ler_porta():
    valor = os.environ.get("PORTA", "")
    if not valor.isdigit():
        sys.exit("Defina a variável de ambiente PORTA (exemplo: PORTA=8081).")
    return int(valor)


class Handler(BaseHTTPRequestHandler):
    server_version = "Cardapio/1.0"

    def responder(self, status, corpo):
        dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def do_GET(self):
        caminho = self.path.split("?")[0].rstrip("/") or "/"

        if caminho == "/saude":
            return self.responder(200, {"status": "ok"})

        if caminho == "/itens":
            return self.responder(200, ITENS)

        correspondencia = re.fullmatch(r"/itens/(\d+)", caminho)
        if correspondencia:
            id_item = int(correspondencia.group(1))
            for item in ITENS:
                if item["id"] == id_item:
                    return self.responder(200, item)
            return self.responder(404, {"erro": f"Item {id_item} não existe."})

        return self.responder(404, {"erro": "Rota não encontrada."})

    def log_message(self, formato, *args):
        print(f"[cardapio:{self.server.server_port}] {self.address_string()} {formato % args}", flush=True)


if __name__ == "__main__":
    porta = ler_porta()
    servidor = ThreadingHTTPServer(("0.0.0.0", porta), Handler)
    print(f"[cardapio:{porta}] no ar", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
