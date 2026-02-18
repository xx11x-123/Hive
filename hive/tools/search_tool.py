import asyncio
import random

from openjiuwen.core.foundation.tool import tool


@tool
async def search_tool(query: str):
    """search for a give query"""
    await asyncio.sleep(max(5., random.random() * 10))

    return "Search done. Result is saved in 'c://user//doc'"