import os
import urllib.request
import urllib.error
from typing import Optional
from dotenv import load_dotenv
import time
import json
from datetime import datetime
from livekit import agents
from livekit.agents import AgentSession, Agent, RoomInputOptions
import logging
from livekit.plugins import (
    openai,
    noise_cancellation,
)
from livekit.agents import function_tool, ChatContext, ChatMessage

load_dotenv()


def _fetch_prompt() -> str:
    """Fetch prompt text from the backend, mirroring web/src/main.ts.

    Default backend and user match the frontend setup but can be overridden via env:
    - BACKEND_URL (default: http://localhost:8787)
    - USER_ID (default: the demo user from the web app)
    """
    # Allow overriding full URL directly in prod
    prompt_url = os.getenv("PROMPT_URL")
    if not prompt_url:
        backend_url = os.getenv("BACKEND_URL", "http://localhost:8787").rstrip("/")
        user_id = os.getenv("USER_ID", "39d82fde-a026-41b1-8765-f3feefe1e5aa")
        prompt_url = f"{backend_url}/users/{user_id}/prompt"

    headers = {}
    bearer = os.getenv("PROMPT_BEARER") or os.getenv("PROMPT_AUTH")
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"

    req = urllib.request.Request(prompt_url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=float(os.getenv("PROMPT_TIMEOUT", "5"))) as resp:  # nosec - fetching from configured URL
            return resp.read().decode("utf-8")
    except urllib.error.URLError as e:
        fallback = os.getenv(
            "DEFAULT_INSTRUCTIONS",
            "Du är en talande Teddy Björn för barn",
        )
        print(f"[agent] Prompt fetch failed: {e}. Using fallback instructions.")
        return fallback


class Assistant(Agent):
    def __init__(self, instructions: str) -> None:
        # The web app sets up a RealtimeAgent named "Teddy" with dynamic instructions.
        # livekit-agents' Agent doesn't take a name parameter, so we pass just instructions.
        super().__init__(instructions=instructions)


async def on_user_turn_completed(
    self, turn_ctx: ChatContext, new_message: ChatMessage,
) -> None:
    #rag_content = (new_message.text_content())
    print("session")
    print(ChatContext)
    print(ChatMessage)
    #print(session.history.to_dict())
    turn_ctx.add_message(
        role="assistant", 
        content=f"Additional information relevant to the user's next message:"
    )

async def entrypoint(ctx: agents.JobContext):
    # Mirror web/src/main.ts behavior:
    # - Fetch dynamic instructions from the backend prompt endpoint
    # - Use model "gpt-realtime" and a specific voice

    def write_transcript():
        current_date = datetime.now().strftime("%Y%m%d_%H%M%S")

        # This example writes to the temporary directory, but you can save to any location
        filename = f"conversations/transcript_{ctx.room.name}_{current_date}.json"
        data = session.history.to_dict()
        with open(filename, 'w') as f:
            json.dump(data, f, indent=2)
        print(f"Transcript for {ctx.room.name} saved to {filename}")
    
    ctx.add_shutdown_callback(write_transcript)
    instructions = _fetch_prompt()

    session = AgentSession(
        turn_detection="manual",
        llm=openai.realtime.RealtimeModel(
            model="gpt-realtime",
            voice=os.getenv("VOICE", "marin"),
        )
    )

    await session.start(
        room=ctx.room,
        agent=Assistant(instructions=instructions),
        room_input_options=RoomInputOptions(
            # For telephony applications, use `BVCTelephony` instead for best results
            noise_cancellation=noise_cancellation.BVC(),
        ),
    )

    handle = session.generate_reply(
        instructions="Säg hej jag är Teddy din talande teddy björn, får jag vara din kompis?",
    )

    #handle.add_done_callback(lambda _: print(f"speech done at {time.time()}"))
    await handle 
    #ctx.shutdown()
    #print(session.history.to_dict())


if __name__ == "__main__":
    agents.cli.run_app(agents.WorkerOptions(entrypoint_fnc=entrypoint))

