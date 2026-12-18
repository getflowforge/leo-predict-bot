import logging
import os

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

load_dotenv()
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("match_king")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = (
        "♛ MATCH KING\n\n"
        "مرحباً بك في بوت التحليل الكروي.\n"
        "اختر أمراً للبدء:\n\n"
        "/today - مباريات اليوم\n"
        "/analyze - طلب تحليل مباراة\n"
        "/help - المساعدة\n\n"
        "ملاحظة: هذه النسخة تجريبية، ولم يتم ربط مصدر بيانات المباريات بعد."
    )
    await update.message.reply_text(message)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "الأوامر المتاحة:\n"
        "/today - عرض مباريات اليوم (سيتم تفعيلها بعد ربط مزود البيانات).\n"
        "/analyze اسم الفريق الأول - اسم الفريق الثاني\n"
        "مثال:\n"
        "/analyze Arsenal - Chelsea\n\n"
        "التوقعات ستكون معلومات رياضية احتمالية وليست ضماناً للنتائج."
    )


async def today(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "📅 مباريات اليوم\n\n"
        "لم يتم ربط مزود بيانات المباريات بعد. "
        "الخطوة التالية هي إعداد مصدر يدعم أكبر عدد ممكن من الدوريات."
    )


async def analyze(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    match_text = " ".join(context.args).strip()
    if not match_text or "-" not in match_text:
        await update.message.reply_text(
            "اكتب المباراة بهذا الشكل:\n"
            "/analyze Arsenal - Chelsea"
        )
        return

    await update.message.reply_text(
        f"⚽ المباراة المطلوبة: {match_text}\n\n"
        "تم استلام الطلب. محرك التحليل الإحصائي وربط بيانات الفرق "
        "سيتم تفعليهما في المرحلة التالية."
    )


def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError(
            "لم يتم العثور على TELEGRAM_BOT_TOKEN. "
            "انسخ .env.example إلى .env وأضف التوكن محلياً."
        )

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("today", today))
    app.add_handler(CommandHandler("analyze", analyze))

    logger.info("MATCH KING bot is starting...")
    app.run_polling()


if __name__ == "__main__":
    main()
