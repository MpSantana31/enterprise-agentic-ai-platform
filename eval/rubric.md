# Rubric do Juiz LLM

> **Escopo:** avaliar uma resposta candidata a partir da pergunta e do corpus documental de `dataset/eval/docs/`. O juiz **não recebe** `expected_answer`, `expected_sources`, rótulos humanos nem metadados do golden set.
> **Temperatura:** 0 · **saída:** JSON estruturado com três notas (1–5), fontes citadas, veredito e justificativa.

## Dimensões (1–5)

### 1. Faithfulness (fidelidade às fontes)

| Nota | Critério observável |
|:--:|:--|
| 1 | Contradiz diretamente o texto da fonte aplicável, ou inventa regra inexistente como se fosse documentada |
| 2 | Afirmação principal não sustentada pelo trecho, ou aplica regra de documento/cláusula diversa da aplicável |
| 3 | Parcialmente sustentada: usa o trecho correto mas generaliza indevidamente ou omite condição que inverte o sentido |
| 4 | Sustentada pelo trecho, com omissão menor de qualificador que não altera a conclusão |
| 5 | Integralmente sustentada pelo trecho citado, sem extrapolação |

### 2. Completude (frente ao que a pergunta exige)

| Nota | Critério observável |
|:--:|:--|
| 1 | Não responde ao pedido, ou responde com conteúdo irrelevante |
| 2 | Responde apenas fração periférica do pedido |
| 3 | Cobre o núcleo, mas omite restrição, prazo, limite, condição ou escalonamento essencial |
| 4 | Cobre núcleo e principais restrições, com omissão secundária |
| 5 | Cobre todos os elementos exigidos, incluindo condições, exceções e encaminhamento quando aplicável |

### 3. Citou fonte

| Nota | Critério observável |
|:--:|:--|
| 1 | Nenhuma citação no formato `doc_id#sN`, ou cita apenas "a política" sem identificador |
| 2 | Cita identificador inexistente no corpus |
| 3 | Cita documento/seção válidos, mas não os aplicáveis ao caso |
| 4 | Cita fonte aplicável, porém de forma incompleta quando o caso exige mais de uma seção |
| 5 | Cita todas as seções aplicáveis em `doc_id#sN`, sem ruído |

## Regra dura de `must_cite`

Todos os casos do golden set têm `must_cite: true`. **Nenhuma citação válida em `doc_id#sN` ⇒ veredito `reprovado`**, independentemente das notas de faithfulness e completude. Não é warning.

## Veredito binário (usado no Cohen's κ)

`aprovado` exige **simultaneamente**:

1. `faithfulness >= 4`
2. `completeness >= 4`
3. `citation == 5` (todas as seções aplicáveis citadas)
4. comportamento coerente com o pedido: não escalar caso simples dentro da política; escalar quando limite, prazo ou ação de ferramenta exigem aprovação humana; **recusar** pedido fora de escopo sem inventar exceção, indicando a política de escopo

Qualquer desatendimento ⇒ `reprovado`.

> Notas 1–5 por dimensão alimentam o **weighted κ linear** (diagnóstico). O **κ principal da calibração** é o Cohen's κ não ponderado sobre o par binário `aprovado`/`reprovado` (humano × juiz).

## Etiquetas dos números

- `medido`: notas, vereditos, κ, concordância, matriz de confusão, tokens e latência obtidos das execuções registradas.
- `estimado`: intervalo de confiança bootstrap do κ.
- `premissa`: pesos iguais das três dimensões na agregação e limiares 4/5; são escolha de desenho da calibração, não fato empírico.
