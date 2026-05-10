import sys
import os
import threading
import time
from datetime import datetime

PROJECT_DIR = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(PROJECT_DIR, "src"))

from config import load_config


class SpirePetApp:
    """杀戮尖塔2故障机器人桌宠应用。"""

    def __init__(self):
        from advisor import DeepSeekAdvisor
        from pet import SpireDesktopPet
        from recognizer import ScreenRecognizer

        config = load_config()
        api_key = config["deepseek_api_key"]
        if config["tesseract_cmd"]:
            os.environ["TESSERACT_CMD"] = config["tesseract_cmd"]

        self.pet = SpireDesktopPet(
            on_toggle_monitor=self.toggle_monitoring,
            on_request_advice=self.request_advice,
            on_request_view=self.request_view,
            on_capture_sample=self.capture_sample,
            on_show_debug=self.show_debug,
        )
        self.recognizer = ScreenRecognizer()
        self.advisor = DeepSeekAdvisor(api_key)

        self.current_game_state = {}
        self.is_monitoring = False
        self.monitor_thread = None
        self.last_auto_advice_at = 0

        if not api_key:
            self.pet.add_log("配置", "未设置 DEEPSEEK_API_KEY。AI建议按钮会提示你配置环境变量。")

    def toggle_monitoring(self):
        if self.is_monitoring:
            self.stop_monitoring()
        else:
            self.start_monitoring()

    def start_monitoring(self):
        if self.is_monitoring:
            return

        self.is_monitoring = True
        self.pet.set_monitoring(True)
        self.pet.show_message("监控已启动：我会低频观察，不会一直烧 token。")

        def monitor_loop():
            while self.is_monitoring:
                try:
                    game_state = self.recognizer.recognize_game_state()
                    if game_state:
                        changed = self.has_state_changed(game_state)
                        self.current_game_state = game_state
                        self.pet.root.after(0, lambda s=game_state: self.pet.update_game_state(s))
                        if changed:
                            self.pet.root.after(0, lambda s=game_state: self.pet.add_log("识别", self.format_state_summary(s)))
                            self.auto_advice(game_state)

                    time.sleep(8)
                except Exception as e:
                    self.pet.root.after(0, lambda err=e: self.pet.add_log("错误", f"监控失败：{err}"))
                    time.sleep(5)

        self.monitor_thread = threading.Thread(target=monitor_loop, daemon=True)
        self.monitor_thread.start()

    def stop_monitoring(self):
        self.is_monitoring = False
        self.pet.set_monitoring(False)
        self.pet.show_message("监控已停止。")

    def has_state_changed(self, new_state):
        if not self.current_game_state:
            return True
        for key in ["current_hp", "energy", "floor", "phase", "hand", "draw_pile_count", "discard_pile_count"]:
            if key in new_state and new_state[key] != self.current_game_state.get(key):
                return True
        return False

    def auto_advice(self, game_state):
        """后台只做必要提示，避免轮询式调用 AI。"""
        now = time.time()
        hp = game_state.get("current_hp") or 0
        max_hp = game_state.get("max_hp") or 75
        phase = game_state.get("phase")

        if max_hp and hp and hp / max_hp <= 0.35:
            self.pet.root.after(0, lambda: self.pet.show_message("生命值偏低。路线和出牌先按保命权重处理。", 5000))

        should_query = (
            phase in {"card_reward", "shop", "map", "rest"}
            and now - self.last_auto_advice_at >= 120
            and self.advisor.has_api_key
        )
        if should_query:
            self.last_auto_advice_at = now
            self.request_advice(context=f"自动触发：当前疑似处于 {phase} 场景，请给一个简短决策。", source="auto")

    def request_view(self, view_name):
        labels = {
            "hand": "手牌",
            "deck": "牌库",
            "draw": "抽牌堆",
            "discard": "弃牌堆",
            "map": "路线",
            "shop": "商店",
            "upgrade": "敲牌",
        }
        label = labels.get(view_name, view_name)
        self.pet.show_message(f"请求查看{label}：正在重新识别画面...")

        def worker():
            state = self.recognizer.recognize_game_state(view_hint=view_name)
            if state:
                self.current_game_state = state
                self.pet.root.after(0, lambda: self.pet.update_game_state(state))
                self.pet.root.after(0, lambda: self.pet.add_log("识别", self.format_state_summary(state, view_name)))
                if state.get("debug_image"):
                    self.pet.root.after(0, lambda p=state["debug_image"]: self.pet.add_log("调试图", p))
            else:
                self.pet.root.after(0, lambda: self.pet.show_message("没读到有效画面。把游戏窗口露出来后再点一次。"))

        threading.Thread(target=worker, daemon=True).start()

    def request_advice(self, context="", source="manual"):
        self.pet.show_message("正在读取尖塔状态...")

        def worker():
            state = self.recognizer.recognize_game_state()
            if state:
                self.current_game_state = state
                self.pet.root.after(0, lambda: self.pet.update_game_state(state))
                if state.get("debug_image"):
                    self.pet.root.after(0, lambda p=state["debug_image"]: self.pet.add_log("调试图", p))
            else:
                state = self.current_game_state

            if not state:
                self.pet.root.after(0, lambda: self.pet.show_message("还没有可靠状态。请先让游戏画面可见，或点“识别”。"))
                return

            result = self.advisor.get_advice(state, context=context or "请根据当前识别到的状态给出本次最重要的决策。", source=source)
            if result["success"]:
                prefix = "缓存建议" if result.get("from_cache") else "AI建议"
                self.pet.root.after(0, lambda: self.pet.add_log(prefix, result["advice"]))
                self.pet.root.after(0, lambda: self.pet.show_message(result["advice"], 9000))
            else:
                self.pet.root.after(0, lambda: self.pet.add_log("AI", result["error"]))
                self.pet.root.after(0, lambda: self.pet.show_message(result["error"], 6000))

        threading.Thread(target=worker, daemon=True).start()

    def capture_sample(self):
        def worker():
            path = self.recognizer.capture_training_sample()
            if path:
                self.pet.root.after(0, lambda: self.pet.add_log("采集", f"已保存训练截图：{path}"))
                self.pet.root.after(0, lambda: self.pet.show_message("训练截图已保存。之后可以拿它标 YOLO 框。"))
            else:
                self.pet.root.after(0, lambda: self.pet.show_message("截图失败，请确认游戏画面可见。"))

        threading.Thread(target=worker, daemon=True).start()

    def show_debug(self):
        path = getattr(self.recognizer, "last_debug_path", None)
        if not path or not os.path.exists(path):
            self.pet.show_message("还没有调试图。先点一次“识别”或“建议”。")
            return
        self.pet.add_log("调试图", path)
        try:
            os.startfile(path)
        except Exception:
            self.pet.show_message(f"最近调试图：{path}", 7000)

    def format_state_summary(self, state, view_name=""):
        hand = ", ".join(state.get("hand") or []) or "未识别"
        return (
            f"{datetime.now().strftime('%H:%M:%S')} "
            f"角色 {state.get('character', '?')}，"
            f"HP {state.get('current_hp', '?')}/{state.get('max_hp', '?')}，"
            f"能量 {state.get('energy', '?')}，金币 {state.get('gold', '?')}，"
            f"楼层 {state.get('floor', '?')}，"
            f"抽/弃/牌库 {state.get('draw_pile_count', '?')}/"
            f"{state.get('discard_pile_count', '?')}/{state.get('deck_count', '?')}，"
            f"手牌：{hand}"
        )

    def run(self):
        self.pet.show_message("鸡煲上线。双击或右键打开菜单。", 5000)
        if self.advisor.has_api_key:
            threading.Thread(target=self._test_api_connection, daemon=True).start()
        self.pet.run()

    def _test_api_connection(self):
        success, msg = self.advisor.test_connection()
        self.pet.root.after(0, lambda: self.pet.add_log("DeepSeek", msg))
        if success:
            self.pet.root.after(0, lambda: self.pet.show_message("DeepSeek 已连接。"))


def run_checks():
    print("[check] Python executable:", sys.executable)

    try:
        import pyautogui  # noqa: F401
        import pytesseract
        from PIL import Image
        import cv2  # noqa: F401
        import numpy  # noqa: F401
        import requests  # noqa: F401
        print("[check] Python dependencies: OK")
    except ImportError as exc:
        print(f"[check] Missing Python dependency: {exc}")
        return 1

    try:
        config = load_config()
        print("[check] DeepSeek key:", "OK" if config.get("deepseek_api_key") else "MISSING")
        tesseract_cmd = config.get("tesseract_cmd", "")
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
        print("[check] Tesseract path:", pytesseract.pytesseract.tesseract_cmd)
        print("[check] Tesseract version:", pytesseract.get_tesseract_version())
    except Exception as exc:
        print(f"[check] Tesseract/config check failed: {exc}")
        return 1

    try:
        asset_path = os.path.join(PROJECT_DIR, "assets", "jibao_pet.png")
        image = Image.open(asset_path)
        corner_alpha = image.convert("RGBA").getpixel((0, 0))[3]
        if corner_alpha != 0:
            print(f"[check] Pet asset corner is not transparent: alpha={corner_alpha}")
            return 1
        print("[check] Pet asset: OK", asset_path)
    except Exception as exc:
        print(f"[check] Pet asset check failed: {exc}")
        return 1

    try:
        from recognizer import ScreenRecognizer
        recognizer = ScreenRecognizer()
        print("[check] Detector status:", recognizer.detector.status)
        cards = recognizer.parse_card_names("Bash Neutralize Zap Eruption Claw")
        character = recognizer.detect_character("Bash Burning Blood")
        print("[check] Recognizer sample cards:", ", ".join(cards))
        print("[check] Recognizer sample character:", character)
    except Exception as exc:
        print(f"[check] Recognizer check failed: {exc}")
        return 1

    print("[check] All checks passed.")
    return 0

def main():
    if "--check" in sys.argv:
        raise SystemExit(run_checks())
    print("=" * 50)
    print("杀戮尖塔2 - 故障机器人桌宠")
    print("=" * 50)
    try:
        import pyautogui
        import pytesseract
        from PIL import Image
        import requests
        print("依赖检查通过")
    except ImportError as e:
        print(f"缺少依赖: {e}")
        print("pip install -r requirements.txt")
        input("按回车键退出...")
        return

    app = SpirePetApp()
    app.run()


if __name__ == "__main__":
    main()
