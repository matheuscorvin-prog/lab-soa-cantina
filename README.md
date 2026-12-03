# Laboratório SOA — A Cantina em três serviços

**Grupo:** Matheus Rezende (RM 559190) — _(acrescente aqui os demais integrantes, se houver)_
**Linguagem dos três serviços:** Python 3, somente biblioteca padrão (nenhuma dependência para instalar)

A cantina do câmpus recebe pedidos pelo celular e avisa quando o pedido é confirmado. O sistema são três
serviços pequenos que conversam por contratos:

- **Cardápio** informa o que há para vender.
- **Pedidos** registra a compra consultando o Cardápio e, ao confirmar, publica o evento `cantina.pedido.confirmado`.
- **Avisos** reage ao evento e registra "Pedido N confirmado, total R$ X".

## Estrutura do repositório

```
contratos/      cardapio.yaml, pedidos.yaml e pedido-confirmado.json (escritos antes do código)
servicos/       cardapio/, pedidos/ e avisos/ (um app.py em cada, sem código compartilhado)
arquitetura/    visões de estrutura e de sequência (.svg e .mmd) e o script que gera os SVGs
evidencias/     saídas reais das Missões 2, 3 e 4
testes/         pedido.json e pedido-indisponivel.json usados nas verificações
scripts/        rodar_tudo.py e gerar_evidencias.py
```

## Como rodar

Requisito: Python 3.8 ou superior e `curl` (no PowerShell, use `curl.exe`).

**Tudo de uma vez** (Cardápio 8081 e 8091, Pedidos 8082, Avisos 8083 e 8084):

```bash
python scripts/rodar_tudo.py
curl -i -X POST http://localhost:8082/pedidos -H "Content-Type: application/json" --data "@testes/pedido.json"
```

**Serviço por serviço** (cada um em um terminal; as portas e endereços vêm de variáveis de ambiente):

```bash
# Linux/macOS
PORTA=8081 python servicos/cardapio/app.py
PORTA=8091 python servicos/cardapio/app.py
PORTA=8083 NOME=avisos-1 python servicos/avisos/app.py
PORTA=8082 CARDAPIO_URL=http://localhost:8081 ASSINANTES=http://localhost:8083/eventos python servicos/pedidos/app.py
```

```powershell
# Windows (PowerShell)
$env:PORTA=8081; python servicos/cardapio/app.py
$env:PORTA=8083; $env:NOME="avisos-1"; python servicos/avisos/app.py
$env:PORTA=8082; $env:CARDAPIO_URL="http://localhost:8081"; $env:ASSINANTES="http://localhost:8083/eventos"; python servicos/pedidos/app.py
```

| Serviço | Variáveis de ambiente |
|---|---|
| Cardápio | `PORTA` |
| Pedidos | `PORTA`, `CARDAPIO_URL`, `ASSINANTES` (opcional, endereços separados por vírgula), `PEDIDOS_DB` (opcional) |
| Avisos | `PORTA`, `NOME` (opcional) |

**Verificação automática:** `python scripts/gerar_evidencias.py` sobe os serviços, executa as verificações das
Missões 2, 3 e 4 com asserts e regrava os arquivos de `evidencias/`.

### Demonstração (derrubar o Avisos)

1. Suba o Cardápio, o Avisos e o Pedidos (comandos acima) e crie um pedido: a linha aparece na saída do Avisos.
2. Encerre o Avisos (Ctrl+C) e crie outro pedido: o Pedidos continua devolvendo `201`, e a falha de entrega só aparece no log dele.
3. Suba um segundo Avisos (`PORTA=8084`) e reinicie o Pedidos com `ASSINANTES=http://localhost:8083/eventos,http://localhost:8084/eventos`: os dois recebem o evento, sem alterar código.

## Decisões do grupo

- **Trilha do canal: A (sem infraestrutura).** O Avisos expõe `POST /eventos` e o Pedidos envia o evento a cada endereço de
  `ASSINANTES`, em segundo plano. Escolhemos a trilha A porque o laboratório pede uma demonstração simples, sem depender de
  instalar um broker, e ela já exercita o que importa: quem publica não espera resposta e não conhece o consumidor. A troca
  por um broker mudaria só a camada de envio e de recebimento; o contrato do evento continua igual.
- **Dados de cada serviço:** Cardápio em memória (dado de referência, igual em todas as instâncias), Pedidos em SQLite próprio e Avisos com registro próprio.
- **Pontos de falha tratados:** Cardápio fora do ar ou travado devolve `503` em até 2 s e nenhum pedido é criado; item inexistente ou indisponível devolve `422`; Avisos fora do ar não afeta o `201` do pedido; o Avisos ignora evento repetido (mesmo `id`), porque a entrega pode ser repetida.

### Prova de fogo (Missão 3)

_A preencher pelo grupo: com qual grupo e em qual linguagem o Pedidos foi testado apontando `CARDAPIO_URL` para o Cardápio
de outro grupo, e o resultado do POST. Este teste depende de um colega e não foi feito neste repositório._

## Arquitetura

As duas visões estão em `arquitetura/` (SVG, e o código-fonte em Mermaid nos arquivos `.mmd`). Traço contínuo é chamada
síncrona, traço tracejado é evento, e cada seta leva o nome do contrato.

**Estrutura**

```mermaid
flowchart LR
    cliente([Cliente])
    ped[Pedidos<br/>porta 8082]
    car[Cardápio<br/>instâncias 8081 e 8091]
    dbp[(pedidos.db<br/>só do Pedidos)]
    dbc[(itens em memória<br/>só do Cardápio)]
    canal{{Canal de eventos<br/>POST /eventos · ASSINANTES}}
    av1[Avisos 1<br/>porta 8083]
    av2[Avisos 2<br/>porta 8084]

    cliente -- "pedidos.yaml" --> ped
    ped -- "cardapio.yaml" --> car
    ped --- dbp
    car --- dbc
    ped -. "pedido-confirmado.json" .-> canal
    canal -. "pedido-confirmado.json" .-> av1
    canal -. "pedido-confirmado.json" .-> av2
```

**Sequência de um pedido, com o caminho de falha do Cardápio**

```mermaid
sequenceDiagram
    actor C as Cliente
    participant P as Pedidos
    participant K as Cardápio
    participant A as Avisos

    C->>P: POST /pedidos (pedidos.yaml)
    P->>K: GET /itens/{id} (cardapio.yaml), tempo limite 2 s
    alt o Cardápio responde e o item está disponível
        K-->>P: 200 item
        Note over P: calcula o total e grava em pedidos.db
        P-->>C: 201 pedido confirmado
        P--)A: evento cantina.pedido.confirmado (pedido-confirmado.json)
        Note over A: registra "Pedido N confirmado, total R$ X"
    else item inexistente, indisponível ou Cardápio sem resposta
        P-->>C: 422 (item inválido) ou 503 (Cardápio fora). Nenhum pedido é criado
    end
```

## Matriz de princípios (Erl, 2007)

| Princípio | Onde aparece no código |
|---|---|
| Contrato padronizado | `contratos/` define as três interfaces (OpenAPI e CloudEvents) e entrou no Git antes de qualquer serviço; os serviços seguem os formatos e códigos de erro do contrato. |
| Baixo acoplamento | O Pedidos só conhece o contrato do Cardápio e o endereço em `CARDAPIO_URL` (`consultar_item` em `servicos/pedidos/app.py`); o Avisos não conhece o Pedidos, só o formato do evento. |
| Abstração | Os contratos mostram operações, entradas, saídas e erros. SQLite, memória e a ordem das consultas são detalhes internos que podem mudar sem alterar o contrato. |
| Reuso | O Cardápio serve ao Pedidos hoje e serviria a qualquer outro consumidor; o evento de pedido confirmado alimenta um segundo consumidor do Avisos sem mudar uma linha do Pedidos (`evidencias/missao4.txt`). |
| Autonomia | Cada serviço tem dados próprios (`pedidos.db`, itens em memória, registro do Avisos), porta e configuração por variável de ambiente, e sobe ou cai sozinho (`evidencias/missao3.txt` e `missao4.txt`). |
| Ausência de estado | Nenhum serviço guarda sessão de quem chamou; duas instâncias do Cardápio respondem exatamente o mesmo (`evidencias/missao2.txt`). |
| Descoberta | Os contratos em `contratos/` funcionam como catálogo; o endereço do outro serviço vem de configuração (`CARDAPIO_URL`, `ASSINANTES`) e cada serviço expõe `GET /saude`. |
| Composição | O Pedidos compõe o Cardápio (preço e disponibilidade) e publica o evento que o Avisos consome, tratando falhas com `422` e `503` (`calcular_pedido` em `servicos/pedidos/app.py`). |

## Evidências

- `evidencias/missao2.txt`: cinco chamadas ao Cardápio, nas instâncias 8081 e 8091.
- `evidencias/missao3.txt`: pedido `201`, consulta `200`, item indisponível `422`, Cardápio derrubado e travado `503` em até 2 s.
- `evidencias/missao4.txt`: linha do Avisos, pedido `201` com o Avisos fora do ar, dois consumidores e evento repetido.

## Uso de IA

Parte do código, dos contratos e deste README foi elaborada com apoio do Claude (Anthropic). _(Ajuste este parágrafo para
descrever, com as suas palavras, o que o grupo usou e conferiu, conforme as regras da disciplina.)_
