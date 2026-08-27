import os
import json
import math
import requests
from flask import Flask, render_template, request, jsonify
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY", "YOUR_OPENWEATHER_API_KEY")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "YOUR_GEMINI_API_KEY")

genai.configure(api_key=GEMINI_API_KEY)

# 東京都内の主要避難所データ
TOKYO_SITES = [
    {"name": "千代田区立麹町小学校", "lat": 35.6836, "lon": 139.7371, "elevation_m": 28, "note": "高台に位置し水害リスクが極めて低い"},
    {"name": "日比谷公園（広域避難場所）", "lat": 35.6734, "lon": 139.7567, "elevation_m": 3, "note": "大規模な避難に適するが標高低め"},
    {"name": "新宿区立新宿中央公園", "lat": 35.6897, "lon": 139.6917, "elevation_m": 38, "note": "武蔵野台地上に位置し水害に強い"},
    {"name": "文京区立第一中学校", "lat": 35.7088, "lon": 139.7523, "elevation_m": 15, "note": "台地縁辺部、建物上層階への退避可"},
    {"name": "港区立麻布中学校", "lat": 35.6531, "lon": 139.7288, "elevation_m": 25, "note": "周辺より標高が高い安全ゾーン"}
]

def get_distance(lat1, lon1, lat2, lon2):
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
    return round(6371000 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)))

def get_user_elevation(lat, lon):
    url = f"https://cyberjapandata2.gsi.go.jp/general/dem/scripts/getelevation.php?lon={lon}&lat={lat}&outtype=JSON"
    try:
        res = requests.get(url, timeout=3).json()
        return res.get("elevation", 10)
    except Exception:
        return 10

def get_tokyo_weather(lat, lon):
    url = f"https://api.openweathermap.org/data/2.5/weather?lat={lat}&lon={lon}&appid={OPENWEATHER_API_KEY}&units=metric&lang=ja"
    try:
        res = requests.get(url, timeout=3).json()
        rain = res.get("rain", {}).get("1h", 0)
        desc = res["weather"][0]["description"] if "weather" in res else "不明"
        return {"rain_1h": rain, "description": desc}
    except Exception:
        return {"rain_1h": 0, "description": "情報取得不可"}

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/navigate", methods=["POST"])
def navigate():
    data = request.json or {}
    user_lat = data.get("lat", 35.6812)
    user_lon = data.get("lon", 139.7671)

    user_elevation = get_user_elevation(user_lat, user_lon)
    weather = get_tokyo_weather(user_lat, user_lon)

    candidate_sites = []
    for site in TOKYO_SITES:
        dist = get_distance(user_lat, user_lon, site["lat"], site["lon"])
        maps_url = f"https://www.google.com/maps/dir/?api=1&origin={user_lat},{user_lon}&destination={site['lat']},{site['lon']}&travelmode=walking"
        candidate_sites.append({
            "name": site["name"],
            "distance_m": dist,
            "elevation_m": site["elevation_m"],
            "note": site["note"],
            "maps_url": maps_url
        })

    model = genai.GenerativeModel("gemini-1.5-flash")
    prompt = f"""
あなたは東京都専属の防災AIエージェントです。大雨・水害時に最も安全な避難所を判定してください。

【現在地データ（東京）】
- 現在地の標高: {user_elevation}m
- 現在の雨量: {weather['rain_1h']} mm/h ({weather['description']})

【避難所リスト】
{json.dumps(candidate_sites, ensure_ascii=False)}

【判定ルール】
1. リストから標高と距離を考慮し、水害リスクの少ないTOP2を選定してください。
2. 都内の地下街・アンダーパス・低地浸水に配慮した避難アドバイスを作成してください。
3. 必ず以下のJSONフォーマットのみで出力してください。

{{
  "recommended_names": ["避難所名1", "避難所名2"],
  "reasons": {{"避難所名1": "理由1", "避難所名2": "理由2"}},
  "warnings": "都内移動時の注意点（地下道回避など）"
}}
"""

    try:
        response = model.generate_content(prompt)
        ai_res = json.loads(response.text.strip().replace("```json", "").replace("```", ""))
    except Exception:
        ai_res = {
            "recommended_names": [candidate_sites[0]["name"], candidate_sites[2]["name"]],
            "reasons": {
                candidate_sites[0]["name"]: "現在地から最も近距離にある指定避難所です。",
                candidate_sites[2]["name"]: "武蔵野台地上に位置し、水害に対する安全性が高い避難所です。"
            },
            "warnings": "大雨時は都内の地下道やアンダーパスの急激な冠水に注意し、地上ルートを選択してください。"
        }

    final_sites = []
    for site in candidate_sites:
        if site["name"] in ai_res.get("recommended_names", []):
            site["recommend_reason"] = ai_res.get("reasons", {}).get(site["name"], "安全な避難先です。")
            final_sites.append(site)

    if not final_sites:
        candidate_sites.sort(key=lambda x: x["distance_m"])
        final_sites = candidate_sites[:2]

    return jsonify({
        "user_status": {
            "elevation": user_elevation,
            "rain_1h": weather["rain_1h"],
            "weather": weather["description"]
        },
        "sites": final_sites,
        "ai_warnings": ai_res.get("warnings", "大雨時の移動には十分注意してください。")
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, debug=True)