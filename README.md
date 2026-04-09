# Image Bot

Telegram-бот для генерации и редактирования изображений через Flux.2 Klein.

- Генерация по текстовому промпту
- Редактирование по фото + текстовой инструкции
- Поддержка GGUF-квантования для экономии VRAM
- Асинхронный, на aiogram 3 + diffusers
- Логирование запросов в SQLite
- Docker + GPU из коробки

## Требования

- Docker + Docker Compose
- NVIDIA GPU с установленным драйвером
- `nvidia-container-toolkit` (чтобы Docker видел GPU)

Проверка:

```bash
nvidia-smi
docker run --rm --gpus all nvidia/cuda:12.8.0-base-ubuntu24.04 nvidia-smi
```

Если второй команде не удалось увидеть GPU — нужно установить или настроить `nvidia-container-toolkit`.

## Быстрый старт

### 1. Создай бота в Telegram

Через [@BotFather](https://t.me/BotFather): создай бота и скопируй токен.

### 2. Настрой `.env`

```bash
cp .env.example .env
```

Открой `.env` и вставь:
- `BOT_TOKEN` — токен от BotFather
- `HF_TOKEN` — токен Hugging Face (обязателен для `black-forest-labs/FLUX.2-klein-9B` и других закрытых моделей). Создать можно на [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens), доступ к модели принять на её странице.

### 3. Запусти

```bash
docker compose up -d --build
```

Первый запуск будет долгим — скачиваются веса модели (~6 GB для Q4_K_M). Последующие запуски используют кэш Hugging Face.

### 4. Проверь

```bash
# Логи
docker compose logs -f

# Healthcheck
curl http://localhost:8080/health

# GPU внутри контейнера
docker compose exec image-bot python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

### 5. Открой бота в Telegram

Отправь `/start`, выбери режим кнопкой и отправь промпт.

## Как работает бот

Два режима, переключаются кнопками:

**Генерация** — отправляешь текст, получаешь картинку. Модель создаёт изображение с нуля по промпту.

**Редактирование** — отправляешь фото + текст (в любом порядке или одним сообщением с подписью). Модель использует фото как референс и генерирует новое изображение на его основе с учётом инструкции.

Оба режима используют один и тот же `Flux2KleinPipeline` — Flux.2 Klein принимает параметр `image` для редактирования нативно, без отдельного img2img пайплайна.

## Настройки `.env`

### Telegram и сервис

| Переменная | По умолчанию | Описание |
|---|---|---|
| `BOT_TOKEN` | — | **Обязательно.** Токен Telegram-бота от BotFather |
| `HF_TOKEN` | — | **Обязательно для закрытых моделей** (например FLUX.2-klein). Токен Hugging Face из [settings/tokens](https://huggingface.co/settings/tokens) |
| `BOT_PARSE_MODE` | `HTML` | Формат разметки сообщений бота (`HTML` или `Markdown`) |
| `LOG_DB_PATH` | `data/requests.db` | Путь к SQLite-базе с логами запросов |
| `LOG_LEVEL` | `INFO` | Уровень логирования (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `HEALTHCHECK_HOST` | `0.0.0.0` | Адрес HTTP-сервера healthcheck |
| `HEALTHCHECK_PORT` | `8080` | Порт healthcheck |

### Модель и бэкенд

| Переменная | По умолчанию | Описание |
|---|---|---|
| `MODEL_ID` | — | Repo ID базовой модели на Hugging Face |
| `MODEL_BACKEND` | `auto` | Бэкенд загрузки модели (см. ниже) |
| `TEXT2IMAGE_MODEL_ID` | — | Отдельная модель для генерации. Если пусто — используется `MODEL_ID` |
| `IMAGE2IMAGE_MODEL_ID` | — | Отдельная модель для редактирования. Если пусто — используется `MODEL_ID` |
| `MODEL_REVISION` | — | Ревизия (ветка/тег/коммит) модели на Hugging Face |
| `MODEL_VARIANT` | — | Вариант весов (например `fp16`) |

#### Значения `MODEL_BACKEND`

- **`flux2_klein_gguf`** — Flux.2 Klein с квантованным GGUF-трансформером. Требует `GGUF_REPO_ID` и `GGUF_FILENAME`. Трансформер подгружается из GGUF-файла, остальные компоненты (VAE, text encoder) — из `MODEL_ID`.
- **`flux2_klein`** — Flux.2 Klein без квантования (полные веса из `MODEL_ID`). Требует больше VRAM.
- **`auto`** — Автоматический выбор через `AutoPipelineForText2Image` / `AutoPipelineForImage2Image` из diffusers. Подходит для любых моделей, поддерживаемых diffusers (Stable Diffusion, SDXL и т.д.).

#### Зачем `MODEL_ID` и `GGUF_REPO_ID` отдельно

При использовании GGUF-квантования модель собирается из двух источников:

- **`MODEL_ID`** (`black-forest-labs/FLUX.2-klein-9B`) — отсюда берутся конфиг пайплайна, VAE, text encoder, scheduler и прочие компоненты
- **`GGUF_REPO_ID`** + **`GGUF_FILENAME`** (`unsloth/FLUX.2-klein-9B-GGUF` / `flux-2-klein-9b-Q4_K_M.gguf`) — отсюда берётся только квантованный трансформер (самая тяжёлая часть модели)

Это позволяет менять уровень квантования, не скачивая всю модель заново — достаточно указать другой `GGUF_FILENAME`.

### GGUF

| Переменная | По умолчанию | Описание |
|---|---|---|
| `GGUF_REPO_ID` | — | Repo ID с GGUF-файлами на Hugging Face |
| `GGUF_FILENAME` | — | Имя конкретного GGUF-файла |

Доступные файлы в `unsloth/FLUX.2-klein-9B-GGUF`:

| Файл | Размер | Для кого |
|---|---|---|
| `flux-2-klein-9b-Q3_K_M.gguf` | ~4.5 GB | Мало VRAM, качество ниже |
| `flux-2-klein-9b-Q4_0.gguf` | ~5.5 GB | Компромисс VRAM/качество |
| `flux-2-klein-9b-Q4_K_M.gguf` | ~5.5 GB | Рекомендуемый старт для 16 GB |
| `flux-2-klein-9b-Q5_K_M.gguf` | ~6.5 GB | Лучше качество, больше VRAM |
| `flux-2-klein-9b-Q6_K.gguf` | ~7.5 GB | Хорошее качество |
| `flux-2-klein-9b-Q8_0.gguf` | ~10 GB | Близко к оригиналу, нужно 24 GB |

### Устройство и оптимизация памяти

| Переменная | По умолчанию | Описание |
|---|---|---|
| `MODEL_DTYPE` | `bf16` | Тип данных для вычислений. `bf16` — стандарт для современных GPU (30xx+). `fp16` — для старых карт без поддержки bfloat16 (20xx и ниже) |
| `MODEL_DEVICE` | `cuda` | Устройство (`cuda` или `cpu`). На CPU будет очень медленно |
| `ENABLE_MODEL_CPU_OFFLOAD` | `false` | Выгружает неактивные части модели из VRAM в RAM. Замедляет инференс, но позволяет запускать модели, которые не влезают в VRAM целиком |
| `ENABLE_ATTENTION_SLICING` | `false` | Разбивает вычисление attention на части. Снижает пиковое потребление VRAM, немного замедляет |
| `ENABLE_VAE_SLICING` | `false` | VAE обрабатывает изображение частями. Помогает при batch-генерации |
| `ENABLE_VAE_TILING` | `false` | VAE обрабатывает изображение тайлами. Помогает при больших разрешениях (>1024) |
| `ENABLE_XFORMERS` | `false` | Memory-efficient attention через xFormers. Требует установленный `xformers` |

### Параметры инференса

| Переменная | По умолчанию | Описание |
|---|---|---|
| `MAX_CONCURRENT_INFERENCES` | `1` | Максимум одновременных генераций. На одной GPU больше 1 обычно не имеет смысла |
| `DEFAULT_WIDTH` | `1024` | Ширина генерируемого изображения в пикселях |
| `DEFAULT_HEIGHT` | `1024` | Высота генерируемого изображения в пикселях |
| `DEFAULT_NUM_INFERENCE_STEPS` | `4` | Количество шагов денойзинга. Flux.2 Klein оптимизирован под 4 шага. Больше шагов — не обязательно лучше для этой модели |
| `DEFAULT_GUIDANCE_SCALE` | `4.0` | Насколько сильно модель следует промпту. Выше — ближе к тексту, но может быть менее натурально. Для Klein рекомендуется 4.0 |
| `DEFAULT_EDIT_STRENGTH` | `0.75` | Сила изменения при редактировании (0.0–1.0). Используется только с бэкендом `auto`. Flux.2 Klein не использует этот параметр — у него своя логика работы с референсным изображением |
| `DEFAULT_SEED` | — | Сид генератора для воспроизводимых результатов. Если пусто или не задан — каждая генерация будет случайной |

## Рекомендации по VRAM

### 4060 Ti 16 GB

```env
GGUF_FILENAME=flux-2-klein-9b-Q4_K_M.gguf
DEFAULT_WIDTH=1024
DEFAULT_HEIGHT=1024
```

Если OOM:

1. Снизь разрешение до `768x768`
2. Попробуй `Q4_0` или `Q3_K_M`
3. Включи `ENABLE_ATTENTION_SLICING=true`
4. Включи `ENABLE_VAE_TILING=true`
5. Крайний случай — `ENABLE_MODEL_CPU_OFFLOAD=true`

### 3090 24 GB

```env
GGUF_FILENAME=flux-2-klein-9b-Q8_0.gguf
DEFAULT_WIDTH=1024
DEFAULT_HEIGHT=1024
```

Можно пробовать `Q6_K` или `Q8_0` и разрешения выше 1024.

## Логи запросов

Все запросы пользователей сохраняются в SQLite (`data/requests.db`):

- время, режим, user_id, username, промпт, file_id фото, статус, raw payload

Посмотреть последние записи:

```bash
# Локально
python scripts/show_requests.py --limit 20

# Через Docker
docker compose exec image-bot python scripts/show_requests.py --limit 20
```

## Полезные команды

```bash
# Запуск
docker compose up -d --build

# Логи
docker compose logs -f

# Перезапуск после изменения .env
docker compose down && docker compose up -d

# Пересборка с нуля
docker compose build --no-cache && docker compose up -d

# Мониторинг GPU
nvidia-smi -l 1

# Зайти в контейнер
docker compose exec image-bot bash
```

## Типичные проблемы

**Контейнер не видит GPU** — проверь `nvidia-smi` на хосте и наличие `nvidia-container-toolkit`. После установки перезапусти Docker daemon.

**CUDA out of memory** — снижай квантование, разрешение, включай оптимизации памяти (см. раздел VRAM).

**Первый запуск очень долгий** — это нормально, скачиваются веса модели. Повторные запуски используют кэш HF.

**Бот не отвечает** — смотри `docker compose logs -f`. Обычно: неправильный токен, ошибка загрузки модели или OOM.

## Структура проекта

```
app/
  bot.py             # Хэндлеры Telegram, запуск бота
  config.py          # Загрузка настроек из .env
  image_service.py   # Загрузка моделей, инференс
  keyboards.py       # Клавиатуры бота
  states.py          # FSM-состояния для редактирования
  storage.py         # Логирование запросов в SQLite
  texts.py           # Тексты сообщений бота
scripts/
  show_requests.py   # Просмотр логов запросов из CLI
```

## Ссылки

- [FLUX.2-klein-9B](https://huggingface.co/black-forest-labs/FLUX.2-klein-9B)
- [FLUX.2-klein-9B-GGUF](https://huggingface.co/unsloth/FLUX.2-klein-9B-GGUF)
- [diffusers — Flux2](https://huggingface.co/docs/diffusers/main/en/api/pipelines/flux2)
