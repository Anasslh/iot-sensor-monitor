"""
MCP client — queries IoT sensors via a Groq LLM using natural language.
"""

import os
import asyncio
import json
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv
from groq import Groq
from mcp import ClientSession
from mcp.client.sse import sse_client

load_dotenv(Path(__file__).parent.parent / ".env")

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
SERVER_URL   = os.getenv("SERVER_URL", "http://localhost:8000/sse")

if GROQ_API_KEY:
    import httpx
    groq_client = Groq(
        api_key=GROQ_API_KEY,
        timeout=httpx.Timeout(60.0, connect=10.0)
    )
else:
    groq_client = None


class MCPClient:
    def __init__(self):
        self.session: Optional[ClientSession] = None
        self.tools = []
        self._exit_stack = AsyncExitStack()

    async def connect(self, server_url: str):
        streams = await self._exit_stack.enter_async_context(sse_client(server_url))
        self.session = await self._exit_stack.enter_async_context(ClientSession(streams[0], streams[1]))
        await self.session.initialize()
        tools_response = await self.session.list_tools()
        self.tools = tools_response.tools
        print(f"Connected to MCP server — {len(self.tools)} tools available")

    async def disconnect(self):
        await self._exit_stack.aclose()

    def get_tools_for_groq(self) -> list:
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.inputSchema
                }
            }
            for tool in self.tools
        ]

    async def call_tool(self, tool_name: str, arguments: dict) -> str:
        result = await self.session.call_tool(tool_name, arguments)
        if result.content:
            return result.content[0].text
        return "No result"

    async def process_query(self, query: str) -> str:
        if not groq_client:
            return "Groq API key not configured. Add GROQ_API_KEY to your .env file."

        messages = [
            {
                "role": "system",
                "content": (
                    "You are an IoT assistant. You query sensor nodes via MCP tools. "
                    "Available sensors: temperature (°C), humidity (%), luminosity (raw analog). "
                    "Multiple nodes may be connected. Always use tools to fetch real data before answering."
                )
            },
            {"role": "user", "content": query}
        ]

        tools = self.get_tools_for_groq()

        try:
            response = groq_client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=messages,
                tools=tools,
                tool_choice="auto",
                max_tokens=1024
            )
        except Exception as e:
            return f"Groq API error: {type(e).__name__}: {str(e)}"

        assistant_message = response.choices[0].message
        iterations = 0
        MAX_ITERATIONS = 5

        while assistant_message.tool_calls:
            if iterations >= MAX_ITERATIONS:
                return "Tool call limit reached. Try rephrasing your question."

            iterations += 1
            messages.append(assistant_message)

            for tool_call in assistant_message.tool_calls:
                tool_name = tool_call.function.name
                arguments = json.loads(tool_call.function.arguments)

                print(f"  -> Calling tool: {tool_name} (step {iterations}/{MAX_ITERATIONS})")

                try:
                    result = await self.call_tool(tool_name, arguments)
                except Exception as e:
                    result = f"Tool error: {str(e)}"

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result
                })

            try:
                response = groq_client.chat.completions.create(
                    model="llama-3.3-70b-versatile",
                    messages=messages,
                    tools=tools,
                    tool_choice="auto",
                    max_tokens=1024
                )
            except Exception as e:
                return f"Groq API error: {str(e)}"

            assistant_message = response.choices[0].message

        return assistant_message.content or "No response"


async def main():
    print("=== IoT Sensor Monitor — MCP Client ===")
    print("Query your sensors in natural language\n")
    print(f"Server: {SERVER_URL}")

    if GROQ_API_KEY:
        print(f"Groq key: {GROQ_API_KEY[:10]}...{GROQ_API_KEY[-4:]}")
    else:
        print("WARNING: Groq API key not configured!")

    print()

    client = MCPClient()

    try:
        await client.connect(SERVER_URL)

        print("\nExample queries:")
        print("  - What is the current temperature?")
        print("  - Give me all sensor readings")
        print("  - Show me the last 20 measurements")
        print("  - What nodes are connected?")
        print("\nType 'quit' to exit\n")

        while True:
            query = input("Query: ").strip()

            if query.lower() in ["quit", "exit", "q"]:
                break

            if not query:
                continue

            print("\nThinking...")
            response = await client.process_query(query)
            print(f"\nAnswer: {response}\n")

    except KeyboardInterrupt:
        print("\nInterrupted.")
    except Exception as e:
        print(f"Connection error: {e}")
    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
