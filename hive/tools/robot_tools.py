import asyncio
import random

from openjiuwen.core.foundation.tool import tool


@tool
async def walk_around():
    """
    Walk around the house randomly
    """
    while True:
        await asyncio.sleep(1000)


@tool
async def search_by_camera(target: str):
    """
    Search target by using camera
    """
    delay = 200 * random.randint(5, 10)

    await asyncio.sleep(delay)
    return f"{target} is found."


@tool
async def grab(target: str):
    """
    Grab a target by name.
    """

    await asyncio.sleep(10)
    return f"{target} is grabbed."


@tool
async def sit(target: str):
    """
    Sit on a target.
    """

    await asyncio.sleep(5)
    return f"Now sits on {target}."


@tool
async def goto(target: str):
    """
    Walk to the target.
    """

    await asyncio.sleep(20)
    return f"Now arrives in {target}."