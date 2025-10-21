# src/main.py
import os
from typing import Optional
from fastapi import FastAPI, Request, HTTPException
from pydantic import BaseModel
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext

load_dotenv()

BOT_TOKEN = 8239609063:AAGItNlvJr6gcABzumYtM2BIKbmwmViC6PI
ADMIN_CHAT_ID = 772766484
WEBHOOK_BASE = os.getenv("WEBHOOK_BASE")
WEBHOOK_SECRET_PATH = os.getenv("WEBHOOK_SECRET_PATH")
FORM_SECRET = Start
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is not set")

bot = Bot(BOT_TOKEN, parse_mode="HTML")
dp = Dispatcher(storage=MemoryStorage())

class LeadForm(StatesGroup):
    name = State()
    contact = State()
    service = State()
    comment = State()

SERVICES = [
    "Подбор и покупка авто",
    "Страхование и юр.сопровождение",
    "Сделки и доставка",
    "Корпоративные автопарки",
    "VIP сопровождение",
    "Детейлинг/шины (координация)",
]

def services_keyboard():
    rows = [[InlineKeyboardButton(text=s, callback_data=f"srv:{s}")] for s in SERVICES]
    return InlineKeyboardMarkup(inline_keyboard=rows)

def main_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Оставить заявку", callback_data="lead:start")],
        [InlineKeyboardButton(text="Список услуг", callback_data="services:list")],
    ])

@dp.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await message.answer(
        "👋 Привет! Я — ваш авто‑консьерж. Помогу с подбором, страхованием, доставкой и сопровождением.\n\n"
        "Выберите действие ниже.",
        reply_markup=main_menu_kb()
    )

@dp.callback_query(F.data == "services:list")
async def show_services(cb: CallbackQuery):
    await cb.message.edit_text("Выберите услугу:", reply_markup=services_keyboard())
    await cb.answer()

@dp.callback_query(F.data.startswith("srv:"))
async def choose_service(cb: CallbackQuery, state: FSMContext):
    service = cb.data.split("srv:", 1)[1]
    await state.update_data(service=service)
    await cb.message.answer(f"Вы выбрали: <b>{service}</b>\n\nКак к вам обращаться?")
    await state.set_state(LeadForm.name)
    await cb.answer()

@dp.callback_query(F.data == "lead:start")
async def lead_start(cb: CallbackQuery, state: FSMContext):
    await cb.message.answer("Давайте оформим заявку. Как к вам обращаться?")
    await state.set_state(LeadForm.name)
    await cb.answer()

@dp.message(LeadForm.name)
async def form_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text.strip())
    await message.answer("Укажите телефон или Telegram (@username):")
    await state.set_state(LeadForm.contact)

@dp.message(LeadForm.contact)
async def form_contact(message: Message, state: FSMContext):
    await state.update_data(contact=message.text.strip())
    data = await state.get_data()
    if "service" not in data:
        await message.answer("Выберите услугу:", reply_markup=services_keyboard())
    else:
        await message.answer("Опишите задачу (коротко):")
        await state.set_state(LeadForm.comment)

@dp.message(LeadForm.comment)
async def form_comment(message: Message, state: FSMContext):
    await state.update_data(comment=message.text.strip())
    data = await state.get_data()
    text = (
        "🆕 <b>Новая заявка</b>\n"
        f"👤 Имя: {data.get('name')}\n"
        f"☎️ Контакт: {data.get('contact')}\n"
        f"🧰 Услуга: {data.get('service')}\n"
        f"📝 Комментарий: {data.get('comment')}"
    )
    if ADMIN_CHAT_ID:
        try:
            await bot.send_message(int(ADMIN_CHAT_ID), text)
        except Exception as e:
            print("Failed to send to admin:", e)
    await message.answer("Спасибо! Мы свяжемся с вами в ближайшее время.")
    await state.clear()

app = FastAPI(title="AutoConcierge Bot")

@app.on_event("startup")
async def on_startup():
    if WEBHOOK_BASE and WEBHOOK_SECRET_PATH:
        url = f"{WEBHOOK_BASE.rstrip('/')}/webhook/{{WEBHOOK_SECRET_PATH}}"
        try:
            await bot.set_webhook(url, allowed_updates=dp.resolve_used_update_types())
            print("Webhook set to:", url)
        except Exception as e:
            print("Webhook setup error:", e)

@app.on_event("shutdown")
async def on_shutdown():
    try:
        await bot.session.close()
    except Exception:
        pass

@app.post("/webhook/{path}")
async def telegram_webhook(request: Request, path: str):
    if not WEBHOOK_SECRET_PATH or path != WEBHOOK_SECRET_PATH:
        raise HTTPException(status_code=403, detail="forbidden")
    update = await request.json()
    await dp.feed_update(bot, update)
    return {"ok": True}

# Public endpoint to receive leads from website
class SiteLead(BaseModel):
    name: str
    contact: str
    message: str = ""
    service: str = "Сайт: заявка"

@app.post("/form/{form_secret}")
async def site_form(form_secret: str, payload: SiteLead):
    if form_secret != (os.getenv("FORM_SECRET") or "form-secret"):
        raise HTTPException(status_code=403, detail="forbidden")
    text = (
        "🌐 <b>Лид с сайта</b>\n"
        f"👤 Имя: {payload.name}\n"
        f"☎️ Контакт: {payload.contact}\n"
        f"🧰 Услуга: {payload.service}\n"
        f"📝 Заявка: {payload.message}"
    )
    if ADMIN_CHAT_ID:
        try:
            await bot.send_message(int(ADMIN_CHAT_ID), text)
        except Exception as e:
            print("Failed to send to admin:", e)
    return {"ok": True}
