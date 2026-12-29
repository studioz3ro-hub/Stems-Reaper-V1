# Z3RO Stem Splitter 0.2.8

Aplicativo Windows x64 para separação local de áudio em stems com modelos Demucs via `audio-separator`. O executável é distribuído sem exigir instalação de Python ou dependências pelo usuário.

## Recursos
- Separação em 4 stems (voz, bateria, baixo e outros) ou 6 stems (inclui guitarra e piano).
- Processamento CPU-first, limitado inicialmente a duas threads.
- Interface gráfica com progresso real durante a inferência.
- Modo headless `--reaper-job <audio> <pasta_saida> <modelo>` para integração com REAPER.
- Arquivos de status JSON e protocolo simples key=value para a integração Lua.
- Cache de modelos em `%LOCALAPPDATA%\Z3RO\StemSeparator\models`.
- FFmpeg integrado ao aplicativo.
- Modo `--self-test` para verificar o executável compilado.

## Integração REAPER — protótipo inicial
O script `reaper/Z3RO_Stem_Splitter.lua` é uma primeira implementação para Windows. O motor deve ficar em:
`<REAPER resource path>\Scripts\Z3RO Stem Splitter\Z3RO_Stem_Splitter.exe`

O script Lua deve ser instalado no Action List do REAPER. Nesta fase, a ação aceita exatamente um item de áudio simples:
- um único take;
- arquivo de origem completo, sem trims/cortes;
- sem fades;
- sem alteração de velocidade ou stretch markers;
- sem take FX ou loop source.

O áudio original não é alterado. O protótipo gera os quatro WAVs e tenta importá-los em novas tracks na posição original. Ainda precisa de validação funcional no REAPER portátil antes de ser considerado estável. Itens com edições, fades ou efeitos serão suportados em etapa posterior por renderização temporária do áudio efetivamente ouvido.

## Formatos
WAV, MP3, FLAC, M4A, AAC, OGG, AIFF e AIF.

## Build
O workflow `.github/workflows/build-windows.yml` compila em runner Windows x64, executa o smoke test do executável e publica o pacote ZIP como artifact do GitHub Actions.

## Estado de validação
A interface gráfica 0.2.8 foi validada em uso real pelo usuário. O modo headless e a integração REAPER ainda precisam passar por teste end-to-end no computador-alvo. A primeira separação baixa o modelo selecionado; é necessária conexão com a internet. Os modelos podem ocupar espaço significativo.

## Dependências e licenças
O motor utiliza `audio-separator`, PyTorch e modelos Demucs. Consulte as licenças e avisos dos respectivos projetos e dos modelos baixados antes de redistribuir o aplicativo ou resultados em contextos comerciais.
