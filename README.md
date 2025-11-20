# NTT Student Support Chatbot

🤖 AI-powered chatbot for Nguyen Tat Thanh University student support system using Flask, Google Generative AI, and Pinecone vector database.

## 📋 Features

- **AI-Powered Conversations**: Uses Google Gemini 1.5 Flash for intelligent responses
- **RAG (Retrieval-Augmented Generation)**: Pinecone vector database for context-aware answers
- **Multi-Agent System**: 
  - Master Agent: General university information
  - Bus Agent: Public transportation routes and schedules
  - Rental Agent: Student housing search and recommendations
- **Text-to-Speech**: Vietnamese TTS support with gTTS
- **Session Management**: Persistent conversation history
- **Real-time Search**: Integration with external APIs for live data

## 🚀 Quick Start

### Prerequisites

- Python 3.9+
- API Keys:
  - Google Gemini API Key
  - Pinecone API Key
  - TPHCM Open Data API Key (for bus routes)

### Installation

1. Clone the repository:
```bash
git clone https://github.com/YOUR_USERNAME/ntt-chatbot.git
cd ntt-chatbot
```

2. Create virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Create `.env` file:
```env
GOOGLE_API_KEY=your_google_gemini_api_key
PINECONE_API_KEY=your_pinecone_api_key
PINECONE_ENVIRONMENT=your_pinecone_environment
PINECONE_INDEX_NAME=your_index_name
TPHCM_API_KEY=your_tphcm_api_key
```

### Running the Chatbot

```bash
python app.py
```

Access at: `http://localhost:8501`

## 🏗️ Architecture

```
ntt-chatbot/
├── app.py                      # Main Flask application
├── agents/                     # Multi-agent system
│   ├── master_agent.py         # Main chatbot logic
│   ├── agent_bus.py            # Bus route agent
│   ├── agent_tro.py            # Rental housing agent
│   └── ...
├── utils/                      # Utility modules
│   ├── search.py               # Pinecone search
│   ├── call_api.py             # External API calls
│   ├── xuly_audio.py           # Text-to-speech
│   ├── session_context.py      # Session management
│   └── ...
├── templates/                  # HTML templates
│   └── index.html
├── static/                     # Static assets
│   ├── css/
│   ├── js/
│   └── images/
└── data/                       # Configuration data
    └── hcm_area_ids.json
```

## 🔧 Configuration

### Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `GOOGLE_API_KEY` | Google Gemini API key | ✅ |
| `PINECONE_API_KEY` | Pinecone API key | ✅ |
| `PINECONE_ENVIRONMENT` | Pinecone environment (e.g., us-east-1) | ✅ |
| `PINECONE_INDEX_NAME` | Pinecone index name | ✅ |
| `TPHCM_API_KEY` | TPHCM Open Data API key | Optional |
| `PORT` | Server port (default: 8501) | Optional |

## 🎯 Usage Examples

### General University Questions
```
User: "Thông tin về ngành Công nghệ thông tin?"
Bot: [Provides information about IT program from vector database]
```

### Bus Route Queries
```
User: "Xe buýt nào đi từ Bến Thành đến trường?"
Bot: [Lists bus routes with real-time schedules]
```

### Housing Search
```
User: "Tìm phòng trọ gần trường giá 2-3 triệu"
Bot: [Shows available rentals matching criteria]
```

## 🧪 Testing

Run the chatbot locally and test with sample queries:

```bash
python app.py
```

Open browser at `http://localhost:8501` and start chatting.

## 📦 Dependencies

Main packages:
- `Flask` - Web framework
- `google-generativeai` - Google Gemini AI
- `pinecone-client` - Vector database
- `gTTS` - Text-to-speech
- `python-dotenv` - Environment variables
- `requests` - HTTP client

See `requirements.txt` for complete list.

## 🔐 Security

- Never commit `.env` file
- Keep API keys secure
- Use environment variables for sensitive data
- Implement rate limiting in production

## 🤝 Contributing

This is a university project. For questions or suggestions, contact the development team.

## 📄 License

MIT License - see LICENSE file for details.

## 👥 Team

NTT Student Support Platform Development Team  
Nguyen Tat Thanh University

## 🙏 Acknowledgments

- Google Generative AI
- Pinecone Vector Database
- TPHCM Open Data API
- Flask Community

---

**Built with ❤️ for NTT Students**
