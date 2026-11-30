# Ferramentas

Ferramentas locais em Python, sem dependências externas:

- `inspect_szs.py` — lista os membros dos arquivos Yaz0/SARC `.szs` e inspeciona um MSBT de exemplo.
- `extract_msbt_texts.py` — extrai as entradas MSBT dos arquivos `*USen.release.szs` para o CSV do projeto, preservando IDs, labels, quebras de linha e códigos especiais como marcadores.
- `apply_translation_batch.py` — aplica um lote JSON ao CSV e valida que os códigos especiais e quebras de linha explícitas foram preservados.
- `build_test_mod.py` — recompõe MSBT/SARC/Yaz0 e monta overlays para Eden e Atmosphère/LayeredFS em `dist/` (inclui ZIP para o cartão SD).
- `check_text_fit.py` — sinaliza linhas traduzidas muito maiores que as originais; é uma triagem, não substitui o teste visual.
- `build_progress_workbook.py` — gera a planilha Excel de resumo, progresso por arquivo, textos traduzidos e pendentes.

Exemplo de extração para Splatoon 2:

```powershell
python tools/extract_msbt_texts.py --input "private-input/splatoon-2/Message" --output "games/splatoon-2/pt-BR/strings.csv"
python tools/check_text_fit.py "games/splatoon-2/pt-BR/strings.csv"
python tools/build_test_mod.py
```

O empacotamento do overlay de teste está implementado; a validação final de carregamento, fontes e layout depende de testar no jogo.

Ao adicionar ferramentas ou scripts, documente versão, origem, uso legítimo e comandos não destrutivos. Não inclua executáveis proprietários, arquivos do jogo, dumps ou chaves neste projeto.
