# Installation Guide - NTT Chatbot

## 📋 Prerequisites

Before installing, ensure you have:

- Python 3.9 or higher
- pip (Python package manager)
- Git
- API Keys:
  - Google Gemini API Key ([Get it here](https://makersuite.google.com/app/apikey))
  - Pinecone API Key ([Sign up here](https://www.pinecone.io/))
  - TPHCM Open Data API Key (Optional - for bus routes)

## 🔧 Step-by-Step Installation

### 1. Clone Repository

```bash
git clone https://github.com/YOUR_USERNAME/ntt-chatbot.git
cd ntt-chatbot
```

### 2. Create Virtual Environment

**Windows:**
```bash
python -m venv venv
venv\Scripts\activate
```

**Linux/Mac:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

**Common Installation Issues:**

If you encounter SSL errors:
```bash
pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements.txt
```

If specific packages fail, install them individually:
```bash
pip install flask
pip install google-generativeai
pip install pinecone-client
pip install gtts
```

### 4. Configure Environment Variables

Create `.env` file:
```bash
cp .env.example .env
```

Edit `.env` with your API keys:
```env
GOOGLE_API_KEY=your_actual_google_gemini_api_key
PINECONE_API_KEY=your_actual_pinecone_api_key
PINECONE_ENVIRONMENT=us-east-1
PINECONE_INDEX_NAME=ntt-chatbot
TPHCM_API_KEY=your_tphcm_api_key (optional)
PORT=8501
```

**Getting API Keys:**

**Google Gemini API:**
1. Go to https://makersuite.google.com/app/apikey
2. Sign in with Google account
3. Click "Create API Key"
4. Copy the key

**Pinecone API:**
1. Sign up at https://www.pinecone.io/
2. Create a new project
3. Go to API Keys section
4. Copy API key and environment

### 5. Setup Pinecone Index (First Time Only)

```python
from pinecone import Pinecone

pc = Pinecone(api_key="your_api_key")

# Create index if not exists
if "ntt-chatbot" not in [index.name for index in pc.list_indexes()]:
    pc.create_index(
        name="ntt-chatbot",
        dimension=768,  # Google embeddings dimension
        metric="cosine"
    )
```

### 6. Run the Application

```bash
python app.py
```

You should see:
```
 * Running on http://0.0.0.0:8501
 * Running on http://127.0.0.1:8501
```

### 7. Access the Chatbot

Open browser and navigate to:
```
http://localhost:8501
```

## 🔍 Verify Installation

Test the chatbot with sample queries:

1. **General Question:**
   - "Thông tin về trường Đại học Nguyễn Tất Thành"

2. **Bus Route:**
   - "Xe buýt nào đi từ Bến Thành?"

3. **Housing:**
   - "Tìm phòng trọ gần trường"

## ⚠️ Troubleshooting

### Port Already in Use

If port 8501 is busy:
```bash
# Change port in .env
PORT=8502

# Or specify in command
python app.py --port 8502
```

### Import Errors

If you get import errors:
```bash
# Reinstall all dependencies
pip uninstall -r requirements.txt -y
pip install -r requirements.txt
```

### Pinecone Connection Errors

Check:
1. API key is correct
2. Environment name matches your Pinecone project
3. Index exists and is active

### Google API Errors

- Ensure API key is valid
- Check quota limits
- Enable Generative Language API in Google Cloud Console

## 🔄 Updating

To update to latest version:

```bash
git pull origin main
pip install -r requirements.txt --upgrade
```

## 🛠️ Development Setup

For development with hot reload:

```bash
pip install flask-cors python-dotenv watchdog
export FLASK_ENV=development  # Linux/Mac
set FLASK_ENV=development     # Windows CMD
$env:FLASK_ENV="development"  # Windows PowerShell

python app.py
```

## 📞 Support

If you encounter issues:

1. Check this guide first
2. Review error messages carefully
3. Verify all API keys are correct
4. Check Python version (must be 3.9+)
5. Contact development team

## ✅ Installation Checklist

- [ ] Python 3.9+ installed
- [ ] Virtual environment created
- [ ] Dependencies installed
- [ ] `.env` file configured
- [ ] API keys obtained
- [ ] Pinecone index created
- [ ] Application runs successfully
- [ ] Can access http://localhost:8501
- [ ] Test query works

---

**Installation completed successfully! 🎉**
