import os, time, asyncio, requests, datetime
import pandas as pd
import pandas_ta as ta
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

# --- CONFIG ---
TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
RR_RATIO = 2.0  # 1:2 Risk-to-Reward
START_TIME = time.time()

def get_market_data():
    """Fetches high-quality 1m chart data from Binance."""
    url = "https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1m&limit=150"
    data = requests.get(url, timeout=10).json()
    df = pd.DataFrame(data, columns=['ts', 'o', 'h', 'l', 'c', 'v', 'ct', 'qv', 'nt', 'tb', 'tq', 'i'])
    df['c'] = df['c'].astype(float)
    return df

def analyze_triple_check(df):
    """Triple-Confirmation Strategy: Trend + Momentum + Strength."""
    c = df['c']
    
    # 1. Indicators
    ema_fast = ta.ema(c, length=20)
    ema_slow = ta.ema(c, length=200) # Trend filter
    rsi = ta.rsi(c, length=14)
    macd = ta.macd(c) # Returns MACD, Signal, Hist
    
    curr_p = c.iloc[-1]
    curr_rsi = rsi.iloc[-1]
    curr_ema_f = ema_fast.iloc[-1]
    curr_ema_s = ema_slow.iloc[-1]
    
    # SL/TP calculation (using 0.4% volatility buffer)
    sl_dist = curr_p * 0.004 
    tp_dist = sl_dist * RR_RATIO

    # TRIPLE CHECK LOGIC
    # Long: Above 200 EMA + MACD Cross + Healthy RSI
    is_long = (curr_p > curr_ema_s) and \
              (macd['MACDh_12_26_9'].iloc[-1] > 0) and \
              (50 < curr_rsi < 65)

    # Short: Below 200 EMA + MACD Cross + Healthy RSI
    is_short = (curr_p < curr_ema_s) and \
               (macd['MACDh_12_26_9'].iloc[-1] < 0) and \
               (35 < curr_rsi < 50)

    if is_long:
        return "🟢 LONG", curr_p, curr_p - sl_dist, curr_p + tp_dist, curr_rsi
    if is_short:
        return "🔴 SHORT", curr_p, curr_p + sl_dist, curr_p - tp_dist, curr_rsi
    return None, curr_p, 0, 0, curr_rsi

async def trade_scanner(context: ContextTypes.DEFAULT_TYPE):
    try:
        df = get_market_data()
        signal, price, sl, tp, rsi = analyze_triple_check(df)
        now = datetime.datetime.now()

        # Send detailed alert in the 'Golden Window' (30-50 mins past the hour)
        if 30 <= now.minute <= 50 and signal:
            msg = (
                f"⚡ *TRIPLE-CONFIRMED SIGNAL* ⚡\n"
                f"━━━━━━━━━━━━━━━\n"
                f"🧭 *Trade:* `{signal}`\n"
                f"💰 *Entry:* `${price:,.2f}`\n\n"
                f"📊 *PLAN (1:{int(RR_RATIO)} RR)*\n"
                f"🛑 *Stop Loss:* `${sl:,.2f}`\n"
                f"🎯 *Take Profit:* `${tp:,.2f}`\n\n"
                f"🧪 *Metrics:* RSI `{rsi:.1f}` | Trend `Verified`\n"
                f"⏰ *Expiry:* {60 - now.minute} mins remaining"
            )
            await context.bot.send_message(CHAT_ID, msg, parse_mode='Markdown')

        # Mandatory hourly heartbeat to verify bot is alive
        elif now.minute == 0:
            await context.bot.send_message(CHAT_ID, f"🔄 *Hourly Heartbeat:* Scan complete. BTC at `${price:,.2f}`. No trade.")

    except Exception as e:
        print(f"Error in scanner: {e}")

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uptime = str(datetime.timedelta(seconds=int(time.time() - START_TIME)))
    await update.message.reply_text(f"🟢 *System Healthy*\nUptime: `{uptime}`\nStatus: `Analyzing Markets`", parse_mode='Markdown')

if __name__ == '__main__':
    application = ApplicationBuilder().token(TOKEN).build()
    application.add_handler(CommandHandler('status', status))
    
    # Run scanner every 60 seconds
    application.job_queue.run_repeating(trade_scanner, interval=60, first=5)
    
    print("Trading Bot Started...")
    application.run_polling(drop_pending_updates=True)
