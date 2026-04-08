from aiogram.types import KeyboardButton, ReplyKeyboardMarkup


MAIN_MENU_KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="Генерация фото")],
        [KeyboardButton(text="Редактирование фото")],
    ],
    resize_keyboard=True,
    input_field_placeholder="Выберите режим работы",
)

