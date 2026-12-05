# GPT-2's tokenizer files

`vocab.bpe` and `encoder.json` are the two vocabulary files OpenAI published
with GPT-2. The field's tokenizer (`../tokenizer_bpe.py`) cuts text with them,
then keeps the pieces its checkpoint was trained on.

They ship here so that starting Mati never needs the network.

| File | Size | sha256 |
|---|---|---|
| `vocab.bpe` | 456,318 bytes | `1ce1664773c50f3e0cc8842619a93edc4624525b728b188a9e0be33b7726adc5` |
| `encoder.json` | 1,042,301 bytes | `196139668be63f3b5d6574427317ae82f612a97c5d1cdaf36ed2256dbf636783` |

The hashes are the ones tiktoken pins for `gpt2`, and they are checked on every
load.

**Licence:** OpenAI's Modified MIT License, reproduced in `LICENSE` beside them
(from https://github.com/openai/gpt-2).
