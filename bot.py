import os
import random
import asyncio
import time
import discord
from discord import app_commands
from discord.ext import commands
from datetime import timedelta
from flask import Flask
from threading import Thread
from typing import Optional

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
intents.presences = True

bot = commands.Bot(command_prefix="!", intents=intents)

TARGET_ROLE_NAME = "기득권자"

VOTE_OPTIONS = {
    "1분": {"minutes": 1, "style": discord.ButtonStyle.primary},
    "5분": {"minutes": 5, "style": discord.ButtonStyle.primary},
    "10분": {"minutes": 10, "style": discord.ButtonStyle.primary},
    "1시간": {"minutes": 60, "style": discord.ButtonStyle.danger},
    "24시간": {"minutes": 1440, "style": discord.ButtonStyle.danger},
    "무죄": {"minutes": 0, "style": discord.ButtonStyle.success},
}


# ==================== 공유 중단 상태 + 버튼 ====================
class SharedStop:
    def __init__(self):
        self.stopped = False


class StopMentionView(discord.ui.View):
    def __init__(self, shared: SharedStop):
        super().__init__(timeout=None)
        self.shared = shared

    @discord.ui.button(label="중단하기", style=discord.ButtonStyle.danger, emoji="🛑")
    async def stop_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.shared.stopped:
            await interaction.response.send_message("이미 중단되었습니다.", ephemeral=True)
            return

        self.shared.stopped = True
        button.disabled = True
        button.label = "중단됨"
        await interaction.response.edit_message(view=self)
        await interaction.followup.send("🛑 반복 멘션이 중단되었습니다!", ephemeral=True)


# ==================== 1. 타임아웃 투표 UI (정확히 30초 + 실시간 남은 시간) ====================
class TimeoutVoteView(discord.ui.View):
    def __init__(self, target: discord.Member, reason: str, role_mention: str, timeout: float = 30.0):
        super().__init__(timeout=None)
        self.target = target
        self.reason = reason
        self.role_mention = role_mention
        self.user_votes = {}
        self.message = None
        self.end_time = time.time() + timeout
        self.finished = False
        self.update_task = None

        for label, info in VOTE_OPTIONS.items():
            button = discord.ui.Button(label=label, style=info["style"], custom_id=f"vote_{label}")
            button.callback = self.make_callback(label)
            self.add_item(button)

        # 정확히 30초 후 강제 종료
        self.timeout_task = asyncio.create_task(self.force_end(timeout))

    def start_live_update(self):
        """메시지 설정 후 호출해서 실시간 업데이트 시작"""
        if self.update_task is None:
            self.update_task = asyncio.create_task(self.live_update())

    async def live_update(self):
        """1초마다 남은 시간을 업데이트"""
        while not self.finished and time.time() < self.end_time:
            await asyncio.sleep(1)
            if self.message and not self.finished:
                try:
                    await self.message.edit(embed=self.build_embed())
                except Exception:
                    break

    async def force_end(self, delay: float):
        await asyncio.sleep(delay)
        if not self.finished:
            await self.on_timeout()

    def make_callback(self, choice: str):
        async def callback(interaction: discord.Interaction):
            if time.time() > self.end_time or self.finished:
                await interaction.response.send_message("투표 시간이 종료되었습니다.", ephemeral=True)
                return

            prev_choice = self.user_votes.get(interaction.user.id)
            self.user_votes[interaction.user.id] = choice

            if prev_choice == choice:
                msg = f"이미 **{choice}**에 투표하셨습니다."
            elif prev_choice:
                msg = f"투표를 **{prev_choice}**에서 **{choice}**(으)로 변경했습니다."
            else:
                msg = f"**{choice}**에 투표했습니다!"

            await interaction.response.send_message(msg, ephemeral=True)
            if self.message:
                await self.message.edit(embed=self.build_embed())

        return callback

    def build_embed(self):
        counts = {opt: 0 for opt in VOTE_OPTIONS}
        for choice in self.user_votes.values():
            counts[choice] += 1

        status_lines = [f"• **{opt}**: {counts[opt]}표" for opt in VOTE_OPTIONS]
        status_text = "\n".join(status_lines)

        remaining = max(0, int(self.end_time - time.time()))

        embed = discord.Embed(
            title="⚖️ 타임아웃 처벌 투표 진행 중",
            description=(
                f"**대상:** {self.target.mention}\n"
                f"**사유:** {self.reason}\n\n"
                f"아래 버튼을 눌러 투표하세요! (1인 1표, 재클릭 시 변경 가능)\n"
                f"**남은 시간: `{remaining}초`**\n"
                f"**[현재 투표 현황 - 총 {len(self.user_votes)}명 참여]**\n{status_text}"
            ),
            color=discord.Color.orange()
        )
        embed.set_footer(text="명령어 실행 후 정확히 30초가 지나면 투표가 강제 종료됩니다.")
        return embed

    async def on_timeout(self):
        if self.finished:
            return
        self.finished = True

        # 업데이트 태스크 정리
        if self.update_task and not self.update_task.done():
            self.update_task.cancel()

        for item in self.children:
            item.disabled = True

        if self.message:
            try:
                # 마지막 임베드 (0초로 표시)
                await self.message.edit(view=self, embed=self.build_embed())
            except:
                pass

        prefix = f"{self.role_mention} " if self.role_mention else ""

        if not self.user_votes:
            if self.message:
                await self.message.channel.send(
                    f"{prefix}투표 참여자가 없어 {self.target.mention}님에 대한 투표가 무효 처리되었습니다."
                )
            return

        counts = {opt: 0 for opt in VOTE_OPTIONS}
        for choice in self.user_votes.values():
            counts[choice] += 1

        max_votes = max(counts.values())
        top_choices = [opt for opt, count in counts.items() if count == max_votes]
        
        final_choice = random.choice(top_choices)
        is_tie = len(top_choices) > 1
        tie_notice = f" *(동률 {top_choices} 중 랜덤 추첨)*" if is_tie else ""

        minutes = VOTE_OPTIONS[final_choice]["minutes"]

        if minutes == 0:
            await self.message.channel.send(
                f"{prefix}🕊️ 투표 결과 **{final_choice}** ({max_votes}표){tie_notice}로 {self.target.mention}님은 타임아웃을 면했습니다!"
            )
        else:
            try:
                await self.target.timeout(timedelta(minutes=minutes), reason=f"투표 결과({final_choice}): {self.reason}")
                await self.message.channel.send(
                    f"{prefix}🔨 투표 결과 **{final_choice}** ({max_votes}표){tie_notice}가 선택되어 {self.target.mention}님이 **{final_choice}** 동안 타임아웃되었습니다!"
                )
            except discord.Forbidden:
                await self.message.channel.send(f"{prefix}❌ 봇의 권한이 부족하거나 대상의 역할이 봇보다 높아 타임아웃을 적용할 수 없습니다.")


# ==================== 2. 팀 뽑기 ====================
def create_team_embed(mentions: list[str], team_count: int, reroll_count: int = 0) -> discord.Embed:
    shuffled = mentions.copy()
    random.shuffle(shuffled)
    teams = [shuffled[i::team_count] for i in range(team_count)]

    title = f"🎉 랜덤 팀 배정 결과 ({len(shuffled)}명 ➔ {team_count}팀)"
    if reroll_count > 0:
        title += f" [다시 섞기 {reroll_count}회차]"

    result_embed = discord.Embed(title=title, color=discord.Color.gold())
    for idx, team in enumerate(teams, start=1):
        team_list = "\n".join([f"• {m}" for m in team])
        result_embed.add_field(name=f"🏆 {idx}팀 ({len(team)}명)", value=team_list, inline=True)
    result_embed.set_footer(text="아래 '다시 섞기' 버튼을 누르면 같은 인원으로 한 번 더 추첨합니다. (5분간 유효)")
    return result_embed

class TeamResultView(discord.ui.View):
    def __init__(self, mentions: list[str], team_count: int, reroll_count: int = 0, timeout: float = 300.0):
        super().__init__(timeout=timeout)
        self.mentions = mentions
        self.team_count = team_count
        self.reroll_count = reroll_count
        self.message = None

    @discord.ui.button(label="다시 섞기", style=discord.ButtonStyle.primary, emoji="🔄")
    async def reroll_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(view=self)

        next_count = self.reroll_count + 1
        new_embed = create_team_embed(self.mentions, self.team_count, next_count)
        new_view = TeamResultView(mentions=self.mentions, team_count=self.team_count, reroll_count=next_count)

        new_msg = await interaction.followup.send(
            content=f"🔄 {interaction.user.mention}님이 팀을 다시 섞었습니다!",
            embed=new_embed,
            view=new_view,
            wait=True
        )
        new_view.message = new_msg

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except Exception:
                pass


# ==================== 3. 슬래시 커맨드 ====================
@bot.event
async def on_ready():
    print(f'로그인 완료: {bot.user}')
    try:
        for guild in bot.guilds:
            bot.tree.copy_global_to(guild=guild)
            synced = await bot.tree.sync(guild=guild)
            print(f'[{guild.name}] 서버에 {len(synced)}개 명령어 즉시 동기화 완료!')
    except Exception as e:
        print(f'동기화 오류: {e}')


@bot.tree.command(name="타임아웃투표", description="특정 유저의 타임아웃 기간을 버튼 투표로 결정합니다. (정확히 30초 + 실시간 남은 시간)")
@app_commands.describe(target="타임아웃할 유저를 멘션하세요", reason="투표 사유")
async def timeout_vote(interaction: discord.Interaction, target: discord.Member, reason: str = "사유 없음"):
    if target.bot or target.guild_permissions.administrator:
        await interaction.response.send_message("봇이나 관리자는 타임아웃할 수 없습니다.", ephemeral=True)
        return

    role = discord.utils.get(interaction.guild.roles, name=TARGET_ROLE_NAME)
    role_mention = role.mention if role else ""
    prefix = f"{role_mention} " if role_mention else ""

    view = TimeoutVoteView(target=target, reason=reason, role_mention=role_mention, timeout=30.0)
    await interaction.response.send_message(
        content=f"{prefix}🚨 {target.mention}님에 대한 타임아웃 투표가 시작되었습니다! (**정확히 30초** 후 자동 종료)",
        embed=view.build_embed(),
        view=view
    )
    view.message = await interaction.original_response()
    view.start_live_update()  # ← 실시간 업데이트 시작


@bot.tree.command(name="팀뽑기", description="멘션으로 지정한 사람들을 무작위 팀으로 나눕니다.")
@app_commands.describe(
    members="팀을 나눌 사람들을 모두 멘션하세요 (예: @철수 @영희 @민수 @지민)",
    team_count="나눌 팀 개수 (기본값: 2팀, 최대 10팀)"
)
async def team_draw(interaction: discord.Interaction, members: str, team_count: app_commands.Range[int, 2, 10] = 2):
    raw_tokens = members.replace(">", "> ").split()
    mentions = []
    for token in raw_tokens:
        if token.startswith("<@") and token.endswith(">"):
            if not token.startswith("<@&") and token not in mentions:
                mentions.append(token)

    if len(mentions) < team_count:
        await interaction.response.send_message(
            f"❌ 최소 **{team_count}명** 이상의 유저를 멘션(@)해야 팀을 나눌 수 있습니다. (현재 인식된 인원: {len(mentions)}명)",
            ephemeral=True
        )
        return

    result_embed = create_team_embed(mentions, team_count)
    view = TeamResultView(mentions=mentions, team_count=team_count)

    await interaction.response.send_message(embed=result_embed, view=view)
    view.message = await interaction.original_response()


# ==================== 4. 반복 멘션 ====================
@bot.tree.command(name="반복멘션", description="지정한 사람들을 여러 번 멘션합니다. (최대 250회, 1초 간격)")
@app_commands.describe(
    times="반복 횟수 (1 ~ 250)",
    user1="멘션할 유저 1 (필수)",
    user2="멘션할 유저 2 (선택)",
    user3="멘션할 유저 3 (선택)",
    user4="멘션할 유저 4 (선택)",
    user5="멘션할 유저 5 (선택)"
)
async def repeat_mention(
    interaction: discord.Interaction,
    times: app_commands.Range[int, 1, 250] = 30,
    user1: discord.Member = None,
    user2: Optional[discord.Member] = None,
    user3: Optional[discord.Member] = None,
    user4: Optional[discord.Member] = None,
    user5: Optional[discord.Member] = None
):
    targets = []
    for u in [user1, user2, user3, user4, user5]:
        if u is not None and u not in targets:
            targets.append(u)

    if not targets:
        await interaction.response.send_message("❌ 최소 1명 이상 멘션할 유저를 지정해야 합니다.", ephemeral=True)
        return

    if len(targets) > 5:
        await interaction.response.send_message("❌ 최대 5명까지만 가능합니다.", ephemeral=True)
        return

    shared = SharedStop()
    mention_str = " ".join(m.mention for m in targets)

    start_view = StopMentionView(shared)
    await interaction.response.send_message(
        f"📢 **반복 멘션 시작!**\n"
        f"• 대상: {mention_str}\n"
        f"• 횟수: **{times}회**\n"
        f"• 간격: **1초**\n"
        f"• 매 메시지마다 **중단하기** 버튼이 달려 있습니다.",
        view=start_view
    )

    for i in range(1, times + 1):
        if shared.stopped:
            await interaction.followup.send(f"🛑 **{i-1}회**에서 중단되었습니다.")
            return

        view = StopMentionView(shared)
        try:
            await interaction.followup.send(
                f"{mention_str}  ({i}/{times})",
                view=view
            )
        except discord.HTTPException:
            await asyncio.sleep(3)
            try:
                await interaction.followup.send(
                    f"{mention_str}  ({i}/{times})",
                    view=view
                )
            except:
                await interaction.followup.send(f"❌ 오류로 인해 **{i-1}회**에서 중단됩니다.")
                return

        await asyncio.sleep(1.0)

    await interaction.followup.send(f"✅ **반복 멘션 완료!** (총 {times}회)")


keep_alive()
TOKEN = os.environ.get("DISCORD_TOKEN")
bot.run(TOKEN)
