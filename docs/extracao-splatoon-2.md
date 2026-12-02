# Extração de textos — Splatoon 2

- Jogo/build: Splatoon 2, versão 5.5.2 (conforme informado pelo usuário).
- Origem: dump local do Eden; os arquivos de origem foram copiados sem alteração para `private-input/`.
- Idioma-fonte: inglês dos EUA (`USen`).
- Arquivos: `CommonMsg_USen.release.szs` e `LayoutMsg_USen.release.szs`.
- Resultado: 331 arquivos MSBT analisados, 9.211 entradas catalogadas; 6 entradas estão vazias no original.
- Progresso: 2.672 entradas traduzidas nos lotes `001` a `087`; os lotes de revisão de layout estão identificados nos nomes dos arquivos.

O extrator descompacta Yaz0, lê os arquivos SARC/MSBT, mantém os IDs e labels, representa códigos de controle como `{TAG:...}` / `{END:...}` e converte quebras de linha explícitas para `\n`. O aplicador de lotes recusa traduções que omitam esses marcadores.

Os arquivos originais ficam em `private-input/` e não devem ser incluídos em commits nem distribuídos. O CSV é um catálogo de trabalho; a tradução ainda precisa de revisão, testes de tamanho/layout e posterior integração no formato do jogo.
