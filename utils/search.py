import os
import requests
import json

# Thêm DuckDuckGo Search (miễn phí, không cần API key)
try:
    from duckduckgo_search import DDGS
    DUCKDUCKGO_AVAILABLE = True
except ImportError:
    DUCKDUCKGO_AVAILABLE = False

def search_duckduckgo(query, count=5, debug=None):
    """Search the web using DuckDuckGo (FREE, no API key needed)"""
    if not DUCKDUCKGO_AVAILABLE:
        if debug: debug.append("DuckDuckGo Search không khả dụng. Cài đặt: pip install duckduckgo-search")
        return "Lỗi: Cần cài đặt duckduckgo-search"
    
    try:
        if debug: debug.append(f"Tìm kiếm với DuckDuckGo: {query}")
        
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=count))
            
            if not results:
                if debug: debug.append("Không tìm thấy kết quả từ DuckDuckGo")
                return "Không tìm thấy kết quả phù hợp"
            
            formatted_results = []
            for result in results:
                title = result.get("title", "")
                body = result.get("body", "")
                url = result.get("href", "")
                
                formatted_results.append(f"Tiêu đề: {title}")
                formatted_results.append(f"Mô tả: {body}")
                formatted_results.append(f"URL: {url}")
                formatted_results.append("")
            
            if debug: debug.append(f"Tìm thấy {len(results)} kết quả từ DuckDuckGo")
            return "\n".join(formatted_results)
            
    except Exception as e:
        if debug: debug.append(f"Lỗi khi tìm kiếm với DuckDuckGo: {str(e)}")
        return f"Lỗi khi tìm kiếm: {str(e)}"

def search_brave(query, api_url, api_key, count=5, debug=None):
    """Search the web using Brave Search API or fallback to DuckDuckGo"""
    
    # Nếu DuckDuckGo khả dụng và không có API key Brave, dùng DuckDuckGo
    if DUCKDUCKGO_AVAILABLE and not api_key:
        if debug: debug.append("Không có BRAVE_API_KEY, sử dụng DuckDuckGo Search")
        return search_duckduckgo(query, count, debug)
    
    if not api_key:
        if debug: debug.append("Không có BRAVE_API_KEY và DuckDuckGo không khả dụng")
        return "Lỗi: Không có API key và không thể tìm kiếm"
    
    try:
        headers = {
            "Accept": "application/json",
            "X-Subscription-Token": api_key
        }
        
        params = {
            "q": query,
            "count": count
        }
        
        response = requests.get(api_url, headers=headers, params=params)
        
        if response.status_code == 200:
            data = response.json()
            results = []
            
            # Xử lý kết quả tìm kiếm
            if "web" in data and "results" in data["web"]:
                for result in data["web"]["results"][:count]:
                    title = result.get("title", "")
                    description = result.get("description", "")
                    url = result.get("url", "")
                    
                    results.append(f"Tiêu đề: {title}")
                    results.append(f"Mô tả: {description}")
                    results.append(f"URL: {url}")
                    results.append("")  # Dòng trống
                
                return "\n".join(results)
            else:
                if debug: debug.append("Không tìm thấy kết quả từ Brave Search")
                return "Không tìm thấy kết quả phù hợp"
        else:
            if debug: debug.append(f"Lỗi từ Brave Search API: Status code {response.status_code}")
            # Fallback to DuckDuckGo if Brave fails
            if DUCKDUCKGO_AVAILABLE:
                if debug: debug.append("Brave Search thất bại, chuyển sang DuckDuckGo")
                return search_duckduckgo(query, count, debug)
            return f"Lỗi: Không thể kết nối đến Brave Search (Mã lỗi: {response.status_code})"
    
    except Exception as e:
        if debug: debug.append(f"Lỗi khi tìm kiếm với Brave: {str(e)}")
        # Fallback to DuckDuckGo if Brave fails
        if DUCKDUCKGO_AVAILABLE:
            if debug: debug.append("Brave Search lỗi, chuyển sang DuckDuckGo")
            return search_duckduckgo(query, count, debug)
        return f"Lỗi khi tìm kiếm: {str(e)}"

def \
    find_relevant_chunks(query, document_content, debug=None):
    """
    Tìm những đoạn liên quan trong nội dung tài liệu bằng phương pháp đơn giản
    dựa trên các từ khóa khi không có vector search
    """
    if not document_content:
        if debug: debug.append("Không có dữ liệu tài liệu để tìm kiếm.")
        return "Không có nội dung tài liệu để tìm kiếm."
    
    try:
        # Phân tích từ khóa trong query
        keywords = extract_keywords(query)
        if debug: debug.append(f"Từ khóa trích xuất: {keywords}")
        
        # Cắt tài liệu thành các đoạn khác nhau để tìm kiếm chính xác hơn
        # Thử cắt theo dấu xuống dòng kép trước, sau đó dấu xuống dòng đơn
        if "\n\n" in document_content:
            paragraphs = document_content.split('\n\n')
            if debug: debug.append(f"Chia tài liệu thành {len(paragraphs)} đoạn theo dấu xuống dòng kép.")
        else:
            paragraphs = document_content.split('\n')
            if debug: debug.append(f"Chia tài liệu thành {len(paragraphs)} đoạn theo dấu xuống dòng đơn.")
        
        # Nếu đoạn quá lớn, chẻ nhỏ hơn
        if len(paragraphs) < 10 and len(document_content) > 5000:
            refined_paragraphs = []
            for para in paragraphs:
                if len(para) > 1000:
                    # Chia thành câu
                    sentences = para.split('. ')
                    # Gom nhóm câu thành đoạn nhỏ hơn
                    for i in range(0, len(sentences), 4):
                        chunk = '. '.join(sentences[i:i+4])
                        if chunk:
                            refined_paragraphs.append(chunk)
                else:
                    refined_paragraphs.append(para)
            paragraphs = refined_paragraphs
            if debug: debug.append(f"Chia lại thành {len(paragraphs)} đoạn nhỏ hơn.")
        
        # Hệ thống điểm số cho từng đoạn
        scored_paragraphs = []
        for para in paragraphs:
            if len(para.strip()) < 20:  # Bỏ qua đoạn quá ngắn
                continue
                
            score = calculate_relevance_score(para, keywords)
            scored_paragraphs.append((para, score))
        
        # Sắp xếp theo điểm giảm dần
        scored_paragraphs.sort(key=lambda x: x[1], reverse=True)
        
        # Nếu có quá nhiều đoạn với điểm số cao, ưu tiên các đoạn ngắn hơn để tránh quá tải context
        if len(scored_paragraphs) > 15:
            # Lọc những đoạn có điểm số cao
            high_scored = [p for p in scored_paragraphs if p[1] > 10]
            
            if len(high_scored) > 10:
                # Chọn những đoạn ngắn hơn trong số các đoạn điểm cao
                high_scored.sort(key=lambda x: len(x[0]))
                top_paragraphs = [p[0] for p in high_scored[:10]]
            else:
                # Nếu ít đoạn điểm cao, lấy hết các đoạn đó
                top_paragraphs = [p[0] for p in high_scored]
        else:
            # Lấy các đoạn có điểm cao nhất, tối đa 8 đoạn
            top_paragraphs = [p[0] for p in scored_paragraphs[:8]]
        
        if not top_paragraphs:
            if debug: debug.append("Không tìm thấy đoạn nào phù hợp.")
            return None
        
        # Kết hợp các đoạn liên quan với điểm số
        result_parts = []
        total_chars = 0
        max_total_chars = 5000  # Giới hạn tổng độ dài để tránh payload quá lớn
        
        for i, para in enumerate(top_paragraphs):
            score = scored_paragraphs[scored_paragraphs.index((para, [s for p, s in scored_paragraphs if p == para][0]))][1]
            para_text = f"[Đoạn {i+1} - Độ liên quan: {score:.1f}]\n{para.strip()}"
            
            # Kiểm tra nếu thêm đoạn này có vượt quá giới hạn không
            if total_chars + len(para_text) > max_total_chars:
                if debug: debug.append(f"Đã đạt giới hạn {max_total_chars} ký tự, dừng thêm đoạn.")
                break
            
            result_parts.append(para_text)
            total_chars += len(para_text)
        
        result = '\n\n'.join(result_parts)
        if debug: debug.append(f"Đã tìm thấy {len(result_parts)} đoạn liên quan (tổng {total_chars} ký tự).")
        
        return result
    
    except Exception as e:
        if debug: debug.append(f"Lỗi khi tìm đoạn liên quan: {str(e)}")
        return None

def extract_keywords(text):
    """Trích xuất từ khóa từ câu hỏi"""
    # Các từ cần bỏ qua
    stopwords = ['là', 'và', 'các', 'của', 'có', 'những', 'cho', 'theo', 'như', 'để', 'không', 'tôi', 'bạn', 'mình', 'gì']
    
    # Chuyển thành chữ thường và tách từ
    words = text.lower().split()
    
    # Lọc ra các từ không nằm trong stopwords và có độ dài > 2
    keywords = [w for w in words if w not in stopwords and len(w) > 2]
    
    return keywords

def calculate_relevance_score(paragraph, keywords):
    """Tính điểm liên quan của đoạn với các từ khóa"""
    paragraph_lower = paragraph.lower()
    
    # Điểm cơ bản
    score = 0
    
    # Tính điểm dựa trên số lần xuất hiện từ khóa
    for keyword in keywords:
        # Từ khóa xuất hiện càng nhiều, điểm càng cao
        count = paragraph_lower.count(keyword)
        score += count * 3
        
        # Từ khóa xuất hiện ở đầu đoạn có trọng số cao hơn
        if paragraph_lower[:50].find(keyword) >= 0:
            score += 5
    
    # Ưu tiên các đoạn có chứa nhiều từ khóa khác nhau
    unique_keywords_found = sum(1 for k in keywords if paragraph_lower.find(k) >= 0)
    score += unique_keywords_found * 10
    
    # Đoạn quá dài hoặc quá ngắn bị trừ điểm
    length = len(paragraph)
    if length < 100:
        score -= 5
    elif length > 2000:
        score -= 10
    
    # Đặc biệt ưu tiên đoạn có từ khóa đặc biệt
    special_keywords = ["học phí", "tuyển sinh", "chuyên ngành", "ngành học", "điểm chuẩn", 
                       "học bổng", "thi", "thời gian", "cơ hội", "việc làm", "nguyễn tất thành", 
                       "đh nguyễn tất thành", "đại học", "tốt nghiệp"]
    
    for kw in special_keywords:
        if kw in paragraph_lower:
            score += 15
    
    return score