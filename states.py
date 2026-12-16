from aiogram.fsm.state import State, StatesGroup


class VehicleSetup(StatesGroup):
    length = State()
    weight_empty = State()
    height = State()


class TripFlow(StatesGroup):
    cargo_weight = State()
    cargo_height = State()
    location_from = State()
    location_to = State()


class SettingsFlow(StatesGroup):
    choosing = State()
    new_value = State()
