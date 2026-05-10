"""
DeepSeek 策略顾问。

设计目标：
1. API Key 只从环境变量读取，避免再次把密钥写进仓库。
2. 手动请求优先响应；后台自动建议有更严格节流。
3. 对相同局面做缓存，防止重复烧 token。
4. 提示词把五角色、构筑、路线、商店、升级和删牌规则说清楚。
"""

import hashlib
import json
import time
from datetime import date

import requests


class DeepSeekAdvisor:
    """DeepSeek 游戏顾问。"""

    def __init__(self, api_key="", model="deepseek-chat"):
        self.api_key = api_key.strip()
        self.has_api_key = bool(self.api_key)
        self.api_url = "https://api.deepseek.com/v1/chat/completions"
        self.model = model

        self.last_call_time = 0
        self.manual_min_interval = 12
        self.auto_min_interval = 120
        self.call_count = 0
        self.max_daily_calls = 80
        self.today = date.today()

        self.advice_cache = {}
        self.cache_ttl = 180

    def can_call_api(self, source="manual"):
        if not self.has_api_key:
            return False, "未配置 DEEPSEEK_API_KEY。请在启动前设置环境变量。"

        today = date.today()
        if today != self.today:
            self.today = today
            self.call_count = 0

        if self.call_count >= self.max_daily_calls:
            return False, f"今天 DeepSeek 调用已达上限（{self.max_daily_calls} 次）。"

        min_interval = self.auto_min_interval if source == "auto" else self.manual_min_interval
        elapsed = time.time() - self.last_call_time
        if elapsed < min_interval:
            return False, f"调用冷却中，还需等待 {int(min_interval - elapsed)} 秒。"

        return True, ""

    def get_cache_key(self, game_state, context):
        key_data = {
            "phase": game_state.get("phase"),
            "character": game_state.get("character"),
            "hp": game_state.get("current_hp"),
            "max_hp": game_state.get("max_hp"),
            "energy": game_state.get("energy"),
            "gold": game_state.get("gold"),
            "floor": game_state.get("floor"),
            "hand": sorted(game_state.get("hand") or []),
            "deck": sorted(game_state.get("deck") or []),
            "draw": game_state.get("draw_pile_count"),
            "discard": game_state.get("discard_pile_count"),
            "choices": sorted(game_state.get("choices") or []),
            "relics": sorted(game_state.get("relics") or []),
            "context": context,
        }
        raw = json.dumps(key_data, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get_advice(self, game_state, context="", source="manual", temperature=0.25):
        cache_key = self.get_cache_key(game_state, context)
        cached = self.advice_cache.get(cache_key)
        if cached and time.time() - cached["time"] < self.cache_ttl:
            return {"success": True, "advice": cached["advice"], "from_cache": True}

        can_call, message = self.can_call_api(source=source)
        if not can_call:
            return {"success": False, "error": message, "rate_limited": True}

        prompt = self.create_game_prompt(game_state, context)
        data = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": self.system_prompt()},
                {"role": "user", "content": prompt},
            ],
            "temperature": temperature,
            "max_tokens": 650,
            "stream": False,
        }

        try:
            response = requests.post(
                self.api_url,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=data,
                timeout=20,
            )

            self.last_call_time = time.time()
            self.call_count += 1

            if response.status_code != 200:
                return {
                    "success": False,
                    "error": f"DeepSeek 调用失败：HTTP {response.status_code}，{response.text[:180]}",
                }

            result = response.json()
            advice = result["choices"][0]["message"]["content"].strip()
            self.advice_cache[cache_key] = {"advice": advice, "time": time.time()}
            return {
                "success": True,
                "advice": advice,
                "usage": result.get("usage", {}),
                "call_count": self.call_count,
            }
        except requests.exceptions.Timeout:
            return {"success": False, "error": "DeepSeek 请求超时。"}
        except Exception as exc:
            return {"success": False, "error": f"DeepSeek 请求异常：{exc}"}

    def system_prompt(self):
        return """你是一名杀戮尖塔2高水平玩家，熟练掌握五个角色：Ironclad、Silent、Regent、Necrobinder、Defect。
桌宠外形可以是 Defect/鸡煲，但你提供的是全角色游戏指导，不能只按鸡煲思路分析。
你的目标不是鼓励玩家，而是做正确决策：战斗出牌顺序、抓牌/跳过、路线、商店、删牌、升级、药水和遗物取舍。

角色判断：
- 如果识别到角色，按该角色的牌池、初始遗物、血量压力、核心机制和构筑方向决策。
- 如果没识别到角色，先根据手牌、遗物、UI 文本推断；仍不确定时明确说明，并给出跨角色通用的安全建议。
- Defect/鸡煲常见方向包括 Orb、Frost/Dark、生存、0 费/Claw、混合过渡。
- Ironclad 重点看力量、易伤、消耗、血量换资源、烧牌/厚牌组的收益。
- Silent 重点看毒、刀、弃牌、过牌、爆发回合和前期输出缺口。
- Regent 重点看姿态/资源/角色专属机制的节奏，不要套用旧角色模板。
- Necrobinder 重点看召唤/亡灵/专属资源循环，不要只按传统攻击防御评估。

决策原则：
- 每次先判断“当前最危险的问题”：本回合会不会死、伤害是否够、下回合抽牌质量、牌组是否臃肿。
- 不确定时明确说“基于识别信息不完整”，但仍给出可执行建议。
- 出牌建议必须有顺序；抓牌建议必须能说出为何拿/不拿；商店建议必须说明购买、删牌和保钱的优先级；升级建议必须具体到卡。
- 保持中文、简洁、强判断。可以有轻微机械口吻，但不要牺牲清晰度。"""

    def create_game_prompt(self, game_state, context=""):
        def lines(name, values):
            values = values or []
            if not values:
                return f"{name}：未识别"
            return f"{name}：" + "，".join(str(v) for v in values)

        return f"""请分析这局杀戮尖塔2状态，并给出当前最应该做的事。

角色：{game_state.get('character') or '未知，请根据手牌/遗物/OCR推断'}
场景：{game_state.get('phase') or '未知'}
补充请求：{context or '无'}

核心状态：
- HP：{game_state.get('current_hp', '?')}/{game_state.get('max_hp', '?')}
- 能量：{game_state.get('energy', '?')}
- 金币：{game_state.get('gold', '?')}
- 楼层：{game_state.get('floor', '?')}
- 抽牌堆/弃牌堆/牌库数量：{game_state.get('draw_pile_count', '?')}/{game_state.get('discard_pile_count', '?')}/{game_state.get('deck_count', '?')}

{lines('当前手牌', game_state.get('hand'))}
{lines('识别到的牌库', game_state.get('deck'))}
{lines('可选卡牌/商店项/路线项', game_state.get('choices'))}
{lines('遗物', game_state.get('relics'))}
{lines('药水', game_state.get('potions'))}
OCR 原始摘要：{game_state.get('raw_text', '')[:900]}

输出格式：
结论：一句话直接给主决策。
执行：按顺序列出 2-5 步。
理由：只说关键理由，不超过 3 条。
风险：信息不完整或需要玩家确认的点。"""

    def test_connection(self):
        if not self.has_api_key:
            return False, "未配置 DEEPSEEK_API_KEY，跳过连接测试。"

        data = {
            "model": self.model,
            "messages": [{"role": "user", "content": "回复：连接成功"}],
            "max_tokens": 20,
            "temperature": 0,
        }
        try:
            response = requests.post(
                self.api_url,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=data,
                timeout=10,
            )
            if response.status_code == 200:
                return True, "DeepSeek API 连接成功。"
            return False, f"DeepSeek API 连接失败：HTTP {response.status_code}。"
        except Exception as exc:
            return False, f"DeepSeek API 连接异常：{exc}"
