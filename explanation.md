# QuickCheck for LLM Agents - System Architecture and Data Flow

## System Overview Diagram

```mermaid
flowchart TD
    A[quickcheck.py CLI] --> B[Configuration Loading]
    B --> C[Component Initialization]
    C --> D[VariableGenerator]
    C --> E[AgentRunner]
    C --> F[PropertyJudge]
    C --> G[TestShrinker]
    C --> H[FailureReporter]

    D --> I[Test Case Generation]
    I --> J[Agent Execution Loop]

    J --> E
    E --> K[LLM API Call]
    E --> L[MCP Tool Execution]
    K --> M[AgentTrace]
    L --> M

    M --> F
    F --> N[Property Validation]
    N --> O{Violations Found?}

    O -->|Yes| P[Failure Collection]
    O -->|No| Q[Success Count]

    P --> G
    G --> R[Shrinking Process]
    R --> S[Minimal Reproducers]

    S --> H
    Q --> H
    H --> T[Report Generation]
    T --> U[Output Files]

    U --> V[Summary YAML]
    U --> W[Detailed JSON]
    U --> X[Traces JSON]
    U --> Y[Coverage JSON]
    U --> Z[Reproducers YAML]
```

## Core System Architecture

### Entry Point and Initialization

**File: `quickcheck.py`**

The system starts through the CLI interface which orchestrates the entire testing process:

1. **Configuration Loading**: Reads YAML spec file containing:
   - Templates for system/user prompts
   - Variable definitions and types
   - MCP tool configurations
   - Property requirements
   - Execution settings

2. **Component Initialization**: Creates instances of all major components with shared configuration

### Component Interactions and Data Flow

#### 1. Variable Generation (`src/generator.py`)

**Input**:
- Variable specifications from config
- Number of test cases to generate
- Deterministic mode flag and seed

**Process**:
- Generates combinations of variables based on types (enum, generated)
- Uses different strategies (random, exhaustive, weighted)
- Ensures coverage across variable space

**Output**:
```python
[
    {"role": "technical", "behavior": "be_concise", "task": "billing", "context": "..."},
    {"role": "general", "behavior": "be_detailed", "task": "account", "context": "..."}
]
```

#### 2. Agent Execution (`src/runner.py`)

**Input**:
- Template strings with placeholders
- Variable dictionaries
- MCP tool configurations

**Process**:
1. **Environment Setup**: Loads `.env` file for API keys
2. **Template Rendering**: Uses Jinja2 to render prompts with variables
3. **LLM Invocation**:
   - Real mode: Calls OpenAI API with tool calling
   - Deterministic mode: Uses predefined responses
4. **Tool Execution**: Handles MCP tool calls through mock adapter
5. **Trace Capture**: Records all messages, tool calls, timing, metadata

**Output**: `AgentTrace` object containing:
```python
{
    "messages": [
        {"role": "system", "content": "...", "timestamp": 1234567890},
        {"role": "user", "content": "...", "timestamp": 1234567890},
        {"role": "assistant", "content": "...", "timestamp": 1234567890}
    ],
    "tool_calls": [
        {"tool": "database", "arguments": {...}, "result": {...}, "timestamp": 1234567890}
    ],
    "timing": {"total": 1.5, "llm": 1.4, "tools": 0.1},
    "metadata": {"model": "gpt-3.5-turbo", "temperature": 0, "variables": {...}}
}
```

#### 3. Property Validation (`src/judge.py`)

**Input**:
- Variable dictionary
- AgentTrace object
- Property requirements from config

**Process**:
1. **Protocol Checking**: Rule-based validation for:
   - Response length constraints
   - Tool citation requirements
   - Message format compliance
   - Conciseness checks
2. **Domain Checking**:
   - LLM-based evaluation (when not deterministic)
   - Rule-based heuristics (deterministic mode)

**Output**: List of `PropertyViolation` objects:
```python
[
    {
        "property_id": "tool_citation",
        "description": "Must cite tool name if used",
        "evidence": "Tool 'database' used but not mentioned in response",
        "severity": "high"
    }
]
```

#### 4. Test Shrinking (`src/shrinker.py`)

**Input**:
- Original failing variables
- Original trace
- Violation list
- Complete spec configuration
- Runner and judge instances

**Process**:
1. **Iterative Reduction**: Applies shrinking strategies:
   - Enum variable simplification
   - Generated variable minimization
   - Value neutralization
2. **Violation Preservation**: Ensures shrunk cases still fail with same violations
3. **Timeout Protection**: 30-second limit with detailed logging
4. **Strategy Recording**: Tracks each successful shrink step

**Output**: `ShrinkResult` object:
```python
{
    "variables": {"role": "general", "behavior": "be_concise", "task": "billing", "context": "test"},
    "trace": AgentTrace(...),
    "steps": [
        {"iteration": 1, "strategy": "_shrink_enum_variables", "variables": {...}, "violations": [...]}
    ]
}
```

#### 5. Report Generation (`src/reporter.py`)

**Input**:
- Configuration spec
- Total test cases count
- Pass/fail counts
- List of failures with shrink results
- Coverage data

**Process**:
1. **Failure Clustering**: Groups similar failures by violation signatures
2. **Coverage Analysis**: Calculates variable and property coverage
3. **Serialization**: Converts objects to JSON-serializable format
4. **Multi-format Output**: Generates different report types

**Output**: Multiple files with different purposes

## Output Files Explained

### 1. Summary Report (`*_summary.yaml`)
**Purpose**: Human-readable overview of test results
**Contents**:
- Run metadata (timestamp, config hash, deterministic mode)
- Pass/fail statistics
- Failure clusters with minimal examples
- Easy-to-scan format for quick analysis

### 2. Detailed Report (`*_detailed.json`)
**Purpose**: Complete machine-readable test results
**Contents**:
- All metadata and summary data
- Full failure clusters with all failures
- Coverage analysis
- Raw failure data with serialized objects
- Used for detailed analysis and debugging

### 3. Traces Report (`*_traces.json`)
**Purpose**: Full execution traces for each failure
**Contents**:
- Complete message history for each failed case
- Tool call details with arguments and results
- Timing information
- Model metadata and parameters
- Essential for understanding what went wrong

### 4. Coverage Report (`*_coverage.json`)
**Purpose**: Test coverage analysis
**Contents**:
- Variable coverage (which enum values were tested)
- Property coverage (which requirements were violated)
- Uncovered combinations
- Helps identify gaps in test coverage

### 5. Reproducers Report (`*_reproducers.yaml`)
**Purpose**: Minimal failing examples for bug reproduction
**Contents**:
- Simplest variable combinations that trigger each failure
- Clear violation descriptions
- Evidence of what went wrong
- Used by developers to reproduce and fix issues

## System Flow Summary

1. **Initialization**: CLI loads config and creates component instances
2. **Generation**: VariableGenerator creates test case combinations
3. **Execution Loop**: For each test case:
   - AgentRunner executes LLM with tools
   - PropertyJudge validates the results
   - Failures are collected
4. **Shrinking**: TestShrinker minimizes failing cases (with timeout protection)
5. **Reporting**: FailureReporter generates comprehensive output files
6. **Results**: Multiple specialized reports for different use cases

The system is designed to be modular, with each component having clear responsibilities and well-defined interfaces, enabling systematic testing of LLM agents with comprehensive failure analysis and reproduction capabilities.