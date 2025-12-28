import discord
from discord.ext import commands
import datetime
import json
import asyncio
from datetime import datetime, timedelta
import os


intents = discord.Intents.default()
intents.voice_states = True
intents.members = True
intents.message_content = True  # This is the crucial line

class StudyTimerBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix='!', intents=intents)
        self.study_times, self.daily_times = self.load_data()  # lifetime, daily
        self.join_times = {}
        self.current_date = datetime.now().strftime("%Y-%m-%d")  # Track current day
        self.daily_current = {}  # In-memory for today: {user_id: seconds}

    def load_data(self):
        try:
            with open('study_data.json', 'r') as f:
                raw_data = json.load(f)
                # Structure: {"lifetime": {user_id: seconds}, "daily": {date: {user_id: seconds}}}
                lifetime = {int(uid): float(sec) for uid, sec in raw_data.get("lifetime", {}).items()}
                daily = {}
                for date_str, users in raw_data.get("daily", {}).items():
                    daily[date_str] = {int(uid): float(sec) for uid, sec in users.items()}
                return lifetime, daily
        except FileNotFoundError:
            return {}, {}
        except Exception as e:
            print(f"Error loading data: {e}, starting fresh.")
            return {}, {}

    def save_data(self):
        data = {
            "lifetime": {str(uid): sec for uid, sec in self.study_times.items()},
            "daily": {
                date: {str(uid): sec for uid, sec in users.items()}
                for date, users in self.daily_times.items()
            }
        }
        with open('study_data.json', 'w') as f:
            json.dump(data, f, indent=4)

    async def on_ready(self):
        print(f'Logged in as {self.user}')

    async def on_voice_state_update(self, member, before, after):
        if member.bot:
            return

        if before.channel is None and after.channel is not None:
            self.join_times[member.id] = datetime.now()
            print(f'{member.name} joined VC')

        elif before.channel is not None and after.channel is None:
            if member.id in self.join_times:
                duration = (datetime.now() - self.join_times[member.id]).total_seconds()
        
                # Add to lifetime
                current_total = self.study_times.get(member.id, 0)
                self.study_times[member.id] = current_total + duration
        
                # Add to today's daily
                today = datetime.now().strftime("%Y-%m-%d")
                if today != self.current_date:
                    # New day started — move yesterday's in-memory to daily_times and reset
                    self.daily_times[self.current_date] = self.daily_current.copy()
                    self.current_date = today
                    self.daily_current = {}
        
                self.daily_current[member.id] = self.daily_current.get(member.id, 0) + duration
        
                del self.join_times[member.id]
                print(f'{member.name} left VC. Added {duration:.0f}s (lifetime: {self.study_times[member.id]:.0f}s)')
                self.save_data()

    async def daily_stats_task(self):
        await self.wait_until_ready()
        channel_id = 1454482317174378609  # ⚠️ REPLACE WITH YOUR ACTUAL CHANNEL ID ⚠️
        channel = self.get_channel(channel_id)
    
        if not channel:
            print("Daily stats channel not found! Set correct channel_id.")
            return
    
        while not self.is_closed():
            now = datetime.now()
            # Check if it's 4:00–4:01 AM
            if now.hour == 4 and now.minute < 5:
                yesterday = (now - timedelta(days=1)).strftime("%Y-%m-%d")
                yesterday_data = self.daily_times.get(yesterday, {})
            
                if yesterday_data:
                    lines = ["**Yesterday's Study Stats 📚**"]
                    for user_id, seconds in yesterday_data.items():
                        member = self.get_user(user_id)
                        name = member.name if member else f"User {user_id}"
                        hours = int(seconds // 3600)
                        minutes = int((seconds % 3600) // 60)
                        lines.append(f"• {name}: {hours}h {minutes}m")
                
                    total_daily = sum(yesterday_data.values())
                    total_h = int(total_daily // 3600)
                    total_m = int((total_daily % 3600) // 60)
                    lines.append(f"\n**Group total: {total_h}h {total_m}m** 🔥")
                
                    await channel.send("\n".join(lines))
            
                # Wait a day to avoid spamming
                await asyncio.sleep(86400)  # 24 hours
            else:
                await asyncio.sleep(60)  # Check every minute

@commands.command(name='studytime')
async def study_time(self, ctx, user: discord.Member = None):
    if user is None:
        user = ctx.author
    total_seconds = self.study_times.get(user.id, 0)
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    seconds = total_seconds % 60
    await ctx.send(f'{user.name} has studied for {hours}h {minutes}m {seconds}s.')

@commands.command(name='resetstudy')
@commands.is_owner()  # Only the bot owner can use this
async def reset_study(self, ctx):
    self.study_times = {}
    self.join_times = {}
    await ctx.send('Study times reset for all users.')

bot = StudyTimerBot()

@bot.command(name='studytime')
async def study_time(ctx, user: discord.Member = None):
    if user is None:
        user = ctx.author
    total_seconds = bot.study_times.get(user.id, 0)
    hours = int(total_seconds // 3600)
    minutes = int((total_seconds % 3600) // 60)
    seconds = int(total_seconds % 60)
    await ctx.send(f'{user.name} has studied for {hours}h {minutes}m {seconds}s.')

@bot.command(name='resetstudy')
@commands.is_owner()
async def reset_study(ctx):
    bot.study_times.clear()
    bot.join_times.clear()
    await ctx.send('Study times reset for all users.')

@bot.command(name='dailystats')
async def daily_stats(ctx, date: str = None):
    if date is None:
        # Show today so far
        data = bot.daily_current
        header = "**Today's Study So Far 📊**"
    else:
        data = bot.daily_times.get(date, {})
        header = f"**Study Stats for {date}**"
    
    if not data:
        await ctx.send("No study time recorded yet for that day!")
        return
    
    lines = [header]
    for user_id, seconds in data.items():
        member = bot.get_user(user_id)
        name = member.name if member else f"User {user_id}"
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        lines.append(f"• {name}: {hours}h {minutes}m")
    
    total = sum(data.values())
    total_h = int(total // 3600)
    total_m = int((total % 3600) // 60)
    lines.append(f"\n**Group total: {total_h}h {total_m}m**")
    
    await ctx.send("\n".join(lines))

@bot.event
async def on_ready():
    print(f'Logged in as {bot.user}')
    bot.loop.create_task(bot.daily_stats_task())  # Start the daily task

bot.run(os.getenv("DISCORD_TOKEN"))