#!/usr/bin/env python3
"""Sobe os serviços, executa as verificações das Missões 2, 3 e 4 e grava evidencias/missaoN.txt.

    python scripts/gerar_evidencias.py

Cada resposta gravada vem de uma chamada HTTP real aos serviços. Se alguma verificação falhar,
o script mostra qual e termina com código 1.
"""
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

RAIZ = Path(__file__).resolve().parent.parent
PY = sys.executable
TMP = Path(tempfile.mkdtemp(prefix="cantina-"))
SERVICOS = []


# ------------------------------------------------------------------ infraestrutura do teste
class Servico:
    def __init__(self, nome, caminho, **ambiente):
        self.nome, self.caminho, self.ambiente = nome, caminho, ambiente
        self.arquivo_log = TMP / f"{nome}-{len(SERVICOS)}.log"
        self.processo = None

    def subir(self):
        saida = open(self.arquivo_log, "a", encoding="utf-8")
        self.processo = subprocess.Popen(
            [PY, str(RAIZ / self.caminho)], env={**os.environ, **self.ambiente}, stdout=saida, stderr=subprocess.STDOUT
        )
        SERVICOS.append(self)
        esperar_no_ar(int(self.ambiente["PORTA"]))
        return self

    def derrubar(self):
        if self.processo and self.processo.poll() is None:
            self.processo.terminate()
            self.processo.wait()

    def log(self):
        return self.arquivo_log.read_text(encoding="utf-8") if self.arquivo_log.exists() else ""


def esperar_no_ar(porta, limite=8.0):
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        try:
            with socket.create_connection(("localhost", porta), timeout=0.3):
                return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError(f"Serviço da porta {porta} não subiu.")


def curl(metodo, url, arquivo_corpo=None):
    """Faz a chamada e devolve (status, texto no formato 'curl -i', corpo, segundos)."""
    partes = urlsplit(url)
    corpo = (RAIZ / arquivo_corpo).read_bytes() if arquivo_corpo else None
    cabecalhos = {"Content-Type": "application/json"} if corpo is not None else {}
    inicio = time.monotonic()
    conexao = http.client.HTTPConnection(partes.hostname, partes.port, timeout=10)
    conexao.request(metodo, partes.path, body=corpo, headers=cabecalhos)
    resposta = conexao.getresponse()
    dados = resposta.read().decode("utf-8")
    duracao = time.monotonic() - inicio
    versao = "1.1" if resposta.version == 11 else "1.0"
    linhas = [f"HTTP/{versao} {resposta.status} {resposta.reason}"] + [f"{k}: {v}" for k, v in resposta.getheaders()]
    return resposta.status, "\n".join(linhas) + "\n\n" + dados, dados, duracao


class Evidencia:
    def __init__(self, titulo):
        self.partes = [titulo, "=" * len(titulo), ""]

    def comando(self, texto, resposta):
        self.partes += [f"$ {texto}", resposta.rstrip(), ""]

    def nota(self, texto):
        self.partes += [f"# {texto}", ""]

    def gravar(self, nome):
        destino = RAIZ / "evidencias" / nome
        destino.parent.mkdir(exist_ok=True)
        destino.write_text("\n".join(self.partes) + "\n", encoding="utf-8")
        print(f"  gravado: evidencias/{nome}")


def verificar(condicao, mensagem):
    if not condicao:
        raise AssertionError(mensagem)
    print(f"  ok  {mensagem}")


def esperar_linha(servico, trecho, limite=5.0):
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if trecho in servico.log():
            return True
        time.sleep(0.1)
    return False


# ------------------------------------------------------------------ missões
def missao2():
    print("\nMissão 2: Cardápio, duas instâncias")
    c1 = Servico("cardapio-8081", "servicos/cardapio/app.py", PORTA="8081").subir()
    Servico("cardapio-8091", "servicos/cardapio/app.py", PORTA="8091").subir()
    ev = Evidencia("Missão 2 - Cardápio (instâncias nas portas 8081 e 8091)")

    s, txt, corpo, _ = curl("GET", "http://localhost:8081/itens")
    ev.comando("curl -i http://localhost:8081/itens", txt)
    verificar(s == 200 and len(json.loads(corpo)) == 4, "GET /itens devolve 200 e quatro itens")

    s, txt, corpo, _ = curl("GET", "http://localhost:8081/itens/1")
    ev.comando("curl -i http://localhost:8081/itens/1", txt)
    item = json.loads(corpo)
    verificar(s == 200 and item["nome"] == "Coxinha" and set(item) == {"id", "nome", "precoCentavos", "disponivel"},
              "GET /itens/1 devolve a Coxinha com os quatro campos do contrato")

    s, txt, _, _ = curl("GET", "http://localhost:8081/itens/99")
    ev.comando("curl -i http://localhost:8081/itens/99", txt)
    verificar(s == 404, "GET /itens/99 devolve 404")

    s, txt, corpo8091, _ = curl("GET", "http://localhost:8091/itens/1")
    ev.comando("curl -i http://localhost:8091/itens/1", txt)
    verificar(s == 200 and json.loads(corpo8091) == item, "a instância 8091 responde o mesmo que a 8081")

    s, txt, _, _ = curl("GET", "http://localhost:8081/saude")
    ev.comando("curl -i http://localhost:8081/saude", txt)
    verificar(s == 200, "GET /saude devolve 200")
    ev.gravar("missao2.txt")
    return c1


def missao3(c1, pedidos_db):
    print("\nMissão 3: Pedidos compondo o Cardápio")
    ev = Evidencia("Missão 3 - Pedidos (porta 8082, Cardápio em http://localhost:8081)")
    ped = Servico("pedidos", "servicos/pedidos/app.py", PORTA="8082", CARDAPIO_URL="http://localhost:8081",
                  PEDIDOS_DB=str(pedidos_db)).subir()

    s, txt, corpo, _ = curl("POST", "http://localhost:8082/pedidos", "testes/pedido.json")
    ev.comando('curl -i -X POST http://localhost:8082/pedidos -H "Content-Type: application/json" --data "@pedido.json"', txt)
    pedido = json.loads(corpo)
    verificar(s == 201 and pedido["totalCentavos"] == 2500 and pedido["status"] == "confirmado",
              "POST /pedidos devolve 201, total 2500 e status confirmado")

    s, txt, corpo, _ = curl("GET", f"http://localhost:8082/pedidos/{pedido['id']}")
    ev.comando(f"curl -i http://localhost:8082/pedidos/{pedido['id']}", txt)
    verificar(s == 200 and json.loads(corpo) == pedido, "GET /pedidos/{id} devolve o mesmo pedido")

    s, txt, _, _ = curl("POST", "http://localhost:8082/pedidos", "testes/pedido-indisponivel.json")
    ev.comando('curl -i -X POST http://localhost:8082/pedidos -H "Content-Type: application/json" --data "@pedido-indisponivel.json"   (item 4, indisponível)', txt)
    verificar(s == 422, "item indisponível devolve 422")

    c1.derrubar()
    s, txt, _, duracao = curl("POST", "http://localhost:8082/pedidos", "testes/pedido.json")
    ev.comando('curl -i -X POST http://localhost:8082/pedidos -H "Content-Type: application/json" --data "@pedido.json"   (Cardápio derrubado)', txt)
    ev.nota(f"Tempo de resposta com o Cardápio fora do ar: {duracao:.2f} s")
    verificar(s == 503 and duracao <= 2.5, f"Cardápio fora do ar: 503 em {duracao:.2f} s (limite de 2 s)")

    # Verificação extra: Cardápio que aceita a conexão e nunca responde (o caso mais difícil)
    buraco = socket.socket()
    buraco.bind(("127.0.0.1", 8089))
    buraco.listen(5)
    aceitas = []
    threading.Thread(target=lambda: [aceitas.append(buraco.accept()) for _ in range(3)], daemon=True).start()
    travado = Servico("pedidos-travado", "servicos/pedidos/app.py", PORTA="8092", CARDAPIO_URL="http://localhost:8089",
                      PEDIDOS_DB=str(TMP / "travado.db")).subir()
    s, txt, _, duracao = curl("POST", "http://localhost:8092/pedidos", "testes/pedido.json")
    ev.comando('curl -i -X POST http://localhost:8092/pedidos ...   (CARDAPIO_URL apontando para um servidor que aceita a conexão e nunca responde)', txt)
    ev.nota(f"Tempo de resposta com o Cardápio travado: {duracao:.2f} s")
    verificar(s == 503 and duracao <= 2.5, f"Cardápio travado: 503 em {duracao:.2f} s, sem pendurar o Pedidos")
    travado.derrubar()
    buraco.close()

    s, txt, _, _ = curl("POST", "http://localhost:8082/pedidos", "testes/pedido-indisponivel.json")
    verificar(s in (422, 503), "Pedidos segue respondendo depois do teste de falha")

    ev.nota("A 'prova de fogo' (CARDAPIO_URL apontando para o Cardápio de OUTRO grupo) não faz parte deste arquivo: "
            "é feita com um colega e registrada no README.")
    ev.gravar("missao3.txt")
    ped.derrubar()


def missao4(pedidos_db):
    print("\nMissão 4: Avisos e o canal de eventos")
    ev = Evidencia("Missão 4 - Avisos (portas 8083 e 8084) e evento cantina.pedido.confirmado")
    Servico("cardapio-8081", "servicos/cardapio/app.py", PORTA="8081").subir()
    avisos1 = Servico("avisos-1", "servicos/avisos/app.py", PORTA="8083", NOME="avisos-1").subir()
    ped = Servico("pedidos", "servicos/pedidos/app.py", PORTA="8082", CARDAPIO_URL="http://localhost:8081",
                  ASSINANTES="http://localhost:8083/eventos", PEDIDOS_DB=str(pedidos_db)).subir()

    # 1) criar um pedido: a linha aparece na saída do Avisos
    s, txt, corpo, _ = curl("POST", "http://localhost:8082/pedidos", "testes/pedido.json")
    ev.comando('curl -i -X POST http://localhost:8082/pedidos -H "Content-Type: application/json" --data "@pedido.json"', txt)
    id1 = json.loads(corpo)["id"]
    verificar(s == 201, "pedido criado com 201")
    verificar(esperar_linha(avisos1, f"Pedido {id1} confirmado, total R$ 25,00"), "o Avisos registrou a linha do pedido")
    ev.nota("Saída do Avisos (avisos-1):")
    ev.partes += [avisos1.log().rstrip(), ""]

    # 2) derrubar o Avisos: o pedido continua 201
    avisos1.derrubar()
    s, txt, corpo, duracao = curl("POST", "http://localhost:8082/pedidos", "testes/pedido.json")
    ev.comando('curl -i -X POST http://localhost:8082/pedidos ...   (Avisos derrubado)', txt)
    verificar(s == 201, f"com o Avisos fora do ar o pedido continua 201 (respondeu em {duracao:.2f} s)")
    verificar(esperar_linha(ped, "não consegui entregar o evento"), "o Pedidos só registrou no log que a entrega falhou")
    ev.nota("Saída do Pedidos (a falha de entrega só aparece no log, o pedido seguiu normalmente):")
    ev.partes += [ped.log().rstrip(), ""]

    # 3) segundo consumidor ligado só por configuração (o código do Pedidos não muda)
    ped.derrubar()
    avisos1b = Servico("avisos-1", "servicos/avisos/app.py", PORTA="8083", NOME="avisos-1").subir()
    avisos2 = Servico("avisos-2", "servicos/avisos/app.py", PORTA="8084", NOME="avisos-2").subir()
    ped2 = Servico("pedidos", "servicos/pedidos/app.py", PORTA="8082", CARDAPIO_URL="http://localhost:8081",
                   ASSINANTES="http://localhost:8083/eventos,http://localhost:8084/eventos",
                   PEDIDOS_DB=str(pedidos_db)).subir()
    ev.nota("Segundo consumidor: só mudou a variável ASSINANTES=http://localhost:8083/eventos,http://localhost:8084/eventos")
    s, txt, corpo, _ = curl("POST", "http://localhost:8082/pedidos", "testes/pedido.json")
    ev.comando('curl -i -X POST http://localhost:8082/pedidos ...   (dois consumidores)', txt)
    id3 = json.loads(corpo)["id"]
    linha = f"Pedido {id3} confirmado, total R$ 25,00"
    verificar(esperar_linha(avisos1b, linha) and esperar_linha(avisos2, linha), "os dois consumidores receberam o mesmo evento")
    ev.nota("Saída do Avisos 1 (depois de religado):")
    ev.partes += [avisos1b.log().rstrip(), ""]
    ev.nota("Saída do Avisos 2:")
    ev.partes += [avisos2.log().rstrip(), ""]

    # 4) idempotência: o mesmo evento entregue duas vezes gera um aviso só
    evento = TMP / "evento.json"
    evento.write_text((RAIZ / "contratos" / "pedido-confirmado.json").read_text(encoding="utf-8"), encoding="utf-8")
    partes = urlsplit("http://localhost:8084/eventos")
    for _ in range(2):
        con = http.client.HTTPConnection(partes.hostname, partes.port, timeout=5)
        con.request("POST", partes.path, body=evento.read_bytes(), headers={"Content-Type": "application/cloudevents+json"})
        con.getresponse().read()
    time.sleep(0.3)
    verificar(avisos2.log().count("Pedido 1 confirmado, total R$ 25,00") == 1, "o mesmo evento entregue duas vezes gera um único aviso")
    ev.nota("Evento de exemplo (contratos/pedido-confirmado.json) entregue duas vezes ao Avisos 2: um único aviso foi registrado.")
    ev.partes += [avisos2.log().rstrip(), ""]
    ev.gravar("missao4.txt")


def main():
    try:
        (RAIZ / "evidencias").mkdir(exist_ok=True)
        pedidos_db = TMP / "pedidos.db"
        c1 = missao2()
        missao3(c1, pedidos_db)
        for servico in list(SERVICOS):
            servico.derrubar()
        missao4(pedidos_db)
        print("\nTodas as verificações passaram.")
        return 0
    except Exception as erro:
        print(f"\nFALHOU: {erro}")
        return 1
    finally:
        for servico in SERVICOS:
            servico.derrubar()
        shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
