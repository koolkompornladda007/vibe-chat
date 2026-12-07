# Backup Notes — สถานะโปรเจกต์ปัจจุบัน

## โครงสร้างไฟล์
```
gemini-chat-vercel/
├── api/
│   └── chat.py          ← Python Flask serverless function
├── public/
│   └── index.html       ← Frontend ทั้งหมด
├── pyproject.toml       ← Python project config (Vercel ต้องการ)
├── requirements.txt     ← flask==3.1.1
├── vercel.json          ← Routing config
└── README.md
```

---

## Environment Variables ที่ต้องตั้งบน Vercel
| ชื่อ | คำอธิบาย | จำเป็น |
|------|-----------|--------|
| `GEMINI_API_KEY` | Google Gemini API Key | ✅ |
| `KNOWLEDGE_API_KEY` | KnowledgeAI API Key | ถ้าใช้ KnowledgeAI |
| `PERSONA` | System prompt ที่ inject ทุก request | ไม่บังคับ |
| `CUSTOM_MODELS` | JSON array ของโมเดล custom | ไม่บังคับ |

---

## โมเดลที่รองรับ (Built-in)
| Model ID | ชื่อ | พิเศษ |
|----------|------|-------|
| `gemma-4-31b-it` | Gemma 4 31B | Think Mode (`thinkingLevel: high`) |
| `gemma-4-26b-a4b-it` | Gemma 4 26B | Think Mode (`thinkingLevel: high`) |
| `gemini-2.5-flash-lite` | Gemini 2.5 Flash Lite | Google Search Grounding |
| `gemini-3.1-flash-lite` | Gemini 3.1 Flash Lite | Google Search Grounding |
| `knowledgeai` | KnowledgeAI | OpenAI-compatible, Think toggle |

---

## ฟีเจอร์ทั้งหมด (Frontend)
- ✅ Chat UI สไตล์ ChatGPT (สีขาว/เทาอ่อน)
- ✅ Sidebar ซ้าย + Speed bar เปรียบเทียบโมเดล
- ✅ ประวัติแชท (localStorage) + checkbox ลบได้
- ✅ Streaming response (ข้อความไหลออกทีละ chunk)
- ✅ Typing indicator (ไข่ปลา 3 จุด)
- ✅ Citations เป็น chip hyperlink สวยงาม
- ✅ Toggle Google Search (Grounding)
- ✅ Toggle Think Mode
- ✅ แนบไฟล์/รูปภาพ (base64)
- ✅ Model selector dropdown มุมล่างขวา
- ✅ Admin Dashboard (admin / sis1234)
  - 📊 ภาพรวม (stats + server status)
  - 🔌 จัดการโมเดล Custom
  - 🧠 Persona (แสดงสถานะ server)
  - 💾 หน่วยความจำ (ล้าง localStorage)
  - 📋 Session Logs (input/output/token)

---

## ฟีเจอร์ Backend (api/chat.py)
- ✅ Gemini streaming SSE
- ✅ Grounding via Interactions API
- ✅ Think mode: `thinkingLevel: "high"` สำหรับ Gemma 4
- ✅ Persona inject server-side (ไม่ผ่าน browser)
- ✅ Custom models จาก `CUSTOM_MODELS` env var
  - รองรับ type: `openai` และ `gemini`
- ✅ `/api/status` endpoint (persona_active, custom_models list)
- ✅ KnowledgeAI built-in

---

## CUSTOM_MODELS Format
```json
[
  {
    "id": "my-model",
    "name": "My Model",
    "endpoint": "https://api.example.com/v1/chat/completions",
    "apiKeyEnv": "MY_MODEL_API_KEY",
    "type": "openai",
    "model": "model-name",
    "extra": {}
  }
]
```

---

## Admin Login
- Username: `admin`
- Password: `sis1234`

---

## GitHub Repo
- https://github.com/torsaktoday/pychat

## Live URL
- https://pychat-six.vercel.app
