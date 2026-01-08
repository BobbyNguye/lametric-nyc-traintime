from flask import Flask, jsonify
from nyct_gtfs import NYCTFeed
from datetime import datetime, timezone
from collections import defaultdict

app = Flask(__name__)

FULTON_STOP_IDS = [
    "A38",   # A/C trains
    "J27",   # J/Z trains  
    "229",   # 2/3 trains
    "418",   # 4/5 trains
]

# Define the order we want lines to appear (no Z train)
LINE_ORDER = ["A", "C", "J", "2", "3", "4", "5"]

# LaMetric icon IDs for each train line and direction
ICON_MAP = {
    ("A", "Up"): "i13160",
    ("A", "Dn"): "i13159",
    ("C", "Up"): "i13153",
    ("C", "Dn"): "i13154",
    ("J", "Up"): "i72281",
    ("J", "Dn"): "i72282",
    ("2", "Up"): "i13170",
    ("2", "Dn"): "i13171",
    ("3", "Up"): "i13172",
    ("3", "Dn"): "i13173",
    ("4", "Up"): "i13177",
    ("4", "Dn"): "i13178",
    ("5", "Up"): "i13179",
    ("5", "Dn"): "i13180",
}

def get_minutes_until(arrival_time):
    """Calculate minutes until arrival from datetime. Returns None if train has passed."""
    # Use timezone-aware now if arrival_time is timezone-aware
    if arrival_time.tzinfo is not None:
        now = datetime.now(timezone.utc)
    else:
        now = datetime.now()
    
    diff = arrival_time - now
    total_seconds = diff.total_seconds()
    
    # Return None for trains that have already departed (even by 1 second)
    if total_seconds < 0:
        return None
    
    return int(total_seconds / 60)

def get_arrivals_for_feed(feed_key, stop_ids):
    """Get upcoming arrivals for specific stops from a feed"""
    arrivals = []
    
    try:
        feed = NYCTFeed(feed_key)
        
        for trip in feed.trips:
            for stop_update in trip.stop_time_updates:
                stop_base = stop_update.stop_id[:-1]
                
                if stop_base in stop_ids:
                    arrival_time = stop_update.arrival
                    if arrival_time:
                        mins = get_minutes_until(arrival_time)
                        # Skip trains that have already departed (None) or are too far out
                        if mins is not None and mins <= 30:
                            direction_code = stop_update.stop_id[-1]
                            arrivals.append({
                                "line": trip.route_id,
                                "direction": "Up" if direction_code == "N" else "Dn",
                                "minutes": mins,
                            })
    except Exception as e:
        print(f"Error fetching feed {feed_key}: {e}")
    
    return arrivals

def get_all_fulton_arrivals():
    """Get all arrivals for Fulton Street station"""
    all_arrivals = []
    
    all_arrivals.extend(get_arrivals_for_feed("A", ["A38"]))
    all_arrivals.extend(get_arrivals_for_feed("J", ["J27"]))
    all_arrivals.extend(get_arrivals_for_feed("1", ["229"]))
    all_arrivals.extend(get_arrivals_for_feed("4", ["418"]))
    
    return all_arrivals

def get_grouped_arrivals():
    """Group arrivals by line and direction, showing next 2 trains each"""
    all_arrivals = get_all_fulton_arrivals()
    
    # Group by line and direction
    grouped = defaultdict(list)
    for arr in all_arrivals:
        key = (arr["line"], arr["direction"])
        grouped[key].append(arr["minutes"])
    
    # Sort times and keep next 2 for each
    for key in grouped:
        grouped[key] = sorted(grouped[key])[:2]
    
    # Build result in desired order (always include all lines)
    result = []
    for line in LINE_ORDER:
        for direction in ["Up", "Dn"]:
            key = (line, direction)
            times = grouped.get(key, [])
            result.append({
                "line": line,
                "direction": direction,
                "times": times,
                "display": f"{line} {direction}: {', '.join(str(t) + 'm' for t in times) if times else 'N/A'}"
            })
    
    return result

@app.route("/")
def home():
    return "Fulton St Subway Times API"

@app.route("/arrivals")
def arrivals():
    return jsonify(get_grouped_arrivals())

@app.route("/debug")
def debug():
    """Debug endpoint to see raw arrival times"""
    debug_info = []
    
    # Check current time info
    now_naive = datetime.now()
    now_utc = datetime.now(timezone.utc)
    
    debug_info.append({
        "now_naive": str(now_naive),
        "now_utc": str(now_utc),
    })
    
    # Get sample arrivals with raw data - search ALL trips for A38 stops
    try:
        feed = NYCTFeed("A")
        found_count = 0
        for trip in feed.trips:
            for stop_update in trip.stop_time_updates:
                if stop_update.stop_id.startswith("A38"):
                    arrival = stop_update.arrival
                    if arrival and found_count < 10:  # Limit to 10 results
                        found_count += 1
                        debug_info.append({
                            "line": trip.route_id,
                            "stop_id": stop_update.stop_id,
                            "arrival_raw": str(arrival),
                            "arrival_tzinfo": str(arrival.tzinfo) if arrival else None,
                            "minutes": get_minutes_until(arrival),
                        })
            if found_count >= 10:
                break
        
        if found_count == 0:
            debug_info.append({"note": "No A38 stops found in feed"})
            
    except Exception as e:
        debug_info.append({"error": str(e)})
    
    return jsonify(debug_info)

@app.route("/lametric")
def lametric():
    grouped = get_grouped_arrivals()
    
    frames = []
    for item in grouped:
        line = item["line"]
        direction = item["direction"]
        times = item["times"]
        
        # Get the icon for this train line and direction
        icon = ICON_MAP.get((line, direction), "i12345")
        
        # Short format (e.g., "2m, 8m") - max 6 chars, or "N/A" if no trains
        if times:
            time_text = ", ".join(f"{t}m" for t in times)[:6]
        else:
            time_text = "N/A"
        
        frames.append({
            "text": time_text,
            "icon": icon,
            "duration": 5000
        })
    
    if not frames:
        frames.append({
            "text": "No trains",
            "icon": "i12345",
            "duration": 5000
        })
    
    return jsonify({"frames": frames})

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)