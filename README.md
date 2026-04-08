# Image Bot

Telegram-бот на `aiogram` с двумя режимами:

- генерация изображения по тексту
- редактирование изображения по фото и тексту

Текущая версия заточена под `FLUX.2-klein` и квантованные GGUF-веса из:

- базовая модель: `black-forest-labs/FLUX.2-klein-9B`
- GGUF-трансформер: `unsloth/FLUX.2-klein-9B-GGUF`

Бот асинхронный, хранит запросы пользователей в SQLite, запускается через Docker и умеет работать на GPU.

## Что умеет

- красивый `/start`
- понятный `/help`
- кнопки `Генерация фото` и `Редактирование фото`
- генерация принимает только текст
- редактирование принимает фото и текст в любом порядке
- модель грузится один раз и остается в памяти процесса
- квантование переключается через `.env`
- запросы пользователей сохраняются в SQLite
- контейнер имеет `healthcheck`

## Как это устроено

Бот использует один `Flux2KleinPipeline`:

- для генерации: только `prompt`
- для редактирования: `prompt + image`

При этом сам pipeline берется из официальной модели `black-forest-labs/FLUX.2-klein-9B`, а трансформер подменяется на GGUF-файл из `unsloth/FLUX.2-klein-9B-GGUF`.

Это важно, потому что уровень квантования меняется не названием основной модели, а файлом `GGUF_FILENAME`.

## Стек

- Python 3.12
- aiogram 3
- diffusers
- transformers
- torch
- gguf
- aiohttp
- aiosqlite

## Структура проекта

```text
app/
  bot.py
  config.py
  image_service.py
  keyboards.py
  states.py
  storage.py
  texts.py
scripts/
  show_requests.py
Dockerfile
docker-compose.yml
requirements.txt
README.md
```

## Требования к машине

Для запуска через Docker на GPU нужно:

- установленный Docker
- установленный драйвер NVIDIA
- установленный `nvidia-container-toolkit`
- рабочая команда `nvidia-smi` на хосте

Быстрая проверка на хосте:

```bash
nvidia-smi
docker --version
docker info | grep -i runtime
```

Если `docker` не видит NVIDIA runtime, контейнер GPU не поднимется как надо.

## Быстрый старт

### 1. Создай Telegram-бота

Через `@BotFather`:

- создай бота
- получи токен
- вставь токен в `.env`

### 2. Создай `.env`

Минимальный рабочий пример под `4060 Ti 16GB`:

```env
BOT_TOKEN=your_telegram_bot_token
BOT_PARSE_MODE=HTML

LOG_DB_PATH=data/requests.db
LOG_LEVEL=INFO

HEALTHCHECK_HOST=0.0.0.0
HEALTHCHECK_PORT=8080

MODEL_ID=black-forest-labs/FLUX.2-klein-9B
MODEL_BACKEND=flux2_klein_gguf
GGUF_REPO_ID=unsloth/FLUX.2-klein-9B-GGUF
GGUF_FILENAME=flux-2-klein-9b-Q4_K_M.gguf

MODEL_DTYPE=bf16
MODEL_DEVICE=cuda

ENABLE_MODEL_CPU_OFFLOAD=false
ENABLE_ATTENTION_SLICING=false
ENABLE_VAE_SLICING=false
ENABLE_VAE_TILING=false
ENABLE_XFORMERS=false

MAX_CONCURRENT_INFERENCES=1

DEFAULT_WIDTH=1024
DEFAULT_HEIGHT=1024
DEFAULT_NUM_INFERENCE_STEPS=4
DEFAULT_GUIDANCE_SCALE=4.0
DEFAULT_EDIT_STRENGTH=0.75
DEFAULT_SEED=0
```

### 3. Собери и подними контейнер

```bash
docker compose up -d --build
```

### 4. Посмотри логи

```bash
docker compose logs -f
```

### 5. Проверь, что контейнер видит GPU

```bash
docker compose exec image-bot python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

Ожидаемо должно быть что-то вроде:

```text
True NVIDIA GeForce RTX 4060 Ti
```

### 6. Проверь healthcheck

```bash
curl http://localhost:8080/health
```

Ожидаемый ответ:

```json
{"status":"ok"}
```

## Первый тест бота

После запуска:

1. отправь `/start`
2. нажми `Генерация фото`
3. отправь простой промпт:

```text
A cat holding a sign that says hello world
```

Для редактирования:

1. нажми `Редактирование фото`
2. отправь фото
3. отправь инструкцию текстом

Можно наоборот:

- сначала текст
- потом фото

Или одним сообщением:

- фото с подписью

## Как менять квантование

Квантование меняется только через `GGUF_FILENAME`.

Примеры:

- `flux-2-klein-9b-Q3_K_M.gguf`
- `flux-2-klein-9b-Q4_0.gguf`
- `flux-2-klein-9b-Q4_K_M.gguf`
- `flux-2-klein-9b-Q5_K_M.gguf`
- `flux-2-klein-9b-Q6_K.gguf`
- `flux-2-klein-9b-Q8_0.gguf`

Общее правило:

- чем ниже квантование, тем меньше VRAM
- чем выше квантование, тем обычно лучше качество
- на `4060 Ti 16GB` разумно начинать с `Q4_K_M`

Если не влезает:

- попробуй `Q4_0`
- потом `Q3_K_M`
- потом снижай размер картинки

## Рекомендуемые пресеты

### Preset 1: Осторожный старт для 16 GB

```env
GGUF_FILENAME=flux-2-klein-9b-Q4_0.gguf
DEFAULT_WIDTH=768
DEFAULT_HEIGHT=768
DEFAULT_NUM_INFERENCE_STEPS=4
DEFAULT_GUIDANCE_SCALE=4.0
ENABLE_MODEL_CPU_OFFLOAD=false
ENABLE_ATTENTION_SLICING=false
ENABLE_VAE_TILING=false
```

### Preset 2: Нормальный старт для 16 GB

```env
GGUF_FILENAME=flux-2-klein-9b-Q4_K_M.gguf
DEFAULT_WIDTH=1024
DEFAULT_HEIGHT=1024
DEFAULT_NUM_INFERENCE_STEPS=4
DEFAULT_GUIDANCE_SCALE=4.0
```

### Preset 3: Качество повыше

```env
GGUF_FILENAME=flux-2-klein-9b-Q5_K_M.gguf
DEFAULT_WIDTH=1024
DEFAULT_HEIGHT=1024
DEFAULT_NUM_INFERENCE_STEPS=4
DEFAULT_GUIDANCE_SCALE=4.0
```

Если карта начнет упираться в память, откатывайся на предыдущий пресет.

## Что означают настройки в `.env`

### Telegram и сервис

- `BOT_TOKEN` — токен Telegram-бота
- `BOT_PARSE_MODE` — формат сообщений Telegram
- `LOG_DB_PATH` — путь до SQLite-базы
- `LOG_LEVEL` — уровень логирования
- `HEALTHCHECK_HOST` — адрес HTTP healthcheck
- `HEALTHCHECK_PORT` — порт healthcheck

### Модель

- `MODEL_ID` — базовый repo id официальной модели
- `MODEL_BACKEND=flux2_klein_gguf` — backend для GGUF-версии `FLUX.2-klein`
- `GGUF_REPO_ID` — repo с квантованными GGUF-файлами
- `GGUF_FILENAME` — конкретный файл квантования

### Устройство и память

- `MODEL_DTYPE` — вычислительный тип, обычно `bf16`
- `MODEL_DEVICE` — обычно `cuda`
- `ENABLE_MODEL_CPU_OFFLOAD` — offload модели в CPU, если не хватает VRAM
- `ENABLE_ATTENTION_SLICING` — уменьшает расход памяти, может замедлить
- `ENABLE_VAE_SLICING` — экономия памяти на VAE
- `ENABLE_VAE_TILING` — полезно для больших изображений
- `ENABLE_XFORMERS` — memory efficient attention, если совместимо

### Инференс

- `MAX_CONCURRENT_INFERENCES` — сколько задач обрабатывать одновременно
- `DEFAULT_WIDTH` — ширина картинки
- `DEFAULT_HEIGHT` — высота картинки
- `DEFAULT_NUM_INFERENCE_STEPS` — количество шагов
- `DEFAULT_GUIDANCE_SCALE` — сила следования промпту
- `DEFAULT_EDIT_STRENGTH` — сила изменения исходного изображения
- `DEFAULT_SEED` — сид для воспроизводимости

## Что лучше ставить сначала

Для `4060 Ti 16GB`:

- `GGUF_FILENAME=flux-2-klein-9b-Q4_K_M.gguf`
- `MODEL_DTYPE=bf16`
- `DEFAULT_WIDTH=1024`
- `DEFAULT_HEIGHT=1024`
- `DEFAULT_NUM_INFERENCE_STEPS=4`
- `MAX_CONCURRENT_INFERENCES=1`

Если получишь OOM:

1. поставь `DEFAULT_WIDTH=768`
2. поставь `DEFAULT_HEIGHT=768`
3. попробуй `flux-2-klein-9b-Q4_0.gguf`
4. включи `ENABLE_ATTENTION_SLICING=true`
5. включи `ENABLE_VAE_TILING=true`
6. если совсем туго, включи `ENABLE_MODEL_CPU_OFFLOAD=true`

## Производительность

На скорость сильнее всего влияют:

- квантование
- размер картинки
- число шагов
- offload
- загрузка GPU

Для первых тестов лучше не менять все сразу.

Нормальный порядок:

1. сначала проверить, что модель вообще заводится
2. потом подобрать квантование
3. потом подобрать resolution
4. потом уже крутить attention slicing и offload

## Мониторинг

Посмотреть логи:

```bash
docker compose logs -f
```

Посмотреть состояние контейнера:

```bash
docker compose ps
```

Посмотреть загрузку GPU на хосте:

```bash
nvidia-smi -l 1
```

## Где хранятся запросы пользователей

Запросы сохраняются в SQLite:

- `data/requests.db`

Сохраняется:

- время
- режим
- user id
- username
- имя
- промпт
- `file_id` фото
- статус
- raw payload Telegram-сообщения

Посмотреть последние запросы:

```bash
python3 scripts/show_requests.py --limit 20
```

Если проект запущен только через Docker:

```bash
docker compose exec image-bot python scripts/show_requests.py --limit 20
```

## Полезные команды

Собрать и запустить:

```bash
docker compose up -d --build
```

Перезапустить после изменения `.env`:

```bash
docker compose down
docker compose up -d
```

Остановить:

```bash
docker compose down
```

Пересобрать с нуля:

```bash
docker compose down
docker compose build --no-cache
docker compose up -d
```

Зайти внутрь контейнера:

```bash
docker compose exec image-bot bash
```

## Типичные проблемы

### Контейнер не видит GPU

Проверь:

- установлен ли драйвер NVIDIA
- работает ли `nvidia-smi`
- установлен ли `nvidia-container-toolkit`

Потом перезапусти Docker и контейнер.

### CUDA out of memory

Что делать:

- уменьшить `DEFAULT_WIDTH` и `DEFAULT_HEIGHT`
- взять более легкий `GGUF_FILENAME`
- включить `ENABLE_ATTENTION_SLICING=true`
- включить `ENABLE_VAE_TILING=true`
- включить `ENABLE_MODEL_CPU_OFFLOAD=true`

### Первый запуск очень долгий

Это нормально.

На первом запуске скачиваются:

- базовая модель
- GGUF-файл квантования
- связанные веса и компоненты pipeline

Повторные запуски обычно быстрее из-за кэша Hugging Face.

### Редактирование не работает как ожидается

Проверь:

- что ты отправил именно фото, а не стикер/документ
- что вместе с фото есть текстовая инструкция
- что модель догрузилась без ошибки

### Бот не отвечает

Смотри:

```bash
docker compose logs -f
```

Чаще всего причина:

- неправильный токен
- ошибка загрузки модели
- OOM на GPU

## Где смотреть код

Основные файлы:

- [app/bot.py](/home/knyze/images_bot/app/bot.py)
- [app/image_service.py](/home/knyze/images_bot/app/image_service.py)
- [app/config.py](/home/knyze/images_bot/app/config.py)
- [docker-compose.yml](/home/knyze/images_bot/docker-compose.yml)
- [Dockerfile](/home/knyze/images_bot/Dockerfile)

## Источники модели

- `FLUX.2-klein-9B`: https://huggingface.co/black-forest-labs/FLUX.2-klein-9B
- `unsloth/FLUX.2-klein-9B-GGUF`: https://huggingface.co/unsloth/FLUX.2-klein-9B-GGUF
