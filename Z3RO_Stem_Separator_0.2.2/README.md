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

## Integração REAPER — primeira versão controlada

O pacote ZIP inclui o motor, o script Lua e o instalador para REAPER portátil.

### Instalação
1. Feche o REAPER.
2. Extraia o ZIP completo para uma pasta.
3. Execute `INSTALAR_NO_REAPER_PORTATIL.bat`.
4. Cole o caminho da pasta raiz da instalação portátil (a pasta que contém `reaper.exe`).
5. Abra o REAPER portátil.
6. Em Actions → Show action list → Load, carregue `Scripts/Z3RO_Stem_Splitter.lua`.

O instalador coloca o executável em `Scripts/Z3RO Stem Splitter/Z3RO_Stem_Splitter.exe` e o Lua em `Scripts/Z3RO_Stem_Splitter.lua`. A instalação principal do REAPER não é modificada, desde que seja selecionada a pasta portátil correta.

### Limites funcionais da primeira integração
- Um item de áudio selecionado, com um único take.
- Arquivo de origem completo, sem trims/cortes, sem start offset, sem alteração de velocidade, stretch markers ou take FX.
- Não aceita itens cujo comprimento exceda o arquivo de origem. Loop source marcado não é bloqueado se o item ainda representar exatamente o arquivo completo.
- O áudio original é preservado.
- O processamento ocorre em segundo plano; os quatro WAVs são importados em novas tracks na posição original.
- Itens editados, com fades, FX de track ou processamento que altere o som ouvido exigirão a etapa posterior de renderização temporária do áudio efetivo.

### Protocolo interno e verificações
O motor grava status JSON para diagnóstico, além de arquivos simples de status e mapa de stems para o Lua. O smoke test do executável verifica imports, FFmpeg e o protocolo de comunicação; o workflow também valida a sintaxe Lua antes de publicar o ZIP. Esses testes automatizados não substituem a validação final end-to-end no REAPER portátil.

## Formatos
WAV, MP3, FLAC, M4A, AAC, OGG, AIFF e AIF.

## Build
O workflow `.github/workflows/build-windows.yml` compila em runner Windows x64, executa o smoke test do executável e publica o pacote ZIP como artifact do GitHub Actions.

## Estado de validação
A interface gráfica 0.2.8 foi validada em uso real pelo usuário. O modo headless e a integração REAPER ainda precisam passar por teste end-to-end no computador-alvo. A primeira separação baixa o modelo selecionado; é necessária conexão com a internet. Os modelos podem ocupar espaço significativo.

## Dependências e licenças
O motor utiliza `audio-separator`, PyTorch e modelos Demucs. Consulte as licenças e avisos dos respectivos projetos e dos modelos baixados antes de redistribuir o aplicativo ou resultados em contextos comerciais.
