# Teste no Nintendo Switch

O pacote do Eden (`load/<title-id>/...`) não pode ser copiado diretamente para o Switch. Para Atmosphère/LayeredFS, use o ZIP:

`dist/Splatoon2-PTBR-Test-Switch.zip`

Extraia o conteúdo do ZIP na raiz do cartão SD. O overlay deve ficar assim:

`sd:/atmosphere/contents/01003BC0000A0000/romfs/Message/CommonMsg_USen.release.szs`

`sd:/atmosphere/contents/01003BC0000A0000/romfs/Message/LayoutMsg_USen.release.szs`

Requisitos para este pacote:

- Atmosphère com LayeredFS carregando mods para Splatoon 2.
- Jogo atualizado para a versão 5.5.2.
- Idioma do jogo em inglês dos EUA (`USen`), que é o arquivo-fonte modificado.
- Reiniciar o jogo depois de copiar os arquivos.

O overlay está completo; a revisão de layout segue em andamento. Teste somente offline/campanha; não use mods em partidas online. Para desativar, remova ou desative apenas este overlay do cartão SD.
