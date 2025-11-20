"""
ALONHADAT DISTRICT ID MAPPING
Discovered: October 29, 2025
Pattern: https://alonhadat.com.vn/nha-dat/cho-thue/phong-tro-nha-tro/ho-chi-minh/{DISTRICT_ID}/{district-slug}.html
"""

# Mapping từ tên quận → (district_id, slug)
# Dựa trên URLs thật từ user
ALONHADAT_DISTRICT_MAPPING = {
    # Quận nội thành
    "quận 1": (132, "quan-1"),
    "q1": (132, "quan-1"),
    "q.1": (132, "quan-1"),
    
    # Quận 2 không có phòng (merged vào Thủ Đức)
    
    "quận 3": (134, "quan-3"),
    "q3": (134, "quan-3"),
    "q.3": (134, "quan-3"),
    
    "quận 4": (135, "quan-4"),
    "q4": (135, "quan-4"),
    "q.4": (135, "quan-4"),
    
    "quận 5": (136, "quan-5"),
    "q5": (136, "quan-5"),
    "q.5": (136, "quan-5"),
    
    "quận 6": (137, "quan-6"),
    "q6": (137, "quan-6"),
    "q.6": (137, "quan-6"),
    
    "quận 7": (138, "quan-7"),
    "q7": (138, "quan-7"),
    "q.7": (138, "quan-7"),
    
    "quận 8": (139, "quan-8"),
    "q8": (139, "quan-8"),
    "q.8": (139, "quan-8"),
    
    # Quận 9 không có phòng (merged vào Thủ Đức)
    
    "quận 10": (141, "quan-10"),
    "q10": (141, "quan-10"),
    "q.10": (141, "quan-10"),
    
    "quận 11": (142, "quan-11"),
    "q11": (142, "quan-11"),
    "q.11": (142, "quan-11"),
    
    "quận 12": (143, "quan-12"),
    "q12": (143, "quan-12"),
    "q.12": (143, "quan-12"),
    
    # Quận ngoại thành
    "quận bình tân": (144, "quan-binh-tan"),
    "bình tân": (144, "quan-binh-tan"),
    "binh tan": (144, "quan-binh-tan"),
    
    "quận bình thạnh": (145, "quan-binh-thanh"),
    "bình thạnh": (145, "quan-binh-thanh"),
    "binh thanh": (145, "quan-binh-thanh"),
    
    "quận gò vấp": (146, "quan-go-vap"),
    "gò vấp": (146, "quan-go-vap"),
    "go vap": (146, "quan-go-vap"),
    
    "quận phú nhuận": (147, "quan-phu-nhuan"),
    "phú nhuận": (147, "quan-phu-nhuan"),
    "phu nhuan": (147, "quan-phu-nhuan"),
    
    "quận tân bình": (148, "quan-tan-binh"),
    "tân bình": (148, "quan-tan-binh"),
    "tan binh": (148, "quan-tan-binh"),
    
    "quận tân phú": (149, "quan-tan-phu"),
    "tân phú": (149, "quan-tan-phu"),
    "tan phu": (149, "quan-tan-phu"),
    
    # Thành phố Thủ Đức (merged từ Q2, Q9, Thủ Đức cũ)
    "thành phố thủ đức": (150, "thanh-pho-thu-duc"),
    "thủ đức": (150, "thanh-pho-thu-duc"),
    "thu duc": (150, "thanh-pho-thu-duc"),
    "tp thủ đức": (150, "thanh-pho-thu-duc"),
    "quận 2": (150, "thanh-pho-thu-duc"),  # Redirect Q2 → Thủ Đức
    "q2": (150, "thanh-pho-thu-duc"),
    "quận 9": (150, "thanh-pho-thu-duc"),  # Redirect Q9 → Thủ Đức
    "q9": (150, "thanh-pho-thu-duc"),
    
    # Huyện (có thể thêm sau nếu cần)
    # "huyện bình chánh": (XXX, "huyen-binh-chanh"),
    # "huyện nhà bè": (XXX, "huyen-nha-be"),
    # "huyện củ chi": (XXX, "huyen-cu-chi"),
    # "huyện hóc môn": (XXX, "huyen-hoc-mon"),
    # "huyện cần giờ": (XXX, "huyen-can-gio"),
}


def get_alonhadat_url(district: str) -> str:
    """
    Tạo URL Alonhadat dựa trên tên quận
    
    Args:
        district: Tên quận (VD: "Quận 1", "Q1", "Bình Thạnh")
    
    Returns:
        URL đầy đủ cho trang tìm kiếm
    
    Examples:
        >>> get_alonhadat_url("Quận 1")
        'https://alonhadat.com.vn/nha-dat/cho-thue/phong-tro-nha-tro/ho-chi-minh/132/quan-1.html'
        
        >>> get_alonhadat_url("Bình Thạnh")
        'https://alonhadat.com.vn/nha-dat/cho-thue/phong-tro-nha-tro/ho-chi-minh/145/quan-binh-thanh.html'
    """
    base_url = "https://alonhadat.com.vn/nha-dat/cho-thue/phong-tro-nha-tro/ho-chi-minh"
    
    if not district:
        # Default: Quận 1 (most active)
        return f"{base_url}/132/quan-1.html"
    
    # Normalize input
    district_normalized = district.lower().strip()
    
    # Remove common prefixes
    district_normalized = district_normalized.replace("quận ", "")
    district_normalized = district_normalized.replace("q.", "q")
    
    # Lookup in mapping
    if district_normalized in ALONHADAT_DISTRICT_MAPPING:
        district_id, slug = ALONHADAT_DISTRICT_MAPPING[district_normalized]
        return f"{base_url}/{district_id}/{slug}.html"
    
    # Fallback: try with "quận" prefix
    with_prefix = f"quận {district_normalized}"
    if with_prefix in ALONHADAT_DISTRICT_MAPPING:
        district_id, slug = ALONHADAT_DISTRICT_MAPPING[with_prefix]
        return f"{base_url}/{district_id}/{slug}.html"
    
    # Last resort: Quận 1
    print(f"⚠️ Không tìm thấy mapping cho '{district}', dùng Quận 1")
    return f"{base_url}/132/quan-1.html"


if __name__ == "__main__":
    # Test cases
    test_districts = [
        "Quận 1",
        "Q1",
        "quận 3",
        "Bình Thạnh",
        "binh thanh",
        "Thủ Đức",
        "Quận 2",  # Should redirect to Thủ Đức
        "Tân Bình",
        "Q12",
    ]
    
    print("🧪 TEST ALONHADAT URL MAPPING")
    print("="*80)
    
    for district in test_districts:
        url = get_alonhadat_url(district)
        print(f"✅ {district:20s} → {url}")
    
    print("\n📊 STATISTICS:")
    print(f"   Total districts mapped: {len(set(ALONHADAT_DISTRICT_MAPPING.values()))}")
    print(f"   Total aliases: {len(ALONHADAT_DISTRICT_MAPPING)}")
