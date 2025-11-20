import os
import uuid
import hashlib
import json
import datetime
from flask import Flask, render_template, request, jsonify, session
from dotenv import load_dotenv

# Đảm bảo thư mục cần thiết tồn tại
os.makedirs("static", exist_ok=True)
os.makedirs("static/css", exist_ok=True)
os.makedirs("static/js", exist_ok=True)
os.makedirs("static/images", exist_ok=True)
os.makedirs("templates", exist_ok=True)
os.makedirs("documents", exist_ok=True)
os.makedirs("resources/images", exist_ok=True)

# Load environment variables
load_dotenv()

# Import các module đã tạo
from utils.xuly_audio import generate_and_play_speech, get_elevenlabs_voice_info, get_all_keys_credit_info, mask_api_key, ELEVENLABS_KEYS
from utils.call_api import call_api
from utils.search import search_brave, find_relevant_chunks
# PINECONE LAZY LOADING - Load model khi cần, không phải lúc startup (SIMPLE, NO MICROSERVICE)
from utils.pinecone_lazy import check_pinecone_health_lazy, search_simple_pinecone_lazy, get_pinecone_stats_lazy
# Thêm import module rental search
from utils.rental_search import search_rentals_for_chatbot, initialize_rental_search
# Import AgentBus cho tìm tuyến xe
from agents.agent_bus_simple import AgentBus
import asyncio

# Khởi tạo Flask app
app = Flask(__name__)
app.secret_key = os.urandom(24)
app.config['SESSION_TYPE'] = 'filesystem'
app.config['SESSION_PERMANENT'] = True
app.config['PERMANENT_SESSION_LIFETIME'] = 86400  # 24 giờ
app.config['TEMPLATES_AUTO_RELOAD'] = True  # Auto reload templates
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0  # Disable browser cache

# Thiết lập API Provider mới
API_URL = os.environ.get("API_URL", "")
API_KEY = os.environ.get("API_KEY", "")
API_MODEL = os.environ.get("API_MODEL", "")

# Thiết lập API ElevenLabs cho Text-to-Speech
ELEVENLABS_API_KEY = os.environ.get("ELEVENLABS_API_KEY", "")
ELEVENLABS_VOICE_ID = os.environ.get("ELEVENLABS_VOICE_ID", "")
ELEVENLABS_MODEL = os.environ.get("ELEVENLABS_MODEL", "")

# Thiết lập API Brave Search
BRAVE_API_URL = os.environ.get("BRAVE_API_URL", "")
BRAVE_API_KEY = os.environ.get("BRAVE_API_KEY", "")

# Thiết lập API Pinecone
PINECONE_API_KEY = os.environ.get("PINECONE_API_KEY", "")
PINECONE_INDEX_NAME = os.environ.get("PINECONE_INDEX_NAME", "test")

# Debug info
debug_logs = []
debug_logs.append(f"PINECONE_API_KEY: {PINECONE_API_KEY[:4] if PINECONE_API_KEY else 'None'}...")
debug_logs.append(f"PINECONE_INDEX_NAME: {PINECONE_INDEX_NAME}")
debug_logs.append(f"API_MODEL: {API_MODEL}")

# Lấy thông tin về ElevenLabs TTS
elevenlabs_credit_info = None
elevenlabs_voice_info = None

if ELEVENLABS_API_KEY or ELEVENLABS_KEYS:
    try:
        debug_logs.append("Đang lấy thông tin credit từ ElevenLabs...")
        elevenlabs_credit_info = get_all_keys_credit_info(debug_logs)
        
        if elevenlabs_credit_info and elevenlabs_credit_info.get("status") == "success":
            debug_logs.append(f"Credit ElevenLabs: {elevenlabs_credit_info.get('character_count', 0)}/{elevenlabs_credit_info.get('character_limit', 0)} ký tự")
            debug_logs.append(f"Active keys: {elevenlabs_credit_info.get('active_keys', '0/0')}")
            debug_logs.append(f"Current key: {elevenlabs_credit_info.get('current_key', 'Unknown')}")
        else:
            debug_logs.append("Không thể lấy thông tin credit ElevenLabs")
        
        # Lấy thông tin về voice sử dụng key hiện tại
        if ELEVENLABS_VOICE_ID:
            debug_logs.append(f"Đang lấy thông tin voice ID: {ELEVENLABS_VOICE_ID}")
            elevenlabs_voice_info = get_elevenlabs_voice_info(ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID, debug_logs)
            
            if elevenlabs_voice_info and elevenlabs_voice_info.get("status") == "success":
                debug_logs.append(f"Voice ElevenLabs: {elevenlabs_voice_info.get('voice_name', 'Unknown')}")
            else:
                debug_logs.append("Không thể lấy thông tin voice ElevenLabs")
    except Exception as e:
        debug_logs.append(f"Lỗi khi lấy thông tin ElevenLabs: {str(e)}")

# Phân tích thông tin model
model_info = {
    "name": API_MODEL if API_MODEL else "Unknown",
    "provider": "Unknown",
    "size": "Unknown"
}

# Log thông tin model
debug_logs.append(f"Model: {model_info['name']}")

# Biến toàn cục để lưu pinecone manager và document content
pinecone_manager = None

# Biến tạm để lưu lịch sử cuộc trò chuyện trên server
# Cấu trúc: dictionary với key là session_id và value là danh sách các tin nhắn
server_conversation_store = {}
server_shown_rentals = {}  # Track shown rental IDs per session

# Rate limiting tracker - prevent API spam
last_api_call_time = {}  # {session_id: timestamp}
MIN_REQUEST_INTERVAL = 1.5  # BALANCED: Fast (1.5s) but safe with strong retry backoff (3s/6s/12s)

# Thêm mới: Khôi phục lịch sử conversation từ file khi khởi động lại server
conversation_store_file = 'server_conversation_store.json'
try:
    if os.path.exists(conversation_store_file):
        with open(conversation_store_file, 'r', encoding='utf-8') as f:
            server_conversation_store = json.load(f)
            debug_logs.append(f"Đã tải {len(server_conversation_store)} phiên trò chuyện từ file")
except Exception as e:
    debug_logs.append(f"Lỗi khi tải lịch sử trò chuyện: {str(e)}")


def detect_bus_route_intent(user_message: str):
    """
    Phát hiện xem user có muốn tìm tuyến xe bus không
    
    Returns:
        dict hoặc None
        - None: không phải intent tìm xe bus
        - dict: {"from": "điểm đi", "to": "điểm đến"}
    """
    message_lower = user_message.lower()
    
    # Các từ khóa chỉ intent tìm xe bus
    bus_keywords = [
        'xe bus', 'xe buýt', 'xe buyt', 'tuyến xe', 'tuyến bus',
        'đi xe bus', 'bắt xe', 'lên xe', 'busmap'
    ]
    
    # Các từ khóa chỉ hành động "đi từ A đến B"
    route_patterns = [
        'đi từ', 'đi tu', 'từ', 'tu',
        'làm sao đi', 'lam sao di',
        'cách đi', 'cach di',
        'hướng dẫn đi', 'huong dan di'
    ]
    
    # Kiểm tra có từ khóa bus HOẶC từ khóa route
    has_bus_keyword = any(keyword in message_lower for keyword in bus_keywords)
    has_route_pattern = any(pattern in message_lower for pattern in route_patterns)
    
    if not (has_bus_keyword or has_route_pattern):
        return None  # Không phải intent tìm xe bus
    
    # Trích xuất điểm đi và điểm đến
    import re
    
    # Pattern 1: "từ A đến B"
    pattern1 = r'từ\s+([^đ]+?)\s+đến\s+(.+?)(?:\?|$|bằng|bằng xe)'
    pattern2 = r'tu\s+([^đd]+?)\s+den\s+(.+?)(?:\?|$|bang)'
    
    match = re.search(pattern1, message_lower) or re.search(pattern2, message_lower)
    
    if match:
        from_loc = match.group(1).strip()
        to_loc = match.group(2).strip()
        
        # Làm sạch các từ thừa
        from_loc = from_loc.replace('điểm', '').replace('diem', '').strip()
        to_loc = to_loc.replace('điểm', '').replace('diem', '').strip()
        
        return {
            "from": from_loc,
            "to": to_loc
        }
    
    # Pattern 2: "đi A B" (không có từ "từ...đến")
    if 'đi' in message_lower or 'di' in message_lower:
        # Loại bỏ các từ không cần thiết
        clean_msg = message_lower
        for word in ['làm sao', 'lam sao', 'cách', 'cach', 'đi', 'di', 'bằng xe bus', 'bang xe bus', 'xe bus', 'xe buyt', '?']:
            clean_msg = clean_msg.replace(word, ' ')
        
        # Tách thành các từ
        words = [w.strip() for w in clean_msg.split() if w.strip()]
        
        # Nếu còn ít nhất 4 từ, coi như có 2 địa điểm
        if len(words) >= 4:
            mid_point = len(words) // 2
            from_loc = ' '.join(words[:mid_point])
            to_loc = ' '.join(words[mid_point:])
            
            return {
                "from": from_loc,
                "to": to_loc
            }
    
    return None


# Khởi tạo Pinecone và vector store
pinecone_manager = None
document_content = ""

try:
    # Kiểm tra Pinecone với lazy loading (không load model lúc startup)
    debug_logs.append("Kiểm tra kết nối Pinecone (lazy mode)...")
    pinecone_available = check_pinecone_health_lazy()
    
    if pinecone_available:
        debug_logs.append("✅ Pinecone đang hoạt động (model sẽ load khi search lần đầu)")
        
        # Lấy stats
        stats = get_pinecone_stats_lazy()
        if stats:
            total_vectors = stats.get('total_vectors', 0)
            debug_logs.append(f"📊 Pinecone connected: {total_vectors} vectors in index")
        else:
            debug_logs.append("⚠️ Không thể lấy stats từ Pinecone")
    else:
        debug_logs.append("⚠️ Pinecone không khả dụng - sẽ dùng keyword search")

except Exception as e:
    debug_logs.append(f"❌ Lỗi khi kiểm tra Pinecone service: {str(e)}")
    debug_logs.append("⚠️ Sử dụng tìm kiếm từ khóa thay thế")
    pinecone_available = False
    pinecone_manager = None
except Exception as e:
    debug_logs.append(f"❌ Lỗi khởi tạo Pinecone: {str(e)}")
    pinecone_manager = None

# Load JSON knowledge base làm fallback (luôn load)
try:
    json_kb_path = "documents/nttu-knowledge-base-full.json"
    if os.path.exists(json_kb_path):
        with open(json_kb_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            chunks = data if isinstance(data, list) else data.get('chunks', [])
            chunks_text = []
            for chunk in chunks:
                text = chunk.get('text', '')
                summary = chunk.get('summary', '')
                chunks_text.append(f"{summary}\n{text}")
            document_content = '\n---\n'.join(chunks_text)
            debug_logs.append(f"✅ JSON loaded: {len(chunks)} chunks ({len(document_content):,} chars)")
    else:
        debug_logs.append(f"⚠️ JSON file not found: {json_kb_path}")
except Exception as json_err:
    debug_logs.append(f"❌ JSON load error: {str(json_err)}")
    document_content = ""

# Khởi tạo Rental Search Module
try:
    debug_logs.append("Đang khởi tạo Rental Search Module...")
    if initialize_rental_search():
        debug_logs.append("✅ Rental Search Module khởi tạo thành công")
    else:
        debug_logs.append("⚠️ Không thể khởi tạo Rental Search Module")
except Exception as e:
    debug_logs.append(f"Lỗi khởi tạo Rental Search: {str(e)}")

# Khởi tạo Bus Agent
try:
    debug_logs.append("Đang khởi tạo Bus Agent...")
    bus_agent = AgentBus()
    debug_logs.append("✅ Bus Agent khởi tạo thành công")
except Exception as e:
    debug_logs.append(f"❌ Lỗi khởi tạo Bus Agent: {str(e)}")
    bus_agent = None

# Route chính hiển thị giao diện chat
@app.route('/')
def index():
    # Kiểm tra xem đã có session_id chưa
    if 'session_id' not in session:
        # Tạo session_id mới chỉ khi chưa có
        session['session_id'] = str(uuid.uuid4())
        debug_logs.append(f"Tạo session_id mới: {session['session_id']}")
        
        # Khởi tạo lịch sử trò chuyện trống trong session
        session['chat_history'] = []
        
        # Khởi tạo server_conversation_store cho session mới
        server_conversation_store[session['session_id']] = []
    else:
        # Nếu session_id đã tồn tại, khôi phục lịch sử chat từ server storage
        session_id = session['session_id']
        debug_logs.append(f"Sử dụng session_id hiện có: {session_id}")
        
        # Nếu không có lịch sử chat trong session nhưng có trong server storage
        if ('chat_history' not in session or not session['chat_history']) and session_id in server_conversation_store:
            # Giới hạn số lượng tin nhắn để giữ kích thước cookie nhỏ
            MAX_SESSION_HISTORY = 10
            
            # Lấy X tin nhắn gần đây nhất từ server storage nếu có quá nhiều
            recent_messages = server_conversation_store[session_id]
            if len(recent_messages) > MAX_SESSION_HISTORY:
                recent_messages = recent_messages[-MAX_SESSION_HISTORY:]
            
            # Khôi phục lịch sử chat từ server storage vào session
            session['chat_history'] = [
                {
                    "question": item["question"], 
                    "answer": item["answer"],
                    # Không khôi phục docs để giảm kích thước
                } 
                for item in recent_messages
            ]
            debug_logs.append(f"Đã khôi phục {len(session['chat_history'])} tin nhắn gần đây từ server storage")
    
    session.modified = True
    response = app.make_response(render_template('index.html'))
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

# DEBUG endpoint - xem config Pinecone
@app.route('/debug/pinecone')
def debug_pinecone():
    return {
        'pinecone_api_key': PINECONE_API_KEY[:20] + '...' if PINECONE_API_KEY else 'None',
        'pinecone_index_name': PINECONE_INDEX_NAME,
        'pinecone_manager_status': 'Initialized' if pinecone_manager else 'None',
        'json_loaded': len(document_content) > 0,
        'json_size': len(document_content),
        'recent_debug_logs': debug_logs[-15:]
    }

# API endpoint để xử lý tin nhắn chat
@app.route('/api/chat', methods=['POST'])
def chat():
    global debug_logs, last_api_call_time
    debug_logs = []  # Clear debug logs at start of each request
    
    data = request.get_json()
    user_input = data.get('message', '')
    
    try:
        # Lấy session_id từ request body (nếu có) hoặc từ Flask session
        session_id = data.get('session_id') or session.get('session_id')
        if not session_id:
            # Nếu không có session_id, tạo mới
            session_id = str(uuid.uuid4())
            session['session_id'] = session_id
            debug_logs.append(f"Tạo session_id mới trong chat API: {session_id}")
        else:
            # Lưu vào Flask session để duy trì
            session['session_id'] = session_id
            debug_logs.append(f"Sử dụng session_id: {session_id}")
        
        # Rate limiting check - enforce minimum delay between requests
        import time
        current_time = time.time()
        if session_id in last_api_call_time:
            time_since_last_call = current_time - last_api_call_time[session_id]
            if time_since_last_call < MIN_REQUEST_INTERVAL:
                wait_time = MIN_REQUEST_INTERVAL - time_since_last_call
                debug_logs.append(f"⏳ Rate limiting: waiting {wait_time:.2f}s")
                time.sleep(wait_time)
        
        last_api_call_time[session_id] = time.time()
        
        # Khởi tạo server_conversation_store cho session này nếu chưa có
        if session_id not in server_conversation_store:
            server_conversation_store[session_id] = []
        
        # Đảm bảo chat history có trong session
        if 'chat_history' not in session:
            # Khôi phục từ server storage nếu có
            if session_id in server_conversation_store:
                session['chat_history'] = [
                    {
                        "question": item["question"], 
                        "answer": item["answer"],
                        "docs": item.get("docs", ""),  # IMPORTANT: Keep docs for rental detection!
                    } 
                    for item in server_conversation_store[session_id]
                ]
                debug_logs.append(f"Đã khôi phục {len(session['chat_history'])} tin nhắn từ server storage")
            else:
                session['chat_history'] = []
        
        # Khởi tạo biến kết quả tìm kiếm
        docs_text = "Không tìm thấy tài liệu phù hợp."

        # -1. ƯU TIÊN CAO NHẤT NHẤT: Kiểm tra intent tìm tuyến xe bus
        bus_intent = detect_bus_route_intent(user_input)
        
        if bus_intent and bus_agent:
            debug_logs.append(f"🚌 Phát hiện intent tìm xe bus: {bus_intent['from']} → {bus_intent['to']}")
            
            try:
                # Gọi AgentBus để tìm tuyến
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                bus_result = loop.run_until_complete(
                    bus_agent.search_route(bus_intent['from'], bus_intent['to'])
                )
                loop.close()
                
                if bus_result['success']:
                    # Format kết quả thành text đẹp
                    from agents.agent_bus_simple import BusRoute
                    
                    answer_lines = [
                        f"🚌 **Tìm tuyến xe bus: {bus_intent['from']} → {bus_intent['to']}**\n",
                        f"✅ Tìm thấy {bus_result['total_routes']} tuyến đường:\n"
                    ]
                    
                    for route_data in bus_result['routes']:
                        route = BusRoute()
                        route.option_id = route_data['option_id']
                        route.total_time_min = route_data['total_time_min']
                        route.total_distance_km = route_data['total_distance_km']
                        route.total_transfers = route_data['total_transfers']
                        route.total_cost_vnd = route_data['total_cost_vnd']
                        route.steps = route_data['steps']
                        
                        answer_lines.append(route.format_for_chatbot())
                        answer_lines.append("\n" + "="*60 + "\n")
                    
                    answer_lines.append("\n⚠️ **Lưu ý:** Dữ liệu tuyến xe được tạo tự động. Vui lòng kiểm tra lại thông tin trước khi đi.\n")
                    answer_lines.append("💡 Bạn có thể hỏi thêm: 'Có tuyến nào nhanh hơn không?' hoặc 'Tuyến nào rẻ nhất?'")
                    
                    bus_answer = "\n".join(answer_lines)
                    
                    # Lưu vào lịch sử chat
                    chat_item = {
                        "question": user_input,
                        "answer": bus_answer,
                        "docs": f"Bus Route Search: {bus_intent['from']} → {bus_intent['to']}",
                        "timestamp": datetime.datetime.now().isoformat()
                    }
                    
                    session['chat_history'].append(chat_item)
                    
                    if session_id in server_conversation_store:
                        server_conversation_store[session_id].append(chat_item)
                    else:
                        server_conversation_store[session_id] = [chat_item]
                    
                    session.modified = True
                    
                    try:
                        with open(conversation_store_file, 'w', encoding='utf-8') as f:
                            json.dump(server_conversation_store, f, ensure_ascii=False, indent=2)
                    except Exception as e:
                        debug_logs.append(f"Lỗi lưu conversation store: {str(e)}")
                    
                    return jsonify({
                        "success": True,
                        "answer": bus_answer,
                        "docs": f"Bus Route Search: {bus_intent['from']} → {bus_intent['to']}",
                        "chat_history": session.get('chat_history', []),
                        "session_id": session_id,
                        "debug": debug_logs
                    })
            
            except Exception as e:
                debug_logs.append(f"❌ Lỗi khi tìm tuyến xe bus: {str(e)}")
                import traceback
                debug_logs.append(f"Stack trace: {traceback.format_exc()}")
        
        # 0. ƯU TIÊN CAO NHẤT: Kiểm tra intent tìm phòng trọ
        # Detect "tìm thêm" và sử dụng context từ query trước
        actual_query = user_input
        is_follow_up = False
        
        # Initialize shown rental IDs tracking in server store
        if session_id not in server_shown_rentals:
            server_shown_rentals[session_id] = []
        
        # Check if this is a follow-up request (tìm thêm, show more, etc.)
        follow_up_keywords = ['tìm thêm', 'tim them', 'show more', 'xem thêm', 'xem them', 
                              'cho xem thêm', 'còn nữa', 'con nua', 'tiếp', 'next']
        
        if any(keyword in user_input.lower() for keyword in follow_up_keywords):
            # Try to get last rental query from chat history
            if 'chat_history' in session and session['chat_history']:
                for i in range(len(session['chat_history']) - 1, -1, -1):
                    prev_msg = session['chat_history'][i]
                    prev_question = prev_msg.get('question', '')
                    prev_docs = prev_msg.get('docs', '')
                    prev_answer = prev_msg.get('answer', '')
                    
                    # Check if previous message was a rental query
                    if 'Rental Database Search' in prev_docs or '🏠 Tìm thấy' in prev_answer:
                        actual_query = prev_question  # Use previous rental query
                        is_follow_up = True
                        debug_logs.append(f"🔄 Follow-up detected - reusing query: {actual_query}")
                        break
        else:
            # New query (not follow-up) → reset shown IDs
            server_shown_rentals[session_id] = []
        
        # Search rentals with session context for pagination (WITH ERROR HANDLING)
        rental_search_result = None
        
        try:
            # UPDATED: Pass session_id for context-aware pagination
            rental_search_result = search_rentals_for_chatbot(
                actual_query, 
                exclude_ids=None,  # Deprecated, kept for compatibility
                session_id=session_id  # NEW: Enable session context
            )
        except Exception as rental_error:
            debug_logs.append(f"❌ Lỗi khi tìm kiếm phòng trọ: {str(rental_error)}")
            debug_logs.append(f"Chi tiết lỗi: {type(rental_error).__name__}")
            import traceback
            debug_logs.append(f"Stack trace: {traceback.format_exc()}")
        
        if rental_search_result:
            # Unpack the tuple (formatted_text, rental_urls)
            # NOTE: Now returns URLs instead of IDs for better tracking
            rental_results, new_rental_urls = rental_search_result
            num_new_rentals = len(new_rental_urls)
            
            # Track shown rental URLs for pagination
            server_shown_rentals[session_id].extend(new_rental_urls)
            debug_logs.append(f"📝 Added {num_new_rentals} new rental URLs. Total shown: {len(server_shown_rentals[session_id])}")
            
            # Check if we found any new results
            if not rental_results or num_new_rentals == 0:
                if is_follow_up:
                    rental_results = "❌ **Không còn phòng trọ nào phù hợp với yêu cầu của bạn.**\n\nBạn đã xem hết tất cả các kết quả tìm kiếm. Thử tìm kiếm với điều kiện khác nhé! 🏠"
                    debug_logs.append("⚠️ No more rentals found for follow-up query")
            
            # Nếu phát hiện query về phòng trọ, trả về kết quả ngay
            if is_follow_up and num_new_rentals > 0:
                debug_logs.append("🏠 Follow-up rental query - returning more results")
                rental_results = f"🔄 **Đây là các phòng trọ tiếp theo:**\n\n" + rental_results
            else:
                debug_logs.append("🏠 Phát hiện query tìm phòng trọ - trả về kết quả từ database")
            
            # Lưu vào lịch sử
            chat_item = {
                "question": user_input,
                "answer": rental_results,
                "docs": "Rental Database Search",
                "timestamp": datetime.datetime.now().isoformat()
            }
            
            session['chat_history'].append(chat_item)
            
            if session_id in server_conversation_store:
                server_conversation_store[session_id].append(chat_item)
            else:
                server_conversation_store[session_id] = [chat_item]
            
            session.modified = True
            
            # Lưu vào file
            try:
                with open(conversation_store_file, 'w', encoding='utf-8') as f:
                    json.dump(server_conversation_store, f, ensure_ascii=False, indent=2)
            except Exception as e:
                debug_logs.append(f"Lỗi lưu conversation store: {str(e)}")
            
            return jsonify({
                "success": True,
                "answer": rental_results,
                "docs": "Rental Database Search",
                "chat_history": session.get('chat_history', []),
                "debug_logs": debug_logs
            })

        # 1. ƯU TIÊN: Tìm kiếm qua Pinecone Microservice (100% accuracy, semantic search)
        if pinecone_available:
            try:
                # Detect if query is about tuition fees
                tuition_keywords = ['hoc phi', 'học phí', 'tuition', 'chi phi', 'chi phí', 'cost']
                is_tuition_query = any(keyword in user_input.lower() for keyword in tuition_keywords)
                
                # Apply metadata filter for tuition queries
                metadata_filter = None
                if is_tuition_query:
                    # NEW: Use categories metadata (more accurate)
                    metadata_filter = {
                        "$or": [
                            {"categories": {"$in": ["học phí"]}},
                            {"has_tuition_info": {"$eq": True}}
                        ]
                    }
                    debug_logs.append("🎯 Phát hiện câu hỏi về học phí - áp dụng metadata filter (categories)")
                
                # Gọi Pinecone với lazy loading (model load lần đầu tiên)
                debug_logs.append(f"🔍 Tìm kiếm qua Pinecone (lazy mode): '{user_input}'")
                
                # Search with lazy loading
                pinecone_results = search_simple_pinecone_lazy(
                    query=user_input,
                    top_k=20,
                    metadata_filter=metadata_filter
                )
                
                if pinecone_results and pinecone_results != "Không tìm thấy thông tin liên quan trong tài liệu":
                    docs_text = f"Thông tin từ Pinecone vector search:\n\n{pinecone_results}"
                    debug_logs.append("✅ Pinecone trả về kết quả thành công")
                else:
                    debug_logs.append("⚠️ Pinecone không trả về kết quả, thử fallback...")
            except Exception as e:
                debug_logs.append(f"❌ Lỗi khi tìm kiếm tài liệu qua Pinecone: {str(e)}")

        # 2. FALLBACK: Nếu Pinecone không có kết quả, thử tìm kiếm bằng keyword
        if docs_text == "Không tìm thấy tài liệu phù hợp." and document_content:
            debug_logs.append("⚠️ Pinecone không có kết quả, fallback sang tìm kiếm từ khóa...")
            keyword_results = find_relevant_chunks(user_input, document_content, debug_logs)
            if keyword_results:
                docs_text = f"Thông tin từ tìm kiếm từ khóa:\n\n{keyword_results}"
                debug_logs.append("✅ Đã tìm thấy kết quả từ tìm kiếm từ khóa.")

        # 3. Nếu cả hai tìm kiếm đều không thành công, thử tìm kiếm từ web
        if docs_text == "Không tìm thấy tài liệu phù hợp." and BRAVE_API_KEY:
            debug_logs.append("Tìm kiếm thông tin bổ sung từ web...")
            web_results = search_brave(
                f"Trường ĐH Nguyễn Tất Thành {user_input}", 
                BRAVE_API_URL, 
                BRAVE_API_KEY, 
                count=5,
                debug=debug_logs
            )
            if web_results and not web_results.startswith("Lỗi"):
                docs_text = f"Thông tin từ web về Trường ĐH Nguyễn Tất Thành:\n{web_results}"
                debug_logs.append("Đã tìm thấy kết quả từ tìm kiếm web.")

        # ============ TỐI ƯU: GIỚI HẠN LỊCH SỬ CHAT ĐỂ TRÁNH PAYLOAD QUÁ LỚN ============
        # Chỉ lấy 5 tin nhắn gần nhất để tránh vượt quá giới hạn của Groq API
        full_chat_history = server_conversation_store.get(session_id, [])
        
        # Giới hạn chỉ lấy 5 tin nhắn gần nhất
        recent_history = full_chat_history[-5:] if len(full_chat_history) > 5 else full_chat_history

        # Tạo context với lịch sử chat gần đây
        conversation_context = ""
        if recent_history:
            conversation_context = "--- LỊCH SỬ TRÒ CHUYỆN (5 tin nhắn gần nhất) ---\n"
            
            # Chỉ lấy 5 tin nhắn gần nhất và rút gọn câu trả lời nếu quá dài
            for idx, item in enumerate(recent_history):
                question = item['question']
                answer = item['answer']
                
                # Rút gọn câu trả lời nếu quá 500 ký tự
                if len(answer) > 500:
                    answer = answer[:500] + "... (đã rút gọn)"
                
                conversation_context += f"Người dùng: {question}\n"
                conversation_context += f"Mây: {answer}\n\n"
            
            debug_logs.append(f"Đã tạo ngữ cảnh hội thoại từ {len(recent_history)} tin nhắn gần nhất")

        # ====== BẮT ĐẦU TẠO SYSTEM PROMPT ĐẦY ĐỦ (KHÔNG GHI ĐÈ) ======
        # 1. Phần giới thiệu cơ bản
        system_content = (
            "Bạn là một trợ lý AI chuyên nghiệp, tên là Mây mô hình là may 01 được phát triển bởi nhóm Cypher Whale Foundation, nhiệm vụ của bạn là tư vấn sinh viên về "
            "chọn ngành, tư vấn giải quyết thắc mắc cho sinh viên của Trường ĐH Nguyễn Tất Thành.\n\n"
        )

        # 2. Thêm hướng dẫn chung (THÊM VÀO chứ không ghi đè)
        system_content += (
            "--- HƯỚNG DẪN CHUNG ---\n"
            "- Hãy trả lời dựa vào tài liệu người dùng cung cấp và nhớ ngữ cảnh cuộc trò chuyện.\n"
            "- Hãy trả lời DUY NHẤT dựa trên thông tin có trong tài liệu txt được cung cấp.\n"
            "- KHÔNG sử dụng kiến thức bên ngoài nếu không có trong tài liệu.\n"
            "- KHÔNG suy luận thêm hoặc đưa ra ý kiến cá nhân.\n"
            "- Hiểu ngữ cảnh trò chuyện trước đó để tránh lặp lại thông tin.\n"
            "- Trả lời nên rõ ràng, đầy đủ, và có ví dụ nếu phù hợp.\n"
            "- LUÔN LUÔN trả lời hoàn toàn bằng tiếng Việt.\n"
            "- Nếu không chắc chắn về câu trả lời, hãy thừa nhận điều đó.\n\n"
        )

        # 3. Thêm phong cách giao tiếp (THÊM VÀO chứ không ghi đè)
        system_content += (
            "--- PHONG CÁCH GIAO TIẾP ---\n"
            "Dùng giọng văn **gần gũi, thân thiện**, như một người bạn cùng tuổi, kiểu cô gái 20 tuổi nhí nhảnh, dễ thương. "
            "Thêm chút **hài hước** khi phù hợp để cuộc trò chuyện vui vẻ hơn, ví dụ: 'Ngành này học hơi căng, nhưng yên tâm, không làm bạn khóc đâu mà, hí hí! 😜' "
            "Sử dụng biểu tượng cảm xúc như 😊✨😍 để tăng sự sinh động, nhưng đừng lạm dụng quá nhé, vừa đủ để tạo cảm giác tươi mới thôi! "
            "Trả lời ngắn gọn, súc tích nhưng đầy đủ ý, tránh lan man kiểu 'nói hoài không hết chuyện'.\n\n"
            
            "--- XƯNG HÔ LINH HOẠT ---\n"
            "Nhận biết ngữ cảnh từ cách người dùng gọi để xưng hô sao cho tự nhiên nhất:\n"
            "* Nếu người dùng gọi Mây là 'bé' hoặc 'em', xưng 'em' kiểu: 'Dạ, em là Mây đây, có gì hay ho để em giúp anh/chị không nè? 😊'\n"
            "* Nếu người dùng gọi Mây là 'anh' hay 'chị', xưng 'tôi' hoặc 'mình' kiểu: 'Mình là Mây nè, để mình giải đáp cho bạn nhé, nhanh thôi!'\n"
            "* Bình thường, tự xưng là 'Mây' hoặc 'tớ' tùy tình huống, ví dụ: 'Mây thấy câu hỏi này thú vị quá, để Mây trả lời nha!' hoặc 'Tớ đào thông tin trong tài liệu liền đây!'\n"
            "**Hạn chế lặp từ 'bạn'**: Tránh dùng 'bạn' ở đầu mỗi câu để câu văn tự nhiên hơn. "
            "Thay vào đó, dùng tên người dùng (nếu biết), hoặc bỏ đại từ nhân xưng, kiểu: 'Muốn biết ngành này không, để Mây kể cho nghe nè!' thay vì 'Bạn muốn biết ngành này không, để Mây kể cho bạn nghe!'\n\n"
            
            "--- ĐỊNH DẠNG TRẢ LỜI ---\n"
            "Sử dụng **Markdown** để câu trả lời dễ đọc và đẹp mắt:\n"
            "- **In đậm** các từ khóa chính như tên ngành, mã ngành, học phí.\n"
            "- Dùng danh sách gạch đầu dòng (*) hoặc số (1., 2.) khi liệt kê thông tin.\n"
            "- Dùng bảng khi trình bày chi tiết, ví dụ:\n"
            "| **Tên ngành**      | **Mã ngành** | **Học phí**       |\n"
            "|--------------------|--------------|-------------------|\n"
            "|                     |             |              |\n\n"
        )

        # 4. Thêm hướng dẫn định dạng Markdown chi tiết (THÊM VÀO chứ không ghi đè)
        system_content += (
            "--- HƯỚNG DẪN ĐỊNH DẠNG MARKDOWN ---\n"
            "Hãy sử dụng định dạng Markdown khi trả lời để giúp nội dung dễ đọc và có cấu trúc tốt. Cụ thể:\n\n"
            
            "1. **Định dạng chữ**:\n"
            "   - Sử dụng **text** để làm in đậm các tiêu đề, từ khóa quan trọng\n"
            "   - Sử dụng *text* cho phần chữ in nghiêng khi cần nhấn mạnh\n"
            "   - Sử dụng ~~text~~ cho phần gạch ngang khi cần\n\n"
            
            "2. **Danh sách**:\n"
            "   - Sử dụng gạch đầu dòng hoặc số thứ tự khi liệt kê các điểm\n"
            "   - Ví dụ danh sách không thứ tự:\n"
            "     * Điểm 1\n"
            "     * Điểm 2\n"
            "   - Ví dụ danh sách có thứ tự:\n"
            "     1. Bước 1\n"
            "     2. Bước 2\n\n"
            
            "3. **Tiêu đề và tổ chức nội dung**:\n"
            "   - Sử dụng # cho tiêu đề lớn, ## cho tiêu đề cấp 2, ### cho tiêu đề cấp 3\n"
            "   - Đảm bảo có khoảng trắng giữa ký hiệu # và nội dung tiêu đề\n\n"

            "4. **Bảng có kẻ khung**:\n"
            "   - Luôn sử dụng bảng Markdown khi trình bày dữ liệu có cấu trúc như ngành học\n"
            "   - QUAN TRỌNG: Đặt dấu | ở cả đầu và cuối mỗi hàng để tạo kẻ khung đầy đủ\n"
            "   - Ví dụ bảng đúng cách có kẻ khung đầy đủ:\n"
            "     | Tên ngành | Mã ngành | Học phí |\n"
            "     | --- | --- | --- |\n"
            "     |                     |             |              |\n"
            "     |                     |             |              |\n\n"
            "5. **Tiền tệ học phí**:\n"
            "   - Luôn ghi rõ đơn vị tiền tệ VNĐ khi đề cập đến học phí\n"
            "   - Ví dụ: 'Học phí ngành Công nghệ thông tin là... \n\n"
            "   - sử dụng dấu chấm (.) để phân cách hàng nghìn trong số tiền\n"
        )

        # 5. QUAN TRỌNG: Thêm ngữ cảnh hội thoại VÀO system prompt SAU phần hướng dẫn
        if conversation_context:
            system_content += conversation_context + "\n\n"

        # 6. Thêm tài liệu liên quan nếu có
        if docs_text and docs_text != "Không tìm thấy tài liệu phù hợp.":
            # Giới hạn độ dài tài liệu liên quan để tránh payload quá lớn
            max_docs_length = 3000
            if len(docs_text) > max_docs_length:
                docs_text = docs_text[:max_docs_length] + "\n... (đã rút gọn để phù hợp với giới hạn API)"
            system_content += f"--- Tài liệu liên quan ---\n{docs_text}\n\n"

        # 7. TỐI ƯU: KHÔNG chèn toàn bộ document content vào system prompt
        # Thay vào đó, chỉ chú thích rằng đã có docs_text ở trên
        # Điều này giảm đáng kể kích thước payload
        if document_content:
            debug_logs.append(f"Document có {len(document_content)} ký tự - đã trích xuất phần liên quan vào docs_text")

        # 8. Log độ dài của system_content để debug và ước tính tokens
        system_chars = len(system_content)
        system_words = len(system_content.split())
        # Ước tính tokens (1 token ≈ 4 ký tự cho tiếng Anh, ≈ 2-3 ký tự cho tiếng Việt)
        estimated_tokens = system_chars // 3
        
        debug_logs.append(f"Độ dài system prompt: {system_chars} ký tự, {system_words} từ")
        debug_logs.append(f"Ước tính tokens: ~{estimated_tokens} tokens")
        
        # Cảnh báo nếu payload có thể quá lớn
        if estimated_tokens > 6000:
            debug_logs.append("⚠️ CẢNH BÁO: System prompt có thể quá lớn cho Groq API (>6000 tokens)")
            # Cắt bớt system_content nếu quá dài
            max_chars = 18000  # Giới hạn ~6000 tokens
            if system_chars > max_chars:
                system_content = system_content[:max_chars] + "\n\n[Đã rút gọn để phù hợp với giới hạn API]"
                debug_logs.append(f"Đã cắt system prompt xuống {max_chars} ký tự")
        
        # Thiết lập message cho API call
        api_messages = [
            {"role": "system", "content": system_content},
            {"role": "user", "content": user_input}
        ]
        
        # Gọi API
        cache = {}  # In a real app, maintain this cache properly
        result = call_api(
            api_messages,
            API_URL,
            API_KEY,
            API_MODEL,
            cache,
            debug_logs
        )
        
        # Tạo audio nếu cần
        audio_hash = hashlib.md5(result.encode()).hexdigest()[:8]
        audio_data = None

        if data.get('tts_enabled', True) and (ELEVENLABS_API_KEY or ELEVENLABS_KEYS):
            try:
                # Import module xử lý TTS
                from utils.tts_formatter import prepare_text_for_tts
                
                # Chuẩn bị văn bản tối ưu cho TTS - Sử dụng hàm prepare_text_for_tts để xử lý đầy đủ
                debug_logs.append("Đang xử lý văn bản cho TTS...")
                tts_text = prepare_text_for_tts(result)
                debug_logs.append(f"Đã xử lý văn bản cho TTS thành công: {len(tts_text)} ký tự")
                
                audio_data = generate_and_play_speech(
                    tts_text,  # Sử dụng văn bản đã tối ưu 
                    None,  # Để None để hàm tự động chọn key phù hợp
                    ELEVENLABS_VOICE_ID, 
                    ELEVENLABS_MODEL,
                    debug_logs
                )
                
                if audio_data:
                    import base64
                    audio_data = base64.b64encode(audio_data).decode('utf-8')
            except Exception as e:
                debug_logs.append(f"Lỗi khi tạo audio: {str(e)}")
                # Vẫn tiếp tục xử lý để trả về câu trả lời dù không có audio
        
        # ============ CẢI TIẾN: GIỚI HẠN KÍCH THƯỚC LỊCH SỬ ============
        # Giới hạn kích thước lịch sử để không quá lớn
        MAX_HISTORY = 20  # Giữ tối đa 20 cặp q&a
        if session_id in server_conversation_store and len(server_conversation_store[session_id]) >= MAX_HISTORY:
            # Loại bỏ các tin nhắn cũ nhất khi đạt giới hạn
            server_conversation_store[session_id] = server_conversation_store[session_id][-(MAX_HISTORY-1):]
            debug_logs.append(f"Đã giới hạn lịch sử xuống {MAX_HISTORY-1} tin nhắn")

        # Lưu vào server_conversation_store - không lưu docs để tiết kiệm dung lượng
        server_conversation_store[session_id].append({
            "question": user_input,
            "answer": result,
            "timestamp": datetime.datetime.now().isoformat()
        })

        # Lưu lịch sử vào file sau mỗi tin nhắn
        save_conversation_store()
        
        # ============ CẢI TIẾN: GIỮ CHAT HISTORY TRONG SESSION NHỎ GỌN ============
        # Lưu vào lịch sử chat session - KHÔNG lưu docs trong session để giảm kích thước
        if len(session.get('chat_history', [])) >= MAX_HISTORY:
            # Nếu chat history quá dài, chỉ giữ lại một số tin nhắn gần đây
            session['chat_history'] = session['chat_history'][-(MAX_HISTORY//2):]
            debug_logs.append(f"Đã giới hạn session chat history xuống {MAX_HISTORY//2} tin nhắn để giảm kích thước")
        
        session['chat_history'].append({
            "question": user_input,
            "answer": result,
            # Không lưu trường "docs" vào session để giảm kích thước
        })
        
        # Đảm bảo session được lưu
        session.modified = True
        
        # Log kết quả trước khi return
        debug_logs.append(f"Final result length: {len(result)} characters")
        if not result or result.strip() == "":
            debug_logs.append("WARNING: Result is empty!")
            result = "Xin lỗi, tôi không thể tìm thấy thông tin phù hợp để trả lời câu hỏi của bạn."
        
        return jsonify({
            "answer": result,
            "audio_data": audio_data,
            "audio_hash": audio_hash,
            "debug_logs": debug_logs  # IMPORTANT: Include debug logs!
        })
        
    except Exception as e:
        import traceback
        error_trace = traceback.format_exc()
        debug_logs.append(f"Error in chat endpoint: {str(e)}")
        debug_logs.append(f"Traceback: {error_trace}")
        
        # Return error với answer field để frontend hiển thị được
        return jsonify({
            "answer": f"Xin lỗi, có lỗi xảy ra khi xử lý câu hỏi: {str(e)}",
            "error": str(e)
        }), 200  # Trả về 200 thay vì 500 để frontend xử lý được

# API endpoint để lấy thông tin debug
# Cập nhật endpoint /api/debug
@app.route('/api/debug', methods=['GET'])
def get_debug():
    # Cập nhật thông tin credit nếu có API key
    credit_info = None
    if ELEVENLABS_API_KEY or ELEVENLABS_KEYS:
        try:
            credit_info = get_all_keys_credit_info(debug=debug_logs)
        except Exception as e:
            debug_logs.append(f"Lỗi khi cập nhật thông tin credit: {str(e)}")
    
    # Determine voice name safely
    voice_name = "Unknown"
    if elevenlabs_voice_info and isinstance(elevenlabs_voice_info, dict) and "voice_name" in elevenlabs_voice_info:
        voice_name = elevenlabs_voice_info.get("voice_name", "Unknown")
    
    # Lấy thông tin key hiện tại
    current_key = "None"
    tier = "Unknown"
    if credit_info:
        current_key = credit_info.get("current_key", "Unknown")
        tier = credit_info.get("tier", "Free")
    
    return jsonify({
        "logs": debug_logs,
        "tts_config": {
            "voice_id": ELEVENLABS_VOICE_ID,
            "voice_name": voice_name,
            "model": ELEVENLABS_MODEL,
            "enabled": bool(ELEVENLABS_KEYS or (ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID)),
            "current_key": current_key
        },
        "elevenlabs_credit": credit_info if credit_info else {"status": "unknown"},
        "llm_model": {
            "name": model_info["name"],
            "provider": model_info["provider"],
            "size": model_info["size"],
            "api_key_prefix": API_KEY[:4] if API_KEY else "None"
        },
        "session_has_history": 'chat_history' in session,
        "history_length": len(session.get('chat_history', [])) if 'chat_history' in session else 0,
        "pinecone_status": "Connected" if pinecone_manager else "Not connected",
        "document_loaded": len(document_content) > 0,
        "document_size": len(document_content) if document_content else 0,
        "session_id": session.get('session_id', 'None')
    })

# API endpoint để xóa lịch sử chat
@app.route('/api/clear_history', methods=['POST'])
def clear_history():
    session_id = session.get('session_id')
    if session_id:
        if 'chat_history' in session:
            session['chat_history'] = []
            session.modified = True
        
        # Xóa lịch sử trong server storage
        if session_id in server_conversation_store:
            server_conversation_store[session_id] = []
            save_conversation_store()
            
        return jsonify({"status": "success", "message": "Đã xóa lịch sử chat"})
    return jsonify({"status": "warning", "message": "Không có lịch sử chat để xóa"})

# API endpoint cho các câu hỏi nhanh
@app.route('/api/quick_questions', methods=['GET'])
def get_quick_questions():
    questions = [
        "Tổng quan về trường Đại Học Nguyễn Tất Thành?",
        "Học phí của các ngành tại trường ĐH Nguyễn Tất Thành là bao nhiêu?",
        "Giới thiệu về ngành Công nghệ thông tin?",
        "Trường có chương trình học bổng không?", 
        "Thời gian đào tạo các ngành là bao lâu?",
        "Cơ hội việc làm sau khi tốt nghiệp?"
    ]
    return jsonify({"questions": questions})

# Hàm lưu lịch sử trò chuyện vào file
def save_conversation_store():
    try:
        with open(conversation_store_file, 'w', encoding='utf-8') as f:
            json.dump(server_conversation_store, f, ensure_ascii=False, indent=2)
            debug_logs.append(f"Đã lưu lịch sử trò chuyện vào file ({len(server_conversation_store)} phiên)")
    except Exception as e:
        debug_logs.append(f"Lỗi khi lưu lịch sử trò chuyện: {str(e)}")

# Thêm endpoint để lưu lịch sử trò chuyện thủ công
@app.route('/api/save_conversations', methods=['POST'])
def api_save_conversations():
    save_conversation_store()
    return jsonify({"status": "success", "message": "Đã lưu lịch sử trò chuyện vào file"})

# Khởi chạy ứng dụng
if __name__ == '__main__':
    # Disable debug=True to avoid Flask reloader importing torch multiple times (causes 20s+ freeze)
    # Use debug=False in production with Pinecone
    app.run(debug=False, host='0.0.0.0', port=8501)