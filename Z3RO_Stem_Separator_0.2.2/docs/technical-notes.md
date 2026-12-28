# Notas técnicas — 0.2.2

- Alvo: Windows x64, CPU.
- Python de build: 3.11 x64.
- `audio-separator` fixado em 0.34.1 para evitar alterações inesperadas durante o build.
- `PyInstaller` fixado em 6.19.0.
- O aplicativo oferece `--self-test`, usado no CI para verificar importação de PyTorch e Audio Separator dentro do executável congelado.
- Os modelos Demucs são baixados pelo motor para o diretório de cache no primeiro uso. Eles não estão embutidos no executável.
- O runner Windows valida o empacotamento e o smoke test; não substitui teste de qualidade de separação nem teste no hardware antigo do usuário.
- A Intel HD Graphics 520 não é selecionada. A configuração é CPU-first.
