# chessburn

App Tkinter para detectar dispositivos ADB, selecionar um pacote ZIP e executar `adb sideload` com confirmação explícita.

## Requisitos

- Python 3.10+ com Tkinter
- Android SDK Platform-Tools (`adb` no `PATH`; `fastboot` opcional para detecção e reboot)
- Sem dependências Python externas

## Executar

```bash
python main.py
```

Opcionalmente, aponte para outro catálogo:

```bash
python main.py --api-url https://chessdr0id.github.io/api/v1/devices.json
```

Também é possível usar a variável `CHESSBURN_API_URL`.

## TUI (`chessburn-tui`)

Cliente de terminal com a mesma lógica de detecção, catálogo, fastboot e sideload:

```bash
python3 tui/main.py
# ou, depois de instalar o pacote:
chessburn-tui
```

Opções: `--api-url` ou `CHESSBURN_API_URL`. Teclas: `Up/Down` navega, `Enter` executa, `r` atualiza dispositivos, `g`/`?` abre os guias, `Esc` volta e `q` sai. O TUI não usa X11/Wayland.

Empacotamento separado:

```bash
./tui/pkg.sh --arch arm64 all
```

Gera pacotes `chessburn-tui` em `dist/` para pacman, apt, dnf, alpine e xbps, com binário `/usr/bin/chessburn-tui`.

## Fluxo

1. Conecte o dispositivo com depuração USB ativa e escolha um ZIP local ou baixe a versão mais recente do catálogo.
2. Confira pacote, SHA-256 e dispositivo de destino.
3. Entre no modo sideload da recovery e use **Check sideload** antes de **Install now**.

Se o aparelho aparecer em fastboot, use os botões **Reboot to recovery** ou **Reboot to Android** com confirmação explícita. O botão **Guides** abre instruções de ADB, fastboot, recovery e sideload.

O app não faz wipe e não altera partições além do `adb sideload` explicitamente confirmado. O reboot via fastboot apenas executa `fastboot reboot`/`fastboot reboot recovery` depois de confirmado. O resultado deve ser conferido na tela do dispositivo e no próprio recovery.

Use o botão **Dark mode**/**Light mode** no rodapé para alternar o tema; a preferência fica salva em `~/.config/chessburn/settings.json` (ou em `$XDG_CONFIG_HOME/chessburn/settings.json`).

## Catálogo `/api/v1/devices.json`

O app usa por padrão `https://chessdr0id.github.io/api/v1/devices.json`. Ele identifica o device conectado pelo `ro.product.device` (codename), busca o JSON indicado em `url` e baixa o `system package` do release mais recente, verificando o `sha256`.

```json
{
  "schema": 1,
  "generated": "2026-12-17T03:49:45Z",
  "count": 11,
  "devices": [
    {
      "codename": "harpia",
      "name": "Motorola Moto G4 Play",
      "arch": "armv7",
      "latest": {
        "version": "2.0",
        "date": "2026-12-16",
        "build": "chessdr0id-2.0-20261216-harpia"
      },
      "url": "https://chessdr0id.github.io/api/v1/devices/harpia.json"
    }
  ]
}
```

O JSON do device contém os releases e arquivos:

```json
{
  "codename": "harpia",
  "name": "Motorola Moto G4 Play",
  "models": ["XT1600", "XT1601"],
  "releases": [
    {
      "version": "2.0",
      "date": "2026-12-16",
      "build": "chessdr0id-2.0-20261216-harpia",
      "files": [
        {
          "name": "chessdr0id-2.0-20261216-harpia.zip",
          "type": "system package",
          "sha256": "...",
          "url": "https://chessdr0id.github.io/downloads/device/harpia/chessdr0id-2.0-20261216-harpia.zip"
        }
      ]
    }
  ]
}
```

O parser também aceita uma lista de devices ou `releases` embutidos no índice. Downloads são salvos em `~/.cache/chessburn` (ou em `CHESSBURN_CACHE`). Sem catálogo/rede, a seleção manual de ZIP continua funcionando.

## Pacotes

```bash
./pkg.sh
./pkg.sh --arch arm64 pacman apt
./pkg.sh --arch armhf dnf alpine xbps
./pkg.sh --arch amd64 all
```

Formatos: `pacman` (`.pkg.tar.zst`), `apt` (`.deb`), `dnf` (`.rpm`), `alpine` (`.apk`) e `xbps` (`.xbps`). Sem argumentos, todos são gerados em `dist/`.

Arquiteturas: `arm64`/`aarch64`, `amd64`/`x86_64` e `armhf`/`armv7l`. Também é possível usar `VERSION`, `REVISION`, `MAINTAINER` e `OUT_DIR` como variáveis de ambiente.

O APK gerado não é assinado; para instalar localmente use `apk add --allow-untrusted`. Para distribuição oficial, assine com a chave da distro.

## Testes

```bash
python -m unittest discover -s tests -v
```

## Estrutura

```text
main.py
core/
  adb.py
  fastboot.py
  detection.py
  package.py
  catalog.py
  recovery.py
  installer.py
ui/
  window.py
  pages.py
  guides.py
  styles.py
tui/
  main.py
  app.py
  pkg.sh
assets/
  icon.svg
  icon.png
tests/
  test_core.py
  test_tui.py
```
