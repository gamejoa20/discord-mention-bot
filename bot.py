import os
import random
import discord
from discord import app_commands
from discord.ext import commands
from datetime import timedelta
from flask import Flask
from threading import Thread

# --- Render 무료 플랜 포트 유지용 미니 웹 서버 ---
app = Flask('')

@app.route('/')
def home():
    return "봇이 정상적으로 작동 중입니다!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_web)
    t.start()
# ------------------------------------------------

intents = discord.Intents.default()
intents.members = True
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)

# 선택지별 설정 (라벨, 타임아웃 시간(분), 버튼 색상)
VOTE_OPTIONS = {
    "1분": {"minutes": 1, "style": discord.ButtonStyle.primary},
    "5분": {"minutes": 5, "style": discord.ButtonStyle.primary},
    "10분": {"minutes": 10, "style": discord.ButtonStyle.primary},
    "1시간": {"minutes": 60, "style": discord.ButtonStyle.danger},
    "24시간": {"minutes": 1440, "style": discord.ButtonStyle.danger},
    "무죄": {"minutes": 0, "style": discord.ButtonStyle.success},
}

class TimeoutVoteView(discord.ui.View):
    def __init__(self, target: discord.Member, reason: str, timeout: float = 30.0):
        super().__init__(timeout=timeout)
        self.target = target
        self.reason = reason
        # 유저별 투표 기록 {user_id: "선택지"} -> 1인 1표 보장 및 표 변경 가능
        self.user_votes = {}
        self.message = None

        # 6개 버튼 동적 생성
        for label, info in VOTE_OPTIONS.items():
            button = discord.ui.Button(label=label, style=info["style"], custom_id=label)
            button.callback = self.make_callback(label)
            self.add_item(button)

    def make_callback(self, choice: str):
        async def callback(interaction: discord.Interaction):
            # 이미 투표한 경우 표 변경, 처음이면 신규 등록
            prev_choice = self.user_votes.get(interaction.user.id)
            self.user_votes[interaction.user.id] = choice

            if prev_choice == choice:
                msg = f"이미 **{choice}**에 투표하셨습니다."
            elif prev_choice:
                msg = f"투표를 **{prev_choice}**에서 **{choice}**(으)로 변경했습니다."
            else:
                msg = f"**{choice}**에 투표했습니다!"

            # 투표 현황 실시간 업데이트
            await interaction.response.send_message(msg, ephemeral=True)
            if self.message:
                await self.message.edit(embed=self.build_embed())

        return callback

    def build_embed(self):
        # 각 항목별 득표수 계산
        counts = {opt: 0 for opt in VOTE_OPTIONS}
        for choice in self.user_votes.values():
            counts[choice] += 1

        status_lines = [f"• **{opt}**: {counts[opt]}표" for opt in VOTE_OPTIONS]
        status_text = "\n".join(status_lines)

        embed = discord.Embed(
            title="⚖️ 타임아웃 처벌 투표 진행 중",
            description=(
                f"**대상:** {self.target.mention}\n"
                f"**사유:** {self.reason}\n\n"
                f"아래 버튼을 눌러 투표하세요! (1인 1표, 재클릭 시 변경 가능)\n"
                f"**[현재 투표 현황 - 총 {len(self.user_votes)}명 참여]**\n{status_text}"
            ),
            color=discord.Color.orange()
        )
        embed.set_footer(text="30초 후 투표가 자동 종료되며, 동률일 경우 무작위 추첨됩니다.")
        return embed

    async def on_timeout(self):
        # 투표 종료 후 모든 버튼 비활성화
        for item in self.children:
            item.disabled = True
        if self.message:
            await self.message.edit(view=self)

        # 참여자가 없는 경우
        if not self.user_votes:
            if self.message:
                await self.message.channel.send(f"투표 참여자가 없어 {self.target.mention}님에 대한 투표가 무효 처리되었습니다.")
            return

        # 득표수 집계
        counts = {opt: 0 for opt in VOTE_OPTIONS}
        for choice in self.user_votes.values():
            counts[choice] += 1

        max_votes = max(counts.values())
        # 최다 득표 항목들 추출 (동률 포함)
        top_choices = [opt for opt, count in counts.items() if count == max_votes]
        
        # 동률일 경우 랜덤 선택 (1개일 때도 정상 작동)
        final_choice = random.choice(top_choices)
        is_tie = len(top_choices) > 1
        tie_notice = f" *(동률 {top_choices} 중 랜덤 추첨)*" if is_tie else ""

        minutes = VOTE_OPTIONS[final_choice]["minutes"]

        if minutes == 0:
            await self.message.channel.send(
                f"🕊️ 투표 결과 **{final_choice}** ({max_votes}표){tie_notice}로 {self.target.mention}님은 타임아웃을 면했습니다!"
            )
        else:
            try:
                await self.target.timeout(timedelta(minutes=minutes), reason=f"투표 결과({final_choice}): {self.reason}")
                await self.message.channel.send(
                    f"🔨 투표 결과 **{final_choice}** ({max_votes}표){tie_notice}가 선택되어 {self.target.mention}님이 **{final_choice}** 동안 타임아웃되었습니다!"
                )
            except discord.Forbidden:
                await self.message.channel.send("❌ 봇의 권한이 부족하거나 대상의 역할이 봇보다 높아 타임아웃을 적용할 수 없습니다.")

@bot.event
async def on_ready():
    print(f'로그인 완료: {bot.user}')
    # 명령어 구조는 동일하므로 API 차단을 피하기 위해 sync는 주석 처리 유지
    # await bot.tree.sync()

@bot.tree.command(name="타임아웃투표", description="특정 유저의 타임아웃 기간을 버튼 투표로 결정합니다.")
@app_commands.describe(target="타임아웃할 유저를 멘션하세요", reason="투표 사유")
async def timeout_vote(interaction: discord.Interaction, target: discord.Member, reason: str = "사유 없음"):
    if target.bot or target.guild_permissions.administrator:
        await interaction.response.send_message("봇이나 관리자는 타임아웃할 수 없습니다.", ephemeral=True)
        return

    view = TimeoutVoteView(target=target, reason=reason, timeout=30.0)
    await interaction.response.send_message(
        content=f"🚨 {target.mention}님에 대한 타임아웃 투표가 시작되었습니다!",
        embed=view.build_embed(),
        view=view
    )
    view.message = await interaction.original_response()

keep_alive()
TOKEN = os.environ.get("DISCORD_TOKEN")
bot.run(TOKEN)
