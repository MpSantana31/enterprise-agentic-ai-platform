# Manifesto de Calibração do Juiz — D2

## Amostra

- Origem: `dataset/eval/dev.jsonl` (30 casos; `held_out.jsonl` intocado).
- Seleção: estratificada por categoria (8 contrato, 8 reembolso, 7 dúvida operacional, 7 fora de escopo), `random.Random(20261228)`, com troca determinística para cobrir as 5 classes de erro.
- Arquivo: `dataset/eval/calibration/sample.jsonl` · SHA-256 `211c24ba1b745f0802210dc7c528795900665f0fdfb0c41c644ed3ecb8fb1038` (medido).
- Candidatas: `dataset/eval/calibration/responses.jsonl` — 30 respostas controladas/sintéticas, 14 aprovadas e 16 reprovadas, construídas a partir dos casos do dev (premissa de desenho para balancear prevalência).
- Rótulos de referência: `dataset/eval/calibration/human_labels.jsonl` — rubric 1–5 + veredito binário, produzidos como rascunho autoral seguindo `eval/rubric.md`; **pendentes de conferência humana** para que o κ seja estritamente humano × juiz.

## Execução do juiz

- Base URL: `https://uncensoredlabs.dev/v1` · modelo: `qwen4-35b-a3b-abliterated` (medido: configurado no ambiente).
- `temperature: 0` · `seed: 20261228` · `max_tokens: 2500` · sem tool calling, apenas chat/completions.
- Cegueira: o prompt contém somente rubric, corpus (`docs/`), pergunta e resposta candidata.
- Hash do prompt por caso: registrado em `judge_labels.jsonl` (`prompt_sha256`).
- Tokens e latência por chamada: registrados com etiqueta `medido`; custo em USD fica `nao_disponivel` porque o provedor não publicou preço neste ambiente.

## Regra dura

Nenhuma citação válida `doc_id#sN` ⇒ `citation = 1` e `verdict = reprovado`, aplicada no prompt e reforçada no código.
