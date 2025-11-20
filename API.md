# API Documentation - NTT Chatbot

## 📡 Chatbot API Endpoints

### Base URL
```
http://localhost:8501
```

## Endpoints

### 1. Chat Message

Send a message to the chatbot and receive AI response.

**Endpoint:** `POST /api/chat`

**Request Body:**
```json
{
  "message": "Thông tin về ngành Công nghệ thông tin?",
  "session_id": "user_123",
  "tts_enabled": false
}
```

**Parameters:**
- `message` (string, required): User's question
- `session_id` (string, optional): Unique session identifier for conversation history
- `tts_enabled` (boolean, optional): Enable text-to-speech response

**Response:**
```json
{
  "success": true,
  "answer": "Ngành Công nghệ thông tin tại trường...",
  "audio_data": "base64_encoded_audio_if_tts_enabled",
  "session_id": "user_123",
  "context_used": true,
  "agent_used": "master"
}
```

**Error Response:**
```json
{
  "success": false,
  "error": "Error message description"
}
```

**Status Codes:**
- `200 OK`: Success
- `400 Bad Request`: Invalid input
- `500 Internal Server Error`: Server error

**Example (cURL):**
```bash
curl -X POST http://localhost:8501/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Học phí ngành CNTT bao nhiêu?",
    "session_id": "student_001"
  }'
```

**Example (Python):**
```python
import requests

response = requests.post(
    "http://localhost:8501/api/chat",
    json={
        "message": "Giờ học của ngành Kỹ thuật phần mềm?",
        "session_id": "student_002"
    }
)

data = response.json()
print(data['answer'])
```

**Example (JavaScript):**
```javascript
fetch('http://localhost:8501/api/chat', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
  },
  body: JSON.stringify({
    message: 'Điều kiện tốt nghiệp?',
    session_id: 'student_003'
  })
})
.then(response => response.json())
.then(data => console.log(data.answer));
```

---

### 2. Bus Route Search

Get public bus routes in Ho Chi Minh City.

**Endpoint:** `POST /api/chat` (handled by bus agent)

**Request:**
```json
{
  "message": "Xe buýt từ Bến Thành đến Thủ Đức",
  "session_id": "user_123"
}
```

**Response:**
```json
{
  "success": true,
  "answer": "Các tuyến xe buýt từ Bến Thành đến Thủ Đức:\n- Tuyến 19: ...\n- Tuyến 109: ...",
  "routes": [
    {
      "route_number": "19",
      "from": "Bến Thành",
      "to": "Thủ Đức",
      "duration": "45 phút"
    }
  ],
  "agent_used": "bus"
}
```

---

### 3. Housing Search

Search for student housing rentals.

**Endpoint:** `POST /api/chat` (handled by rental agent)

**Request:**
```json
{
  "message": "Tìm phòng trọ quận 12 giá 2-3 triệu",
  "session_id": "user_123"
}
```

**Response:**
```json
{
  "success": true,
  "answer": "Tìm thấy 5 phòng trọ phù hợp:\n1. Phòng 20m² - 2.5tr/tháng...",
  "listings": [
    {
      "title": "Phòng trọ 20m²",
      "price": "2,500,000 VNĐ",
      "area": "20m²",
      "location": "Quận 12",
      "url": "https://..."
    }
  ],
  "agent_used": "rental"
}
```

---

## 🔧 Agent Routing

The chatbot uses intelligent agent routing based on query content:

| Agent | Trigger Keywords | Purpose |
|-------|-----------------|---------|
| **Master** | General university questions | University info, programs, admissions |
| **Bus** | "xe buýt", "bus", "tuyến", "đi lại" | Public transportation routes |
| **Rental** | "phòng trọ", "thuê", "nhà trọ" | Student housing search |

---

## 📊 Rate Limiting

To prevent abuse:
- **Rate:** 10 requests per minute per session_id
- **Response:** `429 Too Many Requests` if exceeded

---

## 🔐 Authentication

Currently, the API is open (no authentication required).

For production deployment, implement:
- API key authentication
- JWT tokens
- Session management

---

## 🧪 Testing the API

### Using Postman

1. Create new POST request
2. URL: `http://localhost:8501/api/chat`
3. Headers: `Content-Type: application/json`
4. Body (raw JSON):
```json
{
  "message": "Test question",
  "session_id": "test_001"
}
```

### Using Python Script

```python
import requests

def test_chatbot(message):
    response = requests.post(
        "http://localhost:8501/api/chat",
        json={"message": message, "session_id": "test"}
    )
    return response.json()

# Test
result = test_chatbot("Thông tin về trường?")
print(result['answer'])
```

---

## 📝 Response Format

All API responses follow this structure:

```typescript
interface ChatResponse {
  success: boolean;
  answer: string;
  audio_data?: string;       // Base64 audio if TTS enabled
  session_id: string;
  context_used: boolean;     // Whether RAG context was used
  agent_used: string;        // "master" | "bus" | "rental"
  error?: string;            // Error message if success=false
}
```

---

## 🚀 Integration Examples

### React Integration

```jsx
import { useState } from 'react';

function ChatBot() {
  const [message, setMessage] = useState('');
  const [response, setResponse] = useState('');

  const sendMessage = async () => {
    const res = await fetch('http://localhost:8501/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        message,
        session_id: 'react_user_001'
      })
    });
    
    const data = await res.json();
    setResponse(data.answer);
  };

  return (
    <div>
      <input 
        value={message} 
        onChange={(e) => setMessage(e.target.value)} 
      />
      <button onClick={sendMessage}>Send</button>
      <p>{response}</p>
    </div>
  );
}
```

### Angular Integration

```typescript
import { HttpClient } from '@angular/common/http';

export class ChatService {
  private apiUrl = 'http://localhost:8501/api/chat';

  constructor(private http: HttpClient) {}

  sendMessage(message: string) {
    return this.http.post(this.apiUrl, {
      message,
      session_id: 'angular_user_001'
    });
  }
}
```

---

## 🐛 Error Codes

| Code | Message | Solution |
|------|---------|----------|
| `400` | Invalid request format | Check JSON structure |
| `429` | Rate limit exceeded | Wait 1 minute |
| `500` | Internal server error | Check server logs |
| `503` | Service unavailable | Retry after 30s |

---

## 📞 Support

For API support, contact the development team or check server logs:

```bash
tail -f chatbot.log
```

---

**API Version:** 1.0  
**Last Updated:** November 2025
