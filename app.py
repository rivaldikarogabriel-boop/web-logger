from flask import Flask, request, redirect, render_template_string, jsonify
import requests
import datetime
import json
import os
import base64
import threading
import time
from urllib.parse import quote

app = Flask(__name__)

# =================== KONFIGURASI ===================

# 🔧 GANTI DENGAN TOKEN BOT TELEGRAM ANDA
TELEGRAM_BOT_TOKEN = "YOUR_BOT_TOKEN_HERE"
TELEGRAM_CHAT_ID = "YOUR_CHAT_ID_HERE"

# 🔧 GANTI DENGAN WEBHOOK DISCORD ANDA (opsional)
DISCORD_WEBHOOK_URL = "YOUR_DISCORD_WEBHOOK_HERE"

# ⏰ Link expiry default (dalam jam)
DEFAULT_EXPIRY_HOURS = 24

# 📁 File penyimpanan
DATA_FILE = "tracking_data.json"
LINKS_FILE = "active_links.json"

# =================== TEMPLATE HTML ===================

DASHBOARD_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>📊 Advanced Tracking Dashboard</title>
    <style>
        body { font-family: 'Segoe UI', sans-serif; margin: 20px; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; }
        .container { max-width: 1400px; margin: 0 auto; background: rgba(255,255,255,0.1); padding: 20px; border-radius: 15px; backdrop-filter: blur(10px); }
        h1 { text-align: center; margin-bottom: 30px; }
        .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin-bottom: 20px; }
        .stat-box { background: rgba(255,255,255,0.2); padding: 20px; border-radius: 10px; text-align: center; }
        .stat-number { font-size: 32px; font-weight: bold; color: #ffd700; }
        table { width: 100%; border-collapse: collapse; background: rgba(255,255,255,0.95); color: #333; border-radius: 10px; overflow: hidden; }
        th, td { padding: 15px; text-align: left; border-bottom: 1px solid #ddd; }
        th { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; }
        tr:hover { background-color: #f5f5f5; }
        .screenshot { max-width: 300px; border-radius: 5px; cursor: pointer; transition: transform 0.3s; }
        .screenshot:hover { transform: scale(1.1); }
        .badge { padding: 5px 10px; border-radius: 20px; font-size: 11px; font-weight: bold; }
        .online { background: #4CAF50; color: white; }
        .expired { background: #f44336; color: white; }
        .notification { background: #2196F3; color: white; padding: 10px; border-radius: 5px; margin-bottom: 10px; }
        .btn { background: #4CAF50; color: white; padding: 10px 20px; border: none; border-radius: 5px; cursor: pointer; margin: 5px; }
        .btn-danger { background: #f44336; }
        .link-generator { background: rgba(255,255,255,0.2); padding: 20px; border-radius: 10px; margin-bottom: 20px; }
        input, select { padding: 10px; margin: 5px; border-radius: 5px; border: none; }
    </style>
</head>
<body>
    <div class="container">
        <h1>📊 Advanced Tracking Dashboard</h1>
        
        <div class="notification">
            🔗 Link Generator: <code>{{ base_url }}/track/{{ link_code }}</code> 
            (Expired: {{ expiry_hours }} jam)
        </div>
        
        <div class="stats">
            <div class="stat-box">
                <div class="stat-number">{{ total }}</div>
                <div>Total Target</div>
            </div>
            <div class="stat-box">
                <div class="stat-number">{{ online_links }}</div>
                <div>Link Aktif</div>
            </div>
            <div class="stat-box">
                <div class="stat-number">{{ expired_links }}</div>
                <div>Link Expired</div>
            </div>
            <div class="stat-box">
                <div class="stat-number">{{ with_screenshot }}</div>
                <div>Ada Screenshot</div>
            </div>
        </div>
        
        <div class="link-generator">
            <h3>⚡ Generate Link Baru</h3>
            <form action="/generate" method="POST">
                <input type="number" name="hours" placeholder="Expired dalam jam" value="24" min="1" max="168">
                <input type="text" name="note" placeholder="Catatan (opsional)">
                <button type="submit" class="btn">Generate Link</button>
            </form>
        </div>
        
        <table>
            <tr>
                <th>No</th>
                <th>Waktu</th>
                <th>IP & Lokasi</th>
                <th>Device Info</th>
                <th>Screenshot</th>
                <th>Status</th>
            </tr>
            {% for data in logs %}
            <tr>
                <td>{{ loop.index }}</td>
                <td>
                    {{ data.waktu }}<br>
                    <small style="color: #666;">{{ data.time_ago }}</small>
                </td>
                <td>
                    <strong>{{ data.ip }}</strong><br>
                    🏳️ {{ data.negara }} ({{ data.kode_negara }})<br>
                    🏙️ {{ data.kota }}, {{ data.provinsi }}<br>
                    📍 <a href="https://maps.google.com/?q={{ data.latitude }},{{ data.longitude }}" target="_blank">{{ data.koordinat }}</a><br>
                    📡 {{ data.isp }}
                </td>
                <td>
                    💻 {{ data.device }}<br>
                    🌐 {{ data.browser }}<br>
                    ⚙️ {{ data.os }}<br>
                    <small style="color: #666;">{{ data.user_agent[:50] }}...</small>
                </td>
                <td>
                    {% if data.screenshot %}
                        <img src="data:image/png;base64,{{ data.screenshot }}" class="screenshot" onclick="window.open(this.src)" title="Klik untuk perbesar">
                    {% else %}
                        <span style="color: #999;">Tidak ada</span>
                    {% endif %}
                </td>
                <td>
                    <span class="badge {{ 'online' if data.link_status == 'active' else 'expired' }}">
                        {{ 'AKTIF' if data.link_status == 'active' else 'EXPIRED' }}
                    </span>
                </td>
            </tr>
            {% endfor %}
        </table>
        
        <div style="margin-top: 20px; text-align: center;">
            <a href="/api/data" class="btn">📥 Export JSON</a>
            <a href="/clear" class="btn btn-danger" onclick="return confirm('Yakin hapus semua data?')">🗑️ Clear Data</a>
        </div>
    </div>
</body>
</html>
"""

# =================== FUNGSI UTILITY ===================

def load_data():
    """Load data tracking"""
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r') as f:
            return json.load(f)
    return []

def save_data(data_list):
    """Simpan data tracking"""
    with open(DATA_FILE, 'w') as f:
        json.dump(data_list, f, indent=2)

def load_links():
    """Load active links"""
    if os.path.exists(LINKS_FILE):
        with open(LINKS_FILE, 'r') as f:
            return json.load(f)
    return {}

def save_links(links):
    """Simpan active links"""
    with open(LINKS_FILE, 'w') as f:
        json.dump(links, f, indent=2)

def get_ip_info(ip_address):
    """Dapat info geolocation dari IP"""
    try:
        url = f"http://ip-api.com/json/{ip_address}"
        response = requests.get(url, timeout=3)
        data = response.json()
        
        if data['status'] == 'success':
            return {
                'negara': data.get('country', 'Unknown'),
                'kode_negara': data.get('countryCode', 'Unknown'),
                'provinsi': data.get('regionName', 'Unknown'),
                'kota': data.get('city', 'Unknown'),
                'kode_pos': data.get('zip', 'Unknown'),
                'lat': data.get('lat', 0),
                'lon': data.get('lon', 0),
                'timezone': data.get('timezone', 'Unknown'),
                'isp': data.get('isp', 'Unknown'),
                'org': data.get('org', 'Unknown')
            }
    except:
        pass
    
    return {k: 'Unknown' for k in ['negara', 'kode_negara', 'provinsi', 'kota', 'kode_pos', 'lat', 'lon', 'timezone', 'isp', 'org']}

def parse_user_agent(ua_string):
    """Parse User Agent"""
    ua = ua_string.lower()
    
    os_map = {
        'windows': 'Windows', 'macintosh': 'macOS', 'mac os': 'macOS',
        'linux': 'Linux', 'android': 'Android', 'iphone': 'iOS', 'ipad': 'iOS'
    }
    browser_map = {
        'edg': 'Edge', 'chrome': 'Chrome', 'firefox': 'Firefox',
        'safari': 'Safari', 'opera': 'Opera'
    }
    
    os = next((v for k, v in os_map.items() if k in ua), 'Unknown')
    browser = next((v for k, v in browser_map.items() if k in ua), 'Unknown')
    device = 'Mobile' if 'mobile' in ua else 'Tablet' if 'tablet' in ua else 'Desktop'
    
    return {'os': os, 'browser': browser, 'device': device, 'raw_ua': ua_string[:100]}

def send_telegram_notification(data):
    """Kirim notifikasi ke Telegram"""
    if TELEGRAM_BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        return
    
    try:
        message = f"""
🚨 *TARGET CLICKED!*

📱 IP: `{data['ip']}`
🏳️ Negara: {data['negara']} ({data['kode_negara']})
🏙️ Kota: {data['kota']}, {data['provinsi']}
📡 ISP: {data['isp']}
💻 Device: {data['device']} | {data['os']} | {data['browser']}
📍 Maps: https://maps.google.com/?q={data['latitude']},{data['longitude']}
⏰ Waktu: {data['waktu']}
        """
        
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        payload = {
            'chat_id': TELEGRAM_CHAT_ID,
            'text': message,
            'parse_mode': 'Markdown',
            'disable_web_page_preview': True
        }
        
        requests.post(url, json=payload, timeout=5)
    except Exception as e:
        print(f"Telegram error: {e}")

def send_discord_notification(data):
    """Kirim notifikasi ke Discord"""
    if not DISCORD_WEBHOOK_URL or DISCORD_WEBHOOK_URL == "YOUR_DISCORD_WEBHOOK_HERE":
        return
    
    try:
        embed = {
            "title": "🎯 Target Clicked!",
            "color": 0xff0000,
            "fields": [
                {"name": "📱 IP Address", "value": data['ip'], "inline": True},
                {"name": "🏳️ Negara", "value": f"{data['negara']} ({data['kode_negara']})", "inline": True},
                {"name": "🏙️ Lokasi", "value": f"{data['kota']}, {data['provinsi']}", "inline": False},
                {"name": "📡 ISP", "value": data['isp'], "inline": True},
                {"name": "💻 Device", "value": f"{data['device']} | {data['os']} | {data['browser']}", "inline": False},
                {"name": "📍 Koordinat", "value": f"[{data['koordinat']}](https://maps.google.com/?q={data['latitude']},{data['longitude']})", "inline": False},
                {"name": "⏰ Waktu", "value": data['waktu'], "inline": False}
            ],
            "footer": {"text": "IP Logger System"}
        }
        
        requests.post(DISCORD_WEBHOOK_URL, json={"embeds": [embed]}, timeout=5)
    except Exception as e:
        print(f"Discord error: {e}")

def capture_screenshot_base64(url="https://www.google.com"):
    """
    Capture screenshot menggunakan external service
    Catatan: Butuh integration dengan screenshot API
    """
    # Contoh menggunakan screenshotapi.net (butuh API key)
    # Atau bisa gunakan selenium/playwright di server
    
    # Untuk demo, return placeholder
    # Di production, gunakan: https://screenshotapi.net atau similar
    
    try:
        # Contoh dengan free service (limited)
        screenshot_url = f"https://shot.screenshotapi.net/screenshot?token=DEMO&url={quote(url)}&output=image&file_type=png&wait_for_event=load"
        # Ini hanya contoh, perlu API key beneran
        
        # Return None untuk sekarang (implementasi butuh setup tambahan)
        return None
    except:
        return None

def time_ago(timestamp_str):
    """Hitung waktu yang lalu"""
    try:
        past = datetime.datetime.strptime(timestamp_str, '%Y-%m-%d %H:%M:%S')
        now = datetime.datetime.now()
        diff = now - past
        
        if diff.days > 0:
            return f"{diff.days} hari yang lalu"
        elif diff.seconds > 3600:
            return f"{diff.seconds//3600} jam yang lalu"
        elif diff.seconds > 60:
            return f"{diff.seconds//60} menit yang lalu"
        else:
            return "Baru saja"
    except:
        return timestamp_str

# =================== ROUTES ===================

@app.route('/')
def home():
    return redirect('/dashboard')

@app.route('/track/<link_code>')
def track_with_code(link_code):
    """Tracking dengan link code yang bisa expire"""
    links = load_links()
    
    # Cek apakah link ada dan belum expire
    if link_code not in links:
        return "Link tidak valid atau sudah dihapus", 404
    
    link_data = links[link_code]
    expiry_time = datetime.datetime.fromisoformat(link_data['expiry'])
    
    if datetime.datetime.now() > expiry_time:
        # Link expired
        link_data['status'] = 'expired'
        save_links(links)
        return "⏰ Link sudah expired", 410
    
    # Link masih aktif, proses tracking
    return process_tracking(link_code, active=True)

@app.route('/track')
def track_legacy():
    """Tracking tanpa expiry (legacy)"""
    return process_tracking("legacy", active=True)

def process_tracking(link_code, active=True):
    """Fungsi utama processing tracking"""
    
    # Ambil IP
    if request.headers.get('X-Forwarded-For'):
        ip = request.headers.get('X-Forwarded-For').split(',')[0].strip()
    else:
        ip = request.remote_addr
    
    if ip == '127.0.0.1':
        ip = '8.8.8.8'  # Testing
    
    # Get info
    geo = get_ip_info(ip)
    ua = request.headers.get('User-Agent', '')
    device_info = parse_user_agent(ua)
    
    # Buat record
    record = {
        'link_code': link_code,
        'link_status': 'active' if active else 'expired',
        'waktu': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'time_ago': 'Baru saja',
        'ip': ip,
        'negara': geo['negara'],
        'kode_negara': geo['kode_negara'],
        'provinsi': geo['provinsi'],
        'kota': geo['kota'],
        'kode_pos': geo['kode_pos'],
        'koordinat': f"{geo['lat']}, {geo['lon']}",
        'latitude': geo['lat'],
        'longitude': geo['lon'],
        'timezone': geo['timezone'],
        'isp': geo['isp'],
        'organisasi': geo['org'],
        'os': device_info['os'],
        'browser': device_info['browser'],
        'device': device_info['device'],
        'user_agent': device_info['raw_ua'],
        'referer': request.headers.get('Referer', 'Direct'),
        'screenshot': None  # Akan diisi nanti jika implementasi screenshot aktif
    }
    
    # Simpan data
    data_list = load_data()
    data_list.insert(0, record)
    save_data(data_list)
    
    # Kirim notifikasi (async)
    threading.Thread(target=send_telegram_notification, args=(record,)).start()
    threading.Thread(target=send_discord_notification, args=(record,)).start()
    
    # Redirect
    redirects = {
        'youtube': 'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
        'facebook': 'https://facebook.com',
        'instagram': 'https://instagram.com',
        'google': 'https://google.com',
        'custom': 'https://example.com'
    }
    
    return redirect(redirects.get('youtube'))

@app.route('/generate', methods=['POST'])
def generate_link():
    """Generate link baru dengan expiry"""
    hours = int(request.form.get('hours', DEFAULT_EXPIRY_HOURS))
    note = request.form.get('note', '')
    
    # Generate unique code
    import uuid
    link_code = str(uuid.uuid4())[:8]
    
    expiry = datetime.datetime.now() + datetime.timedelta(hours=hours)
    
    links = load_links()
    links[link_code] = {
        'created': datetime.datetime.now().isoformat(),
        'expiry': expiry.isoformat(),
        'note': note,
        'status': 'active'
    }
    save_links(links)
    
    base_url = request.host_url.rstrip('/')
    full_link = f"{base_url}/track/{link_code}"
    
    return f"""
    <h2>✅ Link Generated!</h2>
    <p><strong>Link:</strong> <code>{full_link}</code></p>
    <p><strong>Expired:</strong> {expiry.strftime('%Y-%m-%d %H:%M:%S')} ({hours} jam)</p>
    <p><strong>Catatan:</strong> {note}</p>
    <br>
    <a href="/dashboard">Kembali ke Dashboard</a>
    """

@app.route('/dashboard')
def dashboard():
    """Dashboard utama"""
    data_list = load_data()
    links = load_links()
    
    # Update time_ago
    for d in data_list:
        d['time_ago'] = time_ago(d['waktu'])
    
    # Hitung stats
    now = datetime.datetime.now()
    online = sum(1 for l in links.values() if datetime.datetime.fromisoformat(l['expiry']) > now)
    expired = len(links) - online
    with_ss = sum(1 for d in data_list if d.get('screenshot'))
    
    return render_template_string(
        DASHBOARD_TEMPLATE,
        logs=data_list,
        total=len(data_list),
        online_links=online,
        expired_links=expired,
        with_screenshot=with_ss,
        base_url=request.host_url.rstrip('/'),
        link_code="[GENERATE_LINK_BARU]",
        expiry_hours=DEFAULT_EXPIRY_HOURS
    )

@app.route('/api/data')
def api_data():
    """API endpoint"""
    return jsonify({
        'status': 'success',
        'total': len(load_data()),
        'data': load_data()
    })

@app.route('/clear')
def clear_data():
    """Hapus semua data"""
    save_data([])
    save_links({})
    return "✅ Data berhasil dihapus! <a href='/dashboard'>Kembali</a>"

# =================== MAIN ===================

if __name__ == '__main__':
    print("=" * 70)
    print("🚀 ADVANCED IP LOGGER SYSTEM")
    print("=" * 70)
    print("📍 Legacy Tracking : http://localhost:5000/track")
    print("📍 Tracked Link    : http://localhost:5000/track/[CODE]")
    print("📊 Dashboard       : http://localhost:5000/dashboard")
    print("⚡ Generate Link   : http://localhost:5000/dashboard (form)")
    print("📡 API             : http://localhost:5000/api/data")
    print("=" * 70)
    print("\n⚠️  KONFIGURASI WAJIB:")
    print("1. Edit TELEGRAM_BOT_TOKEN di kode")
    print("2. Edit TELEGRAM_CHAT_ID di kode")
    print("3. (Opsional) Edit DISCORD_WEBHOOK_URL")
    print("4. Deploy ke cloud untuk akses online!")
    print("=" * 70)
    
    app.run(host='0.0.0.0', port=5000, debug=False)