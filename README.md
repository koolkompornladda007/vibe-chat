# Gemini Chat - พร้อม Deploy บน Vercel

โครงสร้างโฟลเดอร์นี้:
- `index.html` = หน้าเว็บที่ผู้ใช้เห็น (ไม่ต้องใส่ API Key เอง)
- `api/chat.py` = หลังบ้าน (Python) ที่เก็บ API Key ไว้อย่างปลอดภัย แล้วคุยกับ Gemini แทน

## ขั้นตอน Deploy (ไม่ต้องใช้ Terminal)

1. สร้างบัญชี GitHub ฟรีที่ github.com (ถ้ายังไม่มี)
2. สร้าง repository ใหม่ (New repository) ตั้งชื่ออะไรก็ได้ เช่น `gemini-chat`
3. อัปโหลดไฟล์ทั้ง 3 ไฟล์ในโฟลเดอร์นี้ (`index.html`, `api/chat.py`, `README.md`)
   เข้าไปใน repository นั้น ผ่านปุ่ม "Add file" > "Upload files" บนเว็บ GitHub
   (ต้องคงโครงสร้างโฟลเดอร์ไว้ คือ `chat.py` ต้องอยู่ในโฟลเดอร์ชื่อ `api`)
4. ไปที่ vercel.com สมัครสมาชิกโดย "Continue with GitHub" (เชื่อมบัญชีเดียวกัน)
5. กด "Add New..." > "Project" แล้วเลือก repository `gemini-chat` ที่สร้างไว้
6. ก่อนกด Deploy ให้เปิดส่วน "Environment Variables" แล้วเพิ่ม:
   - Name: `GEMINI_API_KEY`
   - Value: (ใส่ Gemini API Key ของคุณ)
7. กด "Deploy" รอสักครู่ Vercel จะให้ลิงก์เว็บมา เช่น `https://gemini-chat-xxxx.vercel.app`
8. ส่งลิงก์นี้ให้ใครก็เข้าแชทได้เลย โดยไม่ต้องมี API Key ของตัวเอง

## ข้อควรระวัง

- API Key ของคุณจะถูกใช้สำหรับทุกคนที่เข้าเว็บนี้ ถ้ามีคนเข้าใช้เยอะ
  ค่าใช้จ่ายฝั่ง Google จะตกอยู่ที่บัญชีคุณทั้งหมด
- ถ้าอยากจำกัดปริมาณการใช้งาน แนะนำตั้ง quota/budget alert ไว้ในหน้า
  Google AI Studio หรือ Google Cloud Console
- ห้ามใส่ API Key ลงตรงๆ ในไฟล์ `index.html` หรือไฟล์ใดๆ ที่เป็นฝั่ง
  frontend เด็ดขาด เพราะใครก็ตามที่เข้าเว็บจะกดดูโค้ดและเอาคีย์ไปใช้ได้
