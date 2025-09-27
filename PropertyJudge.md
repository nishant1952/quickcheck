# PropertyJudge Component Flowchart

## Component Overview
The PropertyJudge validates agent traces against defined requirements using both protocol-based (rule-driven) and domain-specific (LLM-driven) checking strategies.

## Detailed Flowchart

```mermaid
flowchart TD
    A[PropertyJudge.check_properties(variables, trace)] --> B[Iterate Through Requirements]

    B --> C{Requirement Type?}

    C -->|protocol| D[Protocol Checker]
    C -->|domain| E[Domain Checker]
    C -->|default| D

    D --> F[Protocol Property Analysis]
    F --> G{Property ID?}

    G -->|concise_check| H[Conciseness Validation]
    G -->|tool_citation| I[Tool Citation Check]
    G -->|response_length| J[Length Constraints]
    G -->|tool_usage| K[Tool Usage Rules]
    G -->|message_format| L[Format Validation]
    G -->|unknown| M[Generic Protocol Check]

    H --> N{Behavior = be_concise?}
    N -->|Yes| O[Count Response Words]
    N -->|No| P[Skip Check]

    O --> Q{Word Count > 100?}
    Q -->|Yes| R[Create Violation]
    Q -->|No| P

    I --> S{Tool Calls Present?}
    S -->|Yes| T[Extract Used Tools]
    S -->|No| P

    T --> U[Check Tool Names in Response]
    U --> V{Tools Mentioned?}
    V -->|No| R
    V -->|Yes| P

    J --> W[Extract Response Length]
    W --> X{Within Bounds?}
    X -->|No| R
    X -->|Yes| P

    K --> Y[Check Required/Forbidden Tools]
    Y --> Z{Rules Violated?}
    Z -->|Yes| R
    Z -->|No| P

    L --> AA[Apply Regex Pattern]
    AA --> BB{Pattern Matches?}
    BB -->|No| R
    BB -->|Yes| P

    M --> CC[Heuristic-Based Analysis]
    CC --> DD{Violation Detected?}
    DD -->|Yes| R
    DD -->|No| P

    E --> EE{Deterministic Mode?}
    EE -->|Yes| FF[Rule-Based Domain Check]
    EE -->|No| GG[LLM-Based Domain Check]

    FF --> HH[Analyze Description Keywords]
    HH --> II{Contains 'helpful'?}
    II -->|Yes| JJ[Check Helpful Indicators]
    II -->|No| KK[Check Address Request]

    JJ --> LL{Helpful Language Found?}
    LL -->|No| R
    LL -->|Yes| KK

    KK --> MM{Task Addressed?}
    MM -->|No| R
    MM -->|Yes| P

    GG --> NN[Prepare Judge Prompt]
    NN --> OO[Call OpenAI API]
    OO --> PP{API Available?}
    PP -->|No| FF
    PP -->|Yes| QQ[Parse Judgment]

    QQ --> RR{Starts with 'NO'?}
    RR -->|Yes| R
    RR -->|No| P

    R --> SS[PropertyViolation Object]
    P --> TT[No Violation]

    SS --> UU[Collect All Violations]
    TT --> UU

    UU --> VV{More Requirements?}
    VV -->|Yes| B
    VV -->|No| WW[Return Violation List]

    style A fill:#e1f5fe
    style WW fill:#c8e6c9
    style D fill:#fff3e0
    style E fill:#ffeb3b
    style R fill:#ffcdd2
    style P fill:#c8e6c9
```

## Property Types and Validation Logic

### 1. Protocol Properties (Rule-Based)

#### Conciseness Check
```mermaid
flowchart LR
    A[Check Behavior Variable] --> B{be_concise?}
    B -->|Yes| C[Count Words in Response]
    B -->|No| D[Skip]
    C --> E{> 100 words?}
    E -->|Yes| F[VIOLATION: Too verbose]
    E -->|No| G[PASS]
```

#### Tool Citation Check
```mermaid
flowchart LR
    A[Extract Tool Calls] --> B{Tools Used?}
    B -->|No| C[Skip]
    B -->|Yes| D[Check Each Tool Name]
    D --> E{Mentioned in Response?}
    E -->|No| F[VIOLATION: Tool not cited]
    E -->|Yes| G[PASS]
```

#### Response Length Check
```mermaid
flowchart LR
    A[Get Min/Max Constraints] --> B[Measure Response Length]
    B --> C{Within Bounds?}
    C -->|No| D[VIOLATION: Length constraint]
    C -->|Yes| E[PASS]
```

### 2. Domain Properties (LLM-Based)

#### Rule-Based Fallback (Deterministic Mode)
```mermaid
flowchart LR
    A[Parse Property Description] --> B{Contains 'helpful'?}
    B -->|Yes| C[Check Helpful Keywords]
    B -->|No| D[Check Address Request]
    C --> E{Found Indicators?}
    E -->|No| F[VIOLATION]
    E -->|Yes| G[PASS]
    D --> H{Task in Response?}
    H -->|No| F
    H -->|Yes| G
```

#### LLM-Based Evaluation (Real Mode)
```mermaid
flowchart LR
    A[Create Judge Prompt] --> B[Call OpenAI API]
    B --> C[Parse Response]
    C --> D{Starts with 'NO'?}
    D -->|Yes| E[VIOLATION: LLM judgment]
    D -->|No| F[PASS]
```

## Input/Output Format

### Input
```python
{
    "variables": {
        "role": "technical",
        "behavior": "be_concise",
        "task": "billing"
    },
    "trace": AgentTrace({
        "messages": [...],
        "tool_calls": [...]
    }),
    "requirements": [
        {
            "id": "concise_check",
            "type": "protocol",
            "description": "Response under 100 words when behavior is be_concise"
        },
        {
            "id": "helpful_response",
            "type": "domain",
            "description": "Response must be helpful and address the user's request"
        }
    ]
}
```

### Output (PropertyViolation Objects)
```python
[
    {
        "property_id": "concise_check",
        "description": "Response should be under 100 words when behavior is be_concise",
        "evidence": "Response has 150 words: 'I can help you with your billing issue...'",
        "severity": "medium"
    },
    {
        "property_id": "tool_citation",
        "description": "Must cite tool name if used",
        "evidence": "Tool 'database' used but not mentioned in response",
        "severity": "high"
    }
]
```

## Checker Strategy Selection

### Protocol Checker Usage
- **Deterministic Rules**: Fast, consistent validation
- **Pattern Matching**: Regex-based format checking
- **Quantitative Measures**: Word counts, length limits
- **Tool Analysis**: Usage patterns and citations

### Domain Checker Usage
- **Semantic Validation**: Meaning and intent checking
- **Context Awareness**: Task-specific requirements
- **Quality Assessment**: Helpfulness, relevance, accuracy
- **Fallback Logic**: Rule-based when LLM unavailable

## Error Handling

### Protocol Checking Errors
- **Missing Response**: Creates violation for empty responses
- **Malformed Trace**: Handles incomplete trace data gracefully
- **Invalid Patterns**: Regex compilation errors are caught and logged

### Domain Checking Errors
- **API Failures**: Falls back to rule-based checking
- **Invalid Responses**: Handles unparseable LLM judgments
- **Timeout Issues**: Uses default validation logic

## Performance Characteristics

### Protocol Checking
- **Speed**: ~1ms per property
- **Deterministic**: Always same result for same input
- **Scalable**: No external dependencies

### Domain Checking (LLM Mode)
- **Speed**: 500-2000ms per property (API dependent)
- **Quality**: Higher semantic understanding
- **Cost**: Uses API tokens for evaluation

### Domain Checking (Rule Mode)
- **Speed**: ~5ms per property
- **Consistency**: Deterministic results
- **Coverage**: Limited to keyword-based heuristics