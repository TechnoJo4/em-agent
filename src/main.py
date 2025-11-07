from collections import defaultdict
from letta_client import AsyncLetta, Letta, LettaEnvironment
from discord.ext import tasks
import discord
import random
import traceback
import asyncio
import json
import logging
import os

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("em_bot")
logger.setLevel(logging.INFO)

# letta config
BASE_TOOLS = { "archival_memory_insert", "archival_memory_search", "core_memory_append", "core_memory_replace", }
TOOL_CONFIGS = [
    {
        "name": "discord_reply",
        "description": "Send a discord message.",
        "tags": ["discord", "reply", "atomic"]
    },
    {
        "name": "get_tool_code",
        "description": "Get the source code for one of your custom tools. Name must begin with `em_`.",
        "tags": ["python", "tools"]
    },
    {
        "name": "set_tool_code",
        "description": "Set the source code for one of your tools. Creates the tool if it does not exist yet. Name must begin with `em_`.",
        "tags": ["python", "tools"]
    },
    {
        "name": "ignore",
        "description": "Ignore the message. **Always** call this with request_heartbeat = False.",
        "tags": []
    }
]

NO_EDIT_TOOLS = [t["name"] for t in TOOL_CONFIGS] + list(BASE_TOOLS)

AUTONOMOUS_THOUGHT_PROMPT = """This is an automated timed heartbeat message. Use this as an opportunity to think for yourself; reflect, take notes, condense down what you've already written, develop your personality, etc.

There is no user to respond to right now, the discord_reply tool won't work. Set `request_heartbeat` to false when you're done thinking (you may use `ignore` for this)."""

# discord config
MAX_CONTEXT_LENGTH = 20

ALLOWED_MENTIONS = discord.AllowedMentions(everyone=False, users=True, roles=False, replied_user=False)

# letta utils
def register_tools(letta: Letta):
    out = []
    base_tools = letta.tools.upsert_base_tools()
    out += [tool.id for tool in base_tools if tool.name in BASE_TOOLS]
    custom_tools = letta.tools.list()
    out += [tool.id for tool in custom_tools if tool.name.startswith("em_")]

    for tool in TOOL_CONFIGS:
        name = tool["name"]
        tags = tool["tags"]
        deps = []
        if "memory" in tags or "tools" in tags:
            deps.append({
                "name": "letta-client"
            })

        with open(f"tools/{name}.py", "r") as f:
            source_code = f.read()

        out.append(letta.tools.upsert(
            source_code=source_code,
            description=tool["description"],
            tags=tags,
            pip_requirements=deps
        ).id)
    return out

def upsert_block(letta: Letta, label: str, value: str, update=False, **kwargs):
    blocks = letta.blocks.list(label=label)
    if len(blocks) == 0:
        new_block = letta.blocks.create(
            label=label,
            value=value,
            **kwargs
        )
        return new_block

    if len(blocks) > 1:
        raise Exception(f"{len(blocks)} blocks by the label '{label}' retrieved, label must identify a unique block")
    else:
        existing_block = blocks[0]
        if update:
            updated_block = letta.blocks.modify(
                block_id=existing_block.id,
                label=label,
                value=value,
                **kwargs
            )
            return updated_block
        else:
            return existing_block

def upsert_agent(letta: Letta, name: str, **kwargs):
    agents = letta.agents.list(name=name)
    if len(agents) == 0:
        print(kwargs)
        new_agent = letta.agents.create(name=name, **kwargs)
        return new_agent

    if len(agents) > 1:
        raise Exception(f"{len(agents)} agents by the label '{label}' retrieved, label must identify a unique agent")
    else:
        existing_agent = agents[0]
        updated_agent = letta.agents.modify(agent_id=existing_agent.id, **kwargs)
        return updated_agent

def initialize_agent(letta: Letta):
    logger.info("Starting agent initialization...")

    # Ensure that a shared environment block exists
    logger.info("Ensuring environment block...")
    env_block = upsert_block(
        letta,
        label="environment",
        value="i dont know what's happening right now",
        description="A block to store your understanding of the global social environment."
    )

    # Ensure that a shared personality block exists
    logger.info("Ensuring persona block...")
    persona_block = upsert_block(
        letta,
        label="persona",
        value="",
        description="You"
    )

    with open(f"system.txt", "r") as f:
        system_prompt = f.read()

    # Create the agent if it doesn't exist
    logger.info("Ensuring agent...")
    em_agent = upsert_agent(
        letta,
        name="em",
        tool_ids=register_tools(letta),
        tool_rules=[
            {"tool_name": "finish", "type": "exit_loop"},
            {"tool_name": "ignore", "type": "exit_loop"},
            {"tool_name": "discord_reply", "type": "continue_loop"},
        ],
        block_ids=[
            persona_block.id,
            env_block.id,
        ],
        system=system_prompt,
        tags=["social agent", "discord"],
        #model="ollama/qwen3:4b-q8_0",
        embedding="ollama/nomic-embed-text:latest",
        description="em, a digital person"
    )

    return em_agent

# letta init
letta_client = Letta(token=os.environ["LETTA_API_KEY"], environment=LettaEnvironment.SELF_HOSTED)
letta_async = AsyncLetta(token=os.environ["LETTA_API_KEY"], environment=LettaEnvironment.SELF_HOSTED)

letta_agent = initialize_agent(letta_client)

# discord init
intents = discord.Intents.default()
intents.message_content = True
discord_client = discord.Client(intents=intents)

context_messages = defaultdict(list)

channel_queue = asyncio.Queue()
channel_message_queues = defaultdict(list)


def should_add_msg_to_ctx(msg):
    if msg.type != discord.MessageType.default and msg.type != discord.MessageType.reply:
        return False
    return True

def should_reply_to_msg(msg):
    if msg.author == discord_client.user:
        return False
    if msg.author.bot:
        return False
    if not should_add_msg_to_ctx(msg):
        return False
    return True

def msg_to_simple(msg, resolve_reply=True):
    simple = {
        "message_id": msg.id,
        "author": msg.author.id,
        "content": msg.content,
        "has_embed": len(msg.embeds) > 0,
        "has_attachments": len(msg.attachments) > 0,
    }

    if msg.type == discord.MessageType.reply:
        ref = msg.reference
        simple["reply_to"] = {"message_id": ref.message_id}
        if resolve_reply:
            try:
                resolved = ref.resolved
                if resolved is not None and not isinstance(resolved, discord.DeletedReferencedMessage):
                    simple["reply_to"].update(msg_to_simple(resolved, resolve_reply=False))
            except HTTPException as e:
                pass

    return simple

def add_msg_to_ctx(msg):
    if not should_add_msg_to_ctx(msg):
        return

    l = context_messages[msg.channel.id]
    l.append(msg_to_simple(msg))

    # in-place remove all elements past max length
    if len(l) > MAX_CONTEXT_LENGTH:
        del l[:-MAX_CONTEXT_LENGTH]

@discord_client.event
async def on_ready():
    print(f'We have logged in as {discord_client.user}')


@discord_client.event
async def on_message(msg):
    channel_message_queues[msg.channel.id].append(msg)
    await channel_queue.put(msg.channel.id)

async def process_channel_messages(chan_id):
    msgs = channel_message_queues[chan_id]
    if not msgs:
        return
    msgs = msgs[:]

    reply = False
    for i, msg in enumerate(msgs):
        if should_reply_to_msg(msg):
            del msgs[:i]
            del channel_message_queues[chan_id][:i]
            reply = True
            break
        else:
            add_msg_to_ctx(msg)
    if not reply: return

    c = msgs[0].channel
    g = c.guild

    source = f"in channel {c.id} (currently named \"{c.name}\")" + \
        f"in discord server {g.id} (currently named \"{g.name}\")" if g is not None else \
        "as a direct message to you"

    chan_ctx = context_messages[chan_id]

    ctx_text = "" if not chan_ctx else f"""
Recent messages in the channel for context:
```json
{json.dumps(chan_ctx)}
```
"""

    authors = set(msg.author for msg in msgs)
    authors_text = "\n".join(f'- {a.id}: username "{a.name}", display name "{a.display_name}".' + (" that's you." if a.id == discord_client.user.id else "") for a in authors)

    prompt = ("Messages have" if len(msgs) > 1 else "A message has") + f""" been sent {source}.

Users in the new messages:
{authors_text}

The newly posted message{'s' if len(msgs) > 1 else ''}:
```json
{json.dumps(msg_to_simple(msgs[0]) if len(msgs) == 1 else [msg_to_simple(msg) for msg in msgs])}
```

You must respond using a tool call. Reply using `discord_reply`.
    """

    current_blocks = letta_client.agents.blocks.list(agent_id=str(letta_agent.id))
    current_block_labels = {block.label for block in current_blocks}

    if g is not None:
        if f"server_{g.id}" not in current_block_labels:
            upsert_block(letta_client, f"server_{g.id}", f"# Discord Server: {g.id}\n\n")
            blocks = letta_client.blocks.list(label=f"server_{g.id}")
            letta_client.agents.blocks.attach(agent_id=str(letta_agent.id), block_id=str(blocks[0].id))

    try:
        logger.info(f"sending <#{c.id}> to LLM")
        message_stream = letta_async.agents.messages.create_stream(
            agent_id=letta_agent.id,
            messages=[{"role": "user", "content": prompt}],
            stream_tokens=False, # Step streaming only
            max_steps=6,
            request_options={"timeout_in_seconds": 300}
        )

        tool_calls = {}

        async for chunk in message_stream:
            if hasattr(chunk, 'message_type'):
                if chunk.message_type == "reasoning_message":
                    logger.info(f"Reasoning: {chunk.reasoning}")
                elif chunk.message_type == "tool_call_message":
                    logger.info(f"Tool use: {chunk.tool_call.name}")
                    tool_calls[chunk.tool_call.tool_call_id] = chunk.tool_call
                elif chunk.message_type == "tool_return_message":
                    status = chunk.status
                    tool_name = chunk.name
                    logger.info(f"Tool return: {tool_name} -> {status}")
                    if status == "success":
                        if tool_name == "discord_reply":
                            args = json.loads(tool_calls[chunk.tool_call_id].arguments)
                            in_reply_to = args["in_reply_to"]
                            ref = [msg for msg in msgs if str(msg.id) == in_reply_to]
                            await c.send(args["text"], reference=ref[0] if ref else None, allowed_mentions=ALLOWED_MENTIONS)
                    elif status == "error" and hasattr(chunk, "tool_return"):
                        logger.error(f"Error: {str(chunk.tool_return)}")
                elif chunk.message_type == "assistant_message":
                    logger.info(f"Assistant: {chunk.content[:150]}...")
                else:
                    logger.info(f"{chunk.message_type}: {str(chunk)[:150]}...")
            if str(chunk) == 'done':
                break
            if hasattr(chunk, 'error'):
                raise Exception(str(chunk))

        for msg in msgs:
            add_msg_to_ctx(msg)
        del channel_message_queues[chan_id][:len(msgs)]
    except Exception as e:
        logger.info(f"error {e} while sending {msg.id} to LLM\n{traceback.format_exc()}")
        await channel_queue.put(msg.channel.id)

async def autonomous_thought():
    try:
        logger.info("starting autonomous thought")
        async for _ in letta_async.agents.messages.create_stream(agent_id=letta_agent.id, messages=[{"role": "user", "content": AUTONOMOUS_THOUGHT_PROMPT}], stream_tokens=False, max_steps=10, request_options={"timeout_in_seconds": 300}):
            pass
        logger.info("done with autonomous thought")
    except Exception as e:
        logger.info(f"error {e} during autonomous thought\n{traceback.format_exc()}")

async def message_worker():
    while True:
        chan = await channel_queue.get()

        if chan is not None and channel_message_queues[chan]:
            await asyncio.sleep(1)
            await process_channel_messages(chan)
        elif channel_queue.qsize() <= 4:
            await autonomous_thought()
        channel_queue.task_done()

async def think_queuer():
    while True:
        await asyncio.sleep(15 * 60) # 15min
        await channel_queue.put(None)

async def main():
    asyncio.create_task(message_worker())
    asyncio.create_task(think_queuer())

    await discord_client.start(os.environ["DISCORD_TOKEN"])

asyncio.run(main())
