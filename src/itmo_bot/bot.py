# src/itmo_bot/bot.py
import os
from collections import deque
from dotenv import load_dotenv
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters
from telegram import Update
from src.itmo_bot.llm import LLM
from src.itmo_bot.rag import RAG
from src.itmo_bot.utils import load_all_programs_data

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

class Bot:
    def __init__(self):
        self.application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
        self.llm = LLM()
        self.rag = RAG()
        
        self.application.add_handler(CommandHandler("start", self.start))
        self.application.add_handler(CommandHandler("rec", self.start_recommendation))
        self.application.add_handler(CommandHandler("stop", self.stop_recommendation))
        self.application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))
        
        self.user_states = {}
        self.user_histories = {}

    def _get_user_history(self, user_id, maxlen=5):
        if user_id not in self.user_histories:
            self.user_histories[user_id] = deque(maxlen=maxlen)
        return self.user_histories[user_id]

    def _add_to_history(self, user_id, role, content):
        history = self._get_user_history(user_id)
        history.append({"role": role, "content": content})

    def _format_history(self, user_id):
        history = self._get_user_history(user_id)
        formatted = ""
        for msg in history:
            formatted += f"{msg['role']}: {msg['content']}\n"
        return formatted.strip()

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        welcome_text = (
            "Привет! Я бот ИТМО. Помогу тебе разобраться с магистратурами и ответить на организационные вопросы.\n\n"
            "Доступные команды:\n"
            "/start - Перезапустить бота\n"
            "/rec - Получить рекомендацию программы и помощь с учебным планом\n"
            "/stop - Выйти из режима рекомендаций\n\n"
            "Задавайте вопросы о магистерских программах 'Искусственный интеллект' и 'AI Product'."
        )
        await update.message.reply_text(welcome_text)

    async def start_recommendation(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        self.user_states[user_id] = "awaiting_background"
        self.user_histories[user_id] = deque(maxlen=5)
        await update.message.reply_text(
            "Опишите свой бэкграунд (образование, опыт, навыки) и ожидания от программы. "
            "Это поможет мне дать персонализированную рекомендацию по программе и дисциплинам."
        )

    async def stop_recommendation(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        if user_id in self.user_states:
            del self.user_states[user_id]
        if user_id in self.user_histories:
            del self.user_histories[user_id]
        await update.message.reply_text("Вы вышли из режима рекомендаций. Теперь я отвечаю на общие вопросы.")

    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        user_message = update.message.text.strip()
        user_state = self.user_states.get(user_id)

        if user_state == "awaiting_background":
            background = user_message
            self.user_states[user_id] = "recommendation_mode"
            self._add_to_history(user_id, "user_background", background)
            
            try:
                all_programs_data = load_all_programs_data()
                context_text = ""
                for name, data in all_programs_data.items():
                    context_text += f"Программа: {data.get('title', '')}\nURL: {data.get('url', '')}\nО программе: {data.get('about', '')}\nКарьера: {data.get('career', {}).get('text', data.get('career', ''))}\n\n"

                prompt = f"""
Вы являетесь помощником для абитуриентов, выбирающих магистерские программы в Университете ИТМО. При вопросах о датах всегда месяц и год это 08.2025, определенный день месяца ищи в контексте

Контекст программ:
{context_text}

Бэкграунд и ожидания пользователя: {background}

На основе бэкграунда пользователя и информации о программах, дай краткую рекомендацию, какую магистерскую программу выбрать.
Объясни, почему эта программа подходит.
Затем, предложи примерный учебный план (перечисли ключевые дисциплины из программы, которые будут полезны пользователю, основываясь на его бэкграунде, используй только те дисциплины которые есть в контексте).
Объясни, почему вы выбрали именно эти дисциплины.

Ответь строго в формате:
Рекомендация: [Название программы]
Причина: [Краткое объяснение]
Учебный план:
- [Дисциплина 1]
- [Дисциплина 2]
...
Обоснование плана: [Краткое объяснение]
"""
                response = self.llm.generate_response(prompt)
                self._add_to_history(user_id, "assistant_recommendation", response)
                await update.message.reply_text(response)
            except Exception as e:
                await update.message.reply_text(f"Произошла ошибка при генерации рекомендации: {str(e)}")
                self.user_states.pop(user_id, None)
                self.user_histories.pop(user_id, None)
            return

        if user_state == "recommendation_mode":
            self._add_to_history(user_id, "user", user_message)
            history_text = self._format_history(user_id)
            
            try:
                all_programs_data = load_all_programs_data()
                context_text = ""
                for name, data in all_programs_data.items():
                    context_text += f"Программа: {data.get('title', '')}\nURL: {data.get('url', '')}\nО программе: {data.get('about', '')}\nКарьера: {data.get('career', {}).get('text', data.get('career', ''))}\n\n"

                prompt = f"""
Вы являетесь помощником для абитуриентов, выбирающих магистерские программы в Университете ИТМО. При вопросах о датах всегда месяц и год это 08.2025, определенный день месяца ищи в контексте
Пользователь находится в режиме получения персонализированной рекомендации.
Ниже приведена история вашего диалога, касающегося рекомендации:

История диалога:
{history_text}

Контекст программ ИТМО:
{context_text}

На основе истории диалога и контекста, ответьте на последний вопрос пользователя.
Если вопрос не относится к рекомендации программ ИТМО, вежливо напомните, что вы сейчас в режиме рекомендаций.
"""
                response = self.llm.generate_response(prompt)
                self._add_to_history(user_id, "assistant", response)
                await update.message.reply_text(response)
            except Exception as e:
                await update.message.reply_text(f"Произошла ошибка при генерации ответа: {str(e)}")
            return

        context_text, is_relevant = self.rag.retrieve_context(user_message)
        if not is_relevant:
            await update.message.reply_text(
                "Извините, ваш вопрос не связан с информацией о магистерских программах ИТМО "
                "'Искусственный интеллект' и 'AI Product'. "
                "Я могу отвечать только на вопросы по этим программам. "
                "Для получения персонализированной рекомендации используйте команду /rec."
            )
            return

        prompt = f"""
Вы являетесь помощником для абитуриентов, выбирающих магистерские программы в Университете ИТМО. При вопросах о датах всегда месяц и год это 08.2025, определенный день месяца ищи в контексте
Вы можете отвечать ТОЛЬКО на вопросы, касающиеся программ "Искусственный интеллект" и "AI Product".
Используйте ТОЛЬКО предоставленный контекст, не выдумывай факты. Если вопрос не относится к этим программам или информации о них, вежливо сообщите, что вы не можете ответить.

Контекст:
{context_text}

Вопрос пользователя: {user_message}

Ответ:
"""
        try:
            response = self.llm.generate_response(prompt)
            await update.message.reply_text(response)
        except Exception as e:
            await update.message.reply_text(f"Произошла ошибка при генерации ответа: {str(e)}")

    def run(self):
        self.application.run_polling()

def start_bot():
    bot = Bot()
    bot.run()