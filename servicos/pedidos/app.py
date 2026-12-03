"""Serviço Pedidos: registra a compra consultando o Cardápio.

Segue o contrato contratos/pedidos.yaml.
- Composição / reuso: o preço de cada item vem do Cardápio; este serviço não guarda nem conhece preços.
- Baixo acoplamento: a única coisa que sabe do Cardápio é o contrato e o endereço (CARDAPIO_URL).
- Autonomia: os pedidos ficam em um banco SQLite que pertence só a este serviço (PEDIDOS_DB).
- Resiliência: chamada ao Cardápio com tempo limite total de 2 s; sem resposta, devolve 503.

- Evento (trilha A, sem infraestrutura): depois de confirmar, publica cantina.pedido.confirmado
  (envelope CloudEvents, contratos/pedido-confirmado.json) em cada endereço de ASSINANTES. A entrega
  roda em segundo plano: se um assinante estiver fora do ar, o pedido continua devolvendo 201.

Variáveis de ambiente: PORTA, CARDAPIO_URL, ASSINANTES (opcional, endereços separados por vírgula,
por exemplo http://localhost:8083/eventos), PEDIDOS_DB (opcional).
"""
import json
import os
import re
import sqlite3
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TEMPO_LIMITE_CARDAPIO = 2.0  # segundos, somando todas as consultas de um pedido


class ErroDeNegocio(Exception):
    """Erro que vira resposta HTTP (400, 422 ou 503) com mensagem legível."""

    def __init__(self, status, mensagem):
        super().__init__(mensagem)
        self.status = status
        self.mensagem = mensagem


def ler_configuracao():
    porta = os.environ.get("PORTA", "")
    cardapio = os.environ.get("CARDAPIO_URL", "").rstrip("/")
    if not porta.isdigit() or not cardapio:
        sys.exit("Defina PORTA e CARDAPIO_URL (exemplo: PORTA=8082 CARDAPIO_URL=http://localhost:8081).")
    assinantes = [a.strip() for a in os.environ.get("ASSINANTES", "").split(",") if a.strip()]
    return int(porta), cardapio, assinantes, os.environ.get("PEDIDOS_DB", "pedidos.db")


# ----------------------------------------------------------------- armazenamento próprio
class Repositorio:
    def __init__(self, caminho):
        self.trava = threading.Lock()
        self.conexao = sqlite3.connect(caminho, check_same_thread=False)
        self.conexao.execute(
            "CREATE TABLE IF NOT EXISTS pedidos ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, itens TEXT NOT NULL, "
            "total_centavos INTEGER NOT NULL, status TEXT NOT NULL)"
        )
        self.conexao.commit()

    def salvar(self, itens, total_centavos):
        with self.trava:
            cursor = self.conexao.execute(
                "INSERT INTO pedidos (itens, total_centavos, status) VALUES (?, ?, 'confirmado')",
                (json.dumps(itens), total_centavos),
            )
            self.conexao.commit()
            return cursor.lastrowid

    def buscar(self, id_pedido):
        with self.trava:
            linha = self.conexao.execute(
                "SELECT id, itens, total_centavos, status FROM pedidos WHERE id = ?", (id_pedido,)
            ).fetchone()
        if linha is None:
            return None
        return {"id": linha[0], "itens": json.loads(linha[1]), "totalCentavos": linha[2], "status": linha[3]}


# ----------------------------------------------------------------- regras do pedido
def validar_corpo(corpo):
    itens = corpo.get("itens") if isinstance(corpo, dict) else None
    if not isinstance(itens, list) or not itens:
        raise ErroDeNegocio(400, "O campo 'itens' deve ser uma lista com pelo menos um item.")
    for item in itens:
        if not isinstance(item, dict):
            raise ErroDeNegocio(400, "Cada item deve ter 'itemId' e 'quantidade'.")
        id_item, quantidade = item.get("itemId"), item.get("quantidade")
        if isinstance(id_item, bool) or not isinstance(id_item, int):
            raise ErroDeNegocio(400, "'itemId' deve ser um número inteiro.")
        if isinstance(quantidade, bool) or not isinstance(quantidade, int) or quantidade < 1:
            raise ErroDeNegocio(400, "'quantidade' deve ser um número inteiro maior ou igual a 1.")
    return [{"itemId": i["itemId"], "quantidade": i["quantidade"]} for i in itens]


def consultar_item(cardapio_url, id_item, prazo):
    """Pergunta ao Cardápio. Devolve o item, ou None se ele não existe."""
    restante = prazo - time.monotonic()
    if restante <= 0:
        raise ErroDeNegocio(503, "O Cardápio não respondeu a tempo. Tente novamente em instantes.")
    try:
        with urllib.request.urlopen(f"{cardapio_url}/itens/{id_item}", timeout=restante) as resposta:
            return json.loads(resposta.read().decode("utf-8"))
    except urllib.error.HTTPError as erro:
        if erro.code == 404:
            return None
        raise ErroDeNegocio(503, f"O Cardápio respondeu com erro {erro.code}. Tente novamente em instantes.")
    except (urllib.error.URLError, OSError, ValueError):
        raise ErroDeNegocio(503, "O Cardápio está indisponível ou não respondeu a tempo. Tente novamente em instantes.")


def calcular_pedido(cardapio_url, itens):
    prazo = time.monotonic() + TEMPO_LIMITE_CARDAPIO
    cache, total = {}, 0
    for pedido_item in itens:
        id_item = pedido_item["itemId"]
        if id_item not in cache:
            cache[id_item] = consultar_item(cardapio_url, id_item, prazo)
        item = cache[id_item]
        if item is None:
            raise ErroDeNegocio(422, f"O item {id_item} não existe no Cardápio.")
        if not item.get("disponivel"):
            raise ErroDeNegocio(422, f"O item {id_item} ({item.get('nome')}) está indisponível.")
        total += item["precoCentavos"] * pedido_item["quantidade"]
    return total


# ----------------------------------------------------------------- evento
def montar_evento(pedido):
    return {
        "specversion": "1.0",
        "id": str(uuid.uuid4()),
        "source": "/cantina/pedidos",
        "type": "cantina.pedido.confirmado",
        "time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "datacontenttype": "application/json",
        "data": {"pedidoId": pedido["id"], "totalCentavos": pedido["totalCentavos"]},
    }


def entregar(destino, corpo):
    requisicao = urllib.request.Request(
        destino, data=corpo, headers={"Content-Type": "application/cloudevents+json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=2):
            pass
        print(f"[pedidos] evento entregue a {destino}", flush=True)
    except Exception as erro:  # o pedido já foi confirmado: falha de entrega só vai para o log
        print(f"[pedidos] não consegui entregar o evento a {destino}: {erro}", flush=True)


def publicar_evento(assinantes, pedido):
    """Publica sem esperar resposta: uma thread por assinante, para nenhum deles atrasar o pedido."""
    corpo = json.dumps(montar_evento(pedido), ensure_ascii=False).encode("utf-8")
    for destino in assinantes:
        threading.Thread(target=entregar, args=(destino, corpo), daemon=True).start()


def criar_pedido(corpo, cardapio_url, repositorio, assinantes):
    itens = validar_corpo(corpo)
    total = calcular_pedido(cardapio_url, itens)
    id_pedido = repositorio.salvar(itens, total)
    pedido = {"id": id_pedido, "itens": itens, "totalCentavos": total, "status": "confirmado"}
    publicar_evento(assinantes, pedido)
    return pedido


# ----------------------------------------------------------------- HTTP
def criar_handler(cardapio_url, repositorio, assinantes):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Pedidos/1.0"

        def responder(self, status, corpo, cabecalhos=None):
            dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(dados)))
            for nome, valor in (cabecalhos or {}).items():
                self.send_header(nome, valor)
            self.end_headers()
            self.wfile.write(dados)

        def caminho(self):
            return self.path.split("?")[0].rstrip("/") or "/"

        def do_GET(self):
            caminho = self.caminho()
            if caminho == "/saude":
                return self.responder(200, {"status": "ok"})
            correspondencia = re.fullmatch(r"/pedidos/(\d+)", caminho)
            if correspondencia:
                pedido = repositorio.buscar(int(correspondencia.group(1)))
                if pedido is None:
                    return self.responder(404, {"erro": "Pedido não existe."})
                return self.responder(200, pedido)
            return self.responder(404, {"erro": "Rota não encontrada."})

        def do_POST(self):
            if self.caminho() != "/pedidos":
                return self.responder(404, {"erro": "Rota não encontrada."})
            try:
                tamanho = int(self.headers.get("Content-Length") or 0)
                try:
                    corpo = json.loads(self.rfile.read(tamanho).decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    raise ErroDeNegocio(400, "O corpo da requisição não é um JSON válido.")
                pedido = criar_pedido(corpo, cardapio_url, repositorio, assinantes)
            except ErroDeNegocio as erro:
                return self.responder(erro.status, {"erro": erro.mensagem})
            self.responder(201, pedido, {"Location": f"/pedidos/{pedido['id']}"})

        def log_message(self, formato, *args):
            print(f"[pedidos:{self.server.server_port}] {self.address_string()} {formato % args}", flush=True)

    return Handler


if __name__ == "__main__":
    porta, cardapio_url, assinantes, caminho_db = ler_configuracao()
    repositorio = Repositorio(caminho_db)
    servidor = ThreadingHTTPServer(("0.0.0.0", porta), criar_handler(cardapio_url, repositorio, assinantes))
    print(f"[pedidos:{porta}] no ar, Cardápio em {cardapio_url}, assinantes: {assinantes or 'nenhum'}", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
