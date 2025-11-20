import requests
import json
import time
from utils.tts_formatter import  process_vietnamese_only

def call_api(messages, api_url, api_key, model, api_cache, debug, max_retries=2):
    """
    Gọi API LLM với retry logic tối ưu
    IMPROVEMENT: Giảm max_retries từ 4 xuống 2 để tăng tốc độ phản hồi
    """
    
    # Nếu không có trong cache, gọi API với retry logic
    for attempt in range(max_retries):
        try:
            # Thêm chỉ thị rõ ràng về ngôn ngữ vào system message
            if messages and messages[0]["role"] == "system":
                if "\n\nRẤT QUAN TRỌNG:" not in messages[0]["content"]:
                    messages[0]["content"] += "\n\nRẤT QUAN TRỌNG: Luôn trả lời hoàn toàn bằng tiếng Việt. KHÔNG sử dụng tiếng Trung hoặc bất kỳ ngôn ngữ nào khác ngoài tiếng Việt trong phản hồi của bạn."
            
            payload = {
                "model": model,
                "messages": messages,
                "temperature": 0.7
            }
            
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}"
            }
            
            if attempt > 0:
                debug.append(f"🔄 Retry attempt {attempt + 1}/{max_retries}")
            
            debug.append(f"Gửi request đến API: {api_url}")
            debug.append(f"Model: {model}")
            debug.append(f"Messages count: {len(messages)}")
            
            response = requests.post(
                api_url, 
                json=payload, 
                headers=headers,
                timeout=20  # GIẢM từ 60s xuống 20s để phản hồi nhanh hơn
            )
            
            debug.append(f"Response status: {response.status_code}")
            
            # Check for rate limiting (429)
            if response.status_code == 429:
                if attempt < max_retries - 1:
                    # GIẢM wait time: 2s, 4s thay vì 3s, 6s, 12s
                    wait_time = 2 * (2 ** attempt)
                    debug.append(f"⏳ Rate limited (429). Waiting {wait_time}s before retry...")
                    time.sleep(wait_time)
                    continue  # Retry
                else:
                    # Last attempt failed
                    debug.append("❌ Rate limit exceeded after all retries")
                    return "Xin lỗi, hệ thống đang quá tải. Vui lòng đợi 5-10 giây rồi thử lại. 🙏"
            
            response.raise_for_status()
            
            # Parse JSON response
            data = response.json()
            debug.append(f"Response data keys: {list(data.keys())}")
            
            # Lấy content từ response
            full_response = ""
            if "choices" in data and len(data["choices"]) > 0:
                choice = data["choices"][0]
                if "message" in choice and "content" in choice["message"]:
                    full_response = choice["message"]["content"]
                    debug.append(f"Extracted content length: {len(full_response)} characters")
                elif "text" in choice:
                    full_response = choice["text"]
                    debug.append(f"Extracted text length: {len(full_response)} characters")
                else:
                    debug.append(f"Choice structure: {choice.keys()}")
            else:
                debug.append(f"No choices in response. Data: {str(data)[:200]}")
            
            if not full_response or full_response.strip() == "":
                debug.append("WARNING: Empty response from API!")
                return "Xin lỗi, tôi không nhận được phản hồi từ AI. Vui lòng thử lại."
            
            # Xử lý để đảm bảo chỉ có tiếng Việt
            result = process_vietnamese_only(full_response)
            debug.append(f"Final result length: {len(result)} characters")
                
            return result
            
        except requests.exceptions.RequestException as e:
            # Network errors, timeouts, etc.
            if attempt < max_retries - 1:
                wait_time = 2 * (2 ** attempt)  # GIẢM backoff: 2s, 4s thay vì 3s, 6s, 12s
                debug.append(f"⚠️ Request error: {e}. Retrying in {wait_time}s...")
                time.sleep(wait_time)
                continue
            else:
                debug.append(f"❌ API Error after {max_retries} attempts: {e}")
                return "Xin lỗi, không thể kết nối đến AI. Vui lòng kiểm tra kết nối mạng và thử lại."
        
        except Exception as e:
            debug.append(f"❌ Unexpected error: {e}")
            if "429" in str(e) and attempt < max_retries - 1:
                wait_time = 3 * (2 ** attempt)  # Same backoff
                debug.append(f"⏳ Rate limit detected. Waiting {wait_time}s...")
                time.sleep(wait_time)
                continue
            return f"Xin lỗi, có lỗi xảy ra: {str(e)}"
    
    # Should not reach here
    return "Xin lỗi, không thể xử lý yêu cầu sau nhiều lần thử. Vui lòng đợi vài phút rồi thử lại."