# 🚀 Hướng Dẫn Push Lên GitHub

## Bước 1: Tạo Repository Mới Trên GitHub

1. Truy cập https://github.com
2. Đăng nhập vào tài khoản của bạn
3. Click vào nút **"New"** (hoặc dấu **+** ở góc trên phải → **New repository**)
4. Điền thông tin:
   - **Repository name:** `ntt-chatbot`
   - **Description:** `AI-powered chatbot for NTT University using Flask, Google Gemini, and Pinecone`
   - **Visibility:** Chọn **Public** hoặc **Private**
   - ❌ **KHÔNG** check "Initialize this repository with README" (đã có sẵn)
   - ❌ **KHÔNG** chọn .gitignore template
   - ❌ **KHÔNG** chọn license
5. Click **Create repository**

## Bước 2: Kết Nối Repository Local Với GitHub

Sau khi tạo repo, GitHub sẽ hiển thị hướng dẫn. Copy URL của repo (dạng `https://github.com/YOUR_USERNAME/ntt-chatbot.git`)

Chạy lệnh sau trong thư mục `E:\DATT\ntt-chatbot`:

```bash
# Thêm remote origin
git remote add origin https://github.com/YOUR_USERNAME/ntt-chatbot.git

# Kiểm tra remote đã được thêm
git remote -v
```

## Bước 3: Push Code Lên GitHub

```bash
# Push lên branch master
git push -u origin master
```

**Lưu ý:** GitHub có thể yêu cầu đăng nhập:
- **Username:** Tên tài khoản GitHub của bạn
- **Password:** Sử dụng **Personal Access Token** (không phải mật khẩu tài khoản)

### Tạo Personal Access Token (nếu cần):

1. GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic)
2. Generate new token
3. Chọn scopes: `repo` (full control of private repositories)
4. Copy token và sử dụng làm password khi push

## Bước 4: Xác Nhận Push Thành Công

1. Truy cập repository trên GitHub: `https://github.com/YOUR_USERNAME/ntt-chatbot`
2. Kiểm tra các file đã được push:
   - ✅ app.py
   - ✅ README.md
   - ✅ requirements.txt
   - ✅ agents/
   - ✅ utils/
   - ✅ templates/
   - ✅ static/
   - ✅ INSTALLATION.md
   - ✅ API.md

## 📋 Checklist

- [ ] Tạo repository trên GitHub thành công
- [ ] Copy URL repository
- [ ] Chạy `git remote add origin ...`
- [ ] Chạy `git push -u origin master`
- [ ] Kiểm tra files trên GitHub
- [ ] Repository hiển thị đúng mô tả
- [ ] README.md hiển thị đẹp

## 🎯 Repository Structure

Sau khi push, repository sẽ có cấu trúc:

```
ntt-chatbot/
├── README.md              ⭐ Main documentation
├── INSTALLATION.md        📦 Setup guide
├── API.md                 📡 API documentation
├── .gitignore            🚫 Ignored files
├── .env.example          🔧 Environment template
├── requirements.txt       📦 Dependencies
├── app.py                🚀 Main application
├── agents/               🤖 AI agents
├── utils/                🛠️ Utility modules
├── templates/            📄 HTML templates
├── static/               🎨 CSS/JS/Images
└── data/                 💾 Configuration data
```

## 🔄 Cập Nhật Code Sau Này

Khi có thay đổi:

```bash
# Add files
git add .

# Commit
git commit -m "Description of changes"

# Push
git push origin master
```

## 🌐 Chia Sẻ Repository

URL để chia sẻ:
```
https://github.com/YOUR_USERNAME/ntt-chatbot
```

Clone repository:
```bash
git clone https://github.com/YOUR_USERNAME/ntt-chatbot.git
```

---

## ⚠️ Lưu Ý Quan Trọng

1. **KHÔNG push file `.env`** (đã có trong .gitignore)
2. **KHÔNG push API keys** lên GitHub
3. Chỉ push code, không push `__pycache__`
4. Repository này **KHÔNG** chứa backend/frontend/database
5. **CHỈ** chứa chatbot Flask Python

## ✅ Xác Nhận Nội Dung Repository

Repository này bao gồm:
- ✅ Chatbot Flask application (app.py)
- ✅ Multi-agent system (agents/)
- ✅ Utility modules (utils/)
- ✅ Web interface (templates/, static/)
- ✅ Documentation (README, INSTALLATION, API)
- ✅ Dependencies (requirements.txt)
- ✅ Configuration examples (.env.example)

Repository này **KHÔNG** bao gồm:
- ❌ Node.js backend
- ❌ Angular frontend
- ❌ MySQL database
- ❌ Test files (.md, .py test files)
- ❌ Documentation files từ project chính

---

**Push thành công! 🎉**

Repository của bạn đã sẵn sàng để chia sẻ và deploy!
