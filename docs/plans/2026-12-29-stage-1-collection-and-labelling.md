# Etapa 1: coleta, histórias e rotulagem. Plano de implementação

**Goal:** coletar notícias sobre a Enel, sortear uma amostra justa e rotular 500 títulos, com treino e teste já separados.

**Architecture:** regras de texto, histórias e sorteio são código puro. Google Notícias e SQLite ficam em adaptadores. Uma CLI reúne coleta, sorteio e rotulagem; a página web só nasce na etapa 3.

**Tech Stack:** Python 3.12, httpx, defusedxml, SQLite (biblioteca padrão), pytest e ruff. Sem modelo de IA nesta etapa.

**Spec:** [`docs/design.md`](../design.md), seções 5.1 a 5.3, 6.1 e 7.

## Global Constraints

- Código, guia, documentação pública e commits em inglês; títulos em português.
- `news_triage.domain` só importa a biblioteca padrão e ele mesmo.
- Buscas: exatamente `Enel`, `Enel Ceará`, `Enel São Paulo` e `Enel Rio`. Nada de termos como "apagão".
- Rótulos: exatamente `not_relevant`, `negative`, `neutral` e `positive`.
- A rotulagem mostra só o título: sem veículo, data, link ou se o item é de treino ou teste.
- `data/` fica fora do Git, exceto `data/sample-manifest.json`, que não contém títulos. A publicação dos dados é decidida na etapa 4.
- Datas em UTC. Todo sorteio recebe uma semente. O relógio e a espera são recebidos de fora, para os testes não esperarem.
- Os testes não acessam a rede.
- Nenhum `git push` nem repositório no GitHub sem pedido de Davi.

## Decisões que o design deixava em aberto

1. **Mesma história:** proporção de palavras em comum entre dois títulos (Jaccard) de pelo menos **0,40**, em até três dias. Cada palavra é reduzida às seis primeiras letras, sem acentos, para juntar "reconhece" e "reconheceu". Em um teste com 92 títulos reais, os pares vistos entre 0,44 e 0,58 eram do mesmo fato. Falta conferir a faixa de 0,25 a 0,45, o que é feito na tarefa 6.
2. **Comparação com a primeira notícia do grupo**, não com qualquer uma. Isso evita que A pareça com B, B com C, e fatos diferentes acabem juntos.
3. **Divisão:** as 10 semanas mais recentes são o teste, com 20 notícias cada. As 16 anteriores são o treino: 18 ou 19 cada, somando 300.
4. **Fronteira:** uma história de treino dos sete dias antes do corte sai se for parecida com alguma do teste. Um caso que dura semanas não pode aparecer dos dois lados.
5. **Rotulagem no terminal**, com uma tecla por rótulo.
6. **Resposta com 100 itens** indica que a busca foi cortada. O período é dividido ao meio e consultado de novo, até chegar a um dia.

## Review Focus

1. A fonte bloqueia no meio da coleta (429): nada se perde, e rodar de novo continua de onde parou. (Tarefa 3)
2. O título contém " - " além do veículo no fim: só o veículo é removido. (Tarefa 3)
3. Não há histórias suficientes: o sorteio para e mostra a contagem por semana, sem completar com repetidas. (Tarefa 4)
4. O terminal fecha no meio da rotulagem: cada resposta já está gravada. (Tarefa 5)
5. Uma tecla errada: dá para voltar e corrigir, e a resposta anterior continua no histórico. (Tarefa 5)

## Ordem

```
1 base e texto → 2 histórias → 3 coleta → 4 sorteio → 5 rotulagem → 6 coleta real e conferência → 7 rotulagem real
```

## Arquivos

```
src/news_triage/
  domain/models.py         Article, Label, Split
  domain/text.py           normalização e palavras do título
  domain/stories.py        agrupamento
  domain/sampling.py       semanas, divisão e sorteio
  adapters/google_news.py  consulta e leitura do RSS
  adapters/store.py        SQLite
  application/collect.py   coleta por períodos
  application/labelling.py rodadas de rotulagem
  cli.py                   comando `news-triage`
docs/labelling-guide.md
```

---

### Tarefa 1: base do projeto e texto

**Files:** Create `pyproject.toml`, `Makefile`, `.gitignore`, `README.md`, `.github/workflows/ci.yml`, `domain/models.py`, `domain/text.py`; Test `tests/domain/test_text.py`, `tests/domain/test_boundaries.py`

**Interfaces, Produces:**
```python
class Label(StrEnum): NOT_RELEVANT, NEGATIVE, NEUTRAL, POSITIVE   # valores em minúsculas
class Split(StrEnum): TRAIN, TEST

@dataclass(frozen=True)
class Article:
    id: str; title: str; outlet: str; outlet_domain: str
    published_at: datetime; url: str; query: str

def normalize_title(title: str) -> str
def story_words(title: str) -> frozenset[str]
```

- [ ] `git init -b main`, commit de `docs/` e criação do branch `stage-1-collection-labelling`.
- [ ] Configurar o projeto como no `invoice-exception-desk` (setuptools, ruff com as mesmas regras, `make install|test|lint`, CI sem banco). Script: `news-triage = "news_triage.cli:main"`. O README tem só propósito, situação e a frase de que não há vínculo com a Enel.
- [ ] Escrever os testes, que devem falhar:
```python
def test_normalize_ignores_case_accents_and_punctuation():
    assert normalize_title("  Justiça VÊ falhas: Enel! ") == "justica ve falhas enel"

def test_story_words_drop_common_words_and_company_name():
    assert story_words("Justiça reconhece falhas da Enel em SP") == {"justic", "reconh", "falhas"}

def test_story_words_keep_numbers():
    assert "160" in story_words("Ceará registrou 160 mil raios")
```
- [ ] Implementar. Palavras ignoradas: artigos, preposições e conjunções comuns, `enel`, `sp` e `rio`; palavras de uma letra também saem.
- [ ] `test_boundaries.py`: percorrer os imports de `domain/` com `ast` e falhar se houver algo fora da biblioteca padrão e de `news_triage.domain`.
- [ ] `make test lint` passa. Commit: `feat: project skeleton and title normalization`.

### Tarefa 2: histórias

**Files:** Create `domain/stories.py`; Test `tests/domain/test_stories.py`

**Interfaces, Produces:**
```python
def similarity(a: str, b: str) -> float          # 0.0 se um dos títulos ficar sem palavras
def group_stories(articles: Iterable[Article], threshold: float = 0.40,
                  window: timedelta = timedelta(days=3)) -> list[list[Article]]
```

- [ ] Escrever os testes, que devem falhar:
  - "Justiça vê falhas da Enel em apagão que deixou 2,2 milhões de casas sem luz" e "Justiça condena Enel por falhas durante apagão que deixou 2,2 milhões sem energia", no mesmo dia: um grupo.
  - Os mesmos títulos com quatro dias de diferença: dois grupos.
  - "Enel Rio leva cinema ao ar livre à Praça São Pedro" e "Furtos de energia crescem 7% na área da Enel Rio": dois grupos.
  - A parecido com B, B com C, mas A não com C: C fica fora do grupo de A.
  - A mesma lista em outra ordem gera os mesmos grupos.
  - Dois títulos só com palavras ignoradas não se juntam.
- [ ] Implementar: ordenar por data e `id`; cada notícia entra no grupo cuja primeira notícia é a mais parecida, se passar do limite e estiver na janela; senão, abre um grupo.
- [ ] Testes passam. Commit: `feat: group headlines into stories`.

### Tarefa 3: coleta

**Files:** Create `adapters/google_news.py`, `adapters/store.py`, `application/collect.py`, `cli.py`; Test `tests/adapters/test_google_news.py`, `tests/adapters/test_store.py`, `tests/application/test_collect.py`, `tests/fixtures/google_news.xml`

**Interfaces, Produces:**
```python
class RateLimited(Exception): ...
class FeedError(Exception): ...
class GoogleNews:
    def __init__(self, client: httpx.Client): ...
    def search(self, query: str, start: date, end: date) -> list[Article]   # start <= dia < end

class Store:
    def __init__(self, path: Path): ...
    def add_articles(self, articles: list[Article]) -> int                  # quantas eram novas
    def articles(self) -> list[Article]
    def record_window(self, query: str, start: date, end: date, status: str, count: int) -> None
    def done_windows(self) -> set[tuple[str, date, date]]

@dataclass(frozen=True)
class CollectReport: new: int; failed: list[tuple[str, date, date]]; empty: list[tuple[str, date, date]]
def collect(source, store, queries, windows, sleep, pause=5.0) -> CollectReport
```

- [ ] Montar a fixture com itens **inventados** na estrutura real: `title` com " - Veículo" no fim, `link`, `guid`, `pubDate` e `source url`.
- [ ] Testes do adaptador: 
  - A URL usa `after:` e `before:`, `hl=pt-BR`, `gl=BR` e `ceid=BR:pt-419`.
  - `"Aneel - reunião sobre a Enel - O Povo"`, com veículo "O Povo", vira `"Aneel - reunião sobre a Enel"`.
  - Itens fora do período são descartados.
  - Itens cujo domínio é ou termina em `enel.com`, `enel.com.br` ou `enelx.com` são descartados; `painelnoticias.com.br` permanece.
  - Item sem data ou título é ignorado, sem perder os outros.
  - 429 gera `RateLimited`; XML inválido, página HTML e outros erros HTTP geram `FeedError`.
- [ ] Testes do banco: o mesmo `id` duas vezes entra uma vez; o mesmo título normalizado no mesmo veículo também; em outro veículo, entram os dois.
- [ ] Testes da coleta, com fonte e espera falsas:
  - Espera 5 s entre consultas.
  - Em `RateLimited`, espera 60, 120 e 240 s; depois registra o período como falho e **encerra a coleta**, porque a fonte continua bloqueando. Os períodos restantes ficam pendentes.
  - `FeedError` registra a falha e segue.
  - Uma segunda execução consulta só o que não terminou.
  - 100 itens em um período de sete dias geram duas consultas menores; em um dia só, aceita e avisa.
  - Notícias e registro do período são gravados na mesma transação.
- [ ] Implementar, com `defusedxml` para ler o RSS. O `id` é o `guid`.
- [ ] CLI: `news-triage collect backfill --end AAAA-MM-DD` (26 semanas antes da data) e `news-triage collect daily` (últimos dois dias, sem usar `done_windows`). Os dois mostram novas, vazias e falhas, e saem com código 1 se algo falhou.
- [ ] Testes passam. Commit: `feat: resumable news collection`.

### Tarefa 4: sorteio

**Files:** Create `domain/sampling.py`; Modify `adapters/store.py`, `cli.py`; Test `tests/domain/test_sampling.py`

**Interfaces, Produces:**
```python
class NotEnoughStories(Exception): per_week: dict[date, int]
@dataclass(frozen=True)
class SampleItem: article: Article; split: Split; week: date
def draw_sample(stories: list[list[Article]], end: date, seed: int,
                train_weeks=16, test_weeks=10, train_size=300, test_size=200) -> list[SampleItem]
def extend_test(stories, sample: list[SampleItem], end: date, seed: int, count: int) -> list[SampleItem]

# Store
def save_sample(self, items: list[SampleItem]) -> None   # recusa sobrescrever
def add_to_sample(self, items: list[SampleItem]) -> None
def sample(self) -> list[SampleItem]
```

- [ ] Escrever os testes, que devem falhar:
  - Com histórias de sobra: 300 de treino, 200 de teste, 20 por semana de teste e 18 ou 19 por semana de treino.
  - No máximo uma notícia por história, e a mesma semente repete o resultado.
  - Toda notícia de treino é anterior a todas as de teste. A história pertence à semana da sua primeira notícia; se ela cruza o corte, sai da amostra.
  - Uma semana fraca é completada por outras **do mesmo lado**.
  - Uma história de treino a cinco dias do corte e parecida com uma do teste sai; a dez dias, fica.
  - Histórias insuficientes em um lado geram `NotEnoughStories`, com a contagem por semana.
  - `extend_test` só usa semanas de teste, nunca repete uma história e devolve menos itens se elas acabarem.
- [ ] Implementar. A notícia que representa a história é sorteada, para não favorecer o veículo mais rápido.
- [ ] CLI (todos aceitam `--threshold`, padrão 0,40): `sample check` mostra notícias e histórias por semana e se a amostra é possível, sem gravar nada. `sample pairs` lista até 40 pares com semelhança de 0,25 a 0,45, do maior para o menor. `sample draw --end … --seed …` grava a amostra e `data/sample-manifest.json` (datas, corte, semente, limite de semelhança e contagens; sem títulos).
- [ ] Testes passam. Commit: `feat: weekly sample with a time-based split`.

### Tarefa 5: guia e rotulagem

**Files:** Create `application/labelling.py`, `docs/labelling-guide.md`; Modify `adapters/store.py`, `cli.py`; Test `tests/application/test_labelling.py`

**Interfaces, Produces:**
```python
class Round(StrEnum): CALIBRATION, MAIN, AGREEMENT
class Labelling:
    def __init__(self, store: Store, now: Callable[[], datetime], seed: int): ...
    def queue(self, round: Round) -> list[SampleItem]
    def answer(self, item_id: str, round: Round, label: Label) -> None
    def progress(self) -> dict[Round, tuple[int, int]]     # feitos, total
    def test_negatives(self) -> int

# Store: tabela labels só recebe inserções; vale a mais recente por item e rodada
def add_label(self, item_id: str, round: str, label: str, at: datetime) -> None
def labels(self, round: str) -> dict[str, tuple[Label, datetime]]
```

**Rodadas:**
- `calibration`: 50 itens de treino sorteados. Servem para ajustar o guia.
- `main`: os 500, inclusive esses 50, em ordem sorteada, com treino e teste misturados. Só abre depois que a calibração termina.
- `agreement`: 50 itens de treino fora da calibração, cada um liberado sete dias depois de rotulado na `main`.

- [ ] Escrever os testes, que devem falhar: o tamanho e a composição de cada rodada; `main` vazia antes do fim da calibração; `agreement` libera no sétimo dia e não no sexto; uma nova resposta substitui a anterior e o histórico guarda as duas; reabrir o banco mantém as respostas; `test_negatives` conta só o teste na rodada `main`.
- [ ] Teste da CLI com teclado falso: a tela contém o título e **não** contém veículo, data, link nem "train"/"test"; `1` a `4` rotulam; `u` volta um item; `s` deixa para o fim; `q` sai; outra tecla não grava nada.
- [ ] Implementar `news-triage label calibration|main|agreement`, `label status` e `label export` (JSONL em `data/labels/`, como cópia de segurança).
- [ ] Implementar `sample extend-test`: exige a `main` completa; se o teste tiver menos de 60 negativas, sorteia mais 20, registra a ampliação no manifesto e as põe na fila `main`. Com 60 ou mais, não faz nada. Testar os dois casos.
- [ ] Escrever o guia em inglês: a pergunta central ("Would this headline, as written, hurt the company in Brazil?"), os quatro rótulos do design e estas regras para casos difíceis:

| Caso | Rótulo |
|---|---|
| Queda de energia, mesmo causada por tempestade | `negative` |
| Desligamento programado | `neutral` |
| Aumento de tarifa ligado à empresa | `negative` |
| Processo, multa, dívida ou risco à concessão | `negative` |
| Concessão renovada ou decisão favorável | `positive` |
| Furto de energia e prisões | `neutral` |
| Crítica de político ou de moradores | `negative` |
| Enel no exterior, sem efeito citado no Brasil | `not_relevant` |
| Dúvida entre negativo e outro rótulo | `negative` |

- [ ] Testes passam. Commit: `feat: labelling rounds and guide`.

### Tarefa 6: coleta real e conferência

Aqui o projeto pode parar para uma decisão. **Nada é rotulado antes de ela terminar.**

- [ ] Ler os termos de uso do Google Notícias e registrar em `docs/adr/0001-news-source.md` o que permitem sobre consulta automática e publicação de títulos. Se a consulta automática for proibida, **parar e consultar Davi**.
- [ ] `news-triage collect backfill --end 2026-12-28`. São 104 consultas, cerca de 10 minutos sem bloqueio. Repetir depois se a fonte bloquear.
- [ ] `news-triage sample pairs`: conferir os pares. Se pares do mesmo fato ficarem abaixo de 0,40, ou de fatos diferentes acima, ajustar o limite antes do sorteio e registrar o motivo em `docs/adr/0002-story-grouping.md`.
- [ ] `news-triage sample check`:
  - **Dá 300 + 200:** seguir.
  - **Não dá:** parar e levar a contagem a Davi, com duas saídas: ampliar para 52 semanas, mantendo a proporção entre treino e teste, ou reduzir a amostra. As duas mudam o design.
- [ ] `news-triage sample draw --end 2026-12-28 --seed 20261229`. Commit do manifesto e dos ADRs: `docs: record news source, story threshold and sample`.

### Tarefa 7: rotulagem real

- [ ] Rotular os 50 da calibração. Ajustar o guia onde houve dúvida e fazer commit: `docs: freeze labelling guide after calibration`.
- [ ] Rotular os 500 da rodada `main`, em quantas sessões forem necessárias. `label export` ao fim de cada uma.
- [ ] `sample extend-test`, se necessário, até 60 negativas ou o fim das histórias.
- [ ] Sete dias depois, rotular os 50 de `agreement`. Isso não bloqueia o início da etapa 2.

## Pronto quando

- `make test lint` e a CI passam sem rede.
- `label status` mostra a `main` completa.
- O manifesto registra datas, semente, limite e contagens, e está no Git.
- Nenhum título, banco ou rótulo está no Git.
