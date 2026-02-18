# Hive

Hive is an innovative multi-Agent collaboration system that adopts an event-driven architecture design, achieving intelligent task scheduling and automatic progression capabilities. Unlike traditional Agent systems, Hive's Agents can not only respond to direct user requests but, more importantly, can be automatically awakened by internal system events, enabling chain execution and intelligent progression of tasks.

**Core Innovations:**
- **Event-Driven Agent Awakening Mechanism**: Agents can be automatically triggered by system events such as task completion and status changes, without requiring continuous user intervention
- **Intelligent Task Orchestration**: Task Manager acts as a central scheduler that can dynamically create, adjust, and advance subsequent tasks based on task execution status
- **Decoupled Asynchronous Architecture**: Achieves loose coupling between components through a message bus, supporting high concurrency and scalable task processing

The system uses Task Manager to uniformly handle task creation, scheduling, and management, delegating specific execution work to Task Executor. When tasks are completed, the system automatically triggers events to notify Task Manager, which can intelligently analyze the current state and advance the next task, forming an autonomous task execution loop.

## Core Features

- **Event-Driven Multi-Agent Architecture**: Agents can be awakened by user requests or system events
- **Unified Task Scheduling**: Task Manager is responsible for creating, managing, and scheduling all tasks
- **Automatic Task Progression**: Automatically triggers subsequent processes after task completion, enabling chain execution
- **Real-Time Communication**: WebSocket-based real-time message push supporting multiple client connections
- **Flexible Task Management**: Supports task creation, cancellation, modification, querying, and more
- **Extensible Tool System**: Supports custom tools such as robot control, search, etc.

## System Architecture

### Core Components

1. **MessageBus (Message Bus)**
   - Asynchronous event queue and dispatch mechanism
   - Supports decoupling between event publishers and processors
   - Implements non-blocking concurrent event processing

2. **TaskManager (Task Manager)**
   - Task creation, cancellation, modification, and querying
   - Task status management (pending, running, completed, failed, cancelled)
   - Allocates independent workspace and session space for each task

3. **TaskExecutor (Task Executor)**
   - Executes specific task logic
   - Calls tools to complete actual work
   - Notifies TaskManager upon task completion

4. **Runtime (Runtime)**
   - Coordinates work between components
   - Handles event routing and dispatching
   - Manages Agent lifecycle

### MessageBus Event Processing Flow

MessageBus is the core communication hub of the system, responsible for receiving, queuing, dispatching, and processing all events. The following is the detailed event flow process:

```mermaid
flowchart TD
    Start([System Start]) --> Init[Initialize MessageBus]
    Init --> StartLoop[Start dispatch_loop background task]
    StartLoop --> WaitQueue{Wait for event queue}
    
    %% Event sources
    UserInput[User Input<br/>receive_user_message] --> PutEvent1[put_nowait enqueue]
    TaskMgr[TaskManager Operations<br/>create_task/cancel_task etc] --> PutEvent2[put_nowait enqueue]
    TaskExec[TaskExecutor Completion<br/>mark_complete] --> PutEvent3[put enqueue]
    AgentReply[Agent Response] --> PutEvent4[put_nowait enqueue]
    
    PutEvent1 --> EventQueue[Event Queue<br/>asyncio.Queue]
    PutEvent2 --> EventQueue
    PutEvent3 --> EventQueue
    PutEvent4 --> EventQueue
    
    WaitQueue --> EventQueue
    EventQueue -->|Queue not empty| GetEvent[Get event from queue]
    GetEvent --> CreateTask[Create async task<br/>process_event]
    CreateTask --> Route{Route by processor}
    
    %% Routing branches
    Route -->|USER| ProcessUser[process_by_user<br/>Broadcast response to frontend]
    Route -->|TASK_MANAGER| ProcessMgr[process_by_task_manager]
    Route -->|TASK_EXECUTOR| ProcessExec[process_by_executor]
    
    %% Task Manager processing branch
    ProcessMgr --> CheckPublisher{Check publisher}
    CheckPublisher -->|USER| RunTaskAgent[Run TaskManager Agent<br/>Process user request]
    CheckPublisher -->|TASK_EXECUTOR| RunTaskAgent2[Run TaskManager Agent<br/>Process task completion notification]
    RunTaskAgent --> StreamChunk[Stream chunks]
    RunTaskAgent2 --> StreamChunk
    StreamChunk --> NewEvent1[Create TASK_MANAGER_REPLY event]
    NewEvent1 --> PutEvent4
    
    %% Task Executor processing branch
    ProcessExec --> CheckType{Check event type}
    CheckType -->|TASK_CREATED| CreateExecTask[Create TaskExecutor task<br/>Runner.run_agent]
    CheckType -->|TASK_CANCELED| CancelExecTask[Cancel execution task]
    CreateExecTask --> ExecRunning[TaskExecutor running]
    ExecRunning --> ExecComplete[Task completed]
    ExecComplete --> NewEvent2[Create TASK_COMPLETED event]
    NewEvent2 --> PutEvent3
    
    %% User processing branch
    ProcessUser --> Broadcast[WebSocket broadcast]
    Broadcast --> WaitQueue
    
    %% Task completion callback
    ProcessUser --> DoneCallback[on_event_done callback]
    ProcessMgr --> DoneCallback
    ProcessExec --> DoneCallback
    CancelExecTask --> DoneCallback
    DoneCallback --> TaskDone[queue.task_done]
    TaskDone --> CheckStatus{Task status changed?}
    CheckStatus -->|Yes| BroadcastTasks[Broadcast tasks_updated]
    CheckStatus -->|No| WaitQueue
    BroadcastTasks --> WaitQueue
    
    %% Loop
    WaitQueue -->|Queue empty| WaitQueue
    
    style EventQueue fill:#e1f5ff
    style Route fill:#fff4e1
    style ProcessMgr fill:#e8f5e9
    style ProcessExec fill:#fce4ec
    style ProcessUser fill:#f3e5f5
```

**Flow Description:**

1. **Event Generation**: Events can be generated from multiple sources
   - Users send messages via WebSocket
   - TaskManager performs task management operations (create, cancel, modify, etc.)
   - TaskExecutor completes task execution
   - Agents generate responses

2. **Event Enqueuing**: All events enter the asynchronous queue through `put_nowait()` or `put()` methods

3. **Event Dispatching**: `_dispatch_loop` continuously retrieves events from the queue and creates independent asynchronous tasks for processing each event

4. **Event Routing**: `process_event` routes to corresponding handler functions based on the event's `processor` field
   - `USER` → `process_by_user`: Handles user-related events and broadcasts responses
   - `TASK_MANAGER` → `process_by_task_manager`: Runs TaskManager Agent to handle task management logic
   - `TASK_EXECUTOR` → `process_by_executor`: Creates or cancels TaskExecutor tasks

5. **Event Loop**: New events may be generated during processing, which are enqueued again, forming an event-driven loop

6. **Task Completion**: After each event is processed, the queue task is marked as done through a callback function, and checks if status updates need to be broadcast

This design implements a fully asynchronous, non-blocking event processing mechanism that supports high concurrency and complex event flow scenarios.

## Installation and Configuration

### Requirements

- Python 3.8+
- Dependencies (requires installation of openjiuwen and other dependencies)

### Configuration

1. **Environment Variables** (`.env` file):
   ```env
   MODEL_PROVIDER=OpenAI
   MODEL_NAME=your_model_name
   API_KEY=your_api_key
   API_BASE=your_api_base_url
   CONFIG_FILE=configs/example.yaml
   ```

2. **Configuration Files** (`configs/example.yaml` or `configs/robot.yaml`):
   - `task_manager_prompt`: System prompt for Task Manager Agent
   - `task_executor_prompt`: System prompt for Task Executor Agent
   - `tools`: List of available tools
   - `task_types`: List of task types (optional)

## Usage

### Starting the Service

```bash
python app.py
```

The service will start at `http://0.0.0.0:8000`.

### Web Interface

Visit `http://localhost:8000` to open the web interface and interact with the system via WebSocket.

### API Endpoints

- `GET /api/tasks`: Get current task list
- `WebSocket /ws`: WebSocket connection for real-time message interaction

### Task Management Tools

Task Manager Agent can use the following tools:

- `create_task`: Create a new task
- `cancel_task`: Cancel a task
- `modify_task`: Modify task parameters
- `query_task`: Query task information
- `start_task`: Start a pending task
- `list_tasks`: List all tasks

Task Executor Agent can use:

- `mark_complete`: Mark task as completed
- Other custom tools (such as search, robot control, etc.)

## Example Scenario

### Robot Fetching Apple Example

User request: "I'm in the bedroom. Go to the kitchen and grab an apple for me"

**Execution Flow:**

1. **Stage 1**: User sends request
   - Task Manager creates `goto` task (go to kitchen), status: running
   - Task Manager creates `search_with_camera` task (search for apple), status: pending

2. **Stage 2**: Arrive at kitchen
   - Task Manager checks current tasks
   - Task Manager creates `walk_around` task (walk around kitchen), status: running
   - Task Manager starts `search_with_camera` task

3. **Stage 3**: Apple found
   - Task Manager checks current tasks
   - Task Manager cancels `walk_around` task
   - Task Manager creates `grab` task (grab apple)

4. **Stage 4**: Grab completed
   - Task Manager creates `goto` task (go to bedroom)

**Demo Video:**

[![Robot Demo](assets/robot.mp4)](assets/robot.mp4)

Demo video file: `assets/robot.mp4`

## Project Structure

```
hive/
├── app.py                 # FastAPI application entry point
├── hive/
│   ├── bus.py            # Message bus implementation
│   ├── runtime.py        # Runtime coordinator
│   ├── task_manager.py   # Task manager
│   ├── websocket_manager.py  # WebSocket connection management
│   ├── file_manager.py   # File and workspace management
│   ├── common.py         # Common type definitions (Event, etc.)
│   ├── agents/
│   │   ├── agent.py      # Agent base class implementation
│   │   └── agent_factory.py  # Agent factory
│   └── tools/
│       ├── search_tool.py    # Search tool
│       └── robot_tools.py    # Robot control tools
├── configs/
│   ├── example.yaml      # Example configuration
│   └── robot.yaml        # Robot scenario configuration
├── frontend/
│   └── index.html        # Web frontend interface
└── workspace/            # Task workspace (generated at runtime)
```

## Event Types

The system supports the following event types:

- `TASK_CREATED`: Task created
- `TASK_CANCELED`: Task canceled
- `TASK_FAILED`: Task failed
- `TASK_COMPLETED`: Task completed
- `TASK_MODIFIED`: Task modified
- `USER_INPUT`: User input
- `TASK_MANAGER_REPLY`: Task Manager reply

## Development Guide

### Adding New Tools

1. Create a tool file in the `hive/tools/` directory
2. Define tool functions using the `@tool` decorator
3. Add tool names to the `tools` list in the configuration file
4. Export tools in `hive/tools/__init__.py`

### Customizing Agent Prompts

Modify the `task_manager_prompt` and `task_executor_prompt` fields in the YAML configuration files in the `configs/` directory.

## Technical Features

- **Asynchronous Architecture**: Asyncio-based asynchronous event processing
- **Event-Driven**: Achieves component decoupling through message bus
- **Extensibility**: Supports custom Agents, tools, and task types
- **Real-Time**: WebSocket real-time communication supporting multiple clients

## License

This project is licensed under Apache License Version 2.0, January 2004.

## Contributing

Issues and Pull Requests are welcome!
