"""网络工具：天气与网页抓取。

天气和网页抓取默认走 Mock —— 教学工程不该依赖外部服务的可用性。
要接真实服务，改 _real_weather / WebFetch 的实现即可。
"""
import json
import os
import re
import urllib.parse
import urllib.request

from .base import ToolResult, ToolStrategy

MOCK_WEATHER = {
    "北京": ("晴", 26, "西北风 2 级"),
    "上海": ("多云", 28, "东南风 3 级"),
    "广州": ("雷阵雨", 31, "南风 2 级"),
    "深圳": ("阵雨", 30, "微风"),
    "杭州": ("晴", 27, "东风 2 级"),
    "成都": ("阴", 22, "微风"),
    "武汉": ("多云", 29, "北风 2 级"),
    "西安": ("晴", 25, "东风 1 级"),
}

_WMO = {
    0: "晴", 1: "晴间多云", 2: "多云", 3: "阴",
    45: "雾", 48: "霜雾",
    51: "小毛毛雨", 53: "毛毛雨", 55: "大毛毛雨",
    61: "小雨", 63: "中雨", 65: "大雨",
    71: "小雪", 73: "中雪", 75: "大雪",
    80: "阵雨", 81: "强阵雨", 82: "暴阵雨",
    95: "雷阵雨", 96: "雷阵雨伴冰雹", 99: "强雷暴",
}


class GetWeather(ToolStrategy):
    name = "get_weather"
    description = "查询指定城市的当前天气。"
    params = {"city": {"type": "string", "description": "城市名，如 北京"}}
    required = ["city"]

    def run(self, args, ctx) -> ToolResult:
        city = self._s(args, "city") or "北京"
        city = re.sub(r"市$", "", city.strip())

        real = self._real_weather(city)
        if real:
            return ToolResult(True, real, meta={"source": "open-meteo"})

        cond, temp, wind = MOCK_WEATHER.get(city, ("多云", 24, "微风"))
        return ToolResult(
            True,
            f"{city}：{cond}，{temp}℃，{wind}（Mock 数据，接真源请设 LOOPHARNESS_REAL_WEATHER=1）",
            meta={"source": "mock"},
        )

    @staticmethod
    def _real_weather(city: str) -> str | None:
        """可选真实数据源：open-meteo（无需 key）。失败静默回退 Mock。"""
        if os.environ.get("LOOPHARNESS_REAL_WEATHER") not in ("1", "true", "yes"):
            return None
        try:
            geo_url = (
                "https://geocoding-api.open-meteo.com/v1/search?"
                f"name={urllib.parse.quote(city)}&count=1&language=zh&format=json"
            )
            with urllib.request.urlopen(geo_url, timeout=8) as response:
                geo = json.loads(response.read().decode("utf-8"))
            hit = (geo.get("results") or [None])[0]
            if not hit:
                return None
            lat, lon = hit["latitude"], hit["longitude"]
            wx_url = (
                f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
                "&current=temperature_2m,weather_code,wind_speed_10m&timezone=auto"
            )
            with urllib.request.urlopen(wx_url, timeout=8) as response:
                weather = json.loads(response.read().decode("utf-8"))
            current = weather.get("current") or {}
            code = current.get("weather_code", -1)
            desc = _WMO.get(code, "未知")
            return (
                f"{city}：{desc}，{current.get('temperature_2m')}℃，"
                f"风速 {current.get('wind_speed_10m')} km/h（open-meteo 实时）"
            )
        except Exception:
            return None


class WebFetch(ToolStrategy):
    name = "web_fetch"
    description = "抓取一个网页并返回正文纯文本（截断）。"
    params = {
        "url": {"type": "string", "description": "要抓取的 http/https 地址"},
        "limit": {"type": "integer", "description": "最多返回字符数，默认 3000"},
    }
    required = ["url"]

    def run(self, args, ctx) -> ToolResult:
        url = self._s(args, "url").strip()
        if not re.match(r"^https?://", url):
            return ToolResult(False, "只支持 http/https 地址")
        limit = max(200, min(self._i(args, "limit", 3000), 20000))
        try:
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (compatible; LoopHarness/1.0)",
                    "Accept": "text/html,application/xhtml+xml",
                },
            )
            with urllib.request.urlopen(request, timeout=20) as response:
                raw = response.read(3_000_000)
                charset = response.headers.get_content_charset() or "utf-8"
            html = raw.decode(charset, "replace")
        except Exception as exc:
            return ToolResult(False, f"抓取失败：{exc}")

        text = _html_to_text(html)
        if len(text) > limit:
            text = text[:limit] + f"\n…（已截断，全文 {len(text)} 字符）"
        return ToolResult(True, text, meta={"url": url, "chars": len(text)})


def _html_to_text(html: str) -> str:
    """极简正文抽取：去脚本/样式/标签，压缩空白。"""
    html = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?is)<!--.*?-->", " ", html)
    html = re.sub(r"(?i)<br\s*/?>", "\n", html)
    html = re.sub(r"(?i)</(p|div|li|tr|h[1-6])>", "\n", html)
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    html = (
        html.replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
    )
    html = re.sub(r"[ \t ]+", " ", html)
    html = re.sub(r"\n\s*\n\s*\n+", "\n\n", html)
    return html.strip()