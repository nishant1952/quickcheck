# VariableGenerator Component Flowchart

## Component Overview
The VariableGenerator creates test case combinations from variable specifications, supporting different generation strategies and ensuring comprehensive coverage.

## Detailed Flowchart

```mermaid
flowchart TD
    A[VariableGenerator.generate_cases(count)] --> B{Deterministic Mode?}

    B -->|Yes| C[Set Random Seed]
    B -->|No| D[Use Random State]

    C --> E[Parse Variable Specs]
    D --> E

    E --> F{Variable Type?}

    F -->|enum| G[Enum Variable Processing]
    F -->|generated| H[Generated Variable Processing]

    G --> I[Extract Values List]
    I --> J[Apply Selection Strategy]
    J --> K[Random/Weighted Selection]

    H --> L[Determine Generator Type]
    L --> M{Generator Type?}

    M -->|stub| N[Simple Template Rendering]
    M -->|llm| O[LLM-based Generation]
    M -->|custom| P[Custom Generator Function]

    N --> Q[Template + Variable Substitution]
    O --> R[OpenAI API Call for Content]
    P --> S[Execute Custom Logic]

    Q --> T[Combine Variables]
    R --> T
    S --> T
    K --> T

    T --> U[Create Variable Dictionary]
    U --> V{More Cases Needed?}

    V -->|Yes| W[Increment Counter]
    W --> E
    V -->|No| X[Return Generated Cases]

    X --> Y[List of Variable Dictionaries]

    style A fill:#e1f5fe
    style Y fill:#c8e6c9
    style G fill:#fff3e0
    style H fill:#fff3e0
    style T fill:#f3e5f5
```

## Key Processing Steps

### 1. Initialization
- Accepts variable specifications from config
- Sets up deterministic mode with seed if specified
- Parses variable types and constraints

### 2. Variable Type Processing

#### Enum Variables
- **Input**: `{"type": "enum", "values": ["val1", "val2", "val3"]}`
- **Process**: Random or weighted selection from predefined values
- **Output**: Single selected value from the list

#### Generated Variables
- **Input**: `{"type": "generated", "generator": "stub", "template": "context about {{task}}"}`
- **Process**:
  - Stub: Simple template rendering with other variables
  - LLM: OpenAI API call to generate realistic content
  - Custom: User-defined generation function
- **Output**: Generated string content

### 3. Combination Strategy
- Generates all variable combinations for each test case
- Ensures dependencies between variables are resolved
- Maintains consistency across related variables

### 4. Coverage Optimization
- Tracks which variable combinations have been generated
- Avoids unnecessary duplicates in small test sets
- Ensures good coverage across the variable space

## Input/Output Format

### Input
```yaml
variables:
  role:
    type: enum
    values: [customer_support, technical, general]
  behavior:
    type: enum
    values: [be_concise, be_detailed]
  context:
    type: generated
    generator: stub
    template: "context about {{task}}"
```

### Output
```python
[
    {
        "role": "technical",
        "behavior": "be_concise",
        "task": "billing",
        "context": "context about billing_123"
    },
    {
        "role": "general",
        "behavior": "be_detailed",
        "task": "account",
        "context": "context about account_456"
    }
]
```

## Error Handling
- Invalid variable types default to string generation
- Missing generators fall back to stub mode
- API failures for LLM generation use template fallback
- Circular dependencies in variables are detected and resolved