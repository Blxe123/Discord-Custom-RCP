# Quest Control Bot (Railway-hostable)

สั่งทำ Discord Quest ผ่าน slash command ของบอท คุมหลาย user-account ทีเดียว
รันบน Railway (หรือ VPS) ได้ — ไม่ต้องเปิดเครื่องตัวเองค้าง

## บอททำอะไรได้ / ไม่ได้ (สำคัญ)

| Quest type | บน cloud (Railway) |
|---|---|
| 📺 `WATCH_VIDEO` | ✅ **farm จบในตัว** (`/farm`) |
| 🖥️ `PLAY_ON_DESKTOP` | ⚙️ enroll + เฝ้า + DM ตอนเสร็จ — **credit ต้องรัน desktop script ที่เครื่อง** (native client เท่านั้น) |
| 🎮 `PLAY_ACTIVITY` / 📡 `STREAM` | enroll + เฝ้า (ต้องมี call/viewer) |

> ทำไม PLAY_ON_DESKTOP ถึง credit บน cloud ไม่ได้: heartbeat ต้องมาจาก Discord
> desktop native binary — token/REST ปลอมไม่ได้ (ลองแล้ว 401/40001) ดู `../discord-quest-bot/HYBRID_SETUP.md`

## Slash commands

| คำสั่ง | ทำอะไร |
|---|---|
| `/accounts` | ดู account ที่เชื่อมอยู่ + จำนวน quest |
| `/quests [account]` | ดู quest active ทั้งหมด + progress |
| `/enroll [account]` | สมัคร quest ทั้งหมด |
| `/farm [account]` | สั่งทำ: video farm จบในตัว, desktop = enroll+เฝ้า |
| `/status` | งาน farm ที่กำลังรัน |
| `/stop` | หยุด farm ทั้งหมด |

ทุกคำสั่งใช้ได้เฉพาะ `OWNER_ID` (คุณ) คนอื่นในเซิร์ฟกดไม่ได้

---

## Setup

### 1. สร้าง Bot
1. https://discord.com/developers/applications → **New Application**
2. แท็บ **Bot** → **Reset Token** → copy (นี่คือ `DISCORD_BOT_TOKEN`)
3. แท็บ **Installation** หรือ **OAuth2 → URL Generator**:
   - Scopes: `bot` + `applications.commands`
   - Bot Permissions: `Send Messages`, `Embed Links`
   - เปิด URL ที่ได้ → invite บอทเข้า server คุณ

### 2. หา id ที่ต้องใช้
- `OWNER_ID` = user id ของคุณ (เปิด Developer Mode → คลิกขวาตัวเอง → Copy User ID)
- `GUILD_ID` = คลิกขวา server → Copy Server ID (ใส่แล้ว slash command ขึ้นทันที)
- `USER_TOKENS` = user-token ของ alt account (คั่นด้วย comma)

### 3. รัน local (ทดสอบ)
> ⚠️ โปรเจกต์นี้ใช้ **discord.py (ตัวจริง)** ซึ่งชน namespace กับ **discord.py-self**
> ของบอทเก่า (`../discord-quest-bot`) → ใช้ **venv แยก** อย่าลงทับ env เดิม
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env          # แก้ค่าใน .env
python bot.py
```
(บน Railway ไม่ต้องห่วง — แต่ละ deploy เป็น container แยก ไม่ชนกัน)

### 4. Deploy Railway
1. push โฟลเดอร์นี้ขึ้น GitHub repo
2. https://railway.app → **New Project → Deploy from GitHub repo**
3. แท็บ **Variables** → ใส่ `DISCORD_BOT_TOKEN`, `USER_TOKENS`, `OWNER_ID`, (`GUILD_ID`)
4. Railway build ตาม `railway.json` → รัน `python bot.py` อัตโนมัติ
5. ไปที่ server → พิมพ์ `/accounts` เช็คว่าบอทตอบ

> Railway: บอทเป็น **worker** (ไม่ใช่ web service) ไม่ต้อง expose port

---

## ความเสี่ยง
- self-token automation ผิด Discord ToS — account โดนแบนถาวรได้
- อย่า commit `.env` / token ขึ้น public repo (มี `.gitignore` กันให้แล้ว)
- ใส่ token ใน Railway Variables เท่านั้น อย่า hardcode
