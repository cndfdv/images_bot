from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from io import BytesIO

from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, Message
from aiogram.utils.chat_action import ChatActionSender

from app.config import Settings, load_settings, setup_logging
from app.image_service import ImageInferenceService
from app.keyboards import MAIN_MENU_KEYBOARD
from app.states import EditPhotoStates
from app.storage import RequestLogger, UserRequest
from app.texts import (
    EDIT_PROGRESS_TEXT,
    EDIT_PROMPT_TEXT,
    GENERATION_PROGRESS_TEXT,
    GENERATION_PROMPT_TEXT,
    HELP_TEXT,
    START_TEXT,
)

logger = logging.getLogger(__name__)

router = Router()


def _safe_dump(message: Message) -> dict:
    try:
        return message.model_dump(mode="json")
    except Exception:
        return {}


def _extract_photo_file_id(message: Message) -> str | None:
    if not message.photo:
        return None
    return message.photo[-1].file_id


async def _log_request(
    request_logger: RequestLogger,
    message: Message,
    mode: str,
    prompt_text: str | None,
    photo_file_id: str | None,
    status: str,
) -> None:
    await request_logger.save(
        UserRequest(
            mode=mode,
            user_id=message.from_user.id,
            username=message.from_user.username,
            full_name=message.from_user.full_name,
            prompt_text=prompt_text,
            photo_file_id=photo_file_id,
            raw_payload=_safe_dump(message),
            status=status,
        )
    )


async def _download_telegram_photo_bytes(bot: Bot, message: Message) -> bytes:
    file = await bot.get_file(_extract_photo_file_id(message))
    buffer = BytesIO()
    await bot.download(file, destination=buffer)
    return buffer.getvalue()


@router.message(Command("start"))
async def start_command(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(START_TEXT, reply_markup=MAIN_MENU_KEYBOARD)


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    await message.answer(HELP_TEXT, reply_markup=MAIN_MENU_KEYBOARD)


@router.message(F.text == "Генерация фото")
async def generation_mode(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.update_data(mode="generate")
    await message.answer(GENERATION_PROMPT_TEXT, reply_markup=MAIN_MENU_KEYBOARD)


@router.message(F.text == "Редактирование фото")
async def editing_mode(message: Message, state: FSMContext) -> None:
    await state.set_state(EditPhotoStates.waiting_for_assets)
    await state.update_data(mode="edit", prompt_text=None, photo_file_id=None)
    await message.answer(EDIT_PROMPT_TEXT, reply_markup=MAIN_MENU_KEYBOARD)


@router.message(EditPhotoStates.waiting_for_assets, F.photo | F.text)
async def collect_edit_assets(
    message: Message,
    state: FSMContext,
    bot: Bot,
    request_logger: RequestLogger,
    image_service: ImageInferenceService,
) -> None:
    data = await state.get_data()
    prompt_text = data.get("prompt_text")
    photo_file_id = data.get("photo_file_id")
    photo_bytes = data.get("photo_bytes")

    if message.photo:
        photo_file_id = _extract_photo_file_id(message)
        photo_bytes = await _download_telegram_photo_bytes(bot, message)
    if message.text and message.text not in {"Генерация фото", "Редактирование фото"}:
        prompt_text = message.text.strip()
    if message.caption:
        prompt_text = message.caption.strip()

    await state.update_data(prompt_text=prompt_text, photo_file_id=photo_file_id, photo_bytes=photo_bytes)

    if prompt_text and photo_file_id and photo_bytes:
        progress_message = await message.answer(EDIT_PROGRESS_TEXT, reply_markup=MAIN_MENU_KEYBOARD)
        await _log_request(
            request_logger=request_logger,
            message=message,
            mode="edit",
            prompt_text=prompt_text,
            photo_file_id=photo_file_id,
            status="started",
        )
        try:
            async with ChatActionSender.upload_photo(bot=bot, chat_id=message.chat.id):
                result = await image_service.edit(prompt=prompt_text, image_bytes=photo_bytes)
        except Exception:
            logger.exception("Image editing failed")
            await _log_request(
                request_logger=request_logger,
                message=message,
                mode="edit",
                prompt_text=prompt_text,
                photo_file_id=photo_file_id,
                status="failed",
            )
            await progress_message.edit_text(
                "Не смог обработать редактирование. Проверь совместимость модели с img2img и настройки в `.env`."
            )
            return

        await _log_request(
            request_logger=request_logger,
            message=message,
            mode="edit",
            prompt_text=prompt_text,
            photo_file_id=photo_file_id,
            status="completed",
        )
        await state.clear()
        await progress_message.delete()
        await message.answer_photo(
            photo=BufferedInputFile(result.image_bytes, filename="edited.png"),
            caption=(
                "<b>Готово.</b>\n"
                f"Модель: <code>{result.model_id}</code>\n"
                f"Время: <code>{result.elapsed_seconds:.2f} c</code>\n"
                f"Инструкция: <code>{prompt_text}</code>"
            ),
            reply_markup=MAIN_MENU_KEYBOARD,
        )
        return

    missing_parts = []
    if not photo_file_id:
        missing_parts.append("фото")
    if not prompt_text:
        missing_parts.append("текст")

    await _log_request(
        request_logger=request_logger,
        message=message,
        mode="edit_partial",
        prompt_text=prompt_text,
        photo_file_id=photo_file_id,
        status="waiting_for_missing_parts",
    )
    await message.answer(
        "<b>Промежуточно сохранил.</b>\n"
        f"Сейчас жду: {', '.join(missing_parts)}.",
        reply_markup=MAIN_MENU_KEYBOARD,
    )


@router.message(F.photo)
async def reject_photo_in_generation(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    if data.get("mode") == "generate":
        await message.answer(
            "В режиме генерации нужен только текстовый запрос. Фото сюда отправлять не нужно.",
            reply_markup=MAIN_MENU_KEYBOARD,
        )
        return

    await message.answer(
        "Чтобы отредактировать фото, сначала выбери режим «Редактирование фото» кнопкой ниже.",
        reply_markup=MAIN_MENU_KEYBOARD,
    )


@router.message(F.text)
async def handle_text(
    message: Message,
    state: FSMContext,
    request_logger: RequestLogger,
    image_service: ImageInferenceService,
) -> None:
    if message.text in {"Генерация фото", "Редактирование фото"}:
        return

    data = await state.get_data()
    if data.get("mode") == "generate":
        prompt_text = message.text.strip()
        progress_message = await message.answer(GENERATION_PROGRESS_TEXT, reply_markup=MAIN_MENU_KEYBOARD)
        await _log_request(
            request_logger=request_logger,
            message=message,
            mode="generate",
            prompt_text=prompt_text,
            photo_file_id=None,
            status="started",
        )
        try:
            async with ChatActionSender.upload_photo(bot=message.bot, chat_id=message.chat.id):
                result = await image_service.generate(prompt_text)
        except Exception:
            logger.exception("Image generation failed")
            await _log_request(
                request_logger=request_logger,
                message=message,
                mode="generate",
                prompt_text=prompt_text,
                photo_file_id=None,
                status="failed",
            )
            await progress_message.edit_text(
                "Не смог сгенерировать изображение. Проверь модель, VRAM и настройки `.env`."
            )
            return

        await _log_request(
            request_logger=request_logger,
            message=message,
            mode="generate",
            prompt_text=prompt_text,
            photo_file_id=None,
            status="completed",
        )
        await progress_message.delete()
        await message.answer_photo(
            photo=BufferedInputFile(result.image_bytes, filename="generated.png"),
            caption=(
                "<b>Готово.</b>\n"
                f"Модель: <code>{result.model_id}</code>\n"
                f"Время: <code>{result.elapsed_seconds:.2f} c</code>\n"
                f"Промпт: <code>{prompt_text}</code>"
            ),
            reply_markup=MAIN_MENU_KEYBOARD,
        )
        return

    await message.answer(
        "Выбери режим кнопкой ниже: генерация фото или редактирование фото.",
        reply_markup=MAIN_MENU_KEYBOARD,
    )


@router.message()
async def fallback(message: Message) -> None:
    await message.answer(
        "Я пока понимаю команды /start, /help и работу через кнопки меню.",
        reply_markup=MAIN_MENU_KEYBOARD,
    )


async def healthcheck_app() -> web.Application:
    app = web.Application()

    async def health(_: web.Request) -> web.Response:
        return web.json_response({"status": "ok"})

    app.router.add_get("/health", health)
    return app


async def run() -> None:
    settings = load_settings()
    setup_logging(settings.log_level)

    request_logger = RequestLogger(settings.log_db_path)
    await request_logger.init()
    image_service = ImageInferenceService(settings)

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=settings.parse_mode),
    )
    dp = Dispatcher()
    dp["request_logger"] = request_logger
    dp["image_service"] = image_service
    dp.include_router(router)

    app = await healthcheck_app()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host=settings.healthcheck_host, port=settings.healthcheck_port)
    await site.start()
    logger.info(
        "Healthcheck server started on %s:%s",
        settings.healthcheck_host,
        settings.healthcheck_port,
    )

    polling_task = asyncio.create_task(dp.start_polling(bot))
    try:
        await polling_task
    finally:
        polling_task.cancel()
        with suppress(asyncio.CancelledError):
            await polling_task
        await bot.session.close()
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(run())
