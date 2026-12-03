"""QQ 等级加速 - 第一步：进入「额外活跃」任务列表。

当前只实现入口导航，不做具体任务：
  启动 QQ -> 点头像 -> 点等级页 -> 点「额外活跃」-> 停在任务列表并保存 OCR 结果。

后续每个任务的实现方式不同，等入口稳定后再逐个补。

已记录的等级加速规则：
  每日提升的等级天数 = 基础活跃天数 × 付费加速倍数 + 额外活跃天数。

  基础活跃天数：
    - QQ电脑版当天累计登录满 2 小时：+0.5 天
    - QQ手机版当天连续登录满 6 小时：+1 天
    - 当天在线时长计算区间：00:00-23:59

  额外活跃天数：
    - 做任务可获得额外活跃天数。
    - 每个人的任务列表每日只刷新一次，每日 0 点更新当天任务列表。
    - 在 00:00-23:59 内完成任务，对应活跃天数才会计入当日加速天数。
    - 完成等级任务后，必须回到等级页面触发加速，才算加速成功。

  暂停加速说明：
    - 账号被平台冻结时，冻结期内 QQ 等级成长全面暂停，等级加速任务、
      等级加速包等成长相关道具和特权均不生效。
    - 账号恢复正常后，从次日起重新开始等级成长；冻结期内应成长的等级、
      等级加速特权等不会恢复。
"""

import json
import os
import sys
import time
from datetime import datetime
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

for _stream in (sys.stdout, sys.stderr):
    _reconfigure = getattr(_stream, "reconfigure", None)
    if callable(_reconfigure):
        _reconfigure(encoding="utf-8")

from mobileauto.paths import RUNTIME_DIR, ensure_runtime_dirs

ensure_runtime_dirs()

APP_PACKAGE = os.environ.get("MOBILEAUTO_PACKAGE", "com.tencent.mobileqq")
POLL = 0.5
MAX_STEPS = int(os.environ.get("QQ_LEVEL_MAX_STEPS", "90"))
TAP_GAP = 0.35
LOG_FILE = os.path.join(RUNTIME_DIR, "qq_level_live.log")
DEBUG_DIR = os.path.join(RUNTIME_DIR, "debug_clicks")
REPORT_FILE = os.path.join(RUNTIME_DIR, "qq_level_extra_tasks.json")
RULES_FILE = os.path.join(RUNTIME_DIR, "qq_level_rules.json")
FREE_TASKS_FILE = os.path.join(RUNTIME_DIR, "qq_level_free_tasks.json")
LINE = "=" * 58

QQ_LEVEL_RULES = {
    "formula": "每日提升的等级天数 = 基础活跃天数 × 付费加速倍数 + 额外活跃天数",
    "basic_active_days": [
        {"task": "QQ电脑版当天累计登录满2小时", "days": 0.5},
        {"task": "QQ手机版当天连续登录满6小时", "days": 1.0},
    ],
    "time_window": "00:00-23:59",
    "extra_active": [
        "做任务可获得额外活跃天数",
        "任务列表每日只刷新一次，每日0点更新当天任务列表",
        "在00:00-23:59内完成任务，对应天数才计入当日加速天数",
        "完成等级任务后需回到等级页面触发加速，方可加速成功",
    ],
    "pause": [
        "账号被平台冻结时，冻结期内QQ等级成长全面暂停",
        "冻结期内等级加速任务、等级加速包等成长相关道具和特权均不生效",
        "账号恢复正常后从次日起重新恢复等级成长",
        "冻结期间应成长的等级、等级加速特权等不会恢复",
    ],
    "free_task_note": "以下是免费任务目标；额外活跃当天显示上限为0.5天，任务完成后仍需回到等级页触发加速",
}

FREE_EXTRA_TASKS = [
    {"key": "publish_qzone_post", "name": "发布一条空间说说", "reward": "+0.5天", "button": "去完成", "kind": "free", "status": "todo"},
    {"key": "daily_sign_in", "name": "去日签打卡一次卡", "reward": "+0.5天", "button": "去打卡", "kind": "free", "status": "todo"},
    {"key": "read_free_novel", "name": "去看免费小说", "reward": "看3分钟增加0.5天", "button": "去完成", "kind": "free", "status": "todo"},
    {"key": "login_qfarm", "name": "每日登录QQ经典农场", "reward": "+0.5天", "button": "去完成", "kind": "free", "status": "todo"},
    {"key": "get_vip_coupon", "name": "去QQ会员福利社领福利券", "reward": "+0.5天", "button": "去完成", "kind": "free", "status": "todo"},
    {"key": "video_task", "name": "完成视频任务获得加速时长", "reward": "+0.5天", "button": "去完成", "kind": "free", "status": "todo"},
    {"key": "try_mini_game", "name": "体验任一款小游戏15s", "reward": "+0.5天", "button": "去完成", "kind": "free", "status": "todo"},
    {"key": "browse_qzone_feeds", "name": "浏览十条空间好友动态", "reward": "+0.5天", "button": "去完成", "kind": "free", "status": "todo"},
    {"key": "listen_music_coins", "name": "听歌领金币兑换加速", "reward": "+0.5天", "button": "去完成", "kind": "free", "status": "todo"},
]

device: Any = None
engine: Any = None
screen_size = (1080, 1920)
last_tap_time = 0.0
state = "INIT"


def _write(line):
    print(line, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def log(msg):
    _write(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")


def log_box(title, *lines):
    _write("")
    _write(LINE)
    _write(f"  {title}")
    for line in lines:
        _write(f"  {line}")
    _write(LINE)
    _write("")


def log_state(old, new, keywords=None):
    kw = ", ".join((keywords or [])[:3])
    _write(f"[{datetime.now().strftime('%H:%M:%S')}] 页面: {old} -> {new}" + (f"   [{kw}]" if kw else ""))


def log_action(label, x=None, y=None):
    pos = f" @({int(x)},{int(y)})" if x is not None and y is not None else ""
    log(f"  -> {label}{pos}")


def log_detail(msg):
    log(f"     {msg}")


def log_result(ok, label, extra=""):
    mark = "[OK]" if ok else "[FAIL]"
    log(f"     {mark} {label}" + (f"  {extra}" if extra else ""))


def ocr(img):
    global engine
    if engine is None:
        from rapidocr_onnxruntime import RapidOCR
        engine = RapidOCR()
    import cv2

    h, w = img.shape[:2]
    scale = 1.0
    work = img
    if w > 960:
        scale = 960.0 / w
        work = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    result, _ = engine(work)
    items = []
    for row in result or []:
        if not row or len(row) < 3:
            continue
        box, text, score = row[0], row[1], float(row[2])
        pts = [(float(p[0]) / scale, float(p[1]) / scale) for p in box]
        items.append({
            "text": str(text),
            "score": round(float(score), 3),
            "cx": int(sum(p[0] for p in pts) / len(pts)),
            "cy": int(sum(p[1] for p in pts) / len(pts)),
        })
    return items


def has(items, keys, exclude=None):
    for item in items:
        text = item["text"]
        if exclude and any(word in text for word in exclude):
            continue
        if any(key in text for key in keys):
            return item
    return None


def has_all(items, groups):
    return all(has(items, group) for group in groups)


def has_in_band(items, keys, y1, y2, exclude=None):
    """只在屏幕纵向区间内找 OCR 项，避免点到同名的其他区域。"""
    h = screen_size[1]
    for item in items:
        text = item["text"]
        if exclude and any(word in text for word in exclude):
            continue
        if not (h * y1 <= item["cy"] <= h * y2):
            continue
        if any(key in text for key in keys):
            return item
    return None


def brief(items):
    keys = ["消息", "联系人", "动态", "头像", "相册", "会员中心", "资料完成度",
            "我的等级", "今日加速", "额外活跃", "去完成", "去添加", "去打卡", "已完成"]
    words = [item["text"] for item in items if any(key in item["text"] for key in keys)]
    return words[:6]


def tap(x, y, label=""):
    global last_tap_time
    if device is None:
        return False
    now = time.time()
    if now - last_tap_time < TAP_GAP:
        return False
    device.click(int(x), int(y))
    last_tap_time = now
    log_action(label, x, y)
    return True


def tap_item(item, label=""):
    if not item:
        return False
    return tap(item["cx"], item["cy"], label or item["text"])


def tap_ratio(rx, ry, label):
    return tap(screen_size[0] * rx, screen_size[1] * ry, label)


def save_debug(img, tag):
    try:
        import cv2
        os.makedirs(DEBUG_DIR, exist_ok=True)
        cv2.imwrite(os.path.join(DEBUG_DIR, f"qq_level_{tag}_{int(time.time())}.png"), img)
    except Exception:
        pass


def classify(items):
    # 已进入额外活跃任务列表：同时出现顶部卡片和任务按钮
    if has(items, ["额外活跃"]) and has(items, ["去完成", "去添加", "去打卡", "已完成"]):
        return "EXTRA"
    # 账号信息/等级页：我的等级、今日加速、额外活跃
    if has(items, ["账号信息", "我的等级", "今日加速", "去加速", "付费加倍", "日常活跃", "额外活跃"]):
        return "LEVEL"
    # 个人资料页：有资料完成度、QQ空间、我的游戏、个性名片
    if has(items, ["资料完成度", "QQ空间", "我的游戏", "个性名片", "编辑资料"]):
        return "PROFILE"
    # 个人页/侧边抽屉：相册、收藏、文件、会员中心、个性装扮
    if has(items, ["相册", "收藏", "文件", "钱包", "会员中心", "个性装扮"]):
        return "DRAWER"
    # QQ 主页：底部消息/联系人/动态导航
    if has_all(items, [["消息"], ["联系人"]]) or has(items, ["QQ", "动态", "消息"]):
        return "QQ_HOME"
    return "UNKNOWN"


def xpath_click(expressions, label):
    """优先用控件属性点头像，避免依赖固定坐标。"""
    if device is None:
        return False
    for expression in expressions:
        try:
            node = device.xpath(expression)
            if node.exists:
                node.click()
                log_action(f"{label}（XPath）")
                return True
        except Exception:
            pass
    return False


def click_avatar(items):
    """QQ 消息页左上角头像；失败则从左边缘右滑进入个人页。"""
    hit = has(items, ["头像", "个人资料", "我的资料"])
    if tap_item(hit, "点头像（OCR）"):
        return True
    if xpath_click([
        '//*[@resource-id="com.tencent.mobileqq:id/head"]',
        '//*[@content-desc contains("头像")]',
        '//*[@text="头像"]',
    ], "点头像"):
        return True
    if tap_ratio(0.10, 0.085, "点头像（左上兜底）"):
        return True
    if device is None:
        return False
    device.swipe(int(screen_size[0] * 0.02), int(screen_size[1] * 0.5),
                 int(screen_size[0] * 0.78), int(screen_size[1] * 0.5), 0.35)
    log_action("右滑进入个人页")
    return True


def click_profile_card(items):
    """个人页点头像/昵称整块卡片，避开「编辑个签」那一行。"""
    hit = has_in_band(items, ["切换账号", "DearHunger", "编辑个签"], 0.22, 0.31,
                      exclude=["编辑个签", "展示我的独特态度"])
    if hit:
        # 点卡片左侧头像区域，而不是签名输入框
        return tap(screen_size[0] * 0.15, screen_size[1] * 0.25, "点个人资料卡片")
    if xpath_click([
        '//*[@resource-id="com.tencent.mobileqq:id/profile_card"]',
        '//*[@content-desc contains("头像")]',
    ], "点个人资料卡片"):
        return True
    return tap_ratio(0.15, 0.25, "点个人资料卡片（位置兜底）")


def click_profile_level_row(items):
    """资料页点徽章/等级整行，进入账号信息页。"""
    hit = has_in_band(items, ["VIP", "SVIP", "Lv", "等级", "730"], 0.42, 0.55)
    if hit:
        return tap_item(hit, "点等级徽章行")
    if xpath_click([
        '//*[@resource-id="com.tencent.mobileqq:id/level"]',
        '//*[@content-desc contains("等级")]',
        '//*[@text contains("等级")]',
    ], "点等级徽章行"):
        return True
    return tap_ratio(0.50, 0.48, "点等级徽章行（位置兜底）")


def click_extra_active(items):
    """账号信息页点击「额外活跃」卡片。"""
    hit = has_in_band(items, ["额外活跃"], 0.60, 0.95)
    if tap_item(hit, "点额外活跃（OCR）"):
        return True
    return tap_ratio(0.84, 0.80, "点额外活跃（位置兜底）")


def scroll_down_once():
    if device is None:
        return
    device.swipe(screen_size[0] // 2, int(screen_size[1] * 0.72),
                 screen_size[0] // 2, int(screen_size[1] * 0.35), 0.4)
    log_action("向下滑动查找额外活跃")


def return_to_level_page(max_steps=12):
    """完成单个任务后调用：逐层返回到等级页，触发加速。"""
    for _ in range(max_steps):
        if device is None:
            return False
        screen = device.screenshot(format="opencv")
        if screen is not None:
            items = ocr(screen)
            if classify(items) in ("LEVEL", "EXTRA"):
                log_result(True, "回到等级页面，触发加速")
                return True
        device.press("back")
        time.sleep(0.6)
    log_result(False, "回到等级页面失败")
    return False


def write_rules():
    try:
        payload: dict[str, Any] = dict(QQ_LEVEL_RULES)
        payload["free_extra_tasks"] = FREE_EXTRA_TASKS
        with open(RULES_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        with open(FREE_TASKS_FILE, "w", encoding="utf-8") as f:
            json.dump({
                "time": datetime.now().isoformat(timespec="seconds"),
                "note": QQ_LEVEL_RULES["free_task_note"],
                "tasks": FREE_EXTRA_TASKS,
            }, f, ensure_ascii=False, indent=2)
        log_detail(f"规则已保存：{RULES_FILE}")
        log_detail(f"免费任务目标已保存：{FREE_TASKS_FILE}（{len(FREE_EXTRA_TASKS)} 项）")
    except Exception as e:
        log_detail(f"规则保存失败：{e}")


def write_report(items, status="reached_extra_active"):
    report = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "status": status,
        "app": APP_PACKAGE,
        "ocr": items,
        "rule_file": RULES_FILE,
        "reminder": "完成等级任务后需回到等级页面触发加速",
    }
    try:
        with open(REPORT_FILE, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        log_detail(f"任务列表已保存：{REPORT_FILE}")
    except Exception as e:
        log_detail(f"报告保存失败：{e}")


def main():
    global device, state, screen_size

    try:
        with open(LOG_FILE, "w", encoding="utf-8") as f:
            f.write("")
    except Exception:
        pass

    log_box(
        "QQ 等级加速 - 进入额外活跃",
        "当前只做入口导航：启动QQ -> 头像 -> 等级 -> 额外活跃",
        f"App：{APP_PACKAGE}   Ctrl+C 停止",
    )
    write_rules()
    log_detail("关键规则：完成等级任务后必须回到等级页触发加速")

    import uiautomator2 as u2

    log("连接设备...")
    address = os.environ.get("MOBILEAUTO_ADDRESS") or os.environ.get("ATX_AGENT_URL") or ""
    device = u2.connect(address) if address else u2.connect()
    try:
        screen_size = tuple(device.window_size())
    except Exception:
        screen_size = (1080, 1920)
    log(f"屏幕尺寸：{screen_size}（运行时以截图尺寸为准）")

    log(f"启动 {APP_PACKAGE}...")
    try:
        device.app_start(APP_PACKAGE)
    except Exception as e:
        log_detail(f"app_start 失败，继续尝试：{e}")
    time.sleep(3.0)

    no_progress = 0
    account_reported = False
    for step in range(MAX_STEPS):
        try:
            screen = device.screenshot(format="opencv")
            if screen is None:
                time.sleep(POLL)
                continue
            import numpy as np

            h, w = np.asarray(screen).shape[:2]
            if (w, h) != screen_size:
                screen_size = (w, h)
                log_detail(f"截图尺寸：{screen_size}")
            items = ocr(screen)
            new_state = classify(items)
            if new_state != state:
                log_state(state, new_state, brief(items))
                state = new_state
                no_progress = 0
                save_debug(screen, new_state)
            else:
                no_progress += 1

            if state == "QQ_HOME":
                click_avatar(items)
            elif state == "DRAWER":
                if not click_profile_card(items):
                    no_progress += 1
            elif state == "PROFILE":
                if not click_profile_level_row(items):
                    no_progress += 1
            elif state == "LEVEL":
                if not account_reported:
                    write_report(items, "reached_account_info")
                    log_detail("已进入账号信息页，继续点击「额外活跃」")
                    account_reported = True
                if click_extra_active(items):
                    time.sleep(1.0)
                elif no_progress >= 6 and no_progress % 4 == 0:
                    scroll_down_once()
            elif state == "EXTRA":
                log_box(
                    "已进入额外活跃任务列表",
                    f"识别到 {len(items)} 条文字",
                    REPORT_FILE,
                )
                write_report(items)
                return

            if no_progress >= 18:
                log_detail("长时间没有推进，按返回键重试")
                device.press("back")
                no_progress = 0

            time.sleep(POLL)
        except KeyboardInterrupt:
            log("已停止")
            break
        except Exception as e:
            log(f"错误：{e}")
            time.sleep(1.0)

    log_box("未进入额外活跃页面", f"共尝试 {MAX_STEPS} 步，日志：{LOG_FILE}")


if __name__ == "__main__":
    main()
