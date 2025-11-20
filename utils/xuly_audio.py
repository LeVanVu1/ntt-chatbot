import requests
import json
import os
import time
import random
import threading
import queue
from io import BytesIO
from dotenv import load_dotenv
import logging
from concurrent.futures import ThreadPoolExecutor

# Cấu hình logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger('elevenlabs_manager')

# Load environment variables
load_dotenv()

# Danh sách các key ElevenLabs để luân chuyển
ELEVENLABS_KEYS = [
    "sk_612f68026bdfab77fc8fea68e5608b3ae6c5ef30e1e87a82",
    "sk_d02be478086aa614a1af0b93f6fa1e160192c9da1da52f9f",
    "sk_10d2e3db4cc2653774e7c2104b94599cf58db728ff3fc392",
    "sk_70189eab619d912df834ceb5e852b74e79c27c0ced1af69e",
    "sk_a08e3fa0f2eeaf2095199aa85d96a7611d4491f4144fb0e3",
    "sk_f90b865b4b5a5324aa0bb3f681651c64c966374fbda12721",
    "sk_d884e7e9db88ee74bc023fa47f0652114d48ab18946fcff9",
    "sk_c64f5fb4c25289a466ffe09a0e15320274cab7802534381c",
    "sk_b5441cee9ef8c19e5a101ee1c2b8e19e906b417346a1f8d1",
    "sk_a4ecedf7c91af2202b277572a26db5c78f55c649009d86a8",
    "sk_a356db0645c4c8154525ae0f79e9b3bad756575fed099483",
    "sk_ab36f06f4d96d5dba228e7b98892c50d45b8921a4b806cf7",
    "sk_b11142e10d8c01dd56940d097909b9b41ba32056ff11d42a",
    "sk_4a37715371ba3ccd1144414e854071586f14466bf8642639",
    "sk_c26107c1711a5b274e5dd25816fcce9957517d1948cd7768",
    "sk_aaa22c060f6ab9640e368c730a8b1bb96742e44a4277d466",
    "sk_3cf3e62ddfa930590a1bfa46f1b1575ef933b9963a5551ef",
    "sk_bee06a8c504c7c7e8b8763c6cb5a17124c5d43086052cbe4",
    "sk_4edf4fdcdcba84dd535b9563563b483f4c4e2bc3652d9e3f",
    "sk_bf579b1e412b9886c3a359041cc75d5fefbe53b12186b146",
    "sk_6c667729e349e58fb046fd91d032acb2ea75cfe38622add5",
    "sk_e6e2987b2a911a81cfa8a93ef2ad8cc18c987ab60b2033b0",
    "sk_d4fa4b86c5266979ff2c3fe36dcfb77e80354be4e038e824",
    "sk_a3825680784131ac38e255769f00455ef4a79a2bfd570204",
    "sk_5236a2c4d60d4e1c3c9a099e1fb4ba2c53c5afe271907d30",
    "sk_744ffb05015a8f12a04a47486dab6d87a03325a0d0415b61",
    "sk_e3a499249ea280fa3abfa1ae19ae7c5b5a2c4ec9eb6bcbb7",
    "sk_f4dcab5bf33d237898181956107022b63fc0ec19b64d1738",
    "sk_7a6a00ae10cdeb43a612510875e2b11a2cee1112cc2d2bf4",
    "sk_179cc6fe96bc9b8a9fd82749e859ef9816bca55006d09e55",
    "sk_a9c739a58ef84988d768f0697b1f9d91aa6c7243dc7f8eeb",
    "sk_b32aa7ab0f66c72e5e61bfddd45d9d6ccc124374580085d4",
    "sk_25295177cf1f059f6e7dd71033a4696e9fee7d884a08f1b4",
    "sk_25c89cfb3e693289b05be14be86e10560b9a09cfaa7f12c2",
    "sk_abacfd18728356fd0d281fbdce73b3ec289ffe6dbfa8431b",
    "sk_da70b530cc30f181ea1c8a22de345145de57e60f3f14d243",
    "sk_5d9079d591ac36e0fb92c0801cad2ba130d3f05d3f4347e4",
    "sk_d5db0b221fcdc51244259d7bf933b7b6ae6ad47ee44cf396",
    "sk_c4360b35e7d833b508ef1408686b01400a82567e38239da1",
    "sk_3518608dc5c1433ea1c5c9f50c28447383aa426dc2804854",
    "sk_5c8b30c87c9bb1dfc9c00a314ac96449ce2f1799ed64dd7b",
    "sk_6b38f758e412c32da5bf7bde70c995d0af91b54ef251d7d7",
    "sk_0aa342c9b867240b9c6d3469d32d62d353f13f7f5a23a168",
    "sk_0e3aa15bd422dcb90e2f002a21914611ea703079aa22de84",
    "sk_54feacb496168369f7ae09c98311d5a9d801c48824b47067",
]

# Khóa cho thread safety
key_lock = threading.Lock()

# Biến lưu trữ các thông tin về keys - sử dụng cache
keys_info = {
    "current_key_index": 0,
    "keys_credit_info": {},  # Lưu thông tin credit của từng key
    "total_character_count": 0,
    "total_character_limit": 0,
    "active_keys": 0,
    "last_check_time": {},  # Lưu thời gian kiểm tra cuối cùng cho mỗi key
    "rate_limited_keys": set(),  # Set các key đang bị rate limit
    "cache_expiry": 60,  # Cache hết hạn sau 60 giây - đã sửa
    "is_refreshing": False,  # Flag để biết đang refresh hay không
    "last_refresh_time": 0,  # Thời gian refresh gần nhất
    "refresh_interval": 60  # Khoảng thời gian giữa các lần refresh tự động 
}

# Timer để tự động refresh cache định kỳ
refresh_timer = None

def mask_api_key(api_key):
    """Ẩn một phần API key để hiển thị an toàn"""
    if not api_key or len(api_key) < 10:
        return "Invalid key"
    
    # Lấy 8 ký tự đầu và 7 ký tự cuối, phần giữa thay bằng dấu "..."
    return f"{api_key[:8]}....{api_key[-7:]}"

def is_cache_valid(key):
    """Kiểm tra xem cache của key có còn hiệu lực không"""
    current_time = time.time()
    last_check_time = keys_info["last_check_time"].get(key, 0)
    return (current_time - last_check_time) < keys_info["cache_expiry"]

def schedule_refresh():
    """Lên lịch refresh cache định kỳ"""
    global refresh_timer
    
    # Hủy timer cũ nếu có
    if refresh_timer:
        refresh_timer.cancel()
    
    # Tạo timer mới
    refresh_timer = threading.Timer(
        keys_info["refresh_interval"], 
        auto_refresh_cache
    )
    refresh_timer.daemon = True  # Đảm bảo thread sẽ thoát khi chương trình chính kết thúc
    refresh_timer.start()
    
def auto_refresh_cache():
    """Hàm được gọi bởi timer để tự động refresh cache"""
    logger.info("Tự động refresh cache...")
    threading.Thread(target=refresh_all_keys_credit_info_async, args=(None,)).start()
    
    # Lên lịch cho lần refresh tiếp theo
    schedule_refresh()

def generate_and_play_speech(text, api_key, voice_id, model_id, debug=None):
    """
    Tạo giọng nói từ văn bản sử dụng ElevenLabs API
    Sử dụng luân chuyển các key khi cần thiết
    Trả về dữ liệu audio dạng bytes
    """
    if not voice_id:
        if debug: debug.append("Thiếu voice_id cho ElevenLabs")
        return None
    
    # Nếu không có API key cụ thể, sử dụng key từ danh sách
    if not api_key:
        api_key = get_active_elevenlabs_key(text, debug)
        if not api_key:
            if debug: debug.append("Không có key ElevenLabs nào còn đủ credit")
            return None
    
    # Kiểm tra xem có nên refresh cache không
    current_time = time.time()
    if current_time - keys_info["last_refresh_time"] > keys_info["refresh_interval"]:
        if debug: debug.append("Đã quá thời gian refresh, đang cập nhật thông tin credit...")
        # Khởi động thread refresh mới
        threading.Thread(target=refresh_all_keys_credit_info_async, args=(debug,)).start()
    
    try:
        # Chuẩn bị request
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
        
        headers = {
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
            "xi-api-key": api_key
        }
        
        data = {
            "text": text,
            "model_id": model_id or "eleven_monolingual_v1",
            "voice_settings": {
                "stability": 0.71,
                "similarity_boost": 0.5,
                "style": 0.0,
                "use_speaker_boost": True
            }
        }
        
        # Log thông tin request
        if debug: 
            debug.append(f"Đang gửi request đến ElevenLabs")
            debug.append(f"Voice ID: {voice_id}")
            debug.append(f"Model ID: {model_id}")
            debug.append(f"Độ dài text: {len(text)} ký tự")
        
        # Gửi request với timeout
        response = requests.post(
            url, 
            json=data, 
            headers=headers,
            timeout=30  # Tăng timeout cho việc tạo audio
        )
        
        # Xử lý lỗi
        if response.status_code == 429:
            if debug: debug.append(f"Key {mask_api_key(api_key)} bị rate limit, đang chuyển sang key khác...")
            mark_key_rate_limited(api_key)
            # Thử lại với key khác
            new_key = get_active_elevenlabs_key(text, debug)
            if new_key and new_key != api_key:
                if debug: debug.append(f"Thử lại với key khác: {mask_api_key(new_key)}")
                return generate_and_play_speech(text, new_key, voice_id, model_id, debug)
            return None
        
        # Xử lý các lỗi khác
        response.raise_for_status()
        
        if debug: debug.append(f"Nhận được response từ ElevenLabs: {response.status_code}")
        
        # Cập nhật credit đã sử dụng
        update_key_usage(api_key, len(text), debug)
        
        # Trả về dữ liệu audio
        audio_data = response.content
        return audio_data
        
    except requests.exceptions.RequestException as e:
        if debug: debug.append(f"Lỗi khi gọi ElevenLabs API: {str(e)}")
        
        # Kiểm tra xem có phải lỗi rate limit không
        if hasattr(e, 'response') and e.response and e.response.status_code == 429:
            if debug: debug.append(f"Key {mask_api_key(api_key)} bị rate limit, đang chuyển sang key khác...")
            mark_key_rate_limited(api_key)
            # Thử lại với key khác
            new_key = get_active_elevenlabs_key(text, debug)
            if new_key and new_key != api_key:
                if debug: debug.append(f"Thử lại với key khác: {mask_api_key(new_key)}")
                return generate_and_play_speech(text, new_key, voice_id, model_id, debug)
        
        return None
    except Exception as e:
        if debug: debug.append(f"Lỗi không xác định khi tạo audio: {str(e)}")
        return None

def get_active_elevenlabs_key(text, debug=None):
    """
    Lấy một key ElevenLabs còn đủ credit để sử dụng
    Kiểm tra dựa trên độ dài text cần tạo audio
    """
    global keys_info
    
    with key_lock:
        text_length = len(text)
        current_time = time.time()
        
        # Kiểm tra xem có nên làm mới cache không
        if current_time - keys_info["last_refresh_time"] >= keys_info["refresh_interval"]:
            # Không khởi động refresh nếu đang refresh
            if not keys_info["is_refreshing"]:
                if debug: debug.append("Đang làm mới thông tin credit do vượt quá refresh_interval...")
                # Khởi động thread refresh mới - không chờ
                threading.Thread(target=refresh_all_keys_credit_info_async, args=(debug,)).start()
        
        # Thử key hiện tại trước
        current_index = keys_info["current_key_index"]
        current_key = ELEVENLABS_KEYS[current_index]
        
        # Kiểm tra xem key hiện tại có sử dụng được không
        if (current_key not in keys_info["rate_limited_keys"] and 
            is_key_usable(current_key, text_length, debug)):
            return current_key
        
        # Nếu key hiện tại không sử dụng được, kiểm tra tất cả các key khác
        for i in range(len(ELEVENLABS_KEYS)):
            if i == current_index:
                continue  # Đã kiểm tra key này rồi
                
            key = ELEVENLABS_KEYS[i]
            
            # Kiểm tra cache nếu cần
            if key in keys_info["keys_credit_info"] and not is_cache_valid(key):
                if debug: debug.append(f"Cache của key {mask_api_key(key)} đã hết hạn, đang làm mới...")
                credit_info = fetch_key_credit_info(key, debug)
                if credit_info and credit_info.get("status") == "success":
                    keys_info["keys_credit_info"][key] = credit_info
                    keys_info["last_check_time"][key] = current_time
            
            # Kiểm tra xem key có sử dụng được không
            if (key not in keys_info["rate_limited_keys"] and 
                is_key_usable(key, text_length, debug)):
                # Cập nhật key hiện tại
                keys_info["current_key_index"] = i
                if debug: debug.append(f"Chuyển sang sử dụng key: {mask_api_key(key)}")
                return key
        
        # Kiểm tra các key đang bị rate limit có hết thời gian chờ không
        for key in list(keys_info["rate_limited_keys"]):
            last_check_time = keys_info["last_check_time"].get(key, 0)
            time_since_last_check = current_time - last_check_time
            
            if time_since_last_check > 60:  # Sau 60 giây, thử lại key bị rate limit
                if debug: debug.append(f"Thử lại key {mask_api_key(key)} sau khi đã hết thời gian rate limit")
                keys_info["rate_limited_keys"].remove(key)
                
                # Kiểm tra thông tin credit
                credit_info = fetch_key_credit_info(key, debug)
                if credit_info and credit_info.get("status") == "success":
                    # Cập nhật thông tin
                    keys_info["keys_credit_info"][key] = credit_info
                    keys_info["last_check_time"][key] = current_time
                    
                    # Kiểm tra xem key có usable không
                    if is_key_usable(key, text_length, debug):
                        keys_info["current_key_index"] = ELEVENLABS_KEYS.index(key)
                        if debug: debug.append(f"Sử dụng lại key: {mask_api_key(key)} sau khi hết rate limit")
                        return key
        
        # Nếu không có key nào sử dụng được, thử refresh tất cả
        if not keys_info["is_refreshing"]:
            if debug: debug.append("Không tìm thấy key nào sử dụng được, đang refresh tất cả...")
            # Chạy refresh trong một thread mới để không block main thread
            threading.Thread(target=refresh_all_keys_credit_info_async, args=(debug,)).start()
        
        if debug: debug.append("Tất cả các key đều không đủ credit hoặc đang bị rate limit")
        return None

def is_key_usable(api_key, text_length, debug=None):
    """
    Kiểm tra xem một key có đủ credit để xử lý một text có độ dài nhất định không
    """
    # Kiểm tra xem key có đang bị rate limit không
    if api_key in keys_info["rate_limited_keys"]:
        return False
    
    # Kiểm tra thông tin credit của key
    if api_key not in keys_info["keys_credit_info"]:
        return False
    
    credit_info = keys_info["keys_credit_info"].get(api_key, {})
    
    # Kiểm tra xem cache có còn hiệu lực không
    if not is_cache_valid(api_key):
        # Cache đã hết hạn, nhưng để tránh block, trả về True nếu thông tin hiện tại cho thấy key có thể sử dụng
        character_count = credit_info.get("character_count", 0)
        character_limit = credit_info.get("character_limit", 0)
        
        if character_limit > 0 and (character_limit - character_count) >= text_length:
            # Đánh dấu key này cần làm mới trong tương lai
            return True
        
        return False
    
    # Key có thể sử dụng nếu:
    # 1. Có thông tin character_limit
    # 2. Còn đủ credit cho text hiện tại
    character_count = credit_info.get("character_count", 0)
    character_limit = credit_info.get("character_limit", 0)
    
    if character_limit > 0 and (character_limit - character_count) >= text_length:
        return True
    
    return False

def mark_key_rate_limited(api_key):
    """
    Đánh dấu một key đang bị rate limit
    """
    with key_lock:
        keys_info["rate_limited_keys"].add(api_key)
        # Đặt thời gian kiểm tra cuối cùng
        keys_info["last_check_time"][api_key] = time.time()

def update_key_usage(api_key, char_count, debug=None):
    """
    Cập nhật số ký tự đã sử dụng của một key
    """
    with key_lock:
        if api_key in keys_info["keys_credit_info"]:
            credit_info = keys_info["keys_credit_info"][api_key]
            old_count = credit_info.get("character_count", 0)
            credit_info["character_count"] = old_count + char_count
            if debug: debug.append(f"Cập nhật credit sử dụng cho key {mask_api_key(api_key)}: {old_count} -> {credit_info['character_count']}")
            
            # Cập nhật tổng số character_count
            keys_info["total_character_count"] += char_count
            
            # Nếu đã vượt quá 80% credit, fetch mới để có thông tin chính xác
            if (credit_info["character_count"] > 0.8 * credit_info.get("character_limit", 0)) and not keys_info["is_refreshing"]:
                if debug: debug.append(f"Key {mask_api_key(api_key)} đã sử dụng >80% credit, đang fetch lại thông tin...")
                threading.Thread(target=lambda: update_single_key_info(api_key, debug)).start()

def update_single_key_info(api_key, debug=None):
    """Cập nhật thông tin của một key riêng lẻ"""
    try:
        credit_info = fetch_key_credit_info(api_key, debug)
        if credit_info and credit_info.get("status") == "success":
            with key_lock:
                # Cập nhật thông tin
                old_count = keys_info["keys_credit_info"].get(api_key, {}).get("character_count", 0)
                keys_info["keys_credit_info"][api_key] = credit_info
                keys_info["last_check_time"][api_key] = time.time()
                
                # Cập nhật tổng character_count
                new_count = credit_info.get("character_count", 0)
                keys_info["total_character_count"] += (new_count - old_count)
                
                if debug: debug.append(f"Đã cập nhật thông tin credit cho key {mask_api_key(api_key)}: {new_count}/{credit_info.get('character_limit', 0)}")
    except Exception as e:
        if debug: debug.append(f"Lỗi khi cập nhật thông tin key {mask_api_key(api_key)}: {str(e)}")

def fetch_key_credit_info(api_key, debug=None):
    """
    Lấy thông tin credit cho một key cụ thể
    """
    try:
        if debug: debug.append(f"Lấy thông tin credit cho key {mask_api_key(api_key)}...")
        
        url = "https://api.elevenlabs.io/v1/user/subscription"
        headers = {
            "Accept": "application/json",
            "xi-api-key": api_key
        }
        
        response = requests.get(url, headers=headers, timeout=10)
        
        # Kiểm tra rate limit
        if response.status_code == 429:
            if debug: debug.append(f"Key {mask_api_key(api_key)} bị rate limit")
            mark_key_rate_limited(api_key)
            return {"status": "error", "message": "Rate limited", "rate_limited": True}
        
        # Kiểm tra các lỗi khác
        response.raise_for_status()
        
        data = response.json()
        
        # Xử lý dữ liệu từ response với cấu trúc mới của ElevenLabs API
        character_count = 0
        character_limit = 0
        tier = "Unknown"
        
        # Trích xuất thông tin từ cấu trúc API mới
        if 'subscription' in data:
            tier = data['subscription'].get('tier', 'Unknown')
            
            # Lấy thông tin ký tự
            if 'character_count' in data:
                character_count = data['character_count']
            
            if 'character_limit' in data:
                character_limit = data['character_limit']
        
        # Trường hợp API trả về cấu trúc cũ
        else:
            character_count = data.get('character_count', 0)
            character_limit = data.get('character_limit', 0)
            tier = data.get('tier', 'Unknown')
        
        if debug:
            debug.append(f"Thông tin credit ElevenLabs key {mask_api_key(api_key)}: {character_count}/{character_limit}")
            debug.append(f"Tier: {tier}")
        
        # Tính phần trăm đã sử dụng
        percent_used = 0
        if character_limit > 0:
            percent_used = (character_count / character_limit) * 100
        
        # Thông tin tài khoản
        next_charge_date = data.get('next_charge', 'Unknown')
        if 'subscription' in data and 'next_payment' in data['subscription']:
            next_charge_date = data['subscription']['next_payment']
        
        return {
            "status": "success",
            "character_count": character_count,
            "character_limit": character_limit,
            "percent_used": percent_used,
            "tier": tier,
            "next_charge_date": next_charge_date,
            "can_extend": character_limit - character_count > 0
        }
        
    except requests.exceptions.RequestException as e:
        if debug: debug.append(f"Lỗi khi kiểm tra credit ElevenLabs: {str(e)}")
        
        # Đánh dấu key bị rate limit nếu nhận lỗi 429
        if hasattr(e, 'response') and e.response and e.response.status_code == 429:
            mark_key_rate_limited(api_key)
            
        return {"status": "error", "message": str(e)}
    except Exception as e:
        if debug: debug.append(f"Lỗi không xác định khi kiểm tra credit: {str(e)}")
        return {"status": "error", "message": str(e)}

def refresh_all_keys_credit_info(debug=None):
    """
    Làm mới thông tin credit của tất cả các key
    Cập nhật tổng credit khả dụng
    """
    with key_lock:
        # Đánh dấu đang refresh
        keys_info["is_refreshing"] = True
        keys_info["last_refresh_time"] = time.time()
    
    try:
        total_count = 0
        total_limit = 0
        active_keys = 0
        
        # Sử dụng ThreadPoolExecutor để gọi API đồng thời
        results = {}
        
        def fetch_info(key):
            try:
                # Nghỉ ngẫu nhiên từ 0-2 giây để tránh đồng thời quá nhiều request
                time.sleep(random.random() * 2)
                return key, fetch_key_credit_info(key, debug)
            except Exception as e:
                if debug: debug.append(f"Lỗi khi lấy thông tin key {mask_api_key(key)}: {str(e)}")
                return key, {"status": "error", "message": str(e)}
        
        # Tạo một executor với số lượng worker bằng số key chia 2 (để hạn chế đồng thời)
        with ThreadPoolExecutor(max_workers=max(1, len(ELEVENLABS_KEYS) // 2)) as executor:
            # Gửi các request đồng thời
            futures = [executor.submit(fetch_info, key) for key in ELEVENLABS_KEYS]
            
            # Thu thập kết quả
            for future in futures:
                try:
                    key, result = future.result()
                    results[key] = result
                except Exception as e:
                    if debug: debug.append(f"Lỗi khi lấy kết quả: {str(e)}")
        
        with key_lock:
            # Cập nhật thông tin credit
            for key, result in results.items():
                if result and result.get("status") == "success":
                    keys_info["keys_credit_info"][key] = result
                    keys_info["last_check_time"][key] = time.time()
                    
                    total_count += result.get("character_count", 0)
                    total_limit += result.get("character_limit", 0)
                    
                    # Kiểm tra key còn sử dụng được không
                    if result.get("character_limit", 0) > result.get("character_count", 0) and key not in keys_info["rate_limited_keys"]:
                        active_keys += 1
            
            # Cập nhật thông tin tổng
            keys_info["total_character_count"] = total_count
            keys_info["total_character_limit"] = total_limit
            keys_info["active_keys"] = active_keys
            
            if debug: debug.append(f"Đã cập nhật thông tin credit cho {len(results)} key. Tổng: {total_count}/{total_limit}, Còn hoạt động: {active_keys}")
            
            # Đánh dấu đã hoàn thành refresh
            keys_info["is_refreshing"] = False
            
            return {
                "total_character_count": total_count,
                "total_character_limit": total_limit,
                "active_keys": active_keys
            }
    except Exception as e:
        if debug: debug.append(f"Lỗi khi refresh key info: {str(e)}")
        
        with key_lock:
            # Đánh dấu đã hoàn thành refresh dù có lỗi
            keys_info["is_refreshing"] = False
        
        return None

def refresh_all_keys_credit_info_async(debug=None):
    """
    Hàm chạy trong thread riêng để cập nhật thông tin key
    """
    try:
        return refresh_all_keys_credit_info(debug)
    except Exception as e:
        if debug: debug.append(f"Lỗi khi cập nhật thông tin key bất đồng bộ: {str(e)}")
        
        with key_lock:
            # Đánh dấu đã hoàn thành refresh dù có lỗi
            keys_info["is_refreshing"] = False
        
        return None

def get_elevenlabs_voice_info(api_key, voice_id, debug=None):
    """
    Lấy thông tin về voice ElevenLabs
    """
    if not voice_id:
        if debug: debug.append("Không có voice ID để lấy thông tin")
        return {"status": "error", "message": "Thiếu voice ID"}
    
    # Nếu không có API key cụ thể, sử dụng key hiện tại từ danh sách
    if not api_key:
        with key_lock:
            api_key = ELEVENLABS_KEYS[keys_info["current_key_index"]]
    
    try:
        url = f"https://api.elevenlabs.io/v1/voices/{voice_id}"
        
        headers = {
            "Accept": "application/json",
            "xi-api-key": api_key
        }
        
        response = requests.get(url, headers=headers, timeout=10)
        
        # Kiểm tra rate limit
        if response.status_code == 429:
            if debug: debug.append(f"Key {mask_api_key(api_key)} bị rate limit khi lấy thông tin voice")
            mark_key_rate_limited(api_key)
            
            # Thử với key khác
            with key_lock:
                # Chọn một key khác không bị rate limit
                for idx, key in enumerate(ELEVENLABS_KEYS):
                    if key != api_key and key not in keys_info["rate_limited_keys"]:
                        if debug: debug.append(f"Thử lấy thông tin voice với key: {mask_api_key(key)}")
                        return get_elevenlabs_voice_info(key, voice_id, debug)
            
            return {"status": "error", "message": "Tất cả các key đều bị rate limit"}
        
        # Kiểm tra các lỗi khác
        response.raise_for_status()
        
        data = response.json()
        
        # Lấy thông tin cơ bản về voice
        voice_name = data.get('name', 'Unknown')
        voice_description = data.get('description', 'No description')
        voice_preview_url = data.get('preview_url', None)
        
        if debug:
            debug.append(f"Đã lấy thông tin voice: {voice_name}")
        
        return {
            "status": "success",
            "voice_id": voice_id,
            "voice_name": voice_name,
            "voice_description": voice_description,
            "preview_url": voice_preview_url
        }
        
    except requests.exceptions.RequestException as e:
        if debug: debug.append(f"Lỗi khi lấy thông tin voice ElevenLabs: {str(e)}")
        
        # Đánh dấu key bị rate limit nếu nhận lỗi 429
        if hasattr(e, 'response') and e.response and e.response.status_code == 429:
            mark_key_rate_limited(api_key)
        
        return {"status": "error", "message": str(e)}
    except Exception as e:
        if debug: debug.append(f"Lỗi không xác định khi lấy thông tin voice: {str(e)}")
        return {"status": "error", "message": str(e)}

def get_all_keys_credit_info(debug=None):
    """
    Lấy thông tin credit tổng hợp từ tất cả các key
    """
    with key_lock:
        if not keys_info["keys_credit_info"]:
            # Nếu chưa có thông tin, chạy refresh
            if not keys_info["is_refreshing"]:
                # Chạy refresh trong một thread mới để không block main thread
                threading.Thread(target=refresh_all_keys_credit_info_async, args=(debug,)).start()
            
            # Trả về thông tin mặc định trong khi đợi refresh
            return {
                "status": "loading",
                "character_count": 0,
                "character_limit": 0,
                "percent_used": 0,
                "active_keys": f"0/{len(ELEVENLABS_KEYS)}",
                "current_key": mask_api_key(ELEVENLABS_KEYS[keys_info["current_key_index"]])
            }
            
        # Trả về thông tin đã có
        active_keys = 0
        for key in ELEVENLABS_KEYS:
            if key in keys_info["keys_credit_info"] and key not in keys_info["rate_limited_keys"]:
                credit_info = keys_info["keys_credit_info"][key]
                if credit_info.get("character_limit", 0) > credit_info.get("character_count", 0):
                    active_keys += 1
        
        # Cập nhật số key hoạt động
        keys_info["active_keys"] = active_keys
        
        return {
            "status": "success",
            "character_count": keys_info["total_character_count"],
            "character_limit": keys_info["total_character_limit"],
            "percent_used": (keys_info["total_character_count"] / keys_info["total_character_limit"] * 100) if keys_info["total_character_limit"] > 0 else 0,
            "active_keys": f"{active_keys}/{len(ELEVENLABS_KEYS)}",
            "current_key": mask_api_key(ELEVENLABS_KEYS[keys_info["current_key_index"]])
        }

# Khởi động refresh thông tin trong background
threading.Thread(target=refresh_all_keys_credit_info_async).start()