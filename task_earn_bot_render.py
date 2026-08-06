import os, asyncio, logging, sqlite3
from datetime import datetime
from aiohttp import web
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup as M
from telegram.constants import ParseMode
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters

# All bot menu buttons use callback_data (not url). Telegram rejects values like 'tasks' as URLs.
def B(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)

logging.basicConfig(level=logging.INFO, format='%(asctime)s | %(levelname)s | %(name)s | %(message)s')
log=logging.getLogger('taskbot')
TOKEN=('8565442556:AAGl2CnCOzevbCHZrRLRvHAXmaABt1C74Lo').strip()
OWNER = 8693932471
PORT=int(os.getenv('PORT','10000'))
BASE=os.getenv('WEBHOOK_URL','').rstrip('/') or os.getenv('RENDER_EXTERNAL_URL','').rstrip('/')
PATH='/telegram/webhook'
DB=sqlite3.connect('task_earn.db',check_same_thread=False); DB.row_factory=sqlite3.Row
BASE=os.getenv('WEBHOOK_URL','').rstrip('/') or os.getenv('RENDER_EXTERNAL_URL','').rstrip('/')
PATH='/telegram/webhook'
DB=sqlite3.connect('task_earn.db',check_same_thread=False); DB.row_factory=sqlite3.Row

def now(): return datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')
def money(x): return f'₹{float(x):.2f}'
def initdb():
 c=DB.cursor(); c.executescript('''
 CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY,username TEXT,first_name TEXT,balance REAL DEFAULT 0,pending REAL DEFAULT 0,completed INTEGER DEFAULT 0,referrals INTEGER DEFAULT 0,referred_by INTEGER,referral_paid INTEGER DEFAULT 0,upi TEXT DEFAULT '',blocked INTEGER DEFAULT 0,created TEXT);
 CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT,reward REAL,active INTEGER DEFAULT 1,created TEXT);
 CREATE TABLE IF NOT EXISTS submissions(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,task_id INTEGER,reward REAL,status TEXT,created TEXT,reviewed TEXT);
 CREATE TABLE IF NOT EXISTS withdrawals(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,amount REAL,upi TEXT,status TEXT,created TEXT,reviewed TEXT);
 CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,text TEXT,created TEXT);
 CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
 ''')
 for k,v in {'referral':'2','min_tasks':'3','maintenance':'0','log_channel':'','support':'Contact admin for support.','terms':'Complete genuine tasks only. Fake submissions may be rejected.'}.items(): c.execute('INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)',(k,v))
 DB.commit()
def getset(k,d=''):
 r=DB.execute('SELECT value FROM settings WHERE key=?',(k,)).fetchone(); return r['value'] if r else d
def setset(k,v): DB.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(k,str(v))); DB.commit()
def user(u,ref=None):
 r=DB.execute('SELECT * FROM users WHERE user_id=?',(u.id,)).fetchone()
 if r: DB.execute('UPDATE users SET username=?,first_name=? WHERE user_id=?',(u.username or '',u.first_name or '',u.id)); DB.commit(); return
 valid=None
 if ref and ref!=u.id and DB.execute('SELECT user_id FROM users WHERE user_id=?',(ref,)).fetchone(): valid=ref
 DB.execute('INSERT INTO users(user_id,username,first_name,referred_by,created) VALUES(?,?,?,?,?)',(u.id,u.username or '',u.first_name or '',valid,now()))
 if valid: DB.execute('UPDATE users SET referrals=referrals+1 WHERE user_id=?',(valid,))
 DB.commit()
def U(uid): return DB.execute('SELECT * FROM users WHERE user_id=?',(uid,)).fetchone()
def hist(uid,t): DB.execute('INSERT INTO history(user_id,text,created) VALUES(?,?,?)',(uid,t,now())); DB.commit()

def menu(): return M([[B('🟢 𝗧𝗔𝗦𝗞 & 𝗘𝗔𝗥𝗡','tasks'),B('📦 𝗛𝗜𝗦𝗧𝗢𝗥𝗬','history')],[B('👤 𝗔𝗖𝗖𝗢𝗨𝗡𝗧','account'),B('💰 𝗖𝗛𝗘𝗖𝗞','balance')],[B('🎁 𝗥𝗘𝗙𝗘𝗥 & 𝗘𝗔𝗥𝗡','refer')],[B('💸 𝗪𝗜𝗧𝗛𝗗𝗥𝗔𝗪','withdraw'),B('🆘 𝗦𝗨𝗣𝗣𝗢𝗥𝗧','support')],[B('📘 𝗛𝗢𝗪 𝗧𝗢 𝗨𝗦𝗘','howto'),B('📜 𝗧&𝗖','terms')]])
def back(): return M([[B('🏠 𝗠𝗔𝗜𝗡 𝗠𝗘𝗡𝗨','home')]])
def adminmenu(): return M([[B('➕ 𝗔𝗗𝗗 𝗧𝗔𝗦𝗞','aadd'),B('📋 𝗧𝗔𝗦𝗞𝗦','atasks')],[B('💸 𝗪𝗜𝗧𝗛𝗗𝗥𝗔𝗪𝗔𝗟𝗦','awith'),B('📊 𝗦𝗧𝗔𝗧𝗦','astats')],[B('🎁 𝗥𝗘𝗙𝗘𝗥𝗥𝗔𝗟','aref'),B('📢 𝗕𝗥𝗢𝗔𝗗𝗖𝗔𝗦𝗧','abcast')],[B('🔎 𝗨𝗦𝗘𝗥','auser'),B('⚙️ 𝗦𝗘𝗧𝗧𝗜𝗡𝗚𝗦','aset')],[B('🛠️ 𝗠𝗔𝗜𝗡𝗧𝗘𝗡𝗔𝗡𝗖𝗘','amaint')]])
def admin(q):
    return q.effective_user and q.effective_user.id == OWNER

async def start(upd,ctx):
 ref=None
 if ctx.args:
  try: ref=int(ctx.args[0])
  except: pass
 user(upd.effective_user,ref); u=U(upd.effective_user.id)
 if getset('maintenance')=='1' and upd.effective_user.id!=OWNER: return await upd.message.reply_text('🛠️ <b>𝗠𝗔𝗜𝗡𝗧𝗘𝗡𝗔𝗡𝗖𝗘</b>\n\nPlease try later.',parse_mode=ParseMode.HTML)
 await upd.message.reply_text(f'✨ <b>𝗧𝗔𝗦𝗞 & 𝗘𝗔𝗥𝗡</b> ✨\n\n🎯 Complete tasks and earn rewards.\n\n💰 Balance: <b>{money(u["balance"])}</b>\n⏳ Hold: <b>{money(u["pending"])}</b>\n✅ Completed: <b>{u["completed"]}</b>\n\n👇 <b>Choose an option</b>',parse_mode=ParseMode.HTML,reply_markup=menu())
async def home(q,c): await q.answer(); u=U(q.from_user.id); await q.edit_message_text(f'✨ <b>𝗧𝗔𝗦𝗞 & 𝗘𝗔𝗥𝗡</b> ✨\n\n💰 Balance: <b>{money(u["balance"])}</b>\n⏳ Hold: <b>{money(u["pending"])}</b>\n✅ Completed: <b>{u["completed"]}</b>\n\n👇 Choose an option',parse_mode=ParseMode.HTML,reply_markup=menu())
async def tasks(q,c):
 await q.answer(); rows=DB.execute('SELECT * FROM tasks WHERE active=1 ORDER BY id DESC').fetchall()
 if not rows: return await q.edit_message_text('🎯 <b>𝗧𝗔𝗦𝗞𝗦</b>\n\n😴 No task available right now.',parse_mode=ParseMode.HTML,reply_markup=back())
 kb=[[B(f'🟢 {x["title"]} • {money(x["reward"])}',f'task:{x["id"]}')] for x in rows]; kb.append([B('🏠 𝗛𝗢𝗠𝗘','home')])
 await q.edit_message_text('🎯 <b>𝗔𝗩𝗔𝗜𝗟𝗔𝗕𝗟𝗘 𝗧𝗔𝗦𝗞𝗦</b>\n\n👇 Tap a task',parse_mode=ParseMode.HTML,reply_markup=M(kb))
async def task(q,c):
 await q.answer(); tid=int(q.data.split(':')[1]); t=DB.execute('SELECT * FROM tasks WHERE id=? AND active=1',(tid,)).fetchone()
 if not t:return await q.edit_message_text('❌ Task unavailable.',reply_markup=back())
 s=DB.execute("SELECT status FROM submissions WHERE user_id=? AND task_id=? ORDER BY id DESC LIMIT 1",(q.from_user.id,tid)).fetchone()
 kb=[]
 if not s or s['status'] in ('rejected','cancelled'): kb.append([B('✅ 𝗗𝗢𝗡𝗘 / 𝗦𝗨𝗕𝗠𝗜𝗧',f'done:{tid}'),B('❌ 𝗖𝗔𝗡𝗖𝗘𝗟',f'cancel:{tid}')])
 kb.append([B('🔙 𝗧𝗔𝗦𝗞𝗦','tasks')])
 status=f'\n\n📌 Status: <b>{s["status"].upper()}</b>' if s else ''
 await q.edit_message_text(f'🎯 <b>{t["title"]}</b>\n\n💵 Reward: <b>{money(t["reward"])}</b>\n\n📝 Complete the task then press DONE / SUBMIT.\n⏳ Reward stays on HOLD until admin approval.{status}',parse_mode=ParseMode.HTML,reply_markup=M(kb))
async def done(q,c):
 await q.answer(); tid=int(q.data.split(':')[1]); t=DB.execute('SELECT * FROM tasks WHERE id=? AND active=1',(tid,)).fetchone()
 if not t:return
 old=DB.execute("SELECT id FROM submissions WHERE user_id=? AND task_id=? AND status IN ('pending','approved') LIMIT 1",(q.from_user.id,tid)).fetchone()
 if old:return await q.answer('Already submitted.',show_alert=True)
 cid=getset('log_channel')
 if not cid:return await q.edit_message_text('⚠️ <b>Admin setup incomplete.</b>\n\nLog channel has not been configured.',parse_mode=ParseMode.HTML,reply_markup=back())
 cur=DB.execute('INSERT INTO submissions(user_id,task_id,reward,status,created) VALUES(?,?,?,?,?)',(q.from_user.id,tid,t['reward'],'pending',now())); sid=cur.lastrowid
 DB.execute('UPDATE users SET pending=pending+? WHERE user_id=?',(t['reward'],q.from_user.id)); DB.commit(); hist(q.from_user.id,f'Task submitted: {t["title"]} | HOLD {money(t["reward"])}')
 try:
  await c.bot.send_message(int(cid),f'📝 <b>𝗡𝗘𝗪 𝗧𝗔𝗦𝗞 𝗦𝗨𝗕𝗠𝗜𝗦𝗦𝗜𝗢𝗡</b>\n\n🆔 Submission: <code>{sid}</code>\n👤 User: {q.from_user.first_name or "User"}\n🆔 User ID: <code>{q.from_user.id}</code>\n\n🎯 Task: <b>{t["title"]}</b>\n💵 Reward: <b>{money(t["reward"])}</b>\n⏳ Status: <b>HOLD</b>',parse_mode=ParseMode.HTML,reply_markup=M([[B('✅ 𝗔𝗣𝗣𝗥𝗢𝗩𝗘',f'approve:{sid}'),B('❌ 𝗥𝗘𝗝𝗘𝗖𝗧',f'reject:{sid}')]]))
 except Exception as e:
  log.exception(e); DB.execute('DELETE FROM submissions WHERE id=?',(sid,)); DB.execute('UPDATE users SET pending=MAX(0,pending-?) WHERE user_id=?',(t['reward'],q.from_user.id)); DB.commit(); return await q.edit_message_text('❌ <b>Log channel error.</b>\n\nCheck that the bot is admin in the channel and the channel ID is correct.',parse_mode=ParseMode.HTML,reply_markup=back())
 await q.edit_message_text('🎉 <b>𝗦𝗨𝗕𝗠𝗜𝗧𝗧𝗘𝗗</b>\n\n💵 Reward: <b>'+money(t['reward'])+'</b>\n⏳ Added to <b>HOLD</b>.\n👨‍💼 Waiting for admin approval.',parse_mode=ParseMode.HTML,reply_markup=back())
async def cancel(q,c):
 await q.answer('Cancelled.'); tid=int(q.data.split(':')[1]); s=DB.execute("SELECT * FROM submissions WHERE user_id=? AND task_id=? AND status='pending' ORDER BY id DESC LIMIT 1",(q.from_user.id,tid)).fetchone()
 if s: DB.execute("UPDATE submissions SET status='cancelled',reviewed=? WHERE id=?",(now(),s['id'])); DB.execute('UPDATE users SET pending=MAX(0,pending-?) WHERE user_id=?',(s['reward'],q.from_user.id)); DB.commit()
 await q.edit_message_text('❌ <b>𝗧𝗔𝗦𝗞 𝗖𝗔𝗡𝗖𝗘𝗟𝗟𝗘𝗗</b>',parse_mode=ParseMode.HTML,reply_markup=back())
async def account(q,c):
 await q.answer(); u=U(q.from_user.id); await q.edit_message_text(f'👤 <b>𝗠𝗬 𝗔𝗖𝗖𝗢𝗨𝗡𝗧</b>\n\n🆔 <code>{u["user_id"]}</code>\n💰 Balance: <b>{money(u["balance"])}</b>\n⏳ Hold: <b>{money(u["pending"])}</b>\n✅ Completed: <b>{u["completed"]}</b>\n🎁 Referrals: <b>{u["referrals"]}</b>\n💳 UPI: <code>{u["upi"] or "Not set"}</code>',parse_mode=ParseMode.HTML,reply_markup=back())
async def balance(q,c):
 await q.answer(); u=U(q.from_user.id); await q.edit_message_text(f'💰 <b>𝗕𝗔𝗟𝗔𝗡𝗖𝗘</b>\n\n💵 Available: <b>{money(u["balance"])}</b>\n⏳ Hold: <b>{money(u["pending"])}</b>\n✅ Completed: <b>{u["completed"]}</b>',parse_mode=ParseMode.HTML,reply_markup=back())
async def history(q,c):
 await q.answer(); rows=DB.execute('SELECT text,created FROM history WHERE user_id=? ORDER BY id DESC LIMIT 15',(q.from_user.id,)).fetchall(); text='📦 <b>𝗛𝗜𝗦𝗧𝗢𝗥𝗬</b>\n\n'+(''.join(f'• {r["text"]}\n🕒 {r["created"]}\n\n' for r in rows) or 'No history yet.'); await q.edit_message_text(text,parse_mode=ParseMode.HTML,reply_markup=back())
async def refer(q,c):
 await q.answer(); u=U(q.from_user.id); me=await c.bot.get_me(); link=f'https://t.me/{me.username}?start={q.from_user.id}'; await q.edit_message_text(f'🎁 <b>𝗥𝗘𝗙𝗘𝗥 & 𝗘𝗔𝗥𝗡</b>\n\n💵 Reward: <b>{money(getset("referral","2"))}</b>\n👥 Referrals: <b>{u["referrals"]}</b>\n\n🔗 <code>{link}</code>',parse_mode=ParseMode.HTML,reply_markup=back())
async def info(q,c,title,text): await q.answer(); await q.edit_message_text(f'{title}\n\n{text}',parse_mode=ParseMode.HTML,reply_markup=back())
async def setupi(upd,c):
 user(upd.effective_user)
 if not c.args:return await upd.message.reply_text('💳 Use: <code>/setupi yourupi@bank</code>',parse_mode=ParseMode.HTML)
 upi=c.args[0].strip()
 if '@' not in upi:return await upd.message.reply_text('❌ Invalid UPI ID.')
 DB.execute('UPDATE users SET upi=? WHERE user_id=?',(upi,upd.effective_user.id)); DB.commit(); await upd.message.reply_text(f'✅ UPI saved: <code>{upi}</code>',parse_mode=ParseMode.HTML)
async def withdraw(q,c):
 await q.answer(); u=U(q.from_user.id); n=int(getset('min_tasks','3'))
 if u['completed']<n:return await q.edit_message_text(f'🔒 <b>WITHDRAWAL LOCKED</b>\n\nNeed {n} approved tasks.\nCompleted: {u["completed"]}',parse_mode=ParseMode.HTML,reply_markup=back())
 if u['balance']<=0:return await q.edit_message_text('💸 No available balance.',reply_markup=back())
 if not u['upi']:return await q.edit_message_text('💳 Set UPI first with:\n<code>/setupi yourupi@bank</code>',parse_mode=ParseMode.HTML,reply_markup=back())
 c.user_data['state']='withdraw'; await q.message.reply_text(f'💸 <b>WITHDRAW</b>\n\nAvailable: <b>{money(u["balance"])}</b>\nUPI: <code>{u["upi"]}</code>\n\nSend amount:',parse_mode=ParseMode.HTML)

async def admincmd(upd,c):
 if upd.effective_user.id!=OWNER:return await upd.message.reply_text('❌ Admin only.')
 await upd.message.reply_text('🛡️ <b>𝗔𝗗𝗠𝗜𝗡 𝗣𝗔𝗡𝗘𝗟</b>\n\n👇 Choose:',parse_mode=ParseMode.HTML,reply_markup=adminmenu())
async def adminhome(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer(); await q.edit_message_text('🛡️ <b>𝗔𝗗𝗠𝗜𝗡 𝗣𝗔𝗡𝗘𝗟</b>\n\n👇 Choose:',parse_mode=ParseMode.HTML,reply_markup=adminmenu())
async def aadd(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer(); c.user_data['state']='title'; await q.message.reply_text('➕ <b>ADD TASK</b>\n\n📝 Task details/title bhejo.\nExample: <code>Join our Telegram channel</code>',parse_mode=ParseMode.HTML)
async def atasks(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer(); rows=DB.execute('SELECT * FROM tasks ORDER BY id DESC LIMIT 30').fetchall(); text='📋 <b>𝗧𝗔𝗦𝗞𝗦</b>\n\n'+(''.join(f'#{x["id"]} • {x["title"]} • {money(x["reward"])} • {"🟢" if x["active"] else "⚫"}\n' for x in rows) or 'No tasks.'); kb=[[B(f'🔄 Toggle #{x["id"]}',f'toggle:{x["id"]}')] for x in rows]; kb.append([B('🛡️ 𝗔𝗗𝗠𝗜𝗡','admin')]); await q.edit_message_text(text,parse_mode=ParseMode.HTML,reply_markup=M(kb))
async def toggle(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer('Updated.'); tid=int(q.data.split(':')[1]); DB.execute('UPDATE tasks SET active=CASE active WHEN 1 THEN 0 ELSE 1 END WHERE id=?',(tid,)); DB.commit(); await atasks(q,c)
async def astats(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer(); a=DB.execute('SELECT COUNT(*) n FROM users').fetchone()['n']; b=DB.execute('SELECT COUNT(*) n FROM tasks WHERE active=1').fetchone()['n']; p=DB.execute("SELECT COUNT(*) n FROM submissions WHERE status='pending'").fetchone()['n']; w=DB.execute("SELECT COUNT(*) n FROM withdrawals WHERE status='pending'").fetchone()['n']; bal=DB.execute('SELECT COALESCE(SUM(balance),0) n FROM users').fetchone()['n']; hold=DB.execute('SELECT COALESCE(SUM(pending),0) n FROM users').fetchone()['n']; await q.edit_message_text(f'📊 <b>𝗦𝗧𝗔𝗧𝗦</b>\n\n👥 Users: <b>{a}</b>\n🎯 Active tasks: <b>{b}</b>\n⏳ Pending reviews: <b>{p}</b>\n💸 Pending withdrawals: <b>{w}</b>\n💰 Balance total: <b>{money(bal)}</b>\n⏳ Hold total: <b>{money(hold)}</b>',parse_mode=ParseMode.HTML,reply_markup=adminmenu())
async def aref(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer(); c.user_data['state']='ref'; await q.message.reply_text(f'🎁 Current referral: <b>{money(getset("referral","2"))}</b>\n\nSend new amount:',parse_mode=ParseMode.HTML)
async def abcast(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer(); c.user_data['state']='broadcast'; await q.message.reply_text('📢 Send the broadcast message:',parse_mode=ParseMode.HTML)
async def auser(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer(); c.user_data['state']='user'; await q.message.reply_text('🔎 Send numeric Telegram user ID:',parse_mode=ParseMode.HTML)
async def aset(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer(); cid=getset('log_channel') or 'Not set'; await q.edit_message_text(f'⚙️ <b>𝗦𝗘𝗧𝗧𝗜𝗡𝗚𝗦</b>\n\n📢 Log channel: <code>{cid}</code>\n🎁 Referral: <b>{money(getset("referral","2"))}</b>\n🔒 Minimum tasks: <b>{getset("min_tasks","3")}</b>\n🛠 Maintenance: <b>{"ON" if getset("maintenance")=="1" else "OFF"}</b>',parse_mode=ParseMode.HTML,reply_markup=M([[B('📢 𝗦𝗘𝗧 𝗟𝗢𝗚 𝗖𝗛𝗔𝗡𝗡𝗘𝗟','setlog')],[B('🎁 𝗦𝗘𝗧 𝗥𝗘𝗙𝗘𝗥𝗥𝗔𝗟','aref')],[B('🔒 𝗦𝗘𝗧 𝗠𝗜𝗡 𝗧𝗔𝗦𝗞𝗦','setmin')],[B('🛠️ 𝗧𝗢𝗚𝗚𝗟𝗘 𝗠𝗔𝗜𝗡𝗧𝗘𝗡𝗔𝗡𝗖𝗘','amaint')],[B('🛡️ 𝗔𝗗𝗠𝗜𝗡','admin')]]))
async def setlog(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer(); c.user_data['state']='log'; await q.message.reply_text('📢 <b>SET LOG CHANNEL</b>\n\nBot ko channel me Administrator banao, phir numeric channel ID bhejo.\nExample: <code>-1001234567890</code>',parse_mode=ParseMode.HTML)
async def setmin(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer(); c.user_data['state']='min'; await q.message.reply_text('🔒 Minimum approved tasks bhejo. Example: <code>3</code>',parse_mode=ParseMode.HTML)
async def amaint(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer(); setset('maintenance','0' if getset('maintenance')=='1' else '1'); await q.edit_message_text(f'🛠️ Maintenance: <b>{"ON" if getset("maintenance")=="1" else "OFF"}</b>',parse_mode=ParseMode.HTML,reply_markup=adminmenu())
async def awith(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer(); rows=DB.execute("SELECT * FROM withdrawals WHERE status='pending' ORDER BY id").fetchall(); await q.edit_message_text('💸 <b>𝗣𝗘𝗡𝗗𝗜𝗡𝗚 𝗪𝗜𝗧𝗛𝗗𝗥𝗔𝗪𝗔𝗟𝗦</b>',parse_mode=ParseMode.HTML,reply_markup=adminmenu())
 for x in rows[:15]: await q.message.reply_text(f'💸 <b>WITHDRAWAL</b>\n\n🆔 <code>{x["id"]}</code>\n👤 <code>{x["user_id"]}</code>\n💵 <b>{money(x["amount"])}</b>\n💳 <code>{x["upi"]}</code>',parse_mode=ParseMode.HTML,reply_markup=M([[B('✅ 𝗣𝗔𝗜𝗗',f'wpay:{x["id"]}'),B('❌ 𝗥𝗘𝗙𝗨𝗡𝗗',f'wref:{x["id"]}')]]))

async def approve(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer('Approved.'); sid=int(q.data.split(':')[1]); s=DB.execute('SELECT * FROM submissions WHERE id=?',(sid,)).fetchone()
 if not s or s['status']!='pending':return
 DB.execute("UPDATE submissions SET status='approved',reviewed=? WHERE id=?",(now(),sid)); DB.execute('UPDATE users SET pending=MAX(0,pending-?),balance=balance+?,completed=completed+1 WHERE user_id=?',(s['reward'],s['reward'],s['user_id'])); u=U(s['user_id'])
 if u['referred_by'] and not u['referral_paid']:
  rr=float(getset('referral','2')); DB.execute('UPDATE users SET referral_paid=1 WHERE user_id=?',(s['user_id'],)); DB.execute('UPDATE users SET balance=balance+? WHERE user_id=?',(rr,u['referred_by'])); hist(u['referred_by'],f'Referral reward +{money(rr)}')
 DB.commit(); hist(s['user_id'],f'Task approved +{money(s["reward"])}')
 try: await c.bot.send_message(s['user_id'],f'🎉 <b>𝗧𝗔𝗦𝗞 𝗔𝗣𝗣𝗥𝗢𝗩𝗘𝗗</b>\n\n💵 Added: <b>{money(s["reward"])}</b>\n💰 Balance: <b>{money(U(s["user_id"])["balance"])}</b>',parse_mode=ParseMode.HTML)
 except: pass
 await q.edit_message_text(q.message.text+'\n\n✅ <b>APPROVED</b>',parse_mode=ParseMode.HTML,reply_markup=None)
async def reject(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer('Rejected.'); sid=int(q.data.split(':')[1]); s=DB.execute('SELECT * FROM submissions WHERE id=?',(sid,)).fetchone()
 if not s or s['status']!='pending':return
 DB.execute("UPDATE submissions SET status='rejected',reviewed=? WHERE id=?",(now(),sid)); DB.execute('UPDATE users SET pending=MAX(0,pending-?) WHERE user_id=?',(s['reward'],s['user_id'])); DB.commit(); hist(s['user_id'],f'Task rejected {money(s["reward"])}')
 try: await c.bot.send_message(s['user_id'],f'❌ <b>𝗧𝗔𝗦𝗞 𝗥𝗘𝗝𝗘𝗖𝗧𝗘𝗗</b>\n\nHold removed: <b>{money(s["reward"])}</b>',parse_mode=ParseMode.HTML)
 except: pass
 await q.edit_message_text(q.message.text+'\n\n❌ <b>REJECTED</b>',parse_mode=ParseMode.HTML,reply_markup=None)
async def wpay(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer('Paid.'); wid=int(q.data.split(':')[1]); w=DB.execute('SELECT * FROM withdrawals WHERE id=?',(wid,)).fetchone()
 if not w or w['status']!='pending':return
 DB.execute("UPDATE withdrawals SET status='paid',reviewed=? WHERE id=?",(now(),wid)); DB.commit(); hist(w['user_id'],f'Withdrawal paid {money(w["amount"])}')
 try: await c.bot.send_message(w['user_id'],f'✅ <b>𝗪𝗜𝗧𝗛𝗗𝗥𝗔𝗪𝗔𝗟 𝗣𝗔𝗜𝗗</b>\n\n💵 {money(w["amount"])}\n💳 <code>{w["upi"]}</code>',parse_mode=ParseMode.HTML)
 except: pass
 await q.edit_message_text(q.message.text+'\n\n✅ <b>PAID</b>',parse_mode=ParseMode.HTML,reply_markup=None)
async def wref(q,c):
 if not admin(q):return await q.answer('Admin only.',show_alert=True)
 await q.answer('Refunded.'); wid=int(q.data.split(':')[1]); w=DB.execute('SELECT * FROM withdrawals WHERE id=?',(wid,)).fetchone()
 if not w or w['status']!='pending':return
 DB.execute("UPDATE withdrawals SET status='rejected',reviewed=? WHERE id=?",(now(),wid)); DB.execute('UPDATE users SET balance=balance+? WHERE user_id=?',(w['amount'],w['user_id'])); DB.commit(); hist(w['user_id'],f'Withdrawal refunded +{money(w["amount"])}')
 try: await c.bot.send_message(w['user_id'],f'❌ <b>WITHDRAWAL REFUNDED</b>\n\n💵 {money(w["amount"])} returned.',parse_mode=ParseMode.HTML)
 except: pass
 await q.edit_message_text(q.message.text+'\n\n❌ <b>REFUNDED</b>',parse_mode=ParseMode.HTML,reply_markup=None)

async def text(upd,c):
 if not upd.message:return
 uid=upd.effective_user.id; t=upd.message.text.strip(); st=c.user_data.get('state'); user(upd.effective_user)
 if uid==OWNER:
  if st=='title': c.user_data['title']=t;c.user_data['state']='reward';return await upd.message.reply_text(f'✅ Task saved:\n\n🎯 {t}\n\n💵 Reward kitna? Example: <code>10</code>',parse_mode=ParseMode.HTML)
  if st=='reward':
   try:r=float(t); assert r>0
   except:return await upd.message.reply_text('❌ Valid reward bhejo, e.g. 10')
   title=c.user_data.pop('title','Task');c.user_data.pop('state',None);DB.execute('INSERT INTO tasks(title,reward,active,created) VALUES(?,?,1,?)',(title,r,now()));DB.commit();return await upd.message.reply_text(f'🎉 <b>TASK ADDED</b>\n\n🎯 {title}\n💵 {money(r)}',parse_mode=ParseMode.HTML,reply_markup=adminmenu())
  if st=='log':
   try:cid=int(t)
   except:return await upd.message.reply_text('❌ Invalid channel ID. Example: -1001234567890')
   try:
    chat=await c.bot.get_chat(cid); me=await c.bot.get_me(); m=await c.bot.get_chat_member(cid,me.id)
    if m.status not in ('administrator','creator'):raise Exception('bot is not admin')
    setset('log_channel',cid);c.user_data.pop('state',None);return await upd.message.reply_text(f'✅ <b>LOG CHANNEL SAVED</b>\n\n📢 {chat.title or "Channel"}\n🆔 <code>{cid}</code>',parse_mode=ParseMode.HTML,reply_markup=adminmenu())
   except Exception:return await upd.message.reply_text('❌ Bot channel access nahi kar pa raha. Bot ko channel ka Administrator banao aur correct ID bhejo.')
  if st=='ref':
   try:r=float(t);assert r>=0
   except:return await upd.message.reply_text('❌ Valid amount bhejo.')
   setset('referral',r);c.user_data.pop('state',None);return await upd.message.reply_text(f'✅ Referral reward: <b>{money(r)}</b>',parse_mode=ParseMode.HTML,reply_markup=adminmenu())
  if st=='min':
   try:n=int(t);assert n>=1
   except:return await upd.message.reply_text('❌ Whole number bhejo, e.g. 3')
   setset('min_tasks',n);c.user_data.pop('state',None);return await upd.message.reply_text(f'✅ Minimum tasks: <b>{n}</b>',parse_mode=ParseMode.HTML,reply_markup=adminmenu())
  if st=='user':
   try:x=int(t)
   except:return await upd.message.reply_text('❌ Numeric ID bhejo.')
   c.user_data.pop('state',None);u=U(x)
   if not u:return await upd.message.reply_text('❌ User not found.')
   return await upd.message.reply_text(f'🔎 <b>USER</b>\n\nID: <code>{x}</code>\nUsername: @{u["username"] or "none"}\nBalance: <b>{money(u["balance"])}</b>\nHold: <b>{money(u["pending"])}</b>\nTasks: <b>{u["completed"]}</b>\nUPI: <code>{u["upi"] or "none"}</code>',parse_mode=ParseMode.HTML,reply_markup=adminmenu())
  if st=='broadcast':
   c.user_data.pop('state',None); rows=DB.execute('SELECT user_id FROM users WHERE blocked=0').fetchall();ok=bad=0
   for x in rows:
    try:await c.bot.send_message(x['user_id'],t);ok+=1;await asyncio.sleep(.04)
    except:bad+=1
   return await upd.message.reply_text(f'📢 <b>BROADCAST DONE</b>\n\n✅ {ok}\n❌ {bad}',parse_mode=ParseMode.HTML,reply_markup=adminmenu())
 if st=='withdraw':
  c.user_data.pop('state',None)
  try:a=float(t);assert a>0
  except:return await upd.message.reply_text('❌ Valid amount bhejo.')
  u=U(uid)
  if a>u['balance']:return await upd.message.reply_text(f'❌ Insufficient balance. Available: {money(u["balance"])}')
  cid=getset('log_channel')
  if not cid:return await upd.message.reply_text('⚠️ Admin log channel is not configured.')
  cur=DB.execute('INSERT INTO withdrawals(user_id,amount,upi,status,created) VALUES(?,?,?,?,?)',(uid,a,u['upi'],'pending',now()));wid=cur.lastrowid;DB.execute('UPDATE users SET balance=balance-? WHERE user_id=?',(a,uid));DB.commit();hist(uid,f'Withdrawal requested {money(a)}')
  try:await c.bot.send_message(int(cid),f'💸 <b>𝗡𝗘𝗪 𝗪𝗜𝗧𝗛𝗗𝗥𝗔𝗪𝗔𝗟</b>\n\n🆔 <code>{wid}</code>\n👤 <code>{uid}</code>\n💵 <b>{money(a)}</b>\n💳 <code>{u["upi"]}</code>',parse_mode=ParseMode.HTML,reply_markup=M([[B('✅ 𝗣𝗔𝗜𝗗',f'wpay:{wid}'),B('❌ 𝗥𝗘𝗙𝗨𝗡𝗗',f'wref:{wid}')]]))
  except:
   DB.execute('DELETE FROM withdrawals WHERE id=?',(wid,));DB.execute('UPDATE users SET balance=balance+? WHERE user_id=?',(a,uid));DB.commit();return await upd.message.reply_text('❌ Log channel error. Withdrawal refunded.')
  return await upd.message.reply_text(f'✅ <b>WITHDRAWAL SENT</b>\n\n💵 {money(a)}\n💳 <code>{u["upi"]}</code>',parse_mode=ParseMode.HTML,reply_markup=menu())
 await upd.message.reply_text('👇 Use the buttons below.',reply_markup=menu())

async def health(req):return web.Response(text='Task & Earn Bot is running ✅')
async def hook(req):
 try:
  data=await req.json();await APP.process_update(Update.de_json(data,APP.bot));return web.Response(text='OK')
 except Exception as e:log.exception(e);return web.Response(status=500,text='ERROR')
async def run():
 global APP
 if not TOKEN or not OWNER:raise RuntimeError('BOT_TOKEN and OWNER_ID are required')
 if not BASE:raise RuntimeError('WEBHOOK_URL/RENDER_EXTERNAL_URL is missing')
 initdb();APP=Application.builder().token(TOKEN).build()
 APP.add_handler(CommandHandler('start',start));APP.add_handler(CommandHandler('admin',admincmd));APP.add_handler(CommandHandler('setupi',setupi))
 for fn,p in [(home,'^home$'),(tasks,'^tasks$'),(task,'^task:\\d+$'),(done,'^done:\\d+$'),(cancel,'^cancel:\\d+$'),(history,'^history$'),(account,'^account$'),(balance,'^balance$'),(refer,'^refer$'),(withdraw,'^withdraw$')]:APP.add_handler(CallbackQueryHandler(fn,pattern=p))
 APP.add_handler(CallbackQueryHandler(lambda q,c:info(q,c,'🆘 <b>𝗦𝗨𝗣𝗣𝗢𝗥𝗧</b>',getset('support')),'^support$'))
 APP.add_handler(CallbackQueryHandler(lambda q,c:info(q,c,'📘 <b>𝗛𝗢𝗪 𝗧𝗢 𝗨𝗦𝗘</b>','1️⃣ Select task.\n2️⃣ Complete it.\n3️⃣ Press DONE.\n4️⃣ Wait for admin approval.\n5️⃣ Withdraw after minimum tasks.'),'^howto$'))
 APP.add_handler(CallbackQueryHandler(lambda q,c:info(q,c,'📜 <b>𝗧&𝗖</b>',getset('terms')),'^terms$'))
 for fn,p in [(adminhome,'^admin$'),(aadd,'^aadd$'),(atasks,'^atasks$'),(toggle,'^toggle:\\d+$'),(awith,'^awith$'),(astats,'^astats$'),(aref,'^aref$'),(abcast,'^abcast$'),(auser,'^auser$'),(aset,'^aset$'),(setlog,'^setlog$'),(setmin,'^setmin$'),(amaint,'^amaint$'),(approve,'^approve:\\d+$'),(reject,'^reject:\\d+$'),(wpay,'^wpay:\\d+$'),(wref,'^wref:\\d+$')]:APP.add_handler(CallbackQueryHandler(fn,pattern=p))
 APP.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,text))
 await APP.initialize();await APP.start();url=BASE+PATH;await APP.bot.set_webhook(url=url,allowed_updates=Update.ALL_TYPES,drop_pending_updates=True)
 app=web.Application();app.router.add_get('/',health);app.router.add_get('/health',health);app.router.add_post(PATH,hook);runner=web.AppRunner(app);await runner.setup();await web.TCPSite(runner,'0.0.0.0',PORT).start();log.info('🤖 Bot running: %s',url)
 while True:await asyncio.sleep(3600)
if __name__=='__main__':asyncio.run(run())
