import os
import yaml

from openjiuwen.core.foundation.llm import ModelClientConfig, ModelRequestConfig
from openjiuwen.core.runner import Runner
from openjiuwen.core.single_agent import ReActAgentConfig, AgentCard

from hive.agents.agent import ReActAgent
from hive.task_manager import TaskManager
from hive.tools import search_tool, walk_around, grab, goto, search_by_camera, sit



def get_task_manager():
    with open(os.environ.get("CONFIG_FILE", "configs/example.yaml"), "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
        system_prompt = config["task_manager_prompt"]
        tools = config["tools"]

    config = ReActAgentConfig(
        model_name=os.getenv("MODEL_NAME"),
        # model_provider=os.getenv("MODEL_PROVIDER", "OpenAI"),
        # api_key=os.getenv("API_KEY"),
        # api_base=os.getenv("BASE_URL"),
        model_client_config=ModelClientConfig(
            client_provider=os.getenv("MODEL_PROVIDER", "OpenAI"),
            api_key=os.getenv("API_KEY"),
            api_base=os.getenv("API_BASE"),
            verify_ssl=os.getenv("VERIFY_SSL", False),
        ),
        model_config_obj=ModelRequestConfig(
            model=os.getenv("MODEL_NAME"),
            temperature=0.9
        ),
        prompt_template=[
            {"role": "system", "content": system_prompt}
        ],
        max_iterations=50
    )

    task_manager = ReActAgent(AgentCard(name="task_manager"))
    task_manager.configure(config)

    # for tool in tools:
    #     tool = eval(tool)
    #     Runner.resource_mgr.add_tool(tool, tag=task_manager.card.id)
    #     task_manager.ability_manager.add(tool.card)

    task_tools = TaskManager().get_tool_list()
    for tool in task_tools:
        Runner.resource_mgr.add_tool(tool, tag=task_manager.card.id)
        task_manager.ability_manager.add(tool.card)

    return task_manager


def get_task_executor():
    with open(os.environ.get("CONFIG_FILE", "configs/example.yaml"), "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
        system_prompt = config["task_executor_prompt"]
        tools = config["tools"]

    config = ReActAgentConfig(
        # model_name=os.getenv("MODEL_NAME"),
        # model_provider=os.getenv("MODEL_PROVIDER", "OpenAI"),
        # api_key=os.getenv("API_KEY"),
        # api_base=os.getenv("BASE_URL"),
        model_client_config=ModelClientConfig(
            client_provider=os.getenv("MODEL_PROVIDER", "OpenAI"),
            api_key=os.getenv("API_KEY"),
            api_base=os.getenv("API_BASE"),
            verify_ssl=os.getenv("VERIFY_SSL", False),
        ),
        model_config_obj=ModelRequestConfig(
            model=os.getenv("MODEL_NAME"),
            temperature=0.9
        ),
        prompt_template=[
            {"role": "system", "content": system_prompt}
        ],
        max_iterations=50
    )

    task_executor = ReActAgent(AgentCard(name="task_executor"))
    task_executor.configure(config)

    for tool in tools:
        tool = eval(tool)
        Runner.resource_mgr.add_tool(tool, tag=task_executor.card.id)
        task_executor.ability_manager.add(tool.card)

    task_tool = TaskManager().get_tool_list(is_admin=False)[0]
    Runner.resource_mgr.add_tool(task_tool, tag=task_executor.card.id)
    task_executor.ability_manager.add(task_tool.card)

    return task_executor