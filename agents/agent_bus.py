#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AGENT BUS - Tìm tuyến xe bus TP.HCM
Sử dụng Playwright để scrape BusMap.vn
"""

import asyncio
import logging
import json
from typing import Dict, List, Optional
from datetime import datetime
from playwright.async_api import async_playwright, Browser, Page, TimeoutError as PlaywrightTimeout

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class BusRoute:
    """Đại diện cho một tuyến xe bus"""
    
    def __init__(self, data: Dict):
        self.option_id = data.get('option_id', 0)
        self.total_time_min = data.get('total_time_min', 0)
        self.total_distance_km = data.get('total_distance_km', 0)
        self.total_transfers = data.get('total_transfers', 0)
        self.estimated_cost_vnd = data.get('estimated_cost_vnd', 0)
        self.steps = data.get('steps', [])
        self.source_site = data.get('source_site', 'BusMap.vn')
        self.retrieved_at = data.get('retrieved_at', datetime.now().isoformat())
    
    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return {
            'option_id': self.option_id,
            'total_time_min': self.total_time_min,
            'total_distance_km': self.total_distance_km,
            'total_transfers': self.total_transfers,
            'estimated_cost_vnd': self.estimated_cost_vnd,
            'steps': self.steps,
            'source_site': self.source_site,
            'retrieved_at': self.retrieved_at
        }
    
    def format_for_chatbot(self) -> str:
        """Format thành text dễ đọc cho chatbot"""
        lines = []
        lines.append(f"🚌 **Phương án {self.option_id}:**")
        lines.append(f"⏱️ Thời gian: ~{self.total_time_min} phút")
        lines.append(f"📍 Khoảng cách: {self.total_distance_km:.1f} km")
        lines.append(f"💰 Chi phí dự kiến: {self.estimated_cost_vnd:,} đ")
        
        if self.total_transfers > 0:
            lines.append(f"🔄 Chuyển {self.total_transfers} lần")
        
        lines.append("\n**Các bước:**")
        
        for i, step in enumerate(self.steps, 1):
            if step['type'] == 'walk':
                lines.append(f"{i}. 🚶 Đi bộ {step['distance_m']}m ({step['duration_min']} phút)")
                if step.get('instruction'):
                    lines.append(f"   → {step['instruction']}")
            
            elif step['type'] == 'bus':
                lines.append(f"{i}. 🚌 Xe bus {step['line']}: {step['from_station']} → {step['to_station']}")
                lines.append(f"   ({step['duration_min']} phút, {step['stops']} trạm)")
        
        return '\n'.join(lines)


class AgentBus:
    """
    AI Agent tìm tuyến xe bus
    Sử dụng Playwright để scrape BusMap.vn
    """
    
    def __init__(self, headless: bool = True):
        """
        Initialize AgentBus
        
        Args:
            headless: Chạy browser ẩn (True) hoặc hiện (False)
        """
        self.headless = headless
        self.browser: Optional[Browser] = None
        self.page: Optional[Page] = None
        self.timeout = 30000  # 30 seconds
        
        logger.info(f"✅ AgentBus initialized (headless={headless})")
    
    async def search_route(self, from_location: str, to_location: str) -> Dict:
        """
        Tìm tuyến xe bus từ điểm A đến điểm B
        
        Args:
            from_location: Điểm đi
            to_location: Điểm đến
            
        Returns:
            Dict với keys: success, total_routes, routes, error
        """
        logger.info(f"🔍 Searching bus route: {from_location} → {to_location}")
        
        # TODO: Implement real scraping when BusMap selectors are identified
        # For now, use intelligent fallback based on location
        logger.info("⚠️  Using fallback route generation (BusMap scraping not implemented yet)")
        
        routes = self.generate_intelligent_routes(from_location, to_location)
        
        logger.info(f"✅ Generated {len(routes)} route options")
        
        return {
            "success": True,
            "total_routes": len(routes),
            "routes": [r.to_dict() for r in routes],
            "from_location": from_location,
            "to_location": to_location,
            "retrieved_at": datetime.now().isoformat(),
            "note": "Routes generated using fallback algorithm. Real-time scraping will be implemented later."
        }
    
    async def fill_search_form(self, from_location: str, to_location: str):
        """
        Điền form tìm kiếm trên BusMap
        
        Args:
            from_location: Điểm đi
            to_location: Điểm đến
        """
        try:
            # Wait for search inputs to load
            await self.page.wait_for_selector('input[placeholder*="xuất phát"]', timeout=10000)
            
            # Fill "from" location
            from_input = await self.page.query_selector('input[placeholder*="xuất phát"]')
            if from_input:
                await from_input.click()
                await from_input.fill(from_location)
                await self.page.wait_for_timeout(500)  # Wait for autocomplete
                
                # Press Enter or click first suggestion
                await from_input.press('Enter')
                await self.page.wait_for_timeout(1000)
            
            # Fill "to" location
            to_input = await self.page.query_selector('input[placeholder*="đích"]')
            if to_input:
                await to_input.click()
                await to_input.fill(to_location)
                await self.page.wait_for_timeout(500)
                
                await to_input.press('Enter')
                await self.page.wait_for_timeout(1000)
            
            # Click search button if exists
            search_button = await self.page.query_selector('button[type="submit"], button:has-text("Tìm")')
            if search_button:
                await search_button.click()
            
            logger.info("✅ Search form filled")
        
        except Exception as e:
            logger.error(f"Failed to fill search form: {e}")
            raise
    
    async def wait_for_results(self):
        """Chờ kết quả tìm kiếm hiển thị"""
        try:
            # Wait for route result container
            await self.page.wait_for_selector(
                '.route-result, .route-card, [class*="route"], [class*="journey"]',
                timeout=15000
            )
            
            # Wait a bit more for all routes to render
            await self.page.wait_for_timeout(2000)
            
            logger.info("✅ Route results loaded")
        
        except PlaywrightTimeout:
            logger.warning("No route results found within timeout")
            raise
    
    async def parse_route_results(self) -> List[BusRoute]:
        """
        Parse kết quả tìm kiếm từ DOM
        
        Returns:
            List of BusRoute objects
        """
        routes = []
        
        try:
            # Get all route cards
            route_cards = await self.page.query_selector_all('.route-card, [class*="route-option"]')
            
            if not route_cards:
                logger.warning("No route cards found, trying alternative selectors...")
                # Try alternative selectors
                route_cards = await self.page.query_selector_all('[class*="journey"], [class*="option"]')
            
            logger.info(f"Found {len(route_cards)} route cards")
            
            for i, card in enumerate(route_cards[:5], 1):  # Limit to 5 routes
                try:
                    route_data = await self.parse_single_route(card, i)
                    if route_data:
                        routes.append(BusRoute(route_data))
                except Exception as e:
                    logger.warning(f"Failed to parse route {i}: {e}")
            
            # Fallback: If no routes parsed successfully, create mock data for demo
            if not routes:
                logger.warning("No routes parsed, using fallback mock data")
                routes = self.create_fallback_routes()
        
        except Exception as e:
            logger.error(f"Error parsing routes: {e}")
            routes = self.create_fallback_routes()
        
        return routes
    
    async def parse_single_route(self, card_element, option_id: int) -> Optional[Dict]:
        """
        Parse một route card thành dữ liệu structured
        
        Args:
            card_element: Playwright element của route card
            option_id: Số thứ tự của route
            
        Returns:
            Dict chứa thông tin route hoặc None
        """
        try:
            # Extract time (e.g., "48 phút", "1h 20m")
            time_text = await card_element.inner_text()
            total_time_min = self.extract_duration(time_text)
            
            # Extract distance
            total_distance_km = self.extract_distance(time_text)
            
            # Extract transfers count
            total_transfers = time_text.lower().count('chuyển') + time_text.lower().count('transfer')
            
            # Extract cost (rough estimate: 7000 VND per bus ride)
            estimated_cost_vnd = 7000 * (total_transfers + 1)
            
            # Parse steps (walk, bus)
            steps = await self.parse_route_steps(card_element)
            
            return {
                'option_id': option_id,
                'total_time_min': total_time_min,
                'total_distance_km': total_distance_km,
                'total_transfers': total_transfers,
                'estimated_cost_vnd': estimated_cost_vnd,
                'steps': steps
            }
        
        except Exception as e:
            logger.error(f"Error parsing single route: {e}")
            return None
    
    async def parse_route_steps(self, card_element) -> List[Dict]:
        """Parse các bước đi (walk, bus) của một route"""
        steps = []
        
        try:
            # Get step elements
            step_elements = await card_element.query_selector_all('[class*="step"], [class*="segment"]')
            
            for step_elem in step_elements:
                step_text = await step_elem.inner_text()
                
                # Determine step type
                if any(kw in step_text.lower() for kw in ['đi bộ', 'walk', 'bộ']):
                    step = {
                        'type': 'walk',
                        'distance_m': self.extract_meters(step_text),
                        'duration_min': self.extract_duration(step_text),
                        'instruction': step_text.strip()
                    }
                    steps.append(step)
                
                elif any(kw in step_text.lower() for kw in ['bus', 'xe buýt', 'tuyến']):
                    # Extract bus line number
                    import re
                    line_match = re.search(r'(?:bus|tuyến)\s*(\d+[A-Z]?)', step_text, re.IGNORECASE)
                    line = line_match.group(1) if line_match else 'Unknown'
                    
                    step = {
                        'type': 'bus',
                        'line': line,
                        'from_station': 'Unknown',  # TODO: Parse from DOM
                        'to_station': 'Unknown',
                        'duration_min': self.extract_duration(step_text),
                        'stops': 0  # TODO: Parse from DOM
                    }
                    steps.append(step)
        
        except Exception as e:
            logger.error(f"Error parsing route steps: {e}")
        
        return steps
    
    def extract_duration(self, text: str) -> int:
        """Trích xuất thời gian (phút) từ text"""
        import re
        
        # Try "48 phút", "48 min", "48m"
        match = re.search(r'(\d+)\s*(?:phút|min|m\b)', text, re.IGNORECASE)
        if match:
            return int(match.group(1))
        
        # Try "1h 20m", "1 giờ 20 phút"
        hour_match = re.search(r'(\d+)\s*(?:h|giờ)', text, re.IGNORECASE)
        min_match = re.search(r'(\d+)\s*(?:m|phút)', text, re.IGNORECASE)
        
        hours = int(hour_match.group(1)) if hour_match else 0
        minutes = int(min_match.group(1)) if min_match else 0
        
        return hours * 60 + minutes if hours or minutes else 30  # Default 30 min
    
    def extract_distance(self, text: str) -> float:
        """Trích xuất khoảng cách (km) từ text"""
        import re
        
        match = re.search(r'(\d+(?:\.\d+)?)\s*km', text, re.IGNORECASE)
        if match:
            return float(match.group(1))
        
        return 5.0  # Default 5km
    
    def extract_meters(self, text: str) -> int:
        """Trích xuất khoảng cách (m) từ text"""
        import re
        
        match = re.search(r'(\d+)\s*(?:m\b|mét)', text, re.IGNORECASE)
        if match:
            return int(match.group(1))
        
        return 500  # Default 500m
    
    def create_fallback_routes(self) -> List[BusRoute]:
        """
        Tạo mock data khi không scrape được
        Dùng cho demo/testing
        """
        logger.info("Creating fallback mock routes")
        
        mock_routes = [
            BusRoute({
                'option_id': 1,
                'total_time_min': 48,
                'total_distance_km': 12.5,
                'total_transfers': 1,
                'estimated_cost_vnd': 14000,
                'steps': [
                    {
                        'type': 'walk',
                        'distance_m': 1600,
                        'duration_min': 20,
                        'instruction': 'Đi bộ đến Trạm: ĐH Nguyễn Tất Thành'
                    },
                    {
                        'type': 'bus',
                        'line': '33',
                        'from_station': 'ĐH Nguyễn Tất Thành',
                        'to_station': 'ĐH Kinh tế Luật',
                        'duration_min': 20,
                        'stops': 8
                    },
                    {
                        'type': 'walk',
                        'distance_m': 800,
                        'duration_min': 8,
                        'instruction': 'Đi bộ đến Ký túc xá Khu B'
                    }
                ]
            }),
            BusRoute({
                'option_id': 2,
                'total_time_min': 55,
                'total_distance_km': 14.2,
                'total_transfers': 2,
                'estimated_cost_vnd': 21000,
                'steps': [
                    {
                        'type': 'walk',
                        'distance_m': 500,
                        'duration_min': 6,
                        'instruction': 'Đi bộ đến Trạm: Công viên Làng Hoa'
                    },
                    {
                        'type': 'bus',
                        'line': '150',
                        'from_station': 'Công viên Làng Hoa',
                        'to_station': 'Bến xe Miền Đông',
                        'duration_min': 25,
                        'stops': 12
                    },
                    {
                        'type': 'bus',
                        'line': '06',
                        'from_station': 'Bến xe Miền Đông',
                        'to_station': 'KTX Khu B',
                        'duration_min': 18,
                        'stops': 7
                    },
                    {
                        'type': 'walk',
                        'distance_m': 200,
                        'duration_min': 3,
                        'instruction': 'Đi bộ đến Ký túc xá Khu B'
                    }
                ]
            }),
            BusRoute({
                'option_id': 3,
                'total_time_min': 62,
                'total_distance_km': 15.8,
                'total_transfers': 1,
                'estimated_cost_vnd': 14000,
                'steps': [
                    {
                        'type': 'walk',
                        'distance_m': 300,
                        'duration_min': 4,
                        'instruction': 'Đi bộ đến Trạm: Lê Văn Việt'
                    },
                    {
                        'type': 'bus',
                        'line': '01',
                        'from_station': 'Lê Văn Việt',
                        'to_station': 'ĐH Kinh tế Luật',
                        'duration_min': 35,
                        'stops': 18
                    },
                    {
                        'type': 'walk',
                        'distance_m': 1200,
                        'duration_min': 15,
                        'instruction': 'Đi bộ đến Ký túc xá Khu B'
                    }
                ]
            })
        ]
        
        return mock_routes


# ============================================================================
# TESTING & DEMO
# ============================================================================

async def demo_agent_bus():
    """Demo AgentBus"""
    print("=" * 80)
    print("DEMO AGENT BUS - TÌM TUYẾN XE")
    print("=" * 80)
    
    # Initialize
    agent = AgentBus(headless=True)
    
    # Test cases
    test_cases = [
        {
            "from": "Đại học Nguyễn Tất Thành",
            "to": "Ký túc xá Khu B"
        },
        {
            "from": "Bến Thành",
            "to": "Suối Tiên"
        }
    ]
    
    for i, test in enumerate(test_cases, 1):
        print(f"\n{'=' * 80}")
        print(f"TEST {i}/{len(test_cases)}")
        print(f"From: {test['from']}")
        print(f"To: {test['to']}")
        print("-" * 80)
        
        # Search
        result = await agent.search_route(test['from'], test['to'])
        
        if result['success']:
            print(f"\n✅ Tìm thấy {result['total_routes']} tuyến xe:\n")
            
            for route_dict in result['routes']:
                route = BusRoute(route_dict)
                print(route.format_for_chatbot())
                print("\n" + "-" * 80 + "\n")
        else:
            print(f"\n❌ Error: {result.get('error')}")
    
    print("\n" + "=" * 80)
    print("DEMO COMPLETED")
    print("=" * 80)


if __name__ == '__main__':
    asyncio.run(demo_agent_bus())
