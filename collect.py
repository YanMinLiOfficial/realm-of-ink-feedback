"""按相邻的 Steam 补丁公告切分评论。例子见 README.md。"""
import argparse
import json
import time
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen


def utc(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


def save(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def api(route, params):
    url = "https://api.steampowered.com/" + route + "/?" + urlencode(params)
    for retry in range(3):
        time.sleep(1)
        try:
            with urlopen(url, timeout=25) as response:
                return json.load(response)
        except HTTPError as err:
            if err.code not in (429, 502, 503, 504) or retry == 2:
                raise
            delay = err.headers.get("Retry-After", "")
            time.sleep(int(delay) if delay.isdigit() else 5 * (retry + 1))


def is_patch(appid, item):
    if "patchnotes" in (item.get("tags") or []):
        return True
    # 《墨境》部分正式补丁公告没有标签，限定游戏和标题，排除预告及 DLC 发售消息。
    return appid == 2597080 and bool(re.match(
        r"^(?:Realm of Ink\s*[-–—:]\s*)?Version\s+\d+(?:\.\d+)+\s+Update Notes\b",
        item["title"], re.IGNORECASE))


def patches(appid, before, needed):
    found = {}
    for _ in range(20):
        params = dict(appid=appid, feeds="steam_community_announcements", count=100)
        if before:
            params["enddate"] = before
        items = api("ISteamNews/GetNewsForApp/v2", params)["appnews"]["newsitems"]
        if not items:
            break
        for item in items:
            if is_patch(appid, item):
                found[item["gid"]] = item
        if len(found) >= needed:
            break
        oldest = min(i["date"] for i in items)
        if before and oldest >= before:
            break
        before = oldest
    return sorted(found.values(), key=lambda p: p["date"], reverse=True)[:needed]


def collect(appid, lang, start, end, folder):
    folder.mkdir(parents=True, exist_ok=True)
    data = folder / "reviews.json"
    if data.exists():
        return json.loads(data.read_text(encoding="utf-8"))
    state = folder / "progress.json"
    progress = json.loads(state.read_text(encoding="utf-8")) if state.exists() else {}
    rows = progress.get("rows", {})
    cursor = progress.get("cursor", "*")
    expected = progress.get("expected")
    seen = set()
    while cursor:
        if cursor in seen:
            raise RuntimeError("Steam 重复返回同一个分页游标，请稍后重试")
        seen.add(cursor)
        query = dict(appid=appid, filter=1, languages=[lang], purchase_type=1,
                     date_range_start=start, date_range_end=end-1, num_per_page=100,
                     cursor=cursor)
        result = api("IUserReviewsService/GetAppReviews/v1",
                     {"input_json": json.dumps(query, separators=(",", ":"))})["response"]
        if expected is None:
            expected = result.get("total_matching")
        page = result.get("reviews", [])
        if not page:
            if not rows and result.get("total_matching", 0):
                raise RuntimeError("Steam 返回空页，但报告存在评论")
            break
        for review in page:
            if not start <= review["timestamp_created"] < end:
                raise ValueError("评论超出请求区间，请检查 Steam 接口")
            rid = str(review["recommendationid"])
            # 不保留玩家账号、当前游玩时长和事后累积的有用票数。
            rows[rid] = dict(id=rid, created=review["timestamp_created"],
                             updated=review["timestamp_updated"], text=review["review"],
                             positive=review.get("voted_up", False), language=review["language"])
        cursor = result.get("cursor")
        if expected and len(rows) >= expected:
            cursor = None
        save(state, dict(cursor=cursor, rows=rows, expected=expected))
        print(folder.name, "已读取", len(rows), flush=True)
    if expected is not None and len(rows) != expected:
        raise RuntimeError(f"Steam 匹配数 {expected} 与去重后数量 {len(rows)} 不一致，保留分页进度")
    kept = [r for r in rows.values() if r["updated"] < end]
    summary = dict(start_utc=utc(start), cutoff_utc=utc(end), fetched=len(rows), total_matching=expected,
                   excluded_edited=len(rows)-len(kept), kept=len(kept))
    save(data, dict(summary=summary, reviews=kept))
    if state.exists():
        state.unlink()
    return dict(summary=summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("appid", type=int)
    parser.add_argument("--before", help="只看该日期 UTC 零点前发布的公告，格式 YYYY-MM-DD")
    parser.add_argument("--windows", type=int, default=1)
    parser.add_argument("--lang", default="schinese")
    parser.add_argument("--out", type=Path, default=Path("data"))
    args = parser.parse_args()
    if args.windows < 1 or not args.lang.isalpha():
        parser.error("windows 必须为正数，lang 需为 Steam 语言代码")
    before = (int(datetime.strptime(args.before, "%Y-%m-%d").replace(
        tzinfo=timezone.utc).timestamp()) if args.before else None)
    news = patches(args.appid, before, args.windows+1)
    if len(news) < 2:
        parser.error("未识别到两个补丁公告，需核对该游戏的公告标记")
    if len(news) <= args.windows:
        print("可用区间少于请求数量，仅处理", len(news)-1, "个区间")
    for later, earlier in zip(news, news[1:]):
        start, end = earlier["date"], later["date"]
        if start >= end:
            raise ValueError("补丁发布时间重叠，请人工核对")
        folder = args.out / str(args.appid) / args.lang / f"{start}-{end}"
        result = collect(args.appid, args.lang, start, end, folder)
        # 后续公告只用于评估，不能传给待评测的模型。
        save(folder / "evaluation.json", {"previous_title": earlier["title"], "next_patch": later})
        print(earlier["title"], "→", later["title"], result["summary"], flush=True)


if __name__ == "__main__":
    main()
