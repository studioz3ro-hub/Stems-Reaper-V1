# Z3RO Stem Separator 0.2.2

Aplicativo Windows x64 para separação local de áudio em stems com modelos Demucs via `audio-separator`. Esta versão é um pacote de código-fonte preparado para compilação automatizada em Windows; ainda não é um executável validado.

## Recursos
- Separação em 4 stems (voz, bateria, baixo e outros) ou 6 stems (inclui guitarra e piano).
- Processamento CPU-first, com limite inicial de duas threads.
- Interface gráfica simples para selecionar áudio e pasta de destino.
- Cache de modelos em `%LOCALAPPDATA%\Z3RO\StemSeparator\models`.
- Modo `--self-test` para verificar as dependências no executável compilado sem abrir a interface.

## Formatos
WAV, MP3, FLAC, M4A, AAC, OGG, AIFF e AIF.

## Build
O workflow `.github/workflows/build-windows.yml` compila em runner Windows x64, executa o teste de inicialização do executável e publica o binário como artifact do GitHub Actions.

## Estado de validação
A sintaxe pode ser verificada fora do Windows, mas o executável final, a compatibilidade específica com Windows 10 e uma separação real precisam passar no runner Windows e depois em teste no computador-alvo. A primeira separação baixa o modelo selecionado; é necessária conexão com a internet. O tamanho dos modelos pode ser significativo.

## Dependências e licenças
O motor utiliza `audio-separator` e PyTorch. Consulte as licenças e avisos dos respectivos projetos e dos modelos baixados antes de redistribuir o aplicativo ou resultados em contextos comerciais.
