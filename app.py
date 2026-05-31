from flask import Flask, render_template, request, jsonify, send_file
import pandas as pd
import re
from datetime import datetime, timedelta
import os
import sqlite3

app = Flask(__name__)

# ============= FILE PATHS =============
UNIFIED_FILE = 'data/facebook_unified.csv'
SQLITE_DB = 'data/facebook_sqlite.db'

# Ensure data directory exists
os.makedirs('data', exist_ok=True)

# ============= INITIALIZE UNIFIED CSV =============
if not os.path.exists(UNIFIED_FILE):
    df_unified = pd.DataFrame(columns=[
        'post_date', 'saved_at', 'raw_text', 'location', 'action_type',
        'people_mentioned', 'key_quote', 'comment_count', 'comments', 
        'commenters', 'image_url', 'source'
    ])
    df_unified.to_csv(UNIFIED_FILE, index=False)

# ============= ENHANCED DATE EXTRACTION FUNCTIONS =============

def convert_facebook_date_to_iso(date_str):
    """Convert ANY Facebook date format to ISO format YYYY-MM-DD HH:MM:SS"""
    date_str = date_str.strip().lower()
    now = datetime.now()
    
    # FORMAT 1: "1 min ago", "2 minutes ago", "3h ago", "4 hours ago", "5d ago", "6 days ago"
    ago_pattern = r'(\d+)\s+(min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days)\s+ago'
    match = re.search(ago_pattern, date_str, re.IGNORECASE)
    if match:
        number = int(match.group(1))
        unit = match.group(2).lower()
        if unit in ['min', 'mins', 'minute', 'minutes']:
            result = now - timedelta(minutes=number)
        elif unit in ['h', 'hr', 'hrs', 'hour', 'hours']:
            result = now - timedelta(hours=number)
        elif unit in ['d', 'day', 'days']:
            result = now - timedelta(days=number)
        else:
            result = now
        return result.strftime('%Y-%m-%d %H:%M:%S')
    
    # FORMAT 2: "just now"
    if 'just now' in date_str:
        return now.strftime('%Y-%m-%d %H:%M:%S')
    
    # FORMAT 3: "now"
    if date_str == 'now':
        return now.strftime('%Y-%m-%d %H:%M:%S')
    
    # FORMAT 4: "today at 5:40 am"
    today_pattern = r'today at (\d+):(\d+) (am|pm)'
    match = re.search(today_pattern, date_str)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2))
        ampm = match.group(3)
        if ampm == 'pm' and hour != 12:
            hour += 12
        elif ampm == 'am' and hour == 12:
            hour = 0
        result = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        return result.strftime('%Y-%m-%d %H:%M:%S')
    
    # FORMAT 5: "yesterday at 5:40 am"
    yesterday_pattern = r'yesterday at (\d+):(\d+) (am|pm)'
    match = re.search(yesterday_pattern, date_str)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2))
        ampm = match.group(3)
        if ampm == 'pm' and hour != 12:
            hour += 12
        elif ampm == 'am' and hour == 12:
            hour = 0
        yesterday = now - timedelta(days=1)
        result = yesterday.replace(hour=hour, minute=minute, second=0, microsecond=0)
        return result.strftime('%Y-%m-%d %H:%M:%S')
    
    # FORMAT 6: "yesterday" (no time)
    if 'yesterday' in date_str and 'at' not in date_str:
        yesterday = now - timedelta(days=1)
        return yesterday.strftime('%Y-%m-%d') + ' 12:00:00'
    
    # FORMAT 7: "today" (no time)
    if 'today' in date_str and 'at' not in date_str:
        return now.strftime('%Y-%m-%d') + ' 12:00:00'
    
    # FORMAT 8: "Yesterday at 5:40 AM" (capitalized)
    yesterday_pattern2 = r'yesterday at (\d+):(\d+) (am|pm)'
    match = re.search(yesterday_pattern2, date_str, re.IGNORECASE)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2))
        ampm = match.group(3).lower()
        if ampm == 'pm' and hour != 12:
            hour += 12
        elif ampm == 'am' and hour == 12:
            hour = 0
        yesterday = now - timedelta(days=1)
        result = yesterday.replace(hour=hour, minute=minute, second=0)
        return result.strftime('%Y-%m-%d %H:%M:%S')
    
    # FORMAT 9: "Friday at 2:30 PM"
    day_pattern = r'(monday|tuesday|wednesday|thursday|friday|saturday|sunday) at (\d+):(\d+) (am|pm)'
    match = re.search(day_pattern, date_str)
    if match:
        day_name = match.group(1)
        hour = int(match.group(2))
        minute = int(match.group(3))
        ampm = match.group(4)
        if ampm == 'pm' and hour != 12:
            hour += 12
        elif ampm == 'am' and hour == 12:
            hour = 0
        day_map = {'monday':0, 'tuesday':1, 'wednesday':2, 'thursday':3, 'friday':4, 'saturday':5, 'sunday':6}
        target_weekday = day_map.get(day_name, 0)
        current_weekday = now.weekday()
        days_ago = current_weekday - target_weekday
        if days_ago <= 0:
            days_ago += 7
        result_date = now - timedelta(days=days_ago)
        result = result_date.replace(hour=hour, minute=minute, second=0, microsecond=0)
        return result.strftime('%Y-%m-%d %H:%M:%S')
    
    # FORMAT 10: "April 28 at 5:40 AM"
    month_map = {
        'january': '01', 'february': '02', 'march': '03', 'april': '04',
        'may': '05', 'june': '06', 'july': '07', 'august': '08',
        'september': '09', 'october': '10', 'november': '11', 'december': '12'
    }
    pattern = r'([a-z]+) (\d+)(?:st|nd|rd|th)? at (\d+):(\d+) (am|pm)'
    match = re.search(pattern, date_str)
    if match:
        month_name = match.group(1)
        day = int(match.group(2))
        hour = int(match.group(3))
        minute = int(match.group(4))
        ampm = match.group(5)
        if ampm == 'pm' and hour != 12:
            hour += 12
        elif ampm == 'am' and hour == 12:
            hour = 0
        month = month_map.get(month_name, '01')
        year = now.year
        try:
            result_date = datetime(year, int(month), day, hour, minute)
            if result_date > now:
                result_date = result_date.replace(year=year - 1)
            return result_date.strftime('%Y-%m-%d %H:%M:%S')
        except ValueError:
            pass
    
    # FORMAT 11: Simple date "May 11"
    simple_pattern = r'([a-z]+) (\d+)'
    match = re.search(simple_pattern, date_str)
    if match and 'at' not in date_str:
        month_name = match.group(1)
        day = int(match.group(2))
        month = month_map.get(month_name, '01')
        year = now.year
        try:
            result_date = datetime(year, int(month), day, 12, 0)
            if result_date > now:
                result_date = result_date.replace(year=year - 1)
            return result_date.strftime('%Y-%m-%d %H:%M:%S')
        except ValueError:
            pass
    
    # FORMAT 12: Already ISO format
    iso_pattern = r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}'
    if re.match(iso_pattern, date_str):
        return date_str
    
    # FORMAT 13: "2h" (just hours, no "ago")
    short_hour_pattern = r'^(\d+)h$'
    match = re.search(short_hour_pattern, date_str)
    if match:
        hours = int(match.group(1))
        result = now - timedelta(hours=hours)
        return result.strftime('%Y-%m-%d %H:%M:%S')
    
    # FORMAT 14: "2d" (just days, no "ago")
    short_day_pattern = r'^(\d+)d$'
    match = re.search(short_day_pattern, date_str)
    if match:
        days = int(match.group(1))
        result = now - timedelta(days=days)
        return result.strftime('%Y-%m-%d %H:%M:%S')
    
    return None

def extract_facebook_date_line_based(raw_text):
    """Extract date from first few lines (fast)"""
    lines = raw_text.split('\n')
    for i in range(min(8, len(lines))):
        line = lines[i].strip()
        
        # Check for "1 min ago", "2h ago", "3 days ago" patterns
        ago_match = re.search(r'(\d+)\s+(min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days)\s+ago', line, re.IGNORECASE)
        if ago_match:
            return convert_facebook_date_to_iso(ago_match.group(0))
        
        # Check for "2h" (just hours)
        short_hour = re.match(r'^(\d+)h$', line, re.IGNORECASE)
        if short_hour:
            return convert_facebook_date_to_iso(line)
        
        # Check for "2d" (just days)
        short_day = re.match(r'^(\d+)d$', line, re.IGNORECASE)
        if short_day:
            return convert_facebook_date_to_iso(line)
        
        # Check for "today at"
        if 'today at' in line.lower():
            return convert_facebook_date_to_iso(line)
        
        # Check for "yesterday at"
        if 'yesterday at' in line.lower():
            return convert_facebook_date_to_iso(line)
        
        if 'yesterday' in line.lower():
            return convert_facebook_date_to_iso('yesterday')
        
        if 'today' in line.lower():
            return convert_facebook_date_to_iso('today')
        
        if 'just now' in line.lower() or line.lower() == 'now':
            return convert_facebook_date_to_iso('just now')
        
        # Check for "Friday at 2:30 PM"
        day_at_pattern = re.search(r'(monday|tuesday|wednesday|thursday|friday|saturday|sunday) at \d+:\d+ (am|pm)', line, re.IGNORECASE)
        if day_at_pattern:
            return convert_facebook_date_to_iso(day_at_pattern.group(0))
        
        # Check for "April 28 at 5:40 AM"
        month_at_pattern = re.search(r'([a-z]+) \d+(?:st|nd|rd|th)? at \d+:\d+ (am|pm)', line, re.IGNORECASE)
        if month_at_pattern:
            return convert_facebook_date_to_iso(month_at_pattern.group(0))
        
        # Check for "May 11" (simple date)
        simple_date = re.search(r'([a-z]+) \d+', line, re.IGNORECASE)
        if simple_date and 'at' not in line.lower():
            return convert_facebook_date_to_iso(simple_date.group(0))
    
    return None

def extract_facebook_date(raw_text):
    line_date = extract_facebook_date_line_based(raw_text)
    if line_date:
        return line_date
    
    # Full text fallback patterns
    ago_pattern = r'(\d+)\s+(min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days)\s+ago'
    match = re.search(ago_pattern, raw_text, re.IGNORECASE)
    if match:
        return convert_facebook_date_to_iso(match.group(0))
    
    if 'just now' in raw_text.lower():
        return convert_facebook_date_to_iso('just now')
    
    if 'today at' in raw_text.lower():
        today_match = re.search(r'today at \d+:\d+ (am|pm)', raw_text, re.IGNORECASE)
        if today_match:
            return convert_facebook_date_to_iso(today_match.group(0))
    
    if 'yesterday at' in raw_text.lower():
        yesterday_match = re.search(r'yesterday at \d+:\d+ (am|pm)', raw_text, re.IGNORECASE)
        if yesterday_match:
            return convert_facebook_date_to_iso(yesterday_match.group(0))
    
    if 'yesterday' in raw_text.lower():
        return convert_facebook_date_to_iso('yesterday')
    
    if 'today' in raw_text.lower():
        return convert_facebook_date_to_iso('today')
    
    day_pattern = r'(monday|tuesday|wednesday|thursday|friday|saturday|sunday) at \d+:\d+ (am|pm)'
    match = re.search(day_pattern, raw_text, re.IGNORECASE)
    if match:
        return convert_facebook_date_to_iso(match.group(0))
    
    date_pattern = r'([a-z]+ \d+(?:st|nd|rd|th)? at \d+:\d+ (am|pm))'
    match = re.search(date_pattern, raw_text, re.IGNORECASE)
    if match:
        return convert_facebook_date_to_iso(match.group(1))
    
    simple_pattern = r'([a-z]+ \d+)'
    match = re.search(simple_pattern, raw_text, re.IGNORECASE)
    if match and 'at' not in match.group(0):
        return convert_facebook_date_to_iso(match.group(1))
    
    return None

def extract_source(raw_text):
    """Generic source detection - returns 'unknown' for generic use"""
    return 'unknown'

def extract_comments_from_raw_text(raw_text, post_id):
    lines = raw_text.split('\n')
    comments = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        name_match = re.match(r'^([A-Z][a-z]+ [A-Z][a-z]+)$', line)
        name_match_single = re.match(r'^([A-Z][a-z]+)$', line)
        if (name_match or name_match_single) and i + 1 < len(lines):
            commenter = name_match.group(1) if name_match else name_match_single.group(1)
            comment_text = lines[i + 1].strip()
            if comment_text and not re.match(r'^\d+[dhw]$', comment_text) and comment_text != 'Reply':
                sentiment = 'neutral'
                comment_lower = comment_text.lower()
                if any(word in comment_lower for word in ['good', 'thanks', 'congrats', 'proud', 'amen', 'bless', 'nice', 'great']):
                    sentiment = 'positive'
                elif any(word in comment_lower for word in ['bad', 'wrong', 'hate', 'useless']):
                    sentiment = 'negative'
                comment_date = 'unknown'
                date_match = re.search(r'(\d+[dw])\s+Reply', ' '.join(lines[i+2:i+4]))
                if date_match:
                    comment_date = date_match.group(1)
                comments.append({
                    'commenter_name': commenter,
                    'comment_text': comment_text[:500],
                    'comment_date': comment_date,
                    'sentiment': sentiment
                })
                i += 2
                continue
        i += 1
    return comments

# ============= KEYWORD DETECTION =============

def init_keywords_table():
    conn = sqlite3.connect(SQLITE_DB)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS tracked_keywords (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            keyword TEXT UNIQUE,
            created_at TEXT
        )
    ''')
    cursor.execute('SELECT COUNT(*) FROM tracked_keywords')
    count = cursor.fetchone()[0]
    if count == 0:
        default_keywords = ['roads', 'water', 'funeral', 'church', 'fundraising', 
                           'environment', 'education', 'health', 'sports', 'business',
                           'meeting', 'wedding', 'graduation', 'conference', 'workshop',
                           'birthday', 'thanksgiving', 'election', 'campaign']
        for kw in default_keywords:
            cursor.execute('INSERT OR IGNORE INTO tracked_keywords (keyword, created_at) VALUES (?, ?)',
                          (kw, datetime.now().isoformat()))
        print(f"✅ Added {len(default_keywords)} default keywords")
    conn.commit()
    conn.close()
    print("✅ Keywords table initialized")

def detect_action_from_text(raw_text):
    raw_text_lower = raw_text.lower()
    conn = sqlite3.connect(SQLITE_DB)
    cursor = conn.cursor()
    cursor.execute('SELECT keyword FROM tracked_keywords ORDER BY keyword')
    keywords = [row[0] for row in cursor.fetchall()]
    conn.close()
    for keyword in keywords:
        if keyword in raw_text_lower:
            return keyword
    return 'other'

def extract_info_from_post(raw_text):
    raw_text_lower = raw_text.lower()
    locations = []
    location_keywords = ['kirobon', 'tulwet', 'ngata', 'sumeek', 'nyaituga', 
                         'ogilgei', 'chepseon', 'kapchemusar', 'roret', 
                         'mosop', 'salgaa', 'lelechwet', 'rongai', 'rongai constituency']
    for loc in location_keywords:
        if loc in raw_text_lower:
            locations.append(loc.capitalize())
    action = detect_action_from_text(raw_text)
    names = re.findall(r'([A-Z][a-z]+ [A-Z][a-z]+)', raw_text)
    names += re.findall(r'(Mr\.? [A-Z][a-z]+)', raw_text)
    names += re.findall(r'(Hon\.? [A-Z][a-z]+)', raw_text)
    names = list(dict.fromkeys(names))[:5]
    sentences = re.split(r'[.!?\n]+', raw_text)
    key_quote = ''
    for sent in sentences:
        sent = sent.strip()
        if len(sent) > 20 and len(sent) < 150:
            key_quote = sent[:120]
            break
    if not key_quote and sentences:
        key_quote = sentences[0].strip()[:120] if len(sentences[0].strip()) > 20 else ''
    return {
        'locations': ', '.join(locations) if locations else '',
        'action_type': action,
        'people_mentioned': ', '.join(names) if names else '',
        'key_quote': key_quote
    }

# ============= SQLITE INIT =============

def init_sqlite_db():
    conn = sqlite3.connect(SQLITE_DB)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS fb_posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_date TEXT,
            saved_at TEXT,
            raw_text TEXT,
            location TEXT,
            action_type TEXT,
            people_mentioned TEXT,
            key_quote TEXT,
            source TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS fb_comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER,
            commenter_name TEXT,
            comment_text TEXT,
            comment_date TEXT,
            sentiment TEXT,
            FOREIGN KEY (post_id) REFERENCES fb_posts(id)
        )
    ''')
    conn.commit()
    conn.close()
    print("✅ SQLite database initialized")

init_keywords_table()
init_sqlite_db()

# ============= ROUTES =============

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/debug_date', methods=['POST'])
def debug_date():
    data = request.json
    raw_text = data.get('post_text', '')
    if not raw_text:
        return jsonify({'error': 'No text provided'}), 400
    line_date = extract_facebook_date_line_based(raw_text)
    regex_date = extract_facebook_date(raw_text)
    lines = raw_text.split('\n')
    first_few_lines = '\n'.join(lines[:8])
    return jsonify({
        'raw_text_preview': first_few_lines[:800],
        'line_based_extraction': line_date,
        'regex_extraction': regex_date,
        'extracted_date': regex_date,
        'date_found': regex_date is not None,
        'hint': 'Facebook dates look like "1 min ago", "2h ago", "Today at 5:40 AM", "Yesterday", "April 28 at 5:40 AM"'
    })

@app.route('/api/keywords', methods=['GET'])
def get_keywords():
    conn = sqlite3.connect(SQLITE_DB)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM tracked_keywords ORDER BY keyword')
    keywords = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return jsonify(keywords)

@app.route('/api/keywords', methods=['POST'])
def add_keyword():
    data = request.json
    keyword = data.get('keyword', '').strip().lower()
    if not keyword or len(keyword) < 2:
        return jsonify({'error': 'Keyword must be at least 2 characters'}), 400
    conn = sqlite3.connect(SQLITE_DB)
    cursor = conn.cursor()
    try:
        cursor.execute('INSERT INTO tracked_keywords (keyword, created_at) VALUES (?, ?)',
                      (keyword, datetime.now().isoformat()))
        conn.commit()
        keyword_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({'error': f'Keyword "{keyword}" already exists'}), 400
    finally:
        conn.close()
    return jsonify({'message': 'Keyword added', 'id': keyword_id}), 201

@app.route('/api/keywords/<int:keyword_id>', methods=['DELETE'])
def delete_keyword(keyword_id):
    conn = sqlite3.connect(SQLITE_DB)
    cursor = conn.cursor()
    cursor.execute('DELETE FROM tracked_keywords WHERE id = ?', (keyword_id,))
    conn.commit()
    conn.close()
    return jsonify({'message': 'Keyword deleted'})

@app.route('/save_post_unified', methods=['POST'])
def save_post_unified():
    data = request.json
    raw_text = data.get('post_text', '')
    if not raw_text:
        return jsonify({'error': 'No post text provided'}), 400
    
    post_date = extract_facebook_date(raw_text)
    if post_date is None:
        post_date = ''
    
    source = extract_source(raw_text)
    extracted = extract_info_from_post(raw_text)
    comments = extract_comments_from_raw_text(raw_text, 0)
    
    # Prepare unified row (post + all comments in one)
    all_comments_text = ' | '.join([c['comment_text'] for c in comments]) if comments else ''
    all_commenters = ' | '.join([c['commenter_name'] for c in comments]) if comments else ''
    comment_count = len(comments) if comments else 0
    
    unified_row = {
        'post_date': post_date if post_date else '❌ Not detected',
        'saved_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'raw_text': raw_text[:3000],
        'location': extracted['locations'],
        'action_type': extracted['action_type'],
        'people_mentioned': extracted['people_mentioned'],
        'key_quote': extracted['key_quote'],
        'comment_count': comment_count,
        'comments': all_comments_text,
        'commenters': all_commenters,
        'image_url': data.get('image_url', ''),
        'source': source
    }
    
    # Load or create unified CSV
    df_unified = pd.read_csv(UNIFIED_FILE) if os.path.exists(UNIFIED_FILE) else pd.DataFrame(columns=list(unified_row.keys()))
    df_unified = pd.concat([df_unified, pd.DataFrame([unified_row])], ignore_index=True)
    df_unified.to_csv(UNIFIED_FILE, index=False)
    
    # Also save to SQLite for backwards compatibility
    try:
        conn = sqlite3.connect(SQLITE_DB)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO fb_posts (
                post_date, saved_at, raw_text, location, 
                action_type, people_mentioned, key_quote, source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (post_date if post_date else None, datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
              raw_text[:3000], extracted['locations'], extracted['action_type'],
              extracted['people_mentioned'], extracted['key_quote'], source))
        sqlite_post_id = cursor.lastrowid
        for comment in comments:
            cursor.execute('''
                INSERT INTO fb_comments (post_id, commenter_name, comment_text, comment_date, sentiment)
                VALUES (?, ?, ?, ?, ?)
            ''', (sqlite_post_id, comment['commenter_name'], comment['comment_text'], 
                  comment['comment_date'], comment['sentiment']))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"SQLite save error: {e}")
    
    return jsonify({
        'message': 'Post saved to unified CSV',
        'extracted': extracted,
        'post_date': post_date if post_date else '❌ Not detected',
        'comments_found': comment_count,
        'total_posts': len(df_unified)
    })

@app.route('/get_unified_posts', methods=['GET'])
def get_unified_posts():
    """Get all posts from unified CSV"""
    if os.path.exists(UNIFIED_FILE):
        df_unified = pd.read_csv(UNIFIED_FILE)
        df_unified = df_unified.fillna('')
        return jsonify(df_unified.to_dict(orient='records'))
    return jsonify([])

@app.route('/filter_by_date', methods=['POST'])
def filter_by_date():
    """Filter posts by date range"""
    data = request.json
    start_date = data.get('start_date')
    end_date = data.get('end_date')
    
    if not start_date or not end_date:
        return jsonify({'error': 'Provide start_date and end_date'}), 400
    
    if not os.path.exists(UNIFIED_FILE):
        return jsonify({'posts': [], 'total_posts': 0, 'message': 'No data yet'})
    
    df = pd.read_csv(UNIFIED_FILE)
    
    # Filter by date (simple string comparison works with YYYY-MM-DD format)
    filtered = df[(df['post_date'] >= start_date) & (df['post_date'] <= end_date)]
    
    return jsonify({
        'total_posts': len(filtered),
        'start_date': start_date,
        'end_date': end_date,
        'posts': filtered.fillna('').to_dict(orient='records')
    })

@app.route('/export_unified_csv', methods=['GET'])
def export_unified_csv():
    if os.path.exists(UNIFIED_FILE):
        return send_file(UNIFIED_FILE, as_attachment=True, download_name='facebook_unified.csv')
    return jsonify({'error': 'No data file yet'}), 404

@app.route('/stats', methods=['GET'])
def get_stats():
    """Get statistics from unified CSV"""
    if not os.path.exists(UNIFIED_FILE):
        return jsonify({'total_posts': 0, 'action_counts': {}, 'dates_found': 0, 'dates_missing': 0})
    
    df = pd.read_csv(UNIFIED_FILE)
    
    # Count action types
    action_counts = df['action_type'].value_counts().to_dict()
    
    # Count dates
    has_date = df[df['post_date'] != '❌ Not detected'].shape[0]
    no_date = df[df['post_date'] == '❌ Not detected'].shape[0]
    
    return jsonify({
        'total_posts': len(df),
        'action_counts': action_counts,
        'dates_found': has_date,
        'dates_missing': no_date
    })

@app.route('/extract_from_text', methods=['POST'])
def extract_from_text():
    data = request.json
    raw_text = data.get('post_text', '')
    if not raw_text:
        return jsonify({'error': 'No text provided'}), 400
    post_date = extract_facebook_date(raw_text)
    source = extract_source(raw_text)
    extracted = extract_info_from_post(raw_text)
    comments = extract_comments_from_raw_text(raw_text, 0)
    return jsonify({
        'post_date': post_date if post_date else '❌ Not detected',
        'locations': extracted['locations'],
        'action_type': extracted['action_type'],
        'people_mentioned': extracted['people_mentioned'],
        'key_quote': extracted['key_quote'],
        'source': source,
        'comments': comments
    })

if __name__ == '__main__':
    print("🚀 Starting Facebook Data Collector (Enhanced Date Parsing)...")
    print("📍 http://127.0.0.1:5000/")
    print("📁 Data saved to: data/facebook_unified.csv")
    print("📅 Now supports: '1 min ago', 'today at', 'yesterday at', '2h ago', 'May 11' and more")
    app.run(debug=True)