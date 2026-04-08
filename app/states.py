from aiogram.fsm.state import State, StatesGroup


class EditPhotoStates(StatesGroup):
    waiting_for_assets = State()

