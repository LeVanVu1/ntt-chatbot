import re

def digit_to_word(digit):
    """
    Chuyển đổi chữ số thành từ tiếng Việt
    """
    digit_map = {
        '0': 'không',
        '1': 'một',
        '2': 'hai',
        '3': 'ba',
        '4': 'bốn',
        '5': 'năm',
        '6': 'sáu',
        '7': 'bảy',
        '8': 'tám',
        '9': 'chín',
    }
    return digit_map.get(digit, digit)

def format_code_for_speaking(code_str):
    """
    Chuyển đổi chuỗi số thành chuỗi từ đọc từng chữ số
    VD: "7480201" -> "bảy bốn tám không hai không một"
    """
    if not code_str:
        return ""
    return ' '.join(digit_to_word(digit) for digit in str(code_str))

def format_number_for_speaking(number_str):
    """
    Định dạng số để đọc tự nhiên hơn
    VD: 140.613.000 -> "một trăm bốn mươi triệu sáu trăm mười ba nghìn"
    """
    # Đảm bảo number_str là chuỗi
    number_str = str(number_str)
    
    # Loại bỏ dấu chấm và khoảng trắng
    clean_number = number_str.replace('.', '').replace(' ', '')
    
    # Kiểm tra nếu không phải số
    if not clean_number.isdigit():
        return number_str
    
    # Nếu là mã ngành hoặc số nhỏ hơn 100, đọc từng số
    if len(clean_number) == 7 or len(clean_number) < 3:
        return format_code_for_speaking(clean_number)
    
    # Chuyển đổi các số lớn hơn
    number = int(clean_number)
    
    # Xử lý số tỷ
    if number >= 1000000000:
        billions = number // 1000000000
        remainder = number % 1000000000
        result = number_to_vietnamese_words(billions) + " tỷ"
        if remainder > 0:
            result += " " + format_number_for_speaking(str(remainder))
        return result
    
    # Xử lý số triệu
    elif number >= 1000000:
        millions = number // 1000000
        remainder = number % 1000000
        result = number_to_vietnamese_words(millions) + " triệu"
        if remainder > 0:
            result += " " + format_number_for_speaking(str(remainder))
        return result
    
    # Xử lý số nghìn
    elif number >= 1000:
        thousands = number // 1000
        remainder = number % 1000
        result = number_to_vietnamese_words(thousands) + " nghìn"
        if remainder > 0:
            result += " " + format_number_for_speaking(str(remainder))
        return result
    
    # Xử lý số dưới nghìn
    else:
        return number_to_vietnamese_words(number)

def number_to_vietnamese_words(number):
    """
    Chuyển đổi số thành từ tiếng Việt (dưới 1000)
    """
    # Số dưới 10
    if number < 10:
        return digit_to_word(str(number))
    
    # Số từ 10-99
    elif number < 100:
        tens = number // 10
        units = number % 10
        
        # Xử lý hàng chục
        if tens == 1:
            result = "mười"
        else:
            result = digit_to_word(str(tens)) + " mươi"
        
        # Xử lý hàng đơn vị
        if units == 1:
            result += " mốt" if tens > 1 else " một"
        elif units == 5:
            result += " lăm" if tens > 1 else " năm"
        elif units > 0:
            result += " " + digit_to_word(str(units))
            
        return result
    
    # Số từ 100-999
    else:
        hundreds = number // 100
        remainder = number % 100
        
        result = digit_to_word(str(hundreds)) + " trăm"
        
        if remainder > 0:
            tens = remainder // 10
            units = remainder % 10
            
            if tens == 0:
                # x01-x09
                result += " lẻ " + digit_to_word(str(units))
            else:
                if tens == 1:
                    # x10-x19
                    result += " mười"
                    if units == 5:
                        result += " lăm"
                    elif units > 1:
                        result += " " + digit_to_word(str(units))
                else:
                    # x20-x99
                    result += " " + digit_to_word(str(tens)) + " mươi"
                    if units == 1:
                        result += " mốt"
                    elif units == 5:
                        result += " lăm"
                    elif units > 0:
                        result += " " + digit_to_word(str(units))
        
        return result

def format_training_period(time_str):
    """
    Xử lý chuỗi thời gian đào tạo để đọc tự nhiên
    Ví dụ:
    - '3.5 năm' -> 'ba năm rưỡi'
    - '3 - 3.5 năm' -> 'từ ba năm đến ba năm rưỡi'
    """
    # Xử lý khoảng (range)
    if ' - ' in time_str or '-' in time_str:
        parts = re.split(r'\s*-\s*', time_str.strip())
        if len(parts) == 2:
            start, end = parts
            # Loại bỏ 'năm' từ phần đầu nếu có
            if 'năm' in start:
                start = start.replace('năm', '').strip()
            end_with_unit = end
            # Đảm bảo chỉ giữ 'năm' ở cuối
            if 'năm' not in end_with_unit:
                end_with_unit += ' năm'
            
            return f"từ {format_decimal_years(start)} đến {format_decimal_years(end_with_unit)}"
    
    # Xử lý giá trị đơn
    return format_decimal_years(time_str)

def format_decimal_years(year_str):
    """
    Chuyển đổi số năm có dấu thập phân sang dạng đọc tự nhiên
    Ví dụ: '3.5 năm' -> 'ba năm rưỡi'
    """
    year_str = year_str.strip()
    # Tách số và đơn vị
    number_part = re.search(r'([\d\.]+)', year_str)
    unit_part = 'năm' if 'năm' in year_str else ''
    
    if number_part:
        number = number_part.group(1)
        
        # Xử lý số thập phân
        if '.' in number:
            whole, decimal = number.split('.')
            if decimal == '5':
                if whole == '1':
                    return f"một năm rưỡi"
                elif whole == '0':
                    return f"nửa năm"
                else:
                    whole_in_words = number_to_vietnamese_words(int(whole))
                    return f"{whole_in_words} {unit_part} rưỡi"
            else:
                whole_in_words = number_to_vietnamese_words(int(whole))
                decimal_in_words = format_code_for_speaking(decimal)
                return f"{whole_in_words} phẩy {decimal_in_words} {unit_part}"
        else:
            # Số nguyên
            number_in_words = number_to_vietnamese_words(int(number))
            return f"{number_in_words} {unit_part}"
    
    return year_str

def format_subject_group(group_str):
    """
    Xử lý chuỗi tổ hợp xét tuyển để đọc tự nhiên
    Ví dụ: 'A00, C00, D01, D10' -> 'khối A không không, khối C không không, khối D không một, khối D một không'
    """
    if not group_str:
        return ""
    
    # Làm sạch chuỗi
    group_str = group_str.strip().replace(' ', '')
    
    # Tách các tổ hợp
    groups = re.split(r',|;', group_str)
    
    formatted_groups = []
    for group in groups:
        group = group.strip()
        if re.match(r'^[A-D]\d{2}$', group):  # Đảm bảo đúng định dạng khối thi
            letter = group[0]
            numbers = group[1:3]
            
            # Đọc khối
            block = f"khối {letter.upper()}"
            
            # Đọc số
            if numbers == '00':
                number_reading = "không không"
            elif numbers[0] == '0':
                number_reading = f"không {digit_to_word(numbers[1])}"
            else:
                number_reading = f"{digit_to_word(numbers[0])} {digit_to_word(numbers[1])}"
                
            formatted_groups.append(f"{block} {number_reading}")
        else:
            formatted_groups.append(group)  # Giữ nguyên nếu không đúng định dạng
    
    # Nối các tổ hợp với dấu phẩy và từ "và" trước phần tử cuối
    if len(formatted_groups) == 1:
        return formatted_groups[0]
    elif len(formatted_groups) == 2:
        return f"{formatted_groups[0]} và {formatted_groups[1]}"
    else:
        return ", ".join(formatted_groups[:-1]) + f", và {formatted_groups[-1]}"

def remove_emojis(text):
    """Loại bỏ emoji từ văn bản"""
    emoji_pattern = re.compile("["
                               u"\U0001F600-\U0001F64F"  # emoticons
                               u"\U0001F300-\U0001F5FF"  # symbols & pictographs
                               u"\U0001F680-\U0001F6FF"  # transport & map symbols
                               u"\U0001F700-\U0001F77F"  # alchemical symbols
                               u"\U0001F780-\U0001F7FF"  # Geometric Shapes
                               u"\U0001F800-\U0001F8FF"  # Supplemental Arrows-C
                               u"\U0001F900-\U0001F9FF"  # Supplemental Symbols and Pictographs
                               u"\U0001FA00-\U0001FA6F"  # Chess Symbols
                               u"\U0001FA70-\U0001FAFF"  # Symbols and Pictographs Extended-A
                               u"\U00002702-\U000027B0"  # Dingbats
                               u"\U000024C2-\U0001F251" 
                               "]+", flags=re.UNICODE)
    return emoji_pattern.sub(r'', text)

def normalize_vietnamese_text(text):
    """Chuẩn hóa văn bản tiếng Việt (chuẩn hóa khoảng trắng, dấu câu)"""
    # Chuẩn hóa khoảng trắng
    text = re.sub(r'\s+', ' ', text)
    
    # Chuẩn hóa dấu câu (thêm khoảng trắng sau dấu chấm, phẩy, chấm hỏi, chấm than)
    text = re.sub(r'([.,!?])(\S)', r'\1 \2', text)
    
    # Loại bỏ khoảng trắng thừa ở đầu và cuối
    text = text.strip()
    
    # Đảm bảo chữ cái đầu tiên của câu được viết hoa
    sentences = re.split(r'([.!?]\s)', text)
    for i in range(0, len(sentences), 2):
        if i < len(sentences) and sentences[i]:
            sentences[i] = sentences[i][0].upper() + sentences[i][1:]
    
    return ''.join(sentences)

def process_vietnamese_only(text):
    """Đảm bảo chỉ có tiếng Việt trong câu trả lời, loại bỏ các ký tự tiếng Trung"""
    # Kiểm tra có ký tự tiếng Trung không (dựa trên khoảng Unicode chuẩn hơn)
    chinese_pattern = re.compile(r'[\u4e00-\u9fff\u3400-\u4dbf\U00020000-\U0002a6df\U0002a700-\U0002ebef]')
    has_chinese = chinese_pattern.search(text)
    
    # Bộ lọc cơ bản để giữ lại các ký tự tiếng Việt và các ký tự phổ biến khác
    result = ""
    for char in text:
        # Giữ lại các ký tự Latin (bao gồm tiếng Việt), số, dấu câu và khoảng trắng
        if ord(char) < 0x4E00 or ord(char) > 0x9FFF:  # Loại bỏ hầu hết các ký tự tiếng Trung
            result += char
    
    # Thêm thông báo nếu có ký tự tiếng Trung bị loại bỏ
    if has_chinese:
        result = "LƯU Ý: Phản hồi gốc có chứa ký tự không phải tiếng Việt đã được lọc bỏ.\n\n" + result
    
    return result

def extract_plain_text_from_markdown(markdown_text):
    """
    Trích xuất văn bản thuần túy từ Markdown, bỏ qua định dạng, code và bảng
    """
    if not markdown_text:
        return ""
    
    # Tách văn bản thành các dòng
    lines = markdown_text.split('\n')
    
    result_lines = []
    in_code_block = False
    in_table = False
    
    for line in lines:
        # Bỏ qua các khối code
        if line.strip().startswith('```'):
            in_code_block = not in_code_block
            continue
        
        if in_code_block:
            continue
        
        # Bỏ qua các bảng
        if line.strip().startswith('|') and '|' in line[1:]:
            in_table = True
            continue
        
        if in_table and not line.strip().startswith('|'):
            in_table = False
        
        if in_table:
            continue
        
        # Loại bỏ các ký hiệu Markdown
        clean_line = line
        
        # Loại bỏ các heading
        if re.match(r'^#+\s+', clean_line):
            clean_line = re.sub(r'^#+\s+', '', clean_line)
        
        # Loại bỏ inline code
        clean_line = re.sub(r'`([^`]+)`', r'\1', clean_line)
        
        # Loại bỏ bold và italic
        clean_line = re.sub(r'\*\*(.*?)\*\*', r'\1', clean_line)
        clean_line = re.sub(r'\*(.*?)\*', r'\1', clean_line)
        clean_line = re.sub(r'__(.*?)__', r'\1', clean_line)
        clean_line = re.sub(r'_(.*?)_', r'\1', clean_line)
        
        # Loại bỏ strikethrough
        clean_line = re.sub(r'~~(.*?)~~', r'\1', clean_line)
        
        # Loại bỏ list markers
        clean_line = re.sub(r'^\s*[\*\-\+]\s+', '', clean_line)
        clean_line = re.sub(r'^\s*\d+\.\s+', '', clean_line)
        
        # Loại bỏ blockquotes
        clean_line = re.sub(r'^\s*>\s+', '', clean_line)
        
        # Loại bỏ links
        clean_line = re.sub(r'\[(.*?)\]\(.*?\)', r'\1', clean_line)
        
        # Loại bỏ images
        clean_line = re.sub(r'!\[(.*?)\]\(.*?\)', r'\1', clean_line)
        
        # Thêm dòng đã làm sạch nếu không rỗng
        if clean_line.strip():
            result_lines.append(clean_line.strip())
    
    # Nối các dòng bằng dấu cách
    return ' '.join(result_lines)

def clean_response_for_voice(text):
    """Làm sạch văn bản để đọc tốt hơn bằng TTS - phiên bản nâng cao"""
    # Nếu văn bản có phần tóm tắt chuyên biệt cho TTS, sử dụng phần đó
    tts_summary_match = re.search(r'Tóm tắt thông tin dạng văn bản:(.*?)(?=\n\n|$)', text, re.DOTALL)
    if tts_summary_match:
        return tts_summary_match.group(1).strip()
    
    # Trích xuất văn bản thuần túy từ Markdown
    plain_text = extract_plain_text_from_markdown(text)
    
    # Xử lý các ký tự đặc biệt trong học thuật
    academic_replacements = {
        "≤": " nhỏ hơn hoặc bằng ",
        "≥": " lớn hơn hoặc bằng ",
        "≠": " khác ",
        "≈": " xấp xỉ ",
        "∑": " tổng ",
        "∏": " tích ",
        "∫": " tích phân ",
        "∆": " delta ",
        "√": " căn bậc hai ",
        "∞": " vô cùng ",
        "π": " pi ",
        "θ": " theta ",
        "α": " alpha ",
        "β": " beta ",
        "γ": " gamma ",
        "λ": " lambda ",
        "τ": " tau ",
        "σ": " sigma ",
        "μ": " mu ",
        "ω": " omega "
    }
    
    for char, replacement in academic_replacements.items():
        plain_text = plain_text.replace(char, replacement)
    
    # Xử lý các ký hiệu liên quan đến học thuật đặc thù của Nguyễn Tất Thành
    ntt_replacements = {
        "NTT": "Nguyễn Tất Thành",
        "ĐH": "Đại học",
        "CĐ": "Cao đẳng",
        "THPT": "Trung học phổ thông",
        "KTX": "Ký túc xá",
        "SV": "Sinh viên",
        "GV": "Giảng viên",
        "ĐGD": "Đánh giá giảng dạy"
    }
    
    for abbr, full in ntt_replacements.items():
        plain_text = re.sub(r'\b' + abbr + r'\b', full, plain_text)
    
    # Đổi các ký tự toán học thành từ có thể đọc được
    plain_text = plain_text.replace('+', ' cộng ')
    plain_text = plain_text.replace('-', ' trừ ')
    plain_text = plain_text.replace('*', ' nhân ')
    plain_text = plain_text.replace('/', ' chia ')
    plain_text = plain_text.replace('=', ' bằng ')
    plain_text = plain_text.replace('%', ' phần trăm ')
    plain_text = plain_text.replace('&', ' và ')
    plain_text = plain_text.replace('@', ' a còng ')
    plain_text = plain_text.replace('$', ' đô la ')
    plain_text = plain_text.replace('^', ' mũ ')
  
    
    # Chuyển đổi URL thành mô tả ngắn
    plain_text = re.sub(r'https?://\S+', 'đường dẫn website', plain_text)
    
    # Xử lý mã ngành
    plain_text = re.sub(r'mã ngành (\d{7})', 
                    lambda m: f"mã ngành {format_code_for_speaking(m.group(1))}", 
                    plain_text)
    plain_text = re.sub(r'mã (\d{7})', 
                    lambda m: f"mã {format_code_for_speaking(m.group(1))}", 
                    plain_text)
    
    # Xử lý thời gian đào tạo
    plain_text = re.sub(r'(\d+[\.\-\d]*\s*năm)', 
                    lambda m: format_training_period(m.group(1)), 
                    plain_text)
    plain_text = re.sub(r'thời gian đào tạo (\d+[\.\-\d]*\s*năm)', 
                    lambda m: f"thời gian đào tạo {format_training_period(m.group(1))}", 
                    plain_text)
    
    # Xử lý tổ hợp môn
    plain_text = re.sub(r'tổ hợp xét tuyển ([A-D][\d]{2}(?:,\s*[A-D][\d]{2})*)', 
                    lambda m: f"tổ hợp xét tuyển {format_subject_group(m.group(1))}", 
                    plain_text, flags=re.IGNORECASE)
    plain_text = re.sub(r'khối thi ([A-D][\d]{2}(?:,\s*[A-D][\d]{2})*)', 
                    lambda m: f"khối thi {format_subject_group(m.group(1))}", 
                    plain_text, flags=re.IGNORECASE)
    plain_text = re.sub(r'khối ([A-D][\d]{2}(?:,\s*[A-D][\d]{2})*)', 
                    lambda m: f"khối {format_subject_group(m.group(1))}", 
                    plain_text, flags=re.IGNORECASE)
    
    # Xử lý số tiền
    plain_text = re.sub(r'(\d[\d\.]+) VNĐ', 
                    lambda m: f"{format_number_for_speaking(m.group(1))} đồng", 
                    plain_text)
    plain_text = re.sub(r'(\d[\d\.]+) đồng', 
                    lambda m: f"{format_number_for_speaking(m.group(1))} đồng", 
                    plain_text)
    
    # Xử lý các con số lớn khác
    plain_text = re.sub(r'\b\d{5,}\b|\b\d{1,3}\.\d{3,}\b', 
                    lambda m: format_number_for_speaking(m.group(0)), 
                    plain_text)
    
    # Chuẩn hóa khoảng trắng
    plain_text = re.sub(r'\s+', ' ', plain_text)
    
    return plain_text.strip()

def format_text_for_tts(markdown_text):
    """
    Xử lý văn bản Markdown để tối ưu cho TTS
    """
    if not markdown_text:
        return ""
    
    # Kiểm tra nếu văn bản có phần tóm tắt cho TTS
    if "Tóm tắt thông tin dạng văn bản:" in markdown_text:
        # Chỉ lấy phần tóm tắt để đọc
        parts = markdown_text.split("Tóm tắt thông tin dạng văn bản:")
        if len(parts) > 1:
            summary_text = parts[1].strip()
            
            # Xử lý mã ngành
            summary_text = re.sub(r'mã ngành (\d{7})', 
                                lambda m: f"mã ngành {format_code_for_speaking(m.group(1))}", 
                                summary_text)
            summary_text = re.sub(r'mã (\d{7})', 
                                lambda m: f"mã {format_code_for_speaking(m.group(1))}", 
                                summary_text)
            
            # Xử lý thời gian đào tạo
            summary_text = re.sub(r'(\d+[\.\-\d]*\s*năm)', 
                                lambda m: format_training_period(m.group(1)), 
                                summary_text)
            summary_text = re.sub(r'thời gian đào tạo (\d+[\.\-\d]*\s*năm)', 
                                lambda m: f"thời gian đào tạo {format_training_period(m.group(1))}", 
                                summary_text)
            
            # Xử lý tổ hợp môn
            summary_text = re.sub(r'tổ hợp xét tuyển ([A-D][\d]{2}(?:,\s*[A-D][\d]{2})*)', 
                                lambda m: f"tổ hợp xét tuyển {format_subject_group(m.group(1))}", 
                                summary_text, flags=re.IGNORECASE)
            summary_text = re.sub(r'khối thi ([A-D][\d]{2}(?:,\s*[A-D][\d]{2})*)', 
                                lambda m: f"khối thi {format_subject_group(m.group(1))}", 
                                summary_text, flags=re.IGNORECASE)
            
            # Xử lý số tiền
            summary_text = re.sub(r'(\d[\d\.]+) VNĐ', 
                                lambda m: f"{format_number_for_speaking(m.group(1))} đồng", 
                                summary_text)
            summary_text = re.sub(r'(\d[\d\.]+) đồng', 
                                lambda m: f"{format_number_for_speaking(m.group(1))} đồng", 
                                summary_text)
            
            # Xử lý các con số lớn khác
            summary_text = re.sub(r'\b\d{5,}\b|\b\d{1,3}\.\d{3,}\b', 
                                lambda m: format_number_for_speaking(m.group(0)), 
                                summary_text)
            
            return summary_text
    
    # Nếu không có phần tóm tắt riêng cho TTS, xử lý toàn bộ nội dung
    return clean_response_for_voice(markdown_text)

def prepare_text_for_tts(text):
    """Chuẩn bị văn bản để đọc bởi TTS"""
    # Áp dụng các hàm xử lý theo thứ tự tối ưu
    text = remove_emojis(text)
    text = format_text_for_tts(text)
    text = process_vietnamese_only(text)
    text = normalize_vietnamese_text(text)
    
    return text