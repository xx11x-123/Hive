# Hive

Hive是一个中心化的多Agent协作系统，采用事件驱动架构设计，实现了智能任务调度与自动推进能力。与传统Agent系统不同，Hive的Agent不仅能够响应用户的直接请求，更重要的是能够被系统内部事件自动唤醒，从而实现任务的链式执行和智能推进。

**核心创新点：**
- **事件驱动的Agent唤醒机制**：Agent可以被任务完成、状态变更等系统事件自动触发，无需用户持续干预
- **智能任务编排**：Task Manager作为中央调度器，能够根据任务执行情况动态创建、调整和推进后续任务
- **解耦的异步架构**：通过消息总线实现组件间的松耦合，支持高并发和可扩展的任务处理

系统通过Task Manager统一负责任务的创建、调度和管理，将具体执行工作委托给Task Executor。当任务完成时，系统会自动触发事件通知Task Manager，后者可以智能地分析当前状态并推进下一步任务，形成自主的任务执行闭环。

## 核心特性

- **事件驱动的多Agent架构**：Agent可以被用户请求或系统事件自动唤醒
- **统一任务调度**：Task Manager负责创建、管理、调度所有任务
- **任务自动推进**：任务完成后自动触发后续流程，实现任务链式执行
- **实时通信**：基于WebSocket的实时消息推送，支持多客户端连接
- **灵活的任务管理**：支持任务创建、取消、修改、查询等操作
- **可扩展的工具系统**：支持自定义工具，如机器人控制、搜索等

## 系统架构

### 核心组件

1. **MessageBus（消息总线）**
   - 异步事件队列和分发机制
   - 支持事件发布者和处理者的解耦
   - 实现非阻塞的并发事件处理

2. **TaskManager（任务管理器）**
   - 任务的创建、取消、修改、查询
   - 任务状态管理（pending, running, completed, failed, cancelled）
   - 为每个任务分配独立的工作空间和会话空间

3. **TaskExecutor（任务执行器）**
   - 执行具体的任务逻辑
   - 调用工具完成实际工作
   - 任务完成后通知TaskManager

4. **Runtime（运行时）**
   - 协调各个组件的工作
   - 处理事件路由和分发
   - 管理Agent的生命周期

### MessageBus 事件处理流程

MessageBus是系统的核心通信枢纽，负责所有事件的接收、排队、分发和处理。以下是详细的事件流转过程：

```mermaid
flowchart TD
    Start([系统启动]) --> Init[初始化MessageBus]
    Init --> StartLoop[启动dispatch_loop后台任务]
    StartLoop --> WaitQueue{等待事件队列}
    
    %% 事件产生源
    UserInput[用户输入<br/>receive_user_message] --> PutEvent1[put_nowait入队]
    TaskMgr[TaskManager操作<br/>create_task/cancel_task等] --> PutEvent2[put_nowait入队]
    TaskExec[TaskExecutor完成<br/>mark_complete] --> PutEvent3[put入队]
    AgentReply[Agent响应] --> PutEvent4[put_nowait入队]
    
    PutEvent1 --> EventQueue[事件队列<br/>asyncio.Queue]
    PutEvent2 --> EventQueue
    PutEvent3 --> EventQueue
    PutEvent4 --> EventQueue
    
    WaitQueue --> EventQueue
    EventQueue -->|队列非空| GetEvent[从队列获取事件]
    GetEvent --> CreateTask[创建异步任务<br/>process_event]
    CreateTask --> Route{根据processor路由}
    
    %% 路由分支
    Route -->|USER| ProcessUser[process_by_user<br/>广播响应给前端]
    Route -->|TASK_MANAGER| ProcessMgr[process_by_task_manager]
    Route -->|TASK_EXECUTOR| ProcessExec[process_by_executor]
    
    %% Task Manager处理分支
    ProcessMgr --> CheckPublisher{检查publisher}
    CheckPublisher -->|USER| RunTaskAgent[运行TaskManager Agent<br/>处理用户请求]
    CheckPublisher -->|TASK_EXECUTOR| RunTaskAgent2[运行TaskManager Agent<br/>处理任务完成通知]
    RunTaskAgent --> StreamChunk[流式返回chunk]
    RunTaskAgent2 --> StreamChunk
    StreamChunk --> NewEvent1[创建TASK_MANAGER_REPLY事件]
    NewEvent1 --> PutEvent4
    
    %% Task Executor处理分支
    ProcessExec --> CheckType{检查事件类型}
    CheckType -->|TASK_CREATED| CreateExecTask[创建TaskExecutor任务<br/>Runner.run_agent]
    CheckType -->|TASK_CANCELED| CancelExecTask[取消执行任务]
    CreateExecTask --> ExecRunning[TaskExecutor运行中]
    ExecRunning --> ExecComplete[任务完成]
    ExecComplete --> NewEvent2[创建TASK_COMPLETED事件]
    NewEvent2 --> PutEvent3
    
    %% User处理分支
    ProcessUser --> Broadcast[WebSocket广播]
    Broadcast --> WaitQueue
    
    %% 任务完成回调
    ProcessUser --> DoneCallback[on_event_done回调]
    ProcessMgr --> DoneCallback
    ProcessExec --> DoneCallback
    CancelExecTask --> DoneCallback
    DoneCallback --> TaskDone[queue.task_done]
    TaskDone --> CheckStatus{任务状态变更?}
    CheckStatus -->|是| BroadcastTasks[广播tasks_updated]
    CheckStatus -->|否| WaitQueue
    BroadcastTasks --> WaitQueue
    
    %% 循环
    WaitQueue -->|队列为空| WaitQueue
    
    style EventQueue fill:#e1f5ff
    style Route fill:#fff4e1
    style ProcessMgr fill:#e8f5e9
    style ProcessExec fill:#fce4ec
    style ProcessUser fill:#f3e5f5
```

**流程说明：**

1. **事件产生**：事件可以由多个源头产生
   - 用户通过WebSocket发送消息
   - TaskManager执行任务管理操作（创建、取消、修改等）
   - TaskExecutor完成任务执行
   - Agent生成响应

2. **事件入队**：所有事件通过`put_nowait()`或`put()`方法进入异步队列

3. **事件分发**：`_dispatch_loop`持续从队列中取出事件，为每个事件创建独立的异步任务进行处理

4. **事件路由**：`process_event`根据事件的`processor`字段路由到对应的处理函数
   - `USER` → `process_by_user`：处理用户相关事件，广播响应
   - `TASK_MANAGER` → `process_by_task_manager`：运行TaskManager Agent处理任务管理逻辑
   - `TASK_EXECUTOR` → `process_by_executor`：创建或取消TaskExecutor任务

5. **事件循环**：处理过程中可能产生新事件，新事件再次入队，形成事件驱动的循环

6. **任务完成**：每个事件处理完成后，通过回调函数标记队列任务完成，并检查是否需要广播状态更新

这种设计实现了完全异步、非阻塞的事件处理机制，支持高并发和复杂的事件流转场景。

## 安装与配置

### 环境要求

- Python 3.8+
- 依赖包（需要安装openjiuwen等依赖）

### 配置说明

1. **环境变量配置**（`.env`文件）：
   ```env
   MODEL_PROVIDER=OpenAI
   MODEL_NAME=your_model_name
   API_KEY=your_api_key
   API_BASE=your_api_base_url
   CONFIG_FILE=configs/example.yaml
   ```

2. **配置文件**（`configs/example.yaml`或`configs/robot.yaml`）：
   - `task_manager_prompt`: Task Manager Agent的系统提示词
   - `task_executor_prompt`: Task Executor Agent的系统提示词
   - `tools`: 可用的工具列表
   - `task_types`: 任务类型列表（可选）

## 使用方法

### 启动服务

```bash
python app.py
```

服务将在 `http://0.0.0.0:8000` 启动。

### Web界面

访问 `http://localhost:8000` 打开Web界面，通过WebSocket与系统交互。

### API接口

- `GET /api/tasks`: 获取当前任务列表
- `WebSocket /ws`: WebSocket连接，用于实时消息交互

### 任务管理工具

Task Manager Agent可以使用以下工具：

- `create_task`: 创建新任务
- `cancel_task`: 取消任务
- `modify_task`: 修改任务参数
- `query_task`: 查询任务信息
- `start_task`: 启动待执行的任务
- `list_tasks`: 列出所有任务

Task Executor Agent可以使用：

- `mark_complete`: 标记任务完成
- 其他自定义工具（如搜索、机器人控制等）

## 示例场景

### 机器人取苹果示例

用户请求："我在卧室，去厨房拿一个苹果给我"

**执行流程：**

1. **Stage 1**: 用户发送请求
   - Task Manager创建`goto`任务（前往厨房），状态为running
   - Task Manager创建`search_with_camera`任务（搜索苹果），状态为pending

2. **Stage 2**: 到达厨房
   - Task Manager检查当前任务
   - Task Manager创建`walk_around`任务（在厨房走动），状态为running
   - Task Manager启动`search_with_camera`任务

3. **Stage 3**: 找到苹果
   - Task Manager检查当前任务
   - Task Manager取消`walk_around`任务
   - Task Manager创建`grab`任务（抓取苹果）

4. **Stage 4**: 抓取完成
   - Task Manager创建`goto`任务（前往卧室）

**演示视频：**

[![Robot Demo](assets/robot.mp4)](assets/robot.mp4)

演示视频文件：`assets/robot.mp4`

## 项目结构

```
hive/
├── app.py                 # FastAPI应用入口
├── hive/
│   ├── bus.py            # 消息总线实现
│   ├── runtime.py        # 运行时协调器
│   ├── task_manager.py   # 任务管理器
│   ├── websocket_manager.py  # WebSocket连接管理
│   ├── file_manager.py   # 文件和工作空间管理
│   ├── common.py         # 公共类型定义（Event等）
│   ├── agents/
│   │   ├── agent.py      # Agent基类实现
│   │   └── agent_factory.py  # Agent工厂
│   └── tools/
│       ├── search_tool.py    # 搜索工具
│       └── robot_tools.py    # 机器人控制工具
├── configs/
│   ├── example.yaml      # 示例配置
│   └── robot.yaml        # 机器人场景配置
├── frontend/
│   └── index.html        # Web前端界面
└── workspace/            # 任务工作空间（运行时生成）
```

## 事件类型

系统支持以下事件类型：

- `TASK_CREATED`: 任务创建
- `TASK_CANCELED`: 任务取消
- `TASK_FAILED`: 任务失败
- `TASK_COMPLETED`: 任务完成
- `TASK_MODIFIED`: 任务修改
- `USER_INPUT`: 用户输入
- `TASK_MANAGER_REPLY`: Task Manager回复

## 开发指南

### 添加新工具

1. 在`hive/tools/`目录下创建工具文件
2. 使用`@tool`装饰器定义工具函数
3. 在配置文件的`tools`列表中添加工具名称
4. 在`hive/tools/__init__.py`中导出工具

### 自定义Agent提示词

修改`configs/`目录下的YAML配置文件中的`task_manager_prompt`和`task_executor_prompt`字段。

## 技术特点

- **异步架构**：基于asyncio的异步事件处理
- **事件驱动**：通过消息总线实现组件解耦
- **可扩展性**：支持自定义Agent、工具和任务类型
- **实时性**：WebSocket实时通信，支持多客户端

## 许可证

本项目采用 Apache License Version 2.0, January 2004 许可证。

## 贡献

欢迎提交Issue和Pull Request！
