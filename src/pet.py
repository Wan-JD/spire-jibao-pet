"""
Transparent desktop pet UI.

The default state is only the pet sprite, similar to a real desktop pet. Tools,
state, and logs live in a small optional panel opened from the context menu.
"""

from datetime import datetime
import os
import tkinter as tk

from PIL import Image, ImageTk


TRANSPARENT_COLOR = "#ff00ff"


class SpireDesktopPet:
    """Floating desktop pet shell."""

    def __init__(
        self,
        on_toggle_monitor=None,
        on_request_advice=None,
        on_request_view=None,
        on_capture_sample=None,
        on_show_debug=None,
    ):
        self.on_toggle_monitor = on_toggle_monitor
        self.on_request_advice = on_request_advice
        self.on_request_view = on_request_view
        self.on_capture_sample = on_capture_sample
        self.on_show_debug = on_show_debug

        self.root = tk.Tk()
        self.root.title("鸡煲桌宠")
        self.root.overrideredirect(True)
        self.root.wm_attributes("-topmost", True)
        self.root.wm_attributes("-transparentcolor", TRANSPARENT_COLOR)
        self.root.configure(bg=TRANSPARENT_COLOR)

        self.width = 210
        self.height = 210
        self.monitoring = False
        self.game_state = {}
        self.logs = []

        self.pet_image = None
        self.canvas = None
        self.panel = None
        self.panel_status = None
        self.panel_log = None
        self.message_bubble = None

        self.drag_start_x = 0
        self.drag_start_y = 0
        self.float_direction = 1
        self.float_offset = 0

        self.setup_window()
        self.create_pet()
        self.bind_events()
        self.animate_idle()

    def setup_window(self):
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        x = screen_width - self.width - 36
        y = screen_height - self.height - 88
        self.root.geometry(f"{self.width}x{self.height}+{x}+{y}")

    def create_pet(self):
        self.canvas = tk.Canvas(
            self.root,
            width=self.width,
            height=self.height,
            bg=TRANSPARENT_COLOR,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.draw_pet()

    def draw_pet(self):
        self.canvas.delete("all")
        image = self.load_pet_image()
        if image:
            self.pet_image = ImageTk.PhotoImage(image)
            self.canvas.create_image(self.width // 2, self.height // 2 + self.float_offset, image=self.pet_image, anchor=tk.CENTER)
            return

        # Fallback doodle if the PNG is missing.
        self.canvas.create_oval(35, 35, 175, 170, fill="#ffe08a", outline="#1d1510", width=5)
        self.canvas.create_oval(90, 55, 123, 88, fill="#6fe7ff", outline="#1d1510", width=4)
        self.canvas.create_oval(72, 100, 138, 166, fill="#6fe7ff", outline="#1d1510", width=5)

    def load_pet_image(self):
        asset_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "jibao_pet.png")
        if not os.path.exists(asset_path):
            return None
        try:
            image = Image.open(asset_path).convert("RGBA")
            image.thumbnail((195, 195), Image.LANCZOS)
            return image
        except Exception as exc:
            print(f"宠物图片加载失败：{exc}")
            return None

    def animate_idle(self):
        self.float_offset += self.float_direction
        if self.float_offset >= 4 or self.float_offset <= -4:
            self.float_direction *= -1
        self.draw_pet()
        self.root.after(180, self.animate_idle)

    def bind_events(self):
        for widget in (self.root, self.canvas):
            widget.bind("<Button-1>", self.start_drag)
            widget.bind("<B1-Motion>", self.do_drag)
            widget.bind("<Double-Button-1>", lambda _event: self.request_advice())
            widget.bind("<Button-3>", self.show_menu)

    def start_drag(self, event):
        self.drag_start_x = event.x
        self.drag_start_y = event.y

    def do_drag(self, event):
        x = self.root.winfo_x() + event.x - self.drag_start_x
        y = self.root.winfo_y() + event.y - self.drag_start_y
        self.root.geometry(f"+{x}+{y}")

    def show_menu(self, event):
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="获取当前建议", command=self.request_advice)
        menu.add_command(label="识别当前画面", command=lambda: self.request_view("hand"))
        menu.add_command(label=("停止监控" if self.monitoring else "开始监控"), command=self.toggle_monitoring)
        menu.add_separator()
        menu.add_command(label="查看牌库", command=lambda: self.request_view("deck"))
        menu.add_command(label="查看抽牌堆", command=lambda: self.request_view("draw"))
        menu.add_command(label="查看弃牌堆", command=lambda: self.request_view("discard"))
        menu.add_separator()
        menu.add_command(label="路线规划", command=lambda: self.request_context_advice("请重点分析路线规划。"))
        menu.add_command(label="商店建议", command=lambda: self.request_context_advice("请重点分析商店购买、删牌和保钱。"))
        menu.add_command(label="敲牌建议", command=lambda: self.request_context_advice("请重点分析休息点升级哪张牌。"))
        menu.add_separator()
        menu.add_command(label="保存训练截图", command=self.capture_sample)
        menu.add_command(label="打开调试面板", command=self.open_panel)
        menu.add_command(label="打开最近调试图", command=self.show_debug)
        menu.add_separator()
        menu.add_command(label="退出", command=self.root.quit)
        menu.post(event.x_root, event.y_root)

    def toggle_monitoring(self):
        if self.on_toggle_monitor:
            self.on_toggle_monitor()

    def set_monitoring(self, value):
        self.monitoring = value
        self.add_log("系统", "监控已启动" if value else "监控已停止")

    def request_advice(self):
        if self.on_request_advice:
            self.on_request_advice()

    def request_context_advice(self, context):
        if self.on_request_advice:
            self.on_request_advice(context=context)

    def request_view(self, view_name):
        if self.on_request_view:
            self.on_request_view(view_name)

    def capture_sample(self):
        if self.on_capture_sample:
            self.on_capture_sample()

    def show_debug(self):
        if self.on_show_debug:
            self.on_show_debug()

    def update_game_state(self, state):
        self.game_state = state
        self.add_log("识别", self.format_state(state))
        self.refresh_panel()

    def format_state(self, state):
        hand = ", ".join(state.get("hand") or []) or "未识别"
        return (
            f"角色 {state.get('character', '?')} | 场景 {state.get('phase', '?')} | "
            f"HP {state.get('current_hp', '?')}/{state.get('max_hp', '?')} | "
            f"能量 {state.get('energy', '?')} | 金币 {state.get('gold', '?')} | 手牌 {hand}"
        )

    def add_log(self, sender, message):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.logs.append(f"[{timestamp}] {sender}: {message}")
        self.logs = self.logs[-120:]
        self.refresh_panel()

    def open_panel(self):
        if self.panel and self.panel.winfo_exists():
            self.panel.lift()
            return

        self.panel = tk.Toplevel(self.root)
        self.panel.title("鸡煲调试面板")
        self.panel.wm_attributes("-topmost", True)
        self.panel.geometry(f"440x360+{self.root.winfo_x() - 455}+{max(20, self.root.winfo_y())}")
        self.panel.configure(bg="#f7fbff")

        self.panel_status = tk.Label(
            self.panel,
            text="暂无识别状态",
            bg="#e9f7ff",
            fg="#26323a",
            justify=tk.LEFT,
            anchor="w",
            padx=10,
            pady=8,
            font=("Microsoft YaHei", 9),
        )
        self.panel_status.pack(fill=tk.X, padx=10, pady=(10, 6))

        self.panel_log = tk.Text(
            self.panel,
            bg="#ffffff",
            fg="#26323a",
            relief=tk.FLAT,
            wrap=tk.WORD,
            font=("Microsoft YaHei", 9),
        )
        self.panel_log.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        self.refresh_panel()

    def refresh_panel(self):
        if not self.panel or not self.panel.winfo_exists():
            return
        if self.panel_status:
            self.panel_status.config(text=self.format_state(self.game_state) if self.game_state else "暂无识别状态")
        if self.panel_log:
            self.panel_log.delete("1.0", tk.END)
            self.panel_log.insert(tk.END, "\n".join(self.logs))
            self.panel_log.see(tk.END)

    def show_message(self, message, duration=4500):
        if self.message_bubble and self.message_bubble.winfo_exists():
            self.message_bubble.destroy()

        self.message_bubble = tk.Toplevel(self.root)
        self.message_bubble.overrideredirect(True)
        self.message_bubble.wm_attributes("-topmost", True)
        self.message_bubble.configure(bg=TRANSPARENT_COLOR)
        self.message_bubble.wm_attributes("-transparentcolor", TRANSPARENT_COLOR)

        x = self.root.winfo_x() - 220
        y = max(16, self.root.winfo_y() - 18)
        self.message_bubble.geometry(f"260x92+{x}+{y}")

        bubble = tk.Label(
            self.message_bubble,
            text=message,
            bg="#ffffff",
            fg="#26323a",
            wraplength=230,
            justify=tk.LEFT,
            padx=14,
            pady=10,
            font=("Microsoft YaHei", 9),
            relief=tk.FLAT,
        )
        bubble.pack(fill=tk.BOTH, expand=True)
        self.root.after(duration, self.hide_message)

    def hide_message(self):
        if self.message_bubble and self.message_bubble.winfo_exists():
            self.message_bubble.destroy()
        self.message_bubble = None

    def run(self):
        self.root.mainloop()
