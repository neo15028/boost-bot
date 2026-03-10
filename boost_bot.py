import discord
from discord import app_commands
from discord.ui import Button, View
import json
import os

# ---------------------- YOUR EXACT SETTINGS (PRE-FILLED!) ----------------------
# Replace with your bot token (keep the quotes!)
TOKEN = "MTQ4MDg1MTc0NjQwMTAzMDMwNw.GtU4au.oKsbgF9i9NgIYr8daJXukBRzMQg957NK4jCMLk"
ADMIN_ROLE = "Admin"          # Your admin role
BOOSTER_ROLE = "."            # Your booster role (dot)
BOOSTER_CHANNEL = "orders"    # Your order channel
MAX_ORDERS_PER_BOOSTER = 1    # Max 1 order per booster
# Replace with YOUR DISCORD SERVER ID (Developer Mode → Right-click server → Copy ID)
SERVER_ID = 1474395397999956132  # IMPORTANT: Update this!
# -------------------------------------------------------------------------------

# Initialize bot (slash commands + intents)
intents = discord.Intents.default()
intents.message_content = True
bot = discord.Client(intents=intents)
tree = app_commands.CommandTree(bot)

# ---------------------- DATA STORAGE (Works on Render/Local) ----------------------
def load_orders():
    # Use relative path (works on Render/Local/Replit)
    if os.path.exists("orders.json"):
        with open("orders.json", "r") as f:
            return json.load(f)
    return []

def save_orders(orders):
    with open("orders.json", "w") as f:
        json.dump(orders, f, indent=4)

# ---------------------- CLAIM BUTTON (Core Feature) ----------------------
class ClaimButton(View):
    def __init__(self, order_id):
        self.order_id = order_id
        super().__init__(timeout=None)  # Button never expires

    @discord.ui.button(label="✅ CLAIM ORDER", style=discord.ButtonStyle.green)
    async def claim(self, interaction: discord.Interaction, button: Button):
        # Load orders
        orders = load_orders()
        order = next((o for o in orders if o["order_id"] == self.order_id), None)

        # Validation 1: Order exists
        if not order:
            await interaction.response.send_message("❌ Order not found.", ephemeral=True)
            return

        # Validation 2: User has booster role (".")
        if not any(role.name == BOOSTER_ROLE for role in interaction.user.roles):
            await interaction.response.send_message(f"❌ Only users with the `{BOOSTER_ROLE}` role can claim orders.", ephemeral=True)
            return

        # Validation 3: Order not already claimed
        if order["claimed_by"]:
            await interaction.response.send_message(f"❌ Already claimed by {order['claimed_by']}", ephemeral=True)
            return

        # Validation 4: Max 1 order per booster
        booster_orders = len([o for o in orders if o["booster_id"] == interaction.user.id and o["claimed_by"]])
        if booster_orders >= MAX_ORDERS_PER_BOOSTER:
            await interaction.response.send_message(f"❌ Max {MAX_ORDERS_PER_BOOSTER} order at once (you already have 1).", ephemeral=True)
            return

        # Assign order to booster
        order["claimed_by"] = str(interaction.user)
        order["booster_id"] = interaction.user.id
        order["status"] = "Claimed"
        save_orders(orders)

        # Confirm claim
        await interaction.response.send_message(
            f"✅ You claimed Order **#{self.order_id}** ({order['order_name']})",
            ephemeral=False
        )

# ---------------------- SLASH COMMAND: /post_order (Admin Only) ----------------------
@tree.command(
    name="post_order",
    description="Post a new boost order (ADMIN ONLY)",
    guild=discord.Object(id=SERVER_ID)  # Fast sync to your server
)
@app_commands.describe(
    name="Boost service name (e.g., Valorant Bronze to Silver)",
    qty="Quantity (usually 1)",
    price="Price per unit (e.g., 12.99)"
)
async def post_order(interaction: discord.Interaction, name: str, qty: int, price: float):
    # Check admin role ("Admin")
    if not any(role.name == ADMIN_ROLE for role in interaction.user.roles):
        await interaction.response.send_message(f"❌ Only users with the `{ADMIN_ROLE}` role can post orders.", ephemeral=True)
        return

    # Check correct channel ("orders")
    if interaction.channel.name != BOOSTER_CHANNEL:
        target_channel = discord.utils.get(interaction.guild.channels, name=BOOSTER_CHANNEL)
        await interaction.response.send_message(f"⚠️ Use this command in {target_channel.mention}!", ephemeral=True)
        return

    # Create new order
    orders = load_orders()
    order_id = len(orders) + 1
    new_order = {
        "order_id": order_id,
        "order_name": name,
        "quantity": qty,
        "price": price,
        "total": qty * price,
        "claimed_by": None,
        "booster_id": None,
        "status": "Unclaimed",
        "last_progress": None
    }

    # Save order
    orders.append(new_order)
    save_orders(orders)

    # Send order embed with claim button
    embed = discord.Embed(title="📢 NEW BOOST ORDER", color=0x00ff00)
    embed.add_field(name="Order ID", value=f"#{order_id}", inline=True)
    embed.add_field(name="Service", value=name, inline=True)
    embed.add_field(name="Total Price", value=f"${qty * price}", inline=True)
    embed.set_footer(text="Click the green button to claim this order")

    await interaction.response.send_message(embed=embed, view=ClaimButton(order_id))

# ---------------------- SLASH COMMAND: /unclaim (Booster Only) ----------------------
@tree.command(
    name="unclaim",
    description="Unclaim an order (add progress note)",
    guild=discord.Object(id=SERVER_ID)
)
@app_commands.describe(
    order_id="Order ID (e.g., 1)",
    progress="What progress did you make? (e.g., Reached Silver 2)"
)
async def unclaim(interaction: discord.Interaction, order_id: int, progress: str):
    # Check booster role (".")
    if not any(role.name == BOOSTER_ROLE for role in interaction.user.roles):
        await interaction.response.send_message(f"❌ Only users with the `{BOOSTER_ROLE}` role can unclaim orders.", ephemeral=True)
        return

    # Load orders
    orders = load_orders()
    order = next((o for o in orders if o["order_id"] == order_id), None)

    # Validation
    if not order:
        await interaction.response.send_message("❌ Order not found.", ephemeral=True)
        return
    if order["booster_id"] != interaction.user.id:
        await interaction.response.send_message("❌ You did not claim this order!", ephemeral=True)
        return

    # Unclaim and update progress
    order["claimed_by"] = None
    order["booster_id"] = None
    order["status"] = "Unclaimed"
    order["last_progress"] = progress
    save_orders(orders)

    # Repost unclaimed order to "#orders" channel
    target_channel = discord.utils.get(interaction.guild.channels, name=BOOSTER_CHANNEL)
    embed = discord.Embed(title="🔄 ORDER REOPENED", color=0xffcc00)
    embed.add_field(name="Order ID", value=f"#{order_id}", inline=True)
    embed.add_field(name="Service", value=order["order_name"], inline=True)
    embed.add_field(name="Last Progress", value=progress, inline=False)
    embed.set_footer(text="Click the green button to claim this order")
    await target_channel.send(embed=embed, view=ClaimButton(order_id))

    # Confirm unclaim
    await interaction.response.send_message(f"✅ Successfully unclaimed Order #{order_id}", ephemeral=True)

# ---------------------- SLASH COMMAND: /my_orders (Booster Only) ----------------------
@tree.command(
    name="my_orders",
    description="View your claimed orders",
    guild=discord.Object(id=SERVER_ID)
)
async def my_orders(interaction: discord.Interaction):
    # Check booster role (".")
    if not any(role.name == BOOSTER_ROLE for role in interaction.user.roles):
        await interaction.response.send_message(f"❌ Only users with the `{BOOSTER_ROLE}` role can use this command.", ephemeral=True)
        return

    # Load user's orders
    orders = load_orders()
    user_orders = [o for o in orders if o["booster_id"] == interaction.user.id]

    # No orders
    if not user_orders:
        await interaction.response.send_message("❌ You have no claimed orders!", ephemeral=True)
        return

    # List orders
    order_list = "\n".join([f"#{o['order_id']} | {o['order_name']} | Total: ${o['total']}" for o in user_orders])
    await interaction.response.send_message(f"📋 Your Claimed Orders:\n{order_list}", ephemeral=True)

# ---------------------- BOT STARTUP (Sync Commands + Confirm Online) ----------------------
@bot.event
async def on_ready():
    # Fast sync slash commands to your server (1-2 mins)
    await tree.sync(guild=discord.Object(id=SERVER_ID))
    # Global sync (fallback)
    await tree.sync()
    
    # Confirm bot is online
    print(f"✅ Bot is online 24/7 as {bot.user.name}")
    print(f"✅ Config: Admin = {ADMIN_ROLE}, Booster = {BOOSTER_ROLE}, Channel = {BOOSTER_CHANNEL}, Max Orders = {MAX_ORDERS_PER_BOOSTER}")

# ---------------------- RUN THE BOT ----------------------
if __name__ == "__main__":
    # Use token directly (or use env var for Render: os.getenv("DISCORD_TOKEN"))
    bot.run(TOKEN)
