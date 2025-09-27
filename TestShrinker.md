# TestShrinker Component Flowchart

## Component Overview
The TestShrinker finds minimal failing test cases by systematically reducing variable complexity while preserving the original violations, with timeout protection for API-intensive operations.

## Detailed Flowchart

```mermaid
flowchart TD
    A[TestShrinker.shrink_failure(variables, trace, violations, spec)] --> B[Setup Timeout Handler]
    B --> C[Initialize Current Variables]
    C --> D[Set Iteration Counter = 0]

    D --> E{Iteration < Max Iterations?}
    E -->|No| F[Generate Final Trace]
    E -->|Yes| G[Increment Iteration]

    G --> H[Apply Shrinking Strategies]

    H --> I[Strategy 1: Shrink Enum Variables]
    I --> J[Try Canonical Representatives]
    J --> K{Variables Changed?}

    K -->|Yes| L[Test Shrunk Case]
    K -->|No| M[Strategy 2: Shrink Generated Variables]

    L --> N[Run Agent with New Variables]
    N --> O[Judge Properties]
    O --> P{Same Violations?}

    P -->|Yes| Q[Accept Shrunk Version]
    P -->|No| M

    Q --> R[Record Shrink Step]
    R --> S[Update Current Variables]
    S --> T[Set Found Smaller = True]
    T --> U[Break Strategy Loop]

    M --> V[Try Shorter Generated Content]
    V --> W{Variables Changed?}
    W -->|Yes| L
    W -->|No| X[Strategy 3: Neutralize Variables]

    X --> Y[Try Neutral/Default Values]
    Y --> Z{Variables Changed?}
    Z -->|Yes| L
    Z -->|No| AA[Strategy 4: Simplify Values]

    AA --> BB[Try Simpler Representations]
    BB --> CC{Variables Changed?}
    CC -->|Yes| L
    CC -->|No| DD[No More Strategies]

    U --> E
    DD --> EE{Found Smaller This Iteration?}
    EE -->|Yes| E
    EE -->|No| F

    F --> FF[Run Final Agent Execution]
    FF --> GG[Return ShrinkResult]

    HH[Timeout Handler] --> II{Timeout Reached?}
    II -->|Yes| JJ[Create Timeout Error]
    JJ --> KK[Log Current State]
    KK --> LL[Throw TimeoutError with Details]

    style A fill:#e1f5fe
    style GG fill:#c8e6c9
    style I fill:#fff3e0
    style M fill:#fff3e0
    style X fill:#fff3e0
    style AA fill:#fff3e0
    style LL fill:#ffcdd2
```

## Shrinking Strategies Detail

### 1. Enum Variable Shrinking
```mermaid
flowchart LR
    A[Enum Variable] --> B[Get Values List]
    B --> C[Find Current Index]
    C --> D{At First Value?}
    D -->|Yes| E[Try Default Value]
    D -->|No| F[Try Previous Value]
    E --> G[Test Change]
    F --> G
    G --> H{Still Fails?}
    H -->|Yes| I[Accept Change]
    H -->|No| J[Reject Change]
```

**Example Transformation:**
```python
# Before
{"role": "technical", "behavior": "be_detailed"}

# After
{"role": "general", "behavior": "be_concise"}  # Simpler canonical values
```

### 2. Generated Variable Shrinking
```mermaid
flowchart LR
    A[Generated Content] --> B[Extract Template]
    B --> C[Try Shorter Versions]
    C --> D[minimal → simple → test]
    D --> E[Test Each Version]
    E --> F{Still Fails?}
    F -->|Yes| G[Accept Shorter]
    F -->|No| H[Keep Previous]
```

**Example Transformation:**
```python
# Before
{"context": "simple context about billing_315"}

# After
{"context": "test"}  # Minimal content that still triggers violation
```

### 3. Variable Neutralization
```mermaid
flowchart LR
    A[Complex Variables] --> B[Try Default Values]
    B --> C[Empty Strings/Null Values]
    C --> D[Standard Placeholders]
    D --> E[Test Neutralized Set]
    E --> F{Still Fails?}
    F -->|Yes| G[Use Neutral Values]
    F -->|No| H[Keep Original]
```

### 4. Value Simplification
```mermaid
flowchart LR
    A[Complex Values] --> B[Remove Special Characters]
    B --> C[Shorten Strings]
    C --> D[Use Simple Words]
    D --> E[Test Simplified]
    E --> F{Still Fails?}
    F -->|Yes| G[Accept Simple]
    F -->|No| H[Keep Complex]
```

## Timeout Protection System

### Timeout Handler Setup
```mermaid
flowchart TD
    A[Start Shrinking] --> B[Set 30s Alarm]
    B --> C[Register Signal Handler]
    C --> D[Begin Shrinking Loop]

    D --> E{Timeout Signal?}
    E -->|Yes| F[Capture Current State]
    E -->|No| G[Continue Shrinking]

    F --> H[Log Detailed Information]
    H --> I[Throw TimeoutError]

    G --> J{Shrinking Complete?}
    J -->|Yes| K[Clean Up Alarm]
    J -->|No| D

    K --> L[Return Results]
```

### Timeout Error Details
```python
TimeoutError: "Shrinking timeout after 30.2s. Last successful state:
iteration 3, variables: {'role': 'general', 'behavior': 'be_concise',
'task': 'billing', 'context': 'simple'}, total shrink steps: 2"
```

## Input/Output Format

### Input
```python
{
    "original_variables": {
        "role": "technical",
        "behavior": "be_detailed",
        "task": "billing",
        "context": "simple context about billing with extensive details_315"
    },
    "original_trace": AgentTrace(...),
    "violations": [
        PropertyViolation(property_id="concise_check", ...)
    ],
    "spec": {
        "variables": {...},
        "templates": {...},
        "mcp_tools": [...]
    }
}
```

### Output (ShrinkResult)
```python
{
    "variables": {
        "role": "general",        # Shrunk from "technical"
        "behavior": "be_concise", # Shrunk from "be_detailed"
        "task": "billing",        # Unchanged (required for violation)
        "context": "test"         # Shrunk from long description
    },
    "trace": AgentTrace(...),     # Final minimal case trace
    "steps": [
        {
            "iteration": 1,
            "strategy": "_shrink_enum_variables",
            "variables": {"role": "customer_support", ...},
            "violations": [...]
        },
        {
            "iteration": 2,
            "strategy": "_shrink_generated_variables",
            "variables": {"context": "minimal", ...},
            "violations": [...]
        }
    ]
}
```

## Violation Preservation Logic

### Same Violation Check
```mermaid
flowchart LR
    A[Original Violations] --> B[Extract Signatures]
    B --> C[property_id + severity]
    C --> D[Test New Violations]
    D --> E[Compare Signatures]
    E --> F{Match Found?}
    F -->|Yes| G[Preserve Shrink]
    F -->|No| H[Reject Shrink]
```

**Signature Matching:**
```python
# Original violation signature
"concise_check:medium"

# New violation must match
"concise_check:medium"  # ✓ Accept
"concise_check:high"    # ✗ Reject (different severity)
"tool_citation:medium"  # ✗ Reject (different property)
```

## Performance and Resource Management

### Iteration Limits
- **Default**: 10 iterations maximum
- **Rationale**: Prevents infinite shrinking loops
- **Configurable**: Can be adjusted based on complexity

### Timeout Protection
- **Default**: 30 seconds maximum
- **Purpose**: Prevents hanging on expensive API calls
- **Recovery**: Returns last successful shrink state

### Memory Management
- **Deep Copy**: Variables are deep-copied for each attempt
- **Trace Storage**: Only successful shrink traces are kept
- **Cleanup**: Intermediate results are discarded

### API Cost Control
- **Early Termination**: Stops when no improvement found
- **Strategy Ordering**: Cheaper strategies tried first
- **Fallback**: Timeout prevents runaway costs

## Error Scenarios and Handling

### Common Failure Cases
1. **No Shrinking Possible**: Returns original variables
2. **API Failures**: Falls back to original case
3. **Timeout**: Returns best shrink found so far
4. **Invalid Variables**: Rejects malformed shrink attempts

### Recovery Mechanisms
- **Graceful Degradation**: Always returns valid result
- **State Preservation**: Current progress saved on timeout
- **Error Logging**: Detailed information for debugging