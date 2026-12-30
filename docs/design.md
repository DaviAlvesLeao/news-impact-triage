# News Impact Triage: design

- **Data:** 2026-12-29
- **Status:** aprovado por Davi em 2026-12-29
- **Marcação:** itens com **[proposta]** são sugestões e podem ser mudados. Os demais já estão decididos.

## 1. Intenção

Quarto projeto do portfólio de Davi, voltado a vagas de Forward Deployed Engineer (FDE) e AI Engineer, com público internacional. Os anteriores mostram busca com IA, um agente em uma operação e confiabilidade. Este mostra **machine learning clássico em produção**: rótulos próprios, comparação de modelos, custo dos erros, revisão humana e retreino.

Nasce do `setiment-noticias`, um protótipo privado que classifica notícias sem nunca ter medido se acerta. Também serve de estudo: Davi precisa conseguir explicar cada decisão em uma entrevista.

## 2. Problema e usuário **[proposta]**

**Usuário:** analista de comunicação de uma distribuidora de energia. A Enel no Brasil é o exemplo, com notícias públicas.

Toda manhã o analista precisa saber quais notícias exigem resposta. O sentimento do texto não responde isso. No protótipo, "Justiça derruba liminar e mantém processo que pode tirar concessão da Enel" saiu como **neutra**: o tom é neutro, mas o impacto para a empresa é péssimo.

O sistema separa o que o analista precisa ler do que pode ignorar. Ele não responde à imprensa nem decide nada.

## 3. Objetivos e limites

**Objetivos**
1. Classificar o impacto da notícia para a empresa, não o tom do texto.
2. Medir quantas notícias negativas cada solução encontra e quanta leitura ela exige.
3. Verificar se a cascata vale a complexidade, em comparação com cada modelo sozinho.
4. Usar as correções do analista para melhorar o modelo e perceber quando ele piora.

**Fora da versão 1 [proposta]**
- Redes sociais, mapas, reconhecimento de entidades, alertas e resumos.
- Mais de uma empresa. O nome e os termos de busca ficam na configuração, mas só a Enel é avaliada.
- Resumo e texto das matérias. O sistema lê só o título, no produto e na avaliação. Um título pode esconder o que a matéria diz; o README deve citar esse limite.
- Notícias que afetam a empresa sem aparecer nas buscas por "Enel", como uma regra nova do setor.
- Vários usuários e login.

**O que seria fracasso, mesmo funcionando**
- Parecer mais um painel de análise de sentimento.
- Publicar só os números favoráveis ou esconder a incerteza de um teste pequeno.
- Sugerir vínculo com a Enel ou um cliente real. O README deve dizer que não há, e que os rótulos são a leitura de uma pessoa, não fatos sobre a empresa.
- Davi não conseguir explicar o código.

## 4. Abordagens consideradas

| Abordagem | A favor | Contra |
|---|---|---|
| A. Só LLM local | Sem treino, pronto rápido | Mais lento; parecido com os outros projetos |
| B. Só modelo treinado | Rápido, barato, ML clássico | Poucos exemplos; pode errar casos raros |
| **C. Cascata: treinado → LLM → pessoa (escolhida)** | Junta custo, qualidade e revisão humana | Mais peças |

Davi escolheu C. **O sistema atual, A e B são medidos separadamente antes.** Se C não vencer pela regra da seção 6.4, o resultado é publicado e o padrão passa a ser a solução mais simples.

## 5. Como funciona

```
busca → deduplicação → modelo treinado ── claramente não negativa → Skipped
                            │        └─── claramente negativa ────→ Needs attention
                            │ em dúvida
                            └→ LLM local ── negativa ─────────────→ Needs attention
                                   ├─ não negativa, e o treinado tende a concordar → Skipped
                                   └─ conflito ou falha ──────────→ Unsure (pessoa decide)
```

### 5.1 Coleta **[proposta]**
Busca RSS do Google Notícias com termos neutros da configuração: "Enel", "Enel Ceará", "Enel São Paulo" e "Enel Rio". Termos como "apagão" ficam de fora, porque aumentariam artificialmente as negativas.

Em 2026-12-29, testes com recorte por semana devolveram de 26 a 94 itens por busca. Também mostraram três cuidados:
- A fonte recusa muitas consultas seguidas (erro 429). A coleta espera entre elas e tenta de novo mais tarde.
- Comunicados do site da própria Enel aparecem nos resultados e são excluídos: não são imprensa.
- Boa parte dos títulos não cita a Enel. Buscar o nome no título não basta para saber se a notícia é relevante.

Cada notícia guarda título, veículo, data, link e termo de busca. A coleta diária e a coleta do conjunto rotulado usam os mesmos termos. Uma busca que falha ou volta vazia gera aviso e não derruba as outras.

### 5.2 Deduplicação e histórias **[proposta]**
- **Mesma notícia:** mesmo link ou mesmo título normalizado no mesmo veículo. Fica uma só.
- **Mesma história:** o mesmo fato em veículos diferentes, agrupado por semelhança do título em uma janela de três dias. Cada notícia é classificada, mas o analista vê um grupo, que assume o caso mais grave: negativo, depois em dúvida, depois os demais.

### 5.3 Rótulos **[proposta]**

| Rótulo | Quando usar |
|---|---|
| `not_relevant` | Não trata da Enel no Brasil. Inclui Enel de outros países e citação de passagem |
| `negative` | Pode prejudicar a imagem, a concessão ou as finanças: apagão, multa, processo, protesto, crítica |
| `neutral` | Trata da empresa sem ganho nem dano claro: desligamento programado, dado informativo |
| `positive` | Melhora a imagem: investimento, indicador melhor, prêmio |

Quando houver dúvida entre negativo e outro rótulo, vale negativo, porque perder uma negativa é o pior erro. As regras completas, com exemplos difíceis, ficam em um guia de rotulagem escrito antes de começar e ajustado só com os 50 primeiros itens, que depois são rotulados de novo.

### 5.4 Modelo treinado (B) **[proposta]**
Representação do título por um modelo de embeddings que entenda português, seguida de regressão logística. Treina em segundos e é fácil de explicar. Ajustar um BERT em português é uma comparação opcional, só se este ficar abaixo da meta.

O modelo dá uma probabilidade a cada um dos quatro rótulos, mas **a decisão usa só a probabilidade de `negative`**, calibrada. Sozinho, B tem um limite: acima dele, a notícia é mostrada; abaixo, vai para *Skipped*.

### 5.5 LLM local (A) e regra da cascata (C) **[proposta]**
**A:** `qwen2.5:7b` pelo Ollama, em qualquer API compatível com a da OpenAI. Recebe o título, o guia resumido e alguns exemplos do treino, e devolve em JSON o rótulo e uma justificativa curta. Temperatura zero. Sozinho, mostra as `negative` e manda respostas inválidas para *Unsure*.

**C** usa dois limites sobre a probabilidade de `negative` dada por B:

| Situação | Resultado |
|---|---|
| Abaixo do limite inferior | *Skipped*, sem LLM |
| Acima do limite superior | *Needs attention*, sem LLM |
| Entre os dois, LLM diz `negative` | *Needs attention* |
| Entre os dois, LLM diz outro rótulo e a probabilidade é menor que 50% | *Skipped* |
| Entre os dois, LLM diz outro rótulo e a probabilidade é de 50% ou mais | *Unsure* |
| Entre os dois, LLM fora do ar ou inválido duas vezes | *Unsure* |

Não importa se o LLM e B discordam entre `neutral`, `positive` e `not_relevant`: nenhum deles exige resposta. **Nada é descartado por causa de uma falha.**

### 5.6 Tela do analista **[proposta]**
Uma página simples, em inglês, com os títulos em português:
- **Needs attention:** negativas, com a justificativa quando houver.
- **Unsure:** as que a cascata não resolveu.
- **Skipped:** as demais, recolhidas, mas sempre acessíveis.

Cada notícia mostra quem decidiu (modelo, LLM ou pessoa) e botões para confirmar ou corrigir o rótulo. A decisão original nunca é apagada.

### 5.7 Correções, retreino e queda de qualidade **[proposta]**
- **Auditoria:** todo dia, 10% das notícias em *Skipped*, com no mínimo três (ou todas, se houver menos), vão para a revisão, sorteadas e sem mostrar o rótulo dado. Sem isso, um erro confiante nunca apareceria.
- **Retreino:** sob comando. Todas as correções entram no treino. Os limites, porém, são ajustados só com o treino original e a auditoria, que são amostras sorteadas; as demais correções vêm dos casos difíceis e distorceriam as probabilidades.
- **Troca de modelo:** depois da comparação final, as 200 notícias do teste viram um **conjunto de controle**, nunca usado em treino. O modelo novo só entra se, nele, não encontrar menos negativas nem exigir mais leitura que o atual. A versão anterior fica guardada. Como o controle é reutilizado, ele evita retrocessos, mas não serve como nova prova de qualidade.
- **Sinais de piora:** por semana, porcentagem enviada à pessoa e mistura de rótulos; por mês, negativas perdidas achadas na auditoria. Com tão poucos casos, isso só revela quedas grandes, e o README deve dizer isso. O projeto mostra os números; não retreina sozinho.

## 6. Dados e avaliação

As regras desta seção são fechadas **antes** da rotulagem, para que a conclusão não possa ser escolhida depois de ver os números.

### 6.1 Conjunto rotulado **[proposta]**
- **500 notícias**, rotuladas à mão por Davi, lendo só o título, como os modelos.
- **Período:** as 26 semanas anteriores ao início da coleta, com a mesma quantidade sorteada por semana. Se uma semana tiver poucas, usa-se o que houver e completa-se com as outras do mesmo lado da divisão.
- **Uma notícia por história.** Assim, cada item é um fato diferente, e a mesma história não aparece no treino e no teste.
- **Divisão por data:** as semanas mais recentes, somando 200 notícias, são o teste. As 300 anteriores são o treino. As datas de corte são fixadas antes de rotular.
- **Poucas negativas:** se o teste tiver menos de 60, mais notícias das mesmas semanas são sorteadas e somadas a ele, até 60 negativas ou o fim das notícias. Nada muda de lado, e o README informa a ampliação.
- O teste é rotulado **sem ver a resposta de nenhum modelo**. Limites, prompt e modelo são escolhidos por validação cruzada no treino, e os exemplos do prompt nunca são avaliados.
- **Concordância:** 50 notícias do treino são rotuladas de novo uma semana depois. O resultado é só informado no README, para dar noção da dificuldade. Não muda rótulos nem metas.

### 6.2 O que é comparado

| Solução | O que faz |
|---|---|
| Atual | Modelo de sentimento do protótipo, sobre os títulos que citam a Enel; o resto vai para *Skipped* |
| Ler o que cita a Enel no título | Sem IA: a alternativa manual mais simples |
| A | Só o LLM |
| B | Só o modelo treinado |
| C | A cascata |

Em "Atual", vale a regra do protótipo: abaixo de 70% de confiança, a notícia vira neutra e vai para *Skipped*.

### 6.3 Métricas **[proposta]**
Medidas por notícia, sem a ajuda do agrupamento.
- **Negativas encontradas:** das negativas reais, quantas aparecem em *Needs attention* ou *Unsure*. É a métrica principal.
- **Leitura necessária:** porcentagem das notícias que o analista precisa ler, **incluindo a auditoria** de 10% de *Skipped* nas soluções automáticas. A auditoria não conta como negativa encontrada.
- **Também:** acerto por rótulo, tempo por notícia e porcentagem resolvida em cada degrau da cascata.

As duas primeiras são sempre mostradas juntas, porque mandar tudo para a pessoa encontraria 100%.

### 6.4 Meta e regra de decisão **[proposta]**
**Meta:** encontrar pelo menos 95% das negativas no teste. Vale o valor medido, sempre publicado com o intervalo de confiança. Com 60 negativas, 95% significa perder três, e o intervalo vai de cerca de 86% a 99%.

**Limites:** B e C escolhem, na validação cruzada, os limites com menor leitura que encontrem 95%. Depois disso, ficam congelados. A não tem limite ajustável e entra como está.

**C vence se, no teste,** as duas condições valerem:
1. **Contra B:** lê menos, com o intervalo de confiança da diferença inteiro abaixo de zero, e não encontra mais de 3 pontos percentuais a menos.
2. **Contra A:** cumpre a meta e A não; ou as duas cumprem e C lê menos.

**Se C não vencer,** o padrão passa a ser B. Se B não cumprir a meta e A cumprir, passa a ser A. **Se nenhuma cumprir,** o padrão é a que encontrar mais negativas, e o README abre dizendo que a meta não foi atingida. O resultado é publicado em todos os casos.

### 6.5 O que é publicado **[proposta]**
Repositório novo e público, sem o histórico do protótipo. O conjunto de dados traz título, veículo, data, link e rótulo, nunca o texto das matérias. Antes de publicar, os termos de uso do Google Notícias são conferidos; se não permitirem, saem só links e rótulos, com um script que recupera os títulos.

### 6.6 Testes automáticos
Cobrem coleta com feeds gravados, deduplicação, agrupamento, regras da cascata, falhas do LLM, auditoria, correções e troca de modelo. Rodam na CI sem rede e sem LLM. A avaliação completa roda sob comando.

## 7. Arquitetura **[proposta]**

```
CLI e página web (FastAPI) → casos de uso → regras (cascata, grupos, auditoria)
                                  │
                                  └→ feeds · SQLite · modelo treinado · LLM
```

- **Tecnologia:** Python, FastAPI, SQLite e scikit-learn. SQLite basta para um usuário e esse volume.
- **Fronteira:** as regras não dependem de FastAPI, banco, scikit-learn ou LLM.
- **Do protótipo:** aproveita as ideias de coleta e deduplicação, reescritas com testes. O protótipo continua privado e intacto.
- **Rastreio:** cada classificação guarda a versão do modelo, do prompt e dos limites.
- **Custo zero:** tudo roda na máquina de Davi, com 6 GB de memória de vídeo.

## 8. Etapas **[proposta]**

| Etapa | Entrega | Conceitos |
|---|---|---|
| 1 | Coleta, deduplicação, guia e ferramenta de rotulagem | Dados de treino e amostragem (Designing ML Systems) |
| 2 | Avaliação do sistema atual, de A e de B | Bases de comparação e métricas (Designing ML Systems, AI Engineering) |
| 3 | Cascata e tela do analista | Limites, calibração e fronteiras (Arquitetura limpa) |
| 4 | Auditoria, retreino, sinais de piora e README | Mudança dos dados e aprendizado contínuo (Designing ML Systems) |

As quatro etapas formam a versão 1. Na etapa 2, a comparação usa só a validação cruzada; o teste é aberto uma vez, na etapa 3, com todas as soluções prontas.

## 9. Idioma e documentação

Código, README, guia de rotulagem e ADRs em inglês. Os títulos ficam em português, com tradução nos exemplos do README. Este design fica em português, para a aprovação. O README abre com a tabela de resultados.

## 10. O que fica com quem constrói

Modelo de embeddings, medida de semelhança e corte dos grupos, método de calibração, estrutura de pastas, nomes internos, horário da coleta e aparência da tela.
