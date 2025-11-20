"""
Analytics tracking for user events and chatbot usage
Stores events to JSON file for later analysis
"""

import json
import os
from datetime import datetime
from pathlib import Path
from collections import Counter
from typing import Dict, List, Any, Optional

# Analytics data file
ANALYTICS_DIR = Path("data")
ANALYTICS_FILE = ANALYTICS_DIR / "analytics.json"

# Ensure data directory exists
ANALYTICS_DIR.mkdir(exist_ok=True)


def track_event(event_type: str, properties: Optional[Dict[str, Any]] = None, session_id: Optional[str] = None):
    """
    Track user events for analytics
    
    Event types:
        - chat_message: User sent a message
        - rental_search: User searched for rentals
        - rag_query: User asked about university
        - intent_detected: Detected user intent
        - tts_used: Text-to-speech used
        - error_occurred: Error happened
        - cache_hit: Response served from cache
        - cache_miss: Response generated fresh
    
    Args:
        event_type (str): Type of event
        properties (dict): Additional event properties
        session_id (str): User session identifier
    
    Example:
        >>> track_event('rental_search', {
        ...     'district': 'Quận 5',
        ...     'price_range': '2-3 triệu',
        ...     'results_count': 5
        ... })
    """
    event = {
        "timestamp": datetime.now().isoformat(),
        "event_type": event_type,
        "properties": properties or {},
        "session_id": session_id
    }
    
    try:
        # Load existing events
        events = []
        if ANALYTICS_FILE.exists():
            with open(ANALYTICS_FILE, 'r', encoding='utf-8') as f:
                try:
                    events = json.load(f)
                    if not isinstance(events, list):
                        events = []
                except json.JSONDecodeError:
                    events = []
        
        # Append new event
        events.append(event)
        
        # Save back to file
        with open(ANALYTICS_FILE, 'w', encoding='utf-8') as f:
            json.dump(events, f, ensure_ascii=False, indent=2)
        
    except Exception as e:
        print(f"❌ Error tracking event: {e}")


def get_events(days: int = 7, event_type: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Get events from last N days
    
    Args:
        days (int): Number of days to look back
        event_type (str): Filter by event type (optional)
    
    Returns:
        list: List of events
    """
    if not ANALYTICS_FILE.exists():
        return []
    
    try:
        with open(ANALYTICS_FILE, 'r', encoding='utf-8') as f:
            events = json.load(f)
        
        # Filter by date
        from datetime import datetime, timedelta
        cutoff = datetime.now() - timedelta(days=days)
        
        recent = [
            e for e in events 
            if datetime.fromisoformat(e['timestamp']) > cutoff
        ]
        
        # Filter by event type if specified
        if event_type:
            recent = [e for e in recent if e['event_type'] == event_type]
        
        return recent
    
    except Exception as e:
        print(f"❌ Error reading events: {e}")
        return []


def get_analytics_summary(days: int = 7) -> Dict[str, Any]:
    """
    Generate analytics summary for dashboard
    
    Args:
        days (int): Number of days to analyze
    
    Returns:
        dict: Analytics summary with metrics
    
    Example:
        >>> summary = get_analytics_summary(days=7)
        >>> print(summary['total_messages'])
        245
    """
    events = get_events(days=days)
    
    if not events:
        return {
            'period': f"Last {days} days",
            'total_events': 0,
            'total_messages': 0,
            'rental_searches': 0,
            'rag_queries': 0,
            'tts_usage': 0,
            'unique_sessions': 0,
            'popular_districts': [],
            'errors': 0,
            'cache_hit_rate': 0
        }
    
    # Count events by type
    event_counts = Counter(e['event_type'] for e in events)
    
    # Unique sessions
    unique_sessions = len(set(e.get('session_id') for e in events if e.get('session_id')))
    
    # Popular districts from rental searches
    rental_events = [e for e in events if e['event_type'] == 'rental_search']
    districts = [
        e['properties'].get('district') 
        for e in rental_events 
        if e['properties'].get('district')
    ]
    popular_districts = Counter(districts).most_common(5)
    
    # Cache hit rate
    cache_hits = event_counts.get('cache_hit', 0)
    cache_misses = event_counts.get('cache_miss', 0)
    total_cache_requests = cache_hits + cache_misses
    cache_hit_rate = (cache_hits / total_cache_requests * 100) if total_cache_requests > 0 else 0
    
    # Average messages per session
    avg_messages_per_session = event_counts.get('chat_message', 0) / unique_sessions if unique_sessions > 0 else 0
    
    summary = {
        'period': f"Last {days} days",
        'total_events': len(events),
        'total_messages': event_counts.get('chat_message', 0),
        'rental_searches': event_counts.get('rental_search', 0),
        'rag_queries': event_counts.get('rag_query', 0),
        'tts_usage': event_counts.get('tts_used', 0),
        'unique_sessions': unique_sessions,
        'avg_messages_per_session': round(avg_messages_per_session, 2),
        'popular_districts': [
            {'district': d, 'count': c} for d, c in popular_districts
        ],
        'errors': event_counts.get('error_occurred', 0),
        'cache_hit_rate': round(cache_hit_rate, 2),
        'event_breakdown': dict(event_counts)
    }
    
    return summary


def print_analytics_report(days: int = 7):
    """
    Print formatted analytics report to console
    
    Args:
        days (int): Number of days to report
    """
    summary = get_analytics_summary(days=days)
    
    print("\n" + "="*60)
    print(f"📊 ANALYTICS REPORT - {summary['period']}")
    print("="*60)
    
    print(f"\n📈 OVERVIEW:")
    print(f"  • Total Events:          {summary['total_events']:,}")
    print(f"  • Total Messages:        {summary['total_messages']:,}")
    print(f"  • Unique Sessions:       {summary['unique_sessions']:,}")
    print(f"  • Avg Messages/Session:  {summary['avg_messages_per_session']}")
    
    print(f"\n🏠 RENTAL SEARCHES:")
    print(f"  • Total Searches:        {summary['rental_searches']:,}")
    print(f"  • Top Districts:")
    for item in summary['popular_districts']:
        print(f"    - {item['district']}: {item['count']} searches")
    
    print(f"\n🎓 RAG QUERIES:")
    print(f"  • University Questions:  {summary['rag_queries']:,}")
    
    print(f"\n🔊 TEXT-TO-SPEECH:")
    print(f"  • TTS Usage:             {summary['tts_usage']:,}")
    
    print(f"\n⚡ PERFORMANCE:")
    print(f"  • Cache Hit Rate:        {summary['cache_hit_rate']}%")
    
    print(f"\n❌ ERRORS:")
    print(f"  • Error Count:           {summary['errors']:,}")
    
    print("\n" + "="*60 + "\n")


def export_analytics_csv(days: int = 7, output_file: str = "analytics_export.csv"):
    """
    Export analytics to CSV file
    
    Args:
        days (int): Number of days to export
        output_file (str): Output CSV filename
    """
    events = get_events(days=days)
    
    if not events:
        print(f"⚠️  No events found for last {days} days")
        return
    
    try:
        import csv
        
        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            
            # Header
            writer.writerow(['Timestamp', 'Event Type', 'Session ID', 'Properties'])
            
            # Data
            for event in events:
                writer.writerow([
                    event['timestamp'],
                    event['event_type'],
                    event.get('session_id', ''),
                    json.dumps(event.get('properties', {}), ensure_ascii=False)
                ])
        
        print(f"✅ Exported {len(events)} events to {output_file}")
    
    except Exception as e:
        print(f"❌ Error exporting to CSV: {e}")


# Command-line interface
if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1:
        command = sys.argv[1]
        
        if command == "report":
            days = int(sys.argv[2]) if len(sys.argv) > 2 else 7
            print_analytics_report(days=days)
        
        elif command == "export":
            days = int(sys.argv[2]) if len(sys.argv) > 2 else 7
            output = sys.argv[3] if len(sys.argv) > 3 else "analytics_export.csv"
            export_analytics_csv(days=days, output_file=output)
        
        elif command == "test":
            # Test tracking
            track_event('chat_message', {'message_length': 50}, session_id='test-123')
            track_event('rental_search', {'district': 'Quận 5', 'results': 5}, session_id='test-123')
            track_event('tts_used', {}, session_id='test-123')
            print("✅ Test events tracked")
            print_analytics_report(days=1)
        
        else:
            print(f"❌ Unknown command: {command}")
            print("\nUsage:")
            print("  python utils/analytics.py report [days]")
            print("  python utils/analytics.py export [days] [output.csv]")
            print("  python utils/analytics.py test")
    
    else:
        # Default: show 7-day report
        print_analytics_report(days=7)
