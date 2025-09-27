# FailureReporter Component Flowchart

## Component Overview
The FailureReporter transforms raw failure data into comprehensive, actionable reports with failure clustering, coverage analysis, and multiple output formats for different use cases.

## Detailed Flowchart

```mermaid
flowchart TD
    A[FailureReporter.generate_report(spec, total_cases, passes, failures)] --> B[Generate Run ID]
    B --> C[Initialize Report Structure]

    C --> D[Cluster Failures]
    D --> E[Calculate Coverage]
    E --> F[Create Report Metadata]

    D --> G[Group by Violation Signatures]
    G --> H[Create Signature Hash]
    H --> I[property_id + severity + description]
    I --> J[Group Similar Failures]

    J --> K[For Each Cluster]
    K --> L[Find Minimal Example]
    L --> M[Count Frequency]
    M --> N[Extract Representative Failure]

    E --> O[Analyze Variable Coverage]
    O --> P[Enum Value Coverage]
    P --> Q[Calculate Percentages]
    Q --> R[Identify Uncovered Values]

    R --> S[Analyze Property Coverage]
    S --> T[Track Violated Properties]
    T --> U[Count Violation Frequencies]

    F --> V[Serialize Objects to Dictionaries]
    V --> W[Handle AgentTrace Serialization]
    W --> X[Handle PropertyViolation Serialization]

    X --> Y[Generate Multiple Output Files]

    Y --> Z[Summary YAML]
    Y --> AA[Detailed JSON]
    Y --> BB[Traces JSON]
    Y --> CC[Coverage JSON]
    Y --> DD[Reproducers YAML]

    Z --> EE[Human-Readable Overview]
    AA --> FF[Complete Machine-Readable Data]
    BB --> GG[Full Execution Traces]
    CC --> HH[Test Coverage Analysis]
    DD --> II[Minimal Bug Reproducers]

    EE --> JJ[Combine Output Paths]
    FF --> JJ
    GG --> JJ
    HH --> JJ
    II --> JJ

    JJ --> KK[Return Complete Report]

    style A fill:#e1f5fe
    style KK fill:#c8e6c9
    style D fill:#fff3e0
    style E fill:#ffeb3b
    style Y fill:#f3e5f5
```

## Failure Clustering Process

### Signature Generation
```mermaid
flowchart LR
    A[PropertyViolation] --> B[Extract Components]
    B --> C[property_id + severity + description]
    C --> D[Create MD5 Hash]
    D --> E[8-character Cluster ID]

    F[Example Input] --> G["tool_citation:high:Must cite tool name"]
    G --> H[MD5 Hash]
    H --> I["5eaeb96e"]
```

### Clustering Logic
```mermaid
flowchart TD
    A[All Failures] --> B[Extract Violations]
    B --> C[Generate Signature for Each]
    C --> D{Signature Exists?}
    D -->|Yes| E[Add to Existing Cluster]
    D -->|No| F[Create New Cluster]
    E --> G[Update Frequency Count]
    F --> G
    G --> H[Update Minimal Example]
    H --> I{More Failures?}
    I -->|Yes| B
    I -->|No| J[Return Clusters]
```

## Coverage Analysis Detail

### Variable Coverage Calculation
```mermaid
flowchart TD
    A[Variable Specification] --> B{Variable Type?}
    B -->|enum| C[Extract Possible Values]
    B -->|generated| D[Skip Coverage]

    C --> E[Scan All Test Cases]
    E --> F[Collect Used Values]
    F --> G[Calculate Coverage Percentage]
    G --> H[Identify Missing Values]

    I[Example: role enum] --> J["[customer_support, technical, general]"]
    J --> K[Used: customer_support, technical]
    K --> L[Coverage: 66.7%]
    L --> M[Missing: general]
```

### Property Coverage Analysis
```mermaid
flowchart LR
    A[Requirements List] --> B[Track Each Property]
    B --> C[Count Violations per Property]
    C --> D[Mark as Tested/Untested]
    D --> E[Calculate Violation Rates]
```

## Output File Generation

### 1. Summary YAML Generation
```mermaid
flowchart LR
    A[Report Data] --> B[Extract Key Metrics]
    B --> C[Format for Human Reading]
    C --> D[YAML Serialization]
    D --> E[*_summary.yaml]
```

**Content Focus**: Quick overview, failure clusters, minimal examples

### 2. Detailed JSON Generation
```mermaid
flowchart LR
    A[Complete Report] --> B[Serialize All Objects]
    B --> C[Full Failure Data]
    C --> D[JSON Output]
    D --> E[*_detailed.json]
```

**Content Focus**: Machine-readable complete data for analysis tools

### 3. Traces JSON Generation
```mermaid
flowchart LR
    A[Failure List] --> B[Extract Traces]
    B --> C[Serialize AgentTrace Objects]
    C --> D[Serialize PropertyViolations]
    D --> E[*_traces.json]
```

**Content Focus**: Full execution history for debugging

### 4. Coverage JSON Generation
```mermaid
flowchart LR
    A[Coverage Analysis] --> B[Variable Coverage Stats]
    B --> C[Property Coverage Stats]
    C --> D[JSON Format]
    D --> E[*_coverage.json]
```

**Content Focus**: Test completeness and gap identification

### 5. Reproducers YAML Generation
```mermaid
flowchart LR
    A[Failure Clusters] --> B[Extract Minimal Examples]
    B --> C[Use Shrunk Variables]
    C --> D[Clear Descriptions]
    D --> E[*_reproducers.yaml]
```

**Content Focus**: Developer-friendly bug reproduction

## Object Serialization Process

### AgentTrace Serialization
```mermaid
flowchart TD
    A[AgentTrace Object] --> B{Has to_dict()?}
    B -->|Yes| C[Call to_dict()]
    B -->|No| D[Create Empty Dict]
    C --> E[Serialized Trace Data]
    D --> E
```

### PropertyViolation Serialization
```mermaid
flowchart TD
    A[PropertyViolation Object] --> B[Extract Fields]
    B --> C[property_id, description, evidence, severity]
    C --> D[Create Dictionary]
    D --> E[JSON-Serializable Format]
```

### Recursive Object Handling
```mermaid
flowchart LR
    A[Complex Data Structure] --> B{Type?}
    B -->|Object with to_dict()| C[Call to_dict()]
    B -->|Dictionary| D[Recursively Process Values]
    B -->|List/Tuple| E[Process Each Item]
    B -->|Primitive| F[Return As-Is]
    C --> G[Serialized Result]
    D --> G
    E --> G
    F --> G
```

## Input/Output Format

### Input
```python
{
    "spec": {...},  # Complete configuration
    "total_cases": 10,
    "passes": 7,
    "failures": [
        {
            "case_id": 0,
            "variables": {...},
            "trace": AgentTrace(...),
            "violations": [PropertyViolation(...)],
            "shrunk_variables": {...},
            "shrunk_trace": AgentTrace(...),
            "shrink_steps": [...]
        }
    ],
    "deterministic": false,
    "seed": null,
    "all_variables": [...]  # For coverage calculation
}
```

### Output Structure
```python
{
    "metadata": {
        "run_id": "run_20250927_190453_aefb0628_rand",
        "timestamp": "2025-09-27T19:04:53.788760",
        "total_cases": 10,
        "passes": 7,
        "failures": 3,
        "deterministic": false,
        "seed": null,
        "config_hash": "aefb06280706a4d7d49abfa7999eaa09"
    },
    "summary": {
        "pass_rate": 0.7,
        "failure_rate": 0.3,
        "unique_failure_modes": 2,
        "properties_tested": 5,
        "properties_violated": 2
    },
    "failure_clusters": [...],
    "coverage": {...},
    "raw_failures": [...],
    "output_files": {
        "summary": "results/run_..._summary.yaml",
        "detailed": "results/run_..._detailed.json",
        "traces": "results/run_..._traces.json",
        "coverage": "results/run_..._coverage.json",
        "reproducers": "results/run_..._reproducers.yaml"
    }
}
```

## File Purpose and Usage

### For Developers
- **Reproducers YAML**: Copy minimal variables to reproduce bugs
- **Traces JSON**: Examine exact LLM conversations and tool calls
- **Detailed JSON**: Programmatic analysis of failures

### For QA Teams
- **Summary YAML**: Quick failure overview and counts
- **Coverage JSON**: Identify untested scenarios
- **Reproducers YAML**: Validate bug fixes

### For Data Scientists
- **Detailed JSON**: Pattern analysis across failures
- **Coverage JSON**: Test completeness metrics
- **Traces JSON**: Conversation flow analysis

## Performance Characteristics

### Memory Usage
- **Streaming**: Large reports written incrementally to disk
- **Object Cleanup**: Temporary data freed after serialization
- **Memory Peak**: ~10MB per 1000 test cases

### Processing Speed
- **Clustering**: O(n log n) where n = number of failures
- **Serialization**: ~1ms per failure for object conversion
- **File Writing**: ~100ms for complete report set

### Disk Usage
- **Summary**: ~1KB per failure cluster
- **Detailed**: ~5KB per failure (with traces)
- **Traces**: ~10KB per failure (full conversation history)

## Error Handling

### Serialization Errors
- **Missing Methods**: Graceful fallback to string representation
- **Circular References**: Detected and handled with placeholders
- **Invalid Data**: Logged but doesn't stop report generation

### File System Errors
- **Permission Issues**: Logged with clear error messages
- **Disk Space**: Checked before writing large files
- **Path Problems**: Automatic directory creation