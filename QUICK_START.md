# 🚀 Quick Start - Test Chatbot Ngay

## ⚡ Chạy Thử Nhanh (5 phút)

### 1. Cài Đặt Dependencies

```bash
# Tạo virtual environment
python -m venv venv

# Kích hoạt virtual environment
venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/Mac

# Cài packages
pip install -r requirements.txt
```

### 2. Cấu Hình API Keys

Tạo file `.env`:
```env
GOOGLE_API_KEY=your_google_gemini_api_key
PINECONE_API_KEY=your_pinecone_api_key
PINECONE_ENVIRONMENT=us-east-1
PINECONE_INDEX_NAME=ntt-chatbot
PORT=8501
```

**Lấy API Key nhanh:**
- **Google Gemini:** https://makersuite.google.com/app/apikey (FREE)
- **Pinecone:** https://www.pinecone.io/ (FREE tier)

### 3. Chạy Chatbot

```bash
python app.py
```

### 4. Mở Trình Duyệt

```
http://localhost:8501
```

## 🧪 Test Queries

Thử các câu hỏi sau:

**1. Thông tin trường:**
```
Thông tin về trường Đại học Nguyễn Tất Thành
```

**2. Tìm xe buýt:**
```
Xe buýt nào đi từ Bến Thành đến Thủ Đức?
```

**3. Tìm phòng trọ:**
```
Tìm phòng trọ quận 12 giá 2-3 triệu
```

**4. Câu hỏi chung:**
```
Học phí ngành Công nghệ thông tin bao nhiêu?
```

## 📊 Kiểm Tra Hoạt Động

Chatbot hoạt động tốt nếu:
- ✅ Server chạy ở port 8501
- ✅ Web interface hiển thị
- ✅ Gửi tin nhắn → nhận phản hồi
- ✅ Bot trả lời có liên quan đến câu hỏi
- ✅ Không có lỗi trong console

## 🐛 Lỗi Thường Gặp

### Port 8501 đã được sử dụng
```bash
# Đổi port trong .env
PORT=8502

# Hoặc kill process đang dùng port 8501
netstat -ano | findstr :8501
taskkill /PID <PID> /F
```

### Import Error
```bash
pip install --upgrade -r requirements.txt
```

### API Key Invalid
- Kiểm tra file `.env`
- Đảm bảo không có khoảng trắng thừa
- Verify API keys trên trang web của provider

### Pinecone Index Not Found
```python
# Tạo index mới (chỉ cần làm 1 lần)
from pinecone import Pinecone

pc = Pinecone(api_key="your_key")
pc.create_index(
    name="ntt-chatbot",
    dimension=768,
    metric="cosine"
)
```

## 📝 Logs & Debugging

Xem logs trong console để debug:
```bash
python app.py
# Logs sẽ hiển thị ở terminal
```

## ⏹️ Dừng Server

Nhấn `Ctrl + C` trong terminal

## 🎯 Next Steps

Sau khi test thành công:
1. ✅ Push lên GitHub (xem PUSH_TO_GITHUB.md)
2. ✅ Deploy lên server (VPS, Heroku, Railway...)
3. ✅ Tích hợp vào website chính
4. ✅ Thêm features mới

## 💡 Tips

- Giữ terminal mở khi chatbot đang chạy
- Test nhiều loại câu hỏi khác nhau
- Kiểm tra session persistence (hỏi tiếp câu hỏi liên quan)
- Monitor API usage để tránh vượt quota

---

**Chatbot đã sẵn sàng! Happy testing! 🎉**
