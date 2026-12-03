#!/usr/bin/env python3
"""Gera estrutura.svg e sequencia.svg (as duas visões da arquitetura da Cantina).

    python arquitetura/gerar_svg.py

Traço contínuo = chamada síncrona (alguém espera a resposta). Traço tracejado = evento (ninguém espera).
Cada seta leva o nome do contrato. As versões em Mermaid estão em estrutura.mmd e sequencia.mmd.
"""
from pathlib import Path

AZUL, LARANJA, CINZA, FUNDO = "#1f5fbf", "#d9480f", "#444", "#f4f6fa"
QUI = Path(__file__).resolve().parent


def cabecalho(largura, altura):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {largura} {altura}" width="{largura}" height="{altura}" '
        f'font-family="Segoe UI, Arial, sans-serif" font-size="13">\n'
        '<defs>\n'
        f'<marker id="sync" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{AZUL}"/></marker>\n'
        f'<marker id="evt" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{LARANJA}"/></marker>\n'
        f'<marker id="dado" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{CINZA}"/></marker>\n'
        '</defs>\n'
        f'<rect width="{largura}" height="{altura}" fill="white"/>\n'
    )


def caixa(x, y, w, h, linhas, sub=None, arredondada=False, tracejada=False, cor="#222"):
    rx = 22 if arredondada else 6
    traco = ' stroke-dasharray="6 4"' if tracejada else ""
    saida = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{FUNDO}" stroke="{cor}" stroke-width="1.6"{traco}/>\n'
    total = len(linhas) * 17 + (15 if sub else 0)
    topo = y + (h - total) / 2 + 13
    for i, linha in enumerate(linhas):
        saida += f'<text x="{x + w / 2}" y="{topo + i * 17}" text-anchor="middle" font-weight="600" fill="#111">{linha}</text>\n'
    if sub:
        saida += f'<text x="{x + w / 2}" y="{topo + len(linhas) * 17 + 1}" text-anchor="middle" font-size="11.5" fill="#555">{sub}</text>\n'
    return saida


def seta(x1, y1, x2, y2, tipo, rotulo=None, rx=None, ry=None, ancora="middle"):
    cor = {"sync": AZUL, "evt": LARANJA, "dado": CINZA}[tipo]
    traco = ' stroke-dasharray="7 5"' if tipo == "evt" else ""
    saida = f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{cor}" stroke-width="2"{traco} marker-end="url(#{tipo})"/>\n'
    if rotulo:
        tx = rx if rx is not None else (x1 + x2) / 2
        ty = ry if ry is not None else (y1 + y2) / 2 - 7
        saida += f'<text x="{tx}" y="{ty}" text-anchor="{ancora}" font-size="12" font-style="italic" fill="{cor}">{rotulo}</text>\n'
    return saida


def estrutura():
    s = cabecalho(940, 600)
    s += '<text x="470" y="30" text-anchor="middle" font-size="17" font-weight="700" fill="#111">Cantina: visão de estrutura</text>\n'
    s += caixa(40, 80, 150, 64, ["Cliente"], "app / curl")
    s += caixa(340, 70, 230, 84, ["Pedidos"], "Python · porta 8082")
    s += caixa(700, 70, 210, 84, ["Cardápio"], "Python · instâncias 8081 e 8091")
    s += caixa(350, 214, 210, 52, ["pedidos.db (SQLite)"], "dados só do Pedidos", arredondada=True)
    s += caixa(710, 214, 190, 52, ["itens em memória"], "dados só do Cardápio", arredondada=True)
    s += caixa(330, 330, 250, 56, ["Canal de eventos (trilha A)"], "POST /eventos · lista ASSINANTES", tracejada=True, cor=LARANJA)
    s += caixa(150, 450, 230, 70, ["Avisos (consumidor 1)"], "porta 8083 · registro próprio", cor="#222")
    s += caixa(530, 450, 230, 70, ["Avisos (consumidor 2)"], "porta 8084 · só configuração", cor="#222")
    # chamadas síncronas
    s += seta(190, 112, 340, 112, "sync", "pedidos.yaml", ry=100)
    s += seta(570, 112, 700, 112, "sync", "cardapio.yaml", ry=100)
    # acesso aos dados
    s += seta(455, 154, 455, 214, "dado")
    s += seta(805, 154, 805, 214, "dado")
    # eventos
    s += seta(455, 266, 455, 330, "evt", "pedido-confirmado.json", rx=466, ry=300, ancora="start")
    s += seta(420, 386, 290, 450, "evt", "pedido-confirmado.json", rx=268, ry=412, ancora="end")
    s += seta(490, 386, 620, 450, "evt", "pedido-confirmado.json", rx=642, ry=412, ancora="start")
    # legenda
    s += f'<line x1="40" y1="570" x2="90" y2="570" stroke="{AZUL}" stroke-width="2" marker-end="url(#sync)"/><text x="100" y="574" fill="#333">chamada síncrona: alguém espera a resposta</text>\n'
    s += f'<line x1="400" y1="570" x2="450" y2="570" stroke="{LARANJA}" stroke-width="2" stroke-dasharray="7 5" marker-end="url(#evt)"/><text x="460" y="574" fill="#333">evento: ninguém espera</text>\n'
    s += f'<line x1="670" y1="570" x2="720" y2="570" stroke="{CINZA}" stroke-width="2" marker-end="url(#dado)"/><text x="730" y="574" fill="#333">acesso ao dado próprio</text>\n'
    return s + "</svg>\n"


def sequencia():
    s = cabecalho(960, 640)
    s += '<text x="480" y="30" text-anchor="middle" font-size="17" font-weight="700" fill="#111">Cantina: visão de sequência de um pedido</text>\n'
    colunas = {"Cliente": 110, "Pedidos": 360, "Cardápio": 610, "Avisos": 850}
    for nome, x in colunas.items():
        s += caixa(x - 60, 50, 120, 36, [nome])
        s += f'<line x1="{x}" y1="86" x2="{x}" y2="612" stroke="#999" stroke-width="1.2" stroke-dasharray="3 4"/>\n'
    c, p, k, a = (colunas[n] for n in ("Cliente", "Pedidos", "Cardápio", "Avisos"))
    s += seta(c, 125, p, 125, "sync", "POST /pedidos (pedidos.yaml)", ry=118)
    s += seta(p, 165, k, 165, "sync", "GET /itens/{id} (cardapio.yaml)  · tempo limite 2 s", ry=158)
    # quadro alt: sucesso
    s += f'<rect x="40" y="190" width="880" height="230" fill="none" stroke="#888" stroke-width="1.3"/>\n'
    s += '<rect x="40" y="190" width="40" height="20" fill="#e6e9f0" stroke="#888"/><text x="60" y="205" text-anchor="middle" font-size="12" font-weight="700">alt</text>\n'
    s += '<text x="92" y="205" font-size="12" font-style="italic" fill="#333">[o Cardápio responde e o item existe e está disponível]</text>\n'
    s += seta(k, 240, p, 240, "sync", "200 item (nome, preço, disponibilidade)", ry=233)
    s += f'<text x="{p + 10}" y="272" font-size="12" fill="#333">calcula o total e grava em pedidos.db</text>\n'
    s += seta(p, 305, c, 305, "sync", "201 pedido confirmado", ry=298)
    s += seta(p, 350, a, 350, "evt", "evento cantina.pedido.confirmado (pedido-confirmado.json)", ry=343)
    s += f'<text x="{a - 10}" y="385" text-anchor="end" font-size="12" fill="#333">registra "Pedido N confirmado, total R$ X"</text>\n'
    s += f'<text x="{p + 10}" y="408" font-size="11.5" font-style="italic" fill="{LARANJA}">se o Avisos estiver fora do ar, a falha só vai para o log: o 201 já foi devolvido</text>\n'
    # quadro alt: falha
    s += f'<line x1="40" y1="420" x2="920" y2="420" stroke="#888" stroke-dasharray="6 4"/>\n'
    s += '<text x="92" y="441" font-size="12" font-style="italic" fill="#333">[item inexistente ou indisponível / Cardápio sem resposta em 2 s]</text>\n'
    s += f'<rect x="40" y="420" width="880" height="110" fill="none" stroke="#888" stroke-width="1.3"/>\n'
    s += seta(k, 475, p, 475, "sync", "404 ou sem resposta (tempo esgotado)", ry=468)
    s += seta(p, 515, c, 515, "sync", "422 (item inválido) ou 503 (Cardápio fora)", ry=508)
    s += '<text x="480" y="552" text-anchor="middle" font-size="12" font-style="italic" fill="#333">nos dois casos, nenhum pedido é criado</text>\n'
    s += f'<text x="480" y="580" text-anchor="middle" font-size="12" fill="#555">Traço contínuo = chamada síncrona · traço tracejado = evento · cada seta leva o nome do contrato</text>\n'
    return s + "</svg>\n"


if __name__ == "__main__":
    (QUI / "estrutura.svg").write_text(estrutura(), encoding="utf-8")
    (QUI / "sequencia.svg").write_text(sequencia(), encoding="utf-8")
    print("gerados: arquitetura/estrutura.svg e arquitetura/sequencia.svg")
