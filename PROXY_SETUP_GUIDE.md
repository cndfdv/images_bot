# Proxy setup guide for image bot

Этот гайд описывает схему, которая была использована для запуска бота на другой машине так, чтобы трафик шел через прокси на всех важных этапах:

- сборка Docker image;
- скачивание Python-зависимостей;
- скачивание модели с HuggingFace;
- общение с Telegram API;
- работа самого контейнера после запуска.

Код бота менять не нужно. Все настройки делаются через системные сервисы, Docker Compose override и переменные окружения.

## Схема

Используется цепочка:

```text
bot/container -> HTTP proxy 127.0.0.1:8118 -> SOCKS5 tunnel 127.0.0.1:1080 -> remote proxy host
```

Дополнительно используется `redsocks` + `iptables`, чтобы прозрачно завернуть TCP-трафик контейнера на `80/443` через SOCKS5. Это важно для Telegram, потому что не все библиотеки Python гарантированно используют proxy env vars.

## Что нужно на целевой машине

Установить пакеты:

```bash
sudo apt update
sudo apt install -y docker.io docker-compose-v2 privoxy redsocks openssh-client
```

Если используется NVIDIA GPU:

```bash
sudo apt install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
```

Проверки:

```bash
docker --version
docker compose version
nvidia-smi
```

## SOCKS5 tunnel

Пример systemd-сервиса `/etc/systemd/system/socks5_tunnel.service`:

```ini
[Unit]
Description=SOCKS5 SSH tunnel
After=network-online.target
Wants=network-online.target

[Service]
User=usr3
ExecStart=/usr/bin/ssh -N -D 127.0.0.1:1080 -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=no root@77.91.78.64
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Включить:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now socks5_tunnel.service
sudo systemctl status socks5_tunnel.service
```

Порт должен слушаться локально:

```bash
ss -ltnp | grep 1080
```

## HTTP proxy через privoxy

`privoxy` нужен, потому что Docker build, pip, requests и часть Python-библиотек надежнее работают с HTTP proxy, чем с SOCKS proxy.

В `/etc/privoxy/config` добавить:

```text
forward-socks5t / 127.0.0.1:1080 .
```

Обычно `privoxy` слушает `127.0.0.1:8118`.

Перезапуск:

```bash
sudo systemctl restart privoxy
sudo systemctl enable privoxy
sudo systemctl status privoxy
```

Проверка:

```bash
curl -x http://127.0.0.1:8118 https://api.telegram.org
```

Ожидаемо должен быть HTTP-ответ от Telegram, например `200` или JSON-ответ, а не timeout.

## Transparent proxy для контейнера

Для трафика, который не уважает proxy env vars, используется `redsocks`.

Файл `/etc/redsocks.conf`:

```conf
base {
  log_debug = off;
  log_info = on;
  log = "syslog:daemon";
  daemon = on;
  redirector = iptables;
}

redsocks {
  local_ip = 127.0.0.1;
  local_port = 12345;
  ip = 127.0.0.1;
  port = 1080;
  type = socks5;
}
```

Запуск:

```bash
sudo systemctl restart redsocks
sudo systemctl enable redsocks
sudo systemctl status redsocks
```

## iptables rules

Пример скрипта `/usr/local/sbin/imagebot-proxy-rules.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

CHAIN="IMAGEBOT_PROXY"
REDSOCKS_PORT="12345"
PROXY_HOST_IP="77.91.78.64"

iptables -t nat -N "$CHAIN" 2>/dev/null || true
iptables -t nat -F "$CHAIN"

for net in \
  0.0.0.0/8 \
  10.0.0.0/8 \
  127.0.0.0/8 \
  169.254.0.0/16 \
  172.16.0.0/12 \
  192.168.0.0/16 \
  224.0.0.0/4 \
  240.0.0.0/4 \
  "${PROXY_HOST_IP}/32"
do
  iptables -t nat -A "$CHAIN" -d "$net" -j RETURN
done

iptables -t nat -A "$CHAIN" -p tcp -m multiport --dports 80,443 -j REDIRECT --to-ports "$REDSOCKS_PORT"

iptables -t nat -D OUTPUT -p tcp -m owner --uid-owner 0 -j "$CHAIN" 2>/dev/null || true
iptables -t nat -A OUTPUT -p tcp -m owner --uid-owner 0 -j "$CHAIN"
```

Сделать исполняемым:

```bash
sudo chmod +x /usr/local/sbin/imagebot-proxy-rules.sh
```

Systemd service `/etc/systemd/system/imagebot-proxy-rules.service`:

```ini
[Unit]
Description=iptables proxy rules for image bot
After=network-online.target redsocks.service socks5_tunnel.service
Wants=network-online.target redsocks.service socks5_tunnel.service

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/imagebot-proxy-rules.sh
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
```

Включить:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now imagebot-proxy-rules.service
```

Проверить счетчики:

```bash
sudo iptables -t nat -L IMAGEBOT_PROXY -v -n --line-numbers
```

Если бот делает запросы наружу, счетчики на `REDIRECT` должны расти.

## Docker Compose override

В проекте создать `docker-compose.override.yml` на целевой машине:

```yaml
services:
  image-bot:
    build:
      context: .
      network: host
      args:
        HTTP_PROXY: http://127.0.0.1:8118
        HTTPS_PROXY: http://127.0.0.1:8118
        ALL_PROXY: http://127.0.0.1:8118
        http_proxy: http://127.0.0.1:8118
        https_proxy: http://127.0.0.1:8118
        all_proxy: http://127.0.0.1:8118
    environment:
      HTTP_PROXY: http://127.0.0.1:8118
      HTTPS_PROXY: http://127.0.0.1:8118
      ALL_PROXY: http://127.0.0.1:8118
      http_proxy: http://127.0.0.1:8118
      https_proxy: http://127.0.0.1:8118
      all_proxy: http://127.0.0.1:8118
      NO_PROXY: 127.0.0.1,localhost
      no_proxy: 127.0.0.1,localhost
```

Почему HTTP proxy, а не `socks5://`: при сборке Python-зависимостей `pip` может упасть с ошибкой `Missing dependencies for SOCKS support`. Через `privoxy` это обходится без изменения Dockerfile.

## .env

В `.env` на целевой машине добавить:

```env
HTTP_PROXY=http://127.0.0.1:8118
HTTPS_PROXY=http://127.0.0.1:8118
ALL_PROXY=http://127.0.0.1:8118
http_proxy=http://127.0.0.1:8118
https_proxy=http://127.0.0.1:8118
all_proxy=http://127.0.0.1:8118
NO_PROXY=127.0.0.1,localhost
no_proxy=127.0.0.1,localhost
```

Если HuggingFace Xet ведет себя нестабильно, можно добавить:

```env
HF_HUB_DISABLE_XET=1
```

После изменения `.env` контейнер нужно пересоздать:

```bash
docker compose up -d --force-recreate
```

## Сборка и запуск

Из директории проекта:

```bash
docker compose build
docker compose up -d
```

Проверить:

```bash
docker compose ps
docker logs --tail 100 image-bot
```

Ожидаемые признаки:

- контейнер `healthy`;
- в логах есть `Start polling`;
- в логах есть `Run polling for bot ...`;
- после первого запроса на генерацию появляется загрузка модели.

## Проверка загрузки модели

Внутри контейнера:

```bash
docker exec image-bot sh -lc 'du -sh /root/.cache/huggingface'
docker exec image-bot sh -lc 'find /root/.cache/huggingface -type f -name "*.incomplete" -o -type f -name "*.gguf"'
docker logs --tail 100 image-bot
```

Если размер `/root/.cache/huggingface` растет, загрузка идет.

Если виден файл `.incomplete`, это нормально во время скачивания. После завершения он станет обычным файлом.

## Проверка, что трафик идет через прокси

Проверить `redsocks`:

```bash
sudo journalctl -u redsocks --since "10 min ago" --no-pager
```

Для Telegram должны быть строки с адресами вида:

```text
accepted ... ->149.154.xxx.xxx:443
```

Проверить iptables:

```bash
sudo iptables -t nat -L IMAGEBOT_PROXY -v -n --line-numbers
```

Счетчик на правиле `REDIRECT tcp dpts:80,443 redir ports 12345` должен расти.

Проверить активные соединения:

```bash
ss -tnp | grep -E '8118|1080|149.154|443'
```

Важно: `ss` может показывать соединение Python к реальному Telegram IP. При transparent proxy это нормально: `iptables` редиректит трафик на уровне NAT, а `redsocks` в логах показывает, что соединение принято и отправлено через SOCKS.

## Диагностика проблем

Контейнер не видит Telegram:

```bash
docker logs --tail 200 image-bot
sudo journalctl -u redsocks --since "10 min ago" --no-pager
sudo iptables -t nat -L IMAGEBOT_PROXY -v -n --line-numbers
```

Если в логах `TelegramNetworkError` и счетчики `REDIRECT` не растут, значит transparent proxy rules не применились.

Docker build не качает зависимости:

```bash
curl -x http://127.0.0.1:8118 https://pypi.org
docker compose build --no-cache
```

Если был указан `socks5://` и появилась ошибка про SOCKS support, использовать `http://127.0.0.1:8118`.

HuggingFace модель не качается:

```bash
docker exec image-bot sh -lc 'du -sh /root/.cache/huggingface'
docker exec image-bot sh -lc 'ls -lh /root/.cache/huggingface/xet/logs 2>/dev/null'
docker exec image-bot sh -lc 'tail -100 /root/.cache/huggingface/xet/logs/xet_*.log 2>/dev/null'
```

Если cache не растет долго и Xet пишет ошибки, добавить `HF_HUB_DISABLE_XET=1` в `.env` и пересоздать контейнер.

## Быстрый чеклист

```bash
systemctl is-active socks5_tunnel.service
systemctl is-active privoxy
systemctl is-active redsocks
systemctl is-active imagebot-proxy-rules.service
ss -ltnp | grep -E '1080|8118|12345'
sudo iptables -t nat -L IMAGEBOT_PROXY -v -n --line-numbers
docker compose ps
docker logs --tail 80 image-bot
```

Если все сервисы `active`, контейнер `healthy`, а счетчики `iptables` растут, схема прокси работает.
