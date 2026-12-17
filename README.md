# chessburn

App Tkinter para detectar dispositivos ADB, selecionar um pacote ZIP e executar `adb sideload` com confirmação explícita.

## Requisitos

- Python 3.10+ com Tkinter
- Android SDK Platform-Tools (`adb` no `PATH`; `fastboot` opcional para detecção)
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

## Fluxo

1. Conecte o dispositivo com depuração USB ativa e escolha um ZIP local ou baixe a versão mais recente do catálogo.
2. Confira pacote, SHA-256 e dispositivo de destino.
3. Entre no modo sideload da recovery e use **Check sideload** antes de **Install now**.

O app não faz wipe, não reinicia em fastboot e não altera partições além do `adb sideload` explicitamente confirmado. O resultado deve ser conferido na tela do dispositivo e no próprio recovery.

## Catálogo `/api/v1/devices.json`

O cliente aceita uma lista de devices ou um objeto com `devices`. URLs relativas são resolvidas em relação à URL do catálogo.

```json
{
  "schema": 1,
  "generated": "2026-12-16",
  "devices": [
    {
      "id": "harpia",
      "name": "Motorola Moto G4 Play",
      "models": ["XT1600", "XT1601"],
      "maintainer": "bangkkuser",
      "releases": [
        {
          "version": "2.0",
          "date": "2026-12-16",
          "build": "chessdr0id-2.0-20261216-harpia",
          "files": [
            {
              "type": "system package",
              "name": "chessdr0id-2.0-20261216-harpia.zip",
              "url": "downloads/harpia/chessdr0id-2.0-20261216-harpia.zip",
              "sha256": "..."
            },
            {
              "type": "uninstaller",
              "name": "uninstall.zip",
              "url": "downloads/harpia/uninstall.zip",
              "sha256": "..."
            }
          ]
        }
      ]
    }
  ]
}
```

O endpoint no site ainda não foi implementado. Enquanto ele não existir, o app continua funcionando com seleção manual de ZIP.

Downloads são salvos em `~/.cache/chessburn` (ou em `CHESSBURN_CACHE`). Se o catálogo informar `sha256`, o download é verificado antes de aparecer na confirmação.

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
  styles.py
tests/
  test_core.py
```
