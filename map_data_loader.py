import pandas as pd
import json

def load_shelters(geojson_path):
    """
    避難所データ(GeoJSON)を読み込む関数。
    app.pyの TOKYO_SITES と同じ「辞書のリスト」形式で返します。
    """
    try:
        with open(geojson_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        shelter_list = []
        for feature in data.get('features', []):
            props = feature.get('properties', {})
            geom = feature.get('geometry', {})
            
            coords = geom.get('coordinates', [None, None])
            lon = coords[0] if len(coords) > 0 else None
            lat = coords[1] if len(coords) > 1 else None
            
            # ▼ 修正点：よくあるキー名をリストアップして探す
            name_candidates = [
                '指定緊急避難場所_名称', '名称', 'Name', 'name', 
                '施設名称', '施設名', '避難場所名', '避難所名称'
            ]
            
            name = None
            for candidate in name_candidates:
                if props.get(candidate):
                    name = props.get(candidate)
                    break
            
            # ▼ 追加：上記で一致しない場合、「名」や「name」が含まれるキーを自動検索する最強のフォールバック
            if not name:
                for key, val in props.items():
                    if '名' in key or 'name' in key.lower():
                        name = val
                        break
            
            # 最終的にどうしても見つからなければ「名称不明」とする
            name = name or "名称不明"
            
            flood_flag = props.get('洪水') or props.get('is_flood_safe') or props.get('Flood')
            
            # ▼ キー名を app.py に合わせ、足りない項目を追加
            shelter_list.append({
                'name': name,
                'lat': lat,
                'lon': lon,
                'elevation_m': 0,  
                'note': "",        
                'is_flood_safe': flood_flag
            })
            
        df = pd.DataFrame(shelter_list)
        if 'is_flood_safe' in df.columns:
            df['is_flood_safe'] = pd.to_numeric(df['is_flood_safe'], errors='coerce')
            df = df[df['is_flood_safe'] == 1]
            
        return df.drop(columns=['is_flood_safe']).to_dict(orient='records')
        
    except Exception as e:
        print(f"[エラー] 避難所データの読み込みに失敗しました: {e}")
        return []

# ==========================================
# テスト実行用のブロック
# ==========================================
if __name__ == "__main__":
    print("--- 実際のデータ仕様に合わせた読み込みテスト ---")
    
    SHELTER_FILE = 'data/13117_2.geojson' 

    # 1. 避難所データのテスト
    shelters_data = load_shelters(SHELTER_FILE)
    print(f"洪水対応の避難所数: {len(shelters_data)} 件")
    if shelters_data:
        # 先頭の1件だけ中身を綺麗に表示して確認する
        print("【データ構造確認】:", json.dumps(shelters_data[0], indent=2, ensure_ascii=False))
    print("-" * 30)