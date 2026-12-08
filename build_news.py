import datetime
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

JST = ZoneInfo("Asia/Tokyo")


def fetch_text(url: str, timeout: int = 15) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; JemiNewspaper/1.0)"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_rss_items(query: str, limit: int = 4) -> list[dict]:
    encoded = urllib.parse.quote(query)
    url = f"https://news.google.com/rss/search?q={encoded}&hl=ja&gl=JP&ceid=JP:ja"
    try:
        xml_str = fetch_text(url)
        root = ET.fromstring(xml_str)
        items = []
        for item in root.findall(".//item")[:limit]:
            title = (item.findtext("title") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            items.append({"title": title, "pubDate": pub_date})
        return items
    except Exception as e:
        return [{"title": f"（取得エラー: {e}）", "pubDate": ""}]


def fetch_otake_weather() -> tuple[str, str]:
    # 気象庁の広島県予報JSON（大竹市は広島県西部エリア）
    url = "https://www.jma.go.jp/bosai/forecast/data/forecast/340000.json"
    try:
        data = json.loads(fetch_text(url))
        area_weather = data[0]["timeSeries"][0]["areas"][0]
        weathers = area_weather.get("weathers", [])
        today_weather = weathers[0] if weathers else "情報取得中"
        today_weather = re.sub(r"\s+", " ", today_weather).strip()
        return today_weather, "気温差や風向きに気をつけて、羽織れるものがあると安心だよ！"
    except Exception:
        return "広島県・大竹市エリアの天気（取得中）", "朝晩と日中の気温差をチェックしてね！"


def call_gemini_if_available(prompt: str) -> str | None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    models = ["gemini-3.1-flash-lite", "gemini-2.0-flash"]
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
        req = urllib.request.Request(
            url, data=body, headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                if resp.status == 200:
                    res_json = json.loads(resp.read().decode("utf-8"))
                    text = res_json["candidates"][0]["content"]["parts"][0]["text"]
                    return text.replace("```json", "").replace("```", "").strip()
        except Exception:
            continue
    return None


def main() -> None:
    now = datetime.datetime.now(JST)
    weekdays = ["月", "火", "水", "木", "金", "土", "日"]
    date_str = f"{now.year}年{now.month}月{now.day}日({weekdays[now.weekday()]})"

    weather_str, cloth_memo = fetch_otake_weather()
    top_news = fetch_rss_items("日本 ニュース 主要", limit=4)
    chem_news = fetch_rss_items("化学 OR 科学 OR 新素材 OR 電池", limit=3)
    econ_news = fetch_rss_items("日経平均 OR ドル円 OR 株式市場 OR NISA", limit=3)
    idol_news = fetch_rss_items("M!LK OR EBiDAN", limit=3)

    fallback_data = {
        "date": date_str,
        "weather": weather_str,
        "clothMemo": cloth_memo,
        "nikkei": "RSSから取得中",
        "topix": "RSSから取得中",
        "usdjpy": "RSSから取得中",
        "econMemo": econ_news[0]["title"] if econ_news else "経済ニュースを確認しよう",
        "highlights": [
            top_news[0]["title"] if len(top_news) > 0 else "今日の注目ニュースをチェック！",
            chem_news[0]["title"] if len(chem_news) > 0 else "化学・サイエンスの話題をチェック！",
            econ_news[0]["title"] if len(econ_news) > 0 else "マーケット・為替の話題をチェック！",
        ],
        "news1Title": top_news[0]["title"] if top_news else "今日の注目ニュース",
        "news1Body": "\n".join([f"・{n['title']}" for n in top_news[:3]]) or "ニュースを読み込み中",
        "news2Title": chem_news[0]["title"] if chem_news else "化学トピック",
        "news2Body": "\n".join([f"・{n['title']}" for n in chem_news]) or "化学ニュースを読み込み中",
        "news2Simple": "🔰 簡単に言うと：身の回りの素材や技術がどう進化しているか見えるニュースだよ！",
        "news3Title": econ_news[0]["title"] if econ_news else "投資・経済トピック",
        "news3Body": "\n".join([f"・{n['title']}" for n in econ_news]) or "経済ニュースを読み込み中",
        "news3Simple": "🔰 簡単に言うと：金利や為替、企業の動きがこれからの暮らしや資産につながるよ！",
        "news4Body": "\n".join([f"・{n['title']}" for n in idol_news]) or "最新の出演・リリース情報をチェックしよう！",
        "news5Title": "コーヒーブレイク豆知識",
        "news5Body": "1日の中で少しだけ立ち止まって深呼吸すると、頭の中がスッキリ整理されるよ。今日も自分のペースでいこう〜！",
    }

    prompt = f"""あなたは「じぇみちゃん新聞」の編集長です。以下の情報をもとに、本日の新聞JSONを作成してください。マークダウンは使わず、純粋なJSONのみを返してください。
日付: {date_str}
天気: {weather_str}
主要ニュース候補: {json.dumps(top_news, ensure_ascii=False)}
化学ニュース候補: {json.dumps(chem_news, ensure_ascii=False)}
経済ニュース候補: {json.dumps(econ_news, ensure_ascii=False)}
M!LK・EBiDAN候補: {json.dumps(idol_news, ensure_ascii=False)}

出力キー（すべて文字列、highlightsのみ文字列3つの配列）:
date, weather, clothMemo, nikkei, topix, usdjpy, econMemo, highlights,
news1Title, news1Body, news2Title, news2Body, news2Simple,
news3Title, news3Body, news3Simple, news4Body, news5Title, news5Body
"""

    gemini_raw = call_gemini_if_available(prompt)
    final_data = fallback_data
    if gemini_raw:
        try:
            parsed = json.loads(gemini_raw)
            if isinstance(parsed, dict) and parsed.get("date"):
                final_data = {**fallback_data, **parsed}
        except Exception:
            pass

    with open("news.json", "w", encoding="utf-8") as f:
        json.dump(final_data, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
