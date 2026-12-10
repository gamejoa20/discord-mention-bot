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

# 멘션할 역할 이름 설정
TARGET_ROLE_NAME = "기득권자"

VOTE_OPTIONS = {
    "1분": {"minutes": 1, "style": discord.ButtonStyle.primary},
    "5분": {"minutes": 5, "style": discord.ButtonStyle.primary},
    "10분": {"minutes": 10, "style": discord.ButtonStyle.primary},
    "1시간": {"minutes": 60, "style": discord.ButtonStyle.danger},
    "24시간": {"minutes": 1440, "style": discord.ButtonStyle.danger},
    "무죄": {"minutes": 0, "style": discord.ButtonStyle.success},
}

class TimeoutVoteView(discord.ui.View):
    def __init__(self, target: discord.Member, reason: str, role_mention: str, timeout: float = 30.0):
        super().__init__(timeout=timeout)
        self.target = target
        self.reason = reason
        self.role_mention = role_mention
        self.user_votes = {}
        self.message = None

        for label, info in VOTE_OPTIONS.items():
            button = discord.ui.Button(label=label, style=info["style"], custom_id=label)
            button.callback = self.make_callback(label)
            self.add_item(button)

    def make_callback(self, choice: str):
        async def callback(interaction: discord.Interaction):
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
        for item in self.children:
            item.disabled = True
        if self.message:
            await self.message.edit(view=self)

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

@bot.event
async def on_ready():
    print(f'로그인 완료: {bot.user}')
    try:
        # 1. 봇이 들어가 있는 모든 서버에 명령어를 즉시(0초 만에) 복사 및 동기화
        for guild in bot.guilds:
            bot.tree.copy_global_to(guild=guild)
            synced = await bot.tree.sync(guild=guild)
            print(f'[{guild.name}] 서버에 {len(synced)}개 명령어 즉시 동기화 완료!')
    except Exception as e:
        print(f'동기화 오류: {e}')


@bot.tree.command(name="타임아웃투표", description="특정 유저의 타임아웃 기간을 버튼 투표로 결정합니다.")
@app_commands.describe(target="타임아웃할 유저를 멘션하세요", reason="투표 사유")
async def timeout_vote(interaction: discord.Interaction, target: discord.Member, reason: str = "사유 없음"):
    if target.bot or target.guild_permissions.administrator:
        await interaction.response.send_message("봇이나 관리자는 타임아웃할 수 없습니다.", ephemeral=True)
        return

    # 서버에서 '기득권자' 역할 찾기
    role = discord.utils.get(interaction.guild.roles, name=TARGET_ROLE_NAME)
    role_mention = role.mention if role else ""
    prefix = f"{role_mention} " if role_mention else ""

    view = TimeoutVoteView(target=target, reason=reason, role_mention=role_mention, timeout=30.0)
    await interaction.response.send_message(
        content=f"{prefix}🚨 {target.mention}님에 대한 타임아웃 투표가 시작되었습니다!",
        embed=view.build_embed(),
        view=view
    )
    view.message = await interaction.original_response()

keep_alive()
TOKEN = os.environ.get("DISCORD_TOKEN")
bot.run(TOKEN)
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

# 멘션할 역할 이름 설정
TARGET_ROLE_NAME = "기득권자"

VOTE_OPTIONS = {
    "1분": {"minutes": 1, "style": discord.ButtonStyle.primary},
    "5분": {"minutes": 5, "style": discord.ButtonStyle.primary},
    "10분": {"minutes": 10, "style": discord.ButtonStyle.primary},
    "1시간": {"minutes": 60, "style": discord.ButtonStyle.danger},
    "24시간": {"minutes": 1440, "style": discord.ButtonStyle.danger},
    "무죄": {"minutes": 0, "style": discord.ButtonStyle.success},
}

# ==================== 1. 타임아웃 투표 UI ====================
class TimeoutVoteView(discord.ui.View):
    def __init__(self, target: discord.Member, reason: str, role_mention: str, timeout: float = 30.0):
        super().__init__(timeout=timeout)
        self.target = target
        self.reason = reason
        self.role_mention = role_mention
        self.user_votes = {}
        self.message = None

        for label, info in VOTE_OPTIONS.items():
            button = discord.ui.Button(label=label, style=info["style"], custom_id=f"vote_{label}")
            button.callback = self.make_callback(label)
            self.add_item(button)

    def make_callback(self, choice: str):
        async def callback(interaction: discord.Interaction):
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
        for item in self.children:
            item.disabled = True
        if self.message:
            await self.message.edit(view=self)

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


# ==================== 슬래시 커맨드 등록 ====================
@bot.event
async def on_ready():
    print(f'로그인 완료: {bot.user}')
    try:
        synced = await bot.tree.sync()
        print(f'{len(synced)}개의 슬래시 커맨드 동기화 완료')
    except Exception as e:
        print(e)

@bot.tree.command(name="타임아웃투표", description="특정 유저의 타임아웃 기간을 버튼 투표로 결정합니다.")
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
        content=f"{prefix}🚨 {target.mention}님에 대한 타임아웃 투표가 시작되었습니다!",
        embed=view.build_embed(),
        view=view
    )
    view.message = await interaction.original_response()

@bot.tree.command(name="팀뽑기", description="멘션으로 지정한 사람들을 무작위 팀으로 나눕니다.")
@app_commands.describe(
    members="팀을 나눌 사람들을 모두 멘션하세요 (예: @철수 @영희 @민수 @지민)",
    team_count="나눌 팀 개수 (기본값: 2팀, 최대 10팀)"
)
async def team_draw(interaction: discord.Interaction, members: str, team_count: app_commands.Range[int, 2, 10] = 2):
    # 입력된 문자열에서 <@123456> 또는 <@!123456> 형태의 유저 멘션 추출 (중복 제거 유지)
    raw_tokens = members.replace(">", "> ").split()
    mentions = []
    for token in raw_tokens:
        if token.startswith("<@") and token.endswith(">"):
            # 역할 멘션(<@&...>)은 제외하고 유저 멘션만 추출
            if not token.startswith("<@&") and token not in mentions:
                mentions.append(token)

    if len(mentions) < team_count:
        await interaction.response.send_message(
            f"❌ 최소 **{team_count}명** 이상의 유저를 멘션(@)해야 팀을 나눌 수 있습니다. (현재 인식된 인원: {len(mentions)}명)",
            ephemeral=True
        )
        return

    # 무작위 셔플 후 균등 배분
    random.shuffle(mentions)
    teams = [mentions[i::team_count] for i in range(team_count)]

    result_embed = discord.Embed(
        title=f"🎉 랜덤 팀 배정 결과 ({len(mentions)}명 ➔ {team_count}팀)",
        color=discord.Color.gold()
    )
    for idx, team in enumerate(teams, start=1):
        team_list = "\n".join([f"• {m}" for m in team])
        result_embed.add_field(name=f"🏆 {idx}팀 ({len(team)}명)", value=team_list, inline=True)

    await interaction.response.send_message(embed=result_embed)

keep_alive()
TOKEN = os.environ.get("DISCORD_TOKEN")
bot.run(TOKEN)
