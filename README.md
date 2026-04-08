# Image Bot

Telegram-бот на `aiogram` с двумя режимами:

- генерация фото по тексту
- редактирование фото по фото и тексту

Сейчас бот умеет работать с реальными моделями через `diffusers`: одна модель или пара моделей для `text-to-image` и `image-to-image` задаются через `.env`.

## Что умеет

- оформленные команды `/start` и `/help`
- кнопки меню для выбора режима
- режим генерации принимает только текст
- режим редактирования принимает фото и текст в любом порядке
- асинхронная реализация на `aiogram`
- конфиг через `.env`
- логирование пользовательских запросов в SQLite
- запуск в Docker
- healthcheck для контейнера

## Стек

- Python 3.12
- aiogram 3
- aiosqlite
- aiohttp
- diffusers
- transformers
- torch

## Быстрый старт локально

1. Создай файл `.env`:

```env
BOT_TOKEN=your_telegram_bot_token
BOT_PARSE_MODE=HTML
LOG_DB_PATH=data/requests.db
LOG_LEVEL=INFO
HEALTHCHECK_HOST=0.0.0.0
HEALTHCHECK_PORT=8080
MODEL_ID=black-forest-labs/FLUX.2-klein-9B
TEXT2IMAGE_MODEL_ID=
IMAGE2IMAGE_MODEL_ID=
MODEL_REVISION=
MODEL_VARIANT=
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
DEFAULT_NUM_INFERENCE_STEPS=20
DEFAULT_GUIDANCE_SCALE=3.5
DEFAULT_EDIT_STRENGTH=0.75
```

2. Установи зависимости:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

3. Запусти бота:

```bash
python -m app.bot
```

## Запуск через Docker

1. Заполни `.env`
2. Собери и подними контейнер:

```bash
docker compose up -d --build
```

3. Посмотри логи:

```bash
docker compose logs -f
```

4. Проверь healthcheck:

```bash
curl http://localhost:8080/health
```

## Сценарии работы

### Генерация фото

1. Нажми `Генерация фото`
2. Отправь текстовый запрос
3. Бот отправит промпт в модель и вернет готовую картинку

### Редактирование фото

1. Нажми `Редактирование фото`
2. Отправь фото и текст
3. Можно отправить:
   - фото, потом текст
   - текст, потом фото
   - фото с подписью
4. Когда оба элемента получены, бот отправит задачу в image-edit pipeline

## Где сохраняются запросы

Запросы пишутся в SQLite-базу:

- `data/requests.db`

Сохраняется:

- время
- режим
- Telegram user id
- username и имя
- текст запроса
- `file_id` фото
- статус
- сырой payload сообщения

Быстро посмотреть последние запросы можно так:

```bash
python3 scripts/show_requests.py --limit 20
```

## Настройка моделей

Базовый сценарий:

- `MODEL_ID` задает одну модель на оба режима
- `TEXT2IMAGE_MODEL_ID` можно указать отдельно для генерации
- `IMAGE2IMAGE_MODEL_ID` можно указать отдельно для редактирования

Практика для выделенной GPU-машины:

- держи `ENABLE_MODEL_CPU_OFFLOAD=false`, если модель помещается в VRAM
- начинай с `MODEL_DTYPE=bf16`, а если пайплайн капризничает, пробуй `fp16`
- `MAX_CONCURRENT_INFERENCES=1` обычно самый безопасный режим для одной тяжелой модели
- если VRAM не хватает, пробуй `ENABLE_ATTENTION_SLICING=true` и `ENABLE_VAE_TILING=true`

Важно:

- не каждая модель поддерживает и `txt2img`, и `img2img`
- если модель не умеет редактирование, генерация будет работать, а edit-ветка вернет ошибку
- для действительно быстрого продового инференса позже можно отдельно добавить compile, quantization или специализированный backend под выбранную модель

## Где код инференса

Основная точка входа:

- `app/bot.py`
- `app/image_service.py`

В `app/image_service.py` пайплайны грузятся один раз и остаются в памяти процесса.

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
