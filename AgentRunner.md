# AgentRunner Component Flowchart

## Component Overview
The AgentRunner executes LLM agents with MCP tools, handles both real API calls and deterministic mock responses, and captures comprehensive execution traces.

## Detailed Flowchart

```mermaid
flowchart TD
    A[AgentRunner.run_agent(templates, variables, mcp_tools)] --> B[Load Environment Variables]
    B --> C[Initialize MCP Adapter]
    C --> D[Render Jinja2 Templates]

    D --> E[Create System Message]
    D --> F[Create User Message]

    E --> G[Add to Trace]
    F --> G

    G --> H{Deterministic Mode?}

    H -->|Yes| I[Deterministic LLM Execution]
    H -->|No| J[Real LLM Execution]

    I --> K[Generate Hash from Prompts]
    K --> L{Should Use Tools?}
    L -->|Yes| M[Mock Tool Execution]
    L -->|No| N[Generate Mock Response]

    M --> O[Call MCP Adapter]
    O --> P[Add Tool Call to Trace]
    P --> Q[Generate Tool-Aware Response]

    N --> R[Generate Simple Response]
    Q --> S[Apply Behavior Rules]
    R --> S

    S --> T{Concise Behavior + Hash Condition?}
    T -->|Yes| U[Generate Long Response (Violation)]
    T -->|No| V[Generate Appropriate Response]

    J --> W[Initialize OpenAI Client]
    W --> X{Client Available?}
    X -->|No| I
    X -->|Yes| Y[Prepare Messages Array]

    Y --> Z[Format Tools for OpenAI]
    Z --> AA[Make OpenAI API Call]

    AA --> BB{Tool Calls in Response?}
    BB -->|Yes| CC[Handle Tool Calls]
    BB -->|No| DD[Extract Text Response]

    CC --> EE[Execute Each Tool Call]
    EE --> FF[Call MCP Adapter]
    FF --> GG[Add Tool Results to Messages]
    GG --> HH[Make Follow-up API Call]
    HH --> DD

    DD --> II[Add Assistant Message to Trace]
    V --> II
    U --> II

    II --> JJ[Calculate Timing]
    JJ --> KK[Set Trace Metadata]
    KK --> LL[Return Complete AgentTrace]

    style A fill:#e1f5fe
    style LL fill:#c8e6c9
    style I fill:#fff3e0
    style J fill:#ffeb3b
    style CC fill:#f3e5f5
```

## Key Processing Phases

### 1. Setup and Initialization
- **Environment Loading**: Reads `.env` file for API keys
- **MCP Adapter**: Initializes mock tool system
- **Template Rendering**: Uses Jinja2 to substitute variables into prompts

### 2. Execution Mode Selection

#### Deterministic Mode
- **Hash Generation**: Creates reproducible hash from prompts and seed
- **Mock Responses**: Generates consistent responses based on hash
- **Tool Simulation**: Uses predefined tool responses
- **Violation Injection**: Deliberately creates violations for testing

#### Real LLM Mode
- **OpenAI Integration**: Uses actual OpenAI API
- **Tool Calling**: Supports function calling with MCP tools
- **Error Handling**: Falls back to deterministic mode on API failures

### 3. Tool Call Processing
```mermaid
flowchart LR
    A[Tool Call Detected] --> B[Parse Arguments]
    B --> C[Execute via MCP Adapter]
    C --> D[Capture Results]
    D --> E[Add to Message History]
    E --> F[Continue Conversation]
```

### 4. Trace Capture
- **Message History**: All system, user, assistant messages with timestamps
- **Tool Calls**: Function names, arguments, results, execution time
- **Timing Data**: Total time, LLM time, tool time breakdown
- **Metadata**: Model info, temperature, variables, available tools

## Input/Output Format

### Input
```python
{
    "templates": {
        "system": "You are a {{role}} assistant. Always {{behavior}}.",
        "user": "Help me with {{task}}: {{context}}"
    },
    "variables": {
        "role": "technical",
        "behavior": "be_concise",
        "task": "billing",
        "context": "user account issue"
    },
    "mcp_tools": [
        {"name": "database", "mock": true}
    ]
}
```

### Output (AgentTrace)
```python
{
    "messages": [
        {
            "role": "system",
            "content": "You are a technical assistant. Always be_concise.",
            "timestamp": 1758979192.158547
        },
        {
            "role": "user",
            "content": "Help me with billing: user account issue",
            "timestamp": 1758979192.158547
        },
        {
            "role": "assistant",
            "content": "I'll help you with your billing issue. Let me check your account.",
            "timestamp": 1758979194.231891
        }
    ],
    "tool_calls": [
        {
            "tool": "database",
            "arguments": {"action": "query", "query": "user account"},
            "result": {"success": true, "content": "Account found"},
            "timestamp": 1758979193.445123
        }
    ],
    "timing": {
        "total": 2.073344,
        "llm": 1.973344,
        "tools": 0.1
    },
    "metadata": {
        "model": "gpt-3.5-turbo",
        "temperature": 0,
        "deterministic": false,
        "variables": {...},
        "available_tools": ["database"]
    }
}
```

## Error Handling and Fallbacks

### API Failures
- **Network Issues**: Falls back to deterministic mode
- **Rate Limits**: Implements retry logic (when tenacity available)
- **Invalid Responses**: Generates error trace with failure details

### Tool Execution Errors
- **Tool Not Found**: Returns error result in trace
- **Invalid Arguments**: Handles JSON parsing failures gracefully
- **Tool Timeouts**: Logs timeout and continues execution

### Environment Issues
- **Missing API Key**: Falls back to deterministic mode
- **Invalid Configuration**: Uses default values where possible
- **File Access Errors**: Logged but don't stop execution

## Performance Considerations
- **Deterministic Mode**: ~1ms response time for testing
- **Real API Mode**: 1-3s depending on model and complexity
- **Tool Calls**: Add ~100ms per tool (mocked)
- **Memory Usage**: Traces are kept in memory during execution