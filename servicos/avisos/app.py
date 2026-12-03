"""Serviço Avisos: reage quando um pedido é confirmado.

Recebe o evento cantina.pedido.confirmado (envelope CloudEvents, contratos/pedido-confirmado.json)
em POST /eventos e registra uma linha como "Pedido 1 confirmado, total R$ 25,00".

- Baixo acoplamento: não conhece o Pedidos, só o formato do evento.
- Consumidor idempotente: o mesmo evento (mesmo id) entregue duas vezes gera um único aviso.
- Qualquer número de instâncias pode ser ligado só por configuração (PORTA e, se quiser, NOME).

Variáveis de ambiente: PORTA, NOME (opcional).
"""
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TIPO_ESPERADO = "cantina.pedido.confirmado"


def ler_porta():
    valor = os.environ.get("PORTA", "")
    if not valor.isdigit():
        sys.exit("Defina a variável de ambiente PORTA (exemplo: PORTA=8083).")
    return int(valor)


def formatar_reais(centavos):
    return f"R$ {centavos // 100},{centavos % 100:02d}"


class Registro:
    """Memória própria do Avisos: eventos já tratados e as linhas registradas."""

    def __init__(self):
        self.trava = threading.Lock()
        self.ids_vistos = set()
        self.linhas = []

    def registrar(self, id_evento, pedido_id, total_centavos):
        with self.trava:
            if id_evento in self.ids_vistos:
                return None
            self.ids_vistos.add(id_evento)
            linha = f"Pedido {pedido_id} confirmado, total {formatar_reais(total_centavos)}"
            self.linhas.append(linha)
            return linha


def interpretar_evento(evento):
    """Valida o envelope CloudEvents e devolve (id, pedidoId, totalCentavos) ou levanta ValueError."""
    if not isinstance(evento, dict):
        raise ValueError("O evento deve ser um objeto JSON.")
    for campo in ("specversion", "id", "source", "type", "data"):
        if campo not in evento:
            raise ValueError(f"Evento sem o atributo obrigatório '{campo}'.")
    dados = evento["data"]
    if not isinstance(dados, dict) or "pedidoId" not in dados or "totalCentavos" not in dados:
        raise ValueError("O campo 'data' deve ter 'pedidoId' e 'totalCentavos'.")
    if not isinstance(dados["totalCentavos"], int) or isinstance(dados["totalCentavos"], bool):
        raise ValueError("'totalCentavos' deve ser um número inteiro.")
    return str(evento["id"]), dados["pedidoId"], dados["totalCentavos"]


def criar_handler(nome, registro):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Avisos/1.0"

        def responder(self, status, corpo):
            dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)

        def caminho(self):
            return self.path.split("?")[0].rstrip("/") or "/"

        def do_GET(self):
            if self.caminho() == "/saude":
                return self.responder(200, {"status": "ok"})
            if self.caminho() == "/avisos":
                with registro.trava:
                    return self.responder(200, list(registro.linhas))
            return self.responder(404, {"erro": "Rota não encontrada."})

        def do_POST(self):
            if self.caminho() != "/eventos":
                return self.responder(404, {"erro": "Rota não encontrada."})
            try:
                tamanho = int(self.headers.get("Content-Length") or 0)
                evento = json.loads(self.rfile.read(tamanho).decode("utf-8"))
                if isinstance(evento, dict) and evento.get("type") != TIPO_ESPERADO:
                    print(f"[{nome}] evento ignorado (tipo {evento.get('type')!r})", flush=True)
                    return self.responder(202, {"status": "ignorado"})
                id_evento, pedido_id, total = interpretar_evento(evento)
            except (ValueError, UnicodeDecodeError) as erro:
                return self.responder(400, {"erro": str(erro)})

            linha = registro.registrar(id_evento, pedido_id, total)
            if linha is None:
                print(f"[{nome}] evento {id_evento} repetido, já tratado", flush=True)
                return self.responder(202, {"status": "repetido"})
            print(f"[{nome}] {linha}", flush=True)
            self.responder(202, {"status": "registrado"})

        def log_message(self, formato, *args):
            pass  # a saída do serviço fica só com os avisos, para servir de evidência

    return Handler


if __name__ == "__main__":
    porta = ler_porta()
    nome = os.environ.get("NOME") or f"avisos:{porta}"
    servidor = ThreadingHTTPServer(("0.0.0.0", porta), criar_handler(nome, Registro()))
    print(f"[{nome}] no ar", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
