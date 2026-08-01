"""中国体彩竞彩足球 — 实时500.com数据抓取"""
import re, json, logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent / "data"

def get_schedule(force_refresh=False):
    """获取竞彩足球赛程（优先500.com实时抓取，失败用缓存）"""
    cache_file = DATA_DIR / "ticai_cache.json"

    if not force_refresh and cache_file.exists():
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                cached = json.load(f)
            age = time_since(cached.get("scraped_at", ""))
            if age < 3600:  # 1小时有效期
                return {"source": "cache", "total": len(cached.get("matches", [])), "matches": cached.get("matches", [])}
        except Exception:
            pass

    matches = _fetch_500()
    if matches:
        data = {"matches": matches, "scraped_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "total": len(matches)}
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return {"source": "500.com", "total": len(matches), "matches": matches}

    # Fallback: use cache even if expired
    if cache_file.exists():
        with open(cache_file, "r", encoding="utf-8") as f:
            cached = json.load(f)
        return {"source": "expired_cache", "total": len(cached.get("matches", [])), "matches": cached.get("matches", [])}

    return {"source": "none", "total": 0, "matches": []}


def _fetch_500():
    """从500.com竞彩页面抓取真实赛程+SP赔率"""
    import urllib.request
    try:
        req = urllib.request.Request(
            "https://trade.500.com/jczq/",
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        )
        rsp = urllib.request.urlopen(req, timeout=15)
        html = rsp.read().decode("gb2312", errors="replace")
    except Exception as e:
        logger.warning(f"500.com HTTP failed: {e}")
        return None

    matches = []
    # Find all match rows with data attributes
    trs = re.findall(r'<tr class="bet-tb-tr"([^>]*?)>(.*?)</tr>', html, re.DOTALL)

    for tag_html, row_html in trs:
        attrs = dict(re.findall(r'data-(\w+)="([^"]*)"', tag_html))

        # Extract SP values from data-sp attributes in <p class="betbtn">
        sp_all = []
        for m in re.finditer(r'data-sp="(\d+\.\d+)"', row_html):
            sp_all.append(float(m.group(1)))
        # First 3 = normal SP (win/draw/lose), next 3 = handicap SP
        sp_win = sp_all[0] if len(sp_all) >= 1 else None
        sp_draw = sp_all[1] if len(sp_all) >= 2 else None
        sp_lose = sp_all[2] if len(sp_all) >= 3 else None
        sp_h_win = sp_all[3] if len(sp_all) >= 4 else None
        sp_h_draw = sp_all[4] if len(sp_all) >= 5 else None
        sp_h_lose = sp_all[5] if len(sp_all) >= 6 else None

        match = {
            "match_id": attrs.get("id", ""),
            "home": attrs.get("homesxname", ""),
            "away": attrs.get("awaysxname", ""),
            "league": attrs.get("simpleleague", ""),
            "kickoff": f"{attrs.get('matchdate', '')} {attrs.get('matchtime', '')}",
            "handicap": int(attrs.get("rangqiu", 0)) if attrs.get("rangqiu", "").lstrip("+-").isdigit() else 0,
            "status": "未开赛",
            "sp_win": sp_win,
            "sp_draw": sp_draw,
            "sp_lose": sp_lose,
            "sp_h_win": sp_h_win,
            "sp_h_draw": sp_h_draw,
            "sp_h_lose": sp_h_lose,
        }
        matches.append(match)

    logger.info(f"500.com scraped: {len(matches)} matches, {sum(1 for m in matches if m['sp_win'])} with SP")
    return matches


def get_odds(match_id):
    """获取单场比赛赔率"""
    s = get_schedule()
    for m in s.get("matches", []):
        if m["match_id"] == match_id:
            return m
    return None


def time_since(date_str):
    """计算距今秒数"""
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S")
        return (datetime.now() - dt).total_seconds()
    except Exception:
        return 99999


# ===== 包装类（供 app.py 使用） =====
class TiCaiManager:
    def get_schedule(self):
        s = get_schedule()
        return s.get("matches", [])

    def fetch_live(self):
        result = get_schedule(force_refresh=True)
        return result.get("total", 0)
