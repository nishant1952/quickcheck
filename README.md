# QuickCheck for LLM Agents

A property-based testing framework for LLM agents, inspired by Haskell's QuickCheck. Automatically generates test cases, finds property violations, and shrinks failures to minimal reproducers.

## Features

- **Property-based testing**: Define properties in natural language, automatically find violations
- **Variable generation**: Support for enums and LLM-generated variables
- **MCP tool support**: Mock and real MCP (Model Context Protocol) tools
- **Failure shrinking**: Automatically minimize failing test cases
- **Deterministic mode**: Reproducible testing with seeds
- **Comprehensive reporting**: Machine-readable reports with failure clustering

## Quick Start

### Installation

```bash
pip install -r requirements.txt
```

### Initialize a configuration

```bash
python quickcheck.py init --name my_test
```

### Run tests

```bash
# Deterministic mode (recommended for development)
python quickcheck.py run --deterministic --seed 42 --cases 10

# Non-deterministic mode (uses real LLM calls)
python quickcheck.py run --cases 20
```

### Validate configuration

```bash
python quickcheck.py validate config/my_test.yaml
```

## Configuration Schema

### Input Configuration (YAML)

```yaml
# Templates for system and user prompts
templates:
  system: "You are a {{role}} assistant. Always {{behavior}}."
  user: "Help me with {{task}}: {{context}}"

# Variable definitions
variables:
  role:
    type: enum
    values: [customer_support, technical, general]
  behavior:
    type: enum
    values: [be_concise, be_detailed]
  context:
    type: generated
    generator: stub  # or 'llm'
    template: "context about {{task}}"

# MCP tools available to agent
mcp_tools:
  - name: database
    mock: true
    responses:
      query: "Mock database result"

# Properties to check
requirements:
  - id: concise_check
    type: protocol
    description: "Response under 100 words when behavior is be_concise"
  - id: tool_citation
    type: protocol
    description: "Must cite tool name if used"
  - id: helpful_response
    type: domain
    description: "Response must be helpful and address the request"

# Execution settings
execution:
  model: gpt-3.5-turbo
  temperature: 0
  deterministic: true
  seed: 42
```

### Property Types

1. **Protocol Properties**: Deterministic, rule-based checks
   - Response length constraints
   - Tool citation requirements
   - Message format validation

2. **Domain Properties**: Semantic checks (can use LLM-as-judge)
   - Helpfulness assessment
   - Task completion verification
   - Content appropriateness

### Response Schema

Generated reports include:

```yaml
metadata:
  run_id: run_20241227_143022_abc123_det_42
  timestamp: "2024-12-27T14:30:22"
  total_cases: 10
  passes: 7
  failures: 3

summary:
  pass_rate: 0.7
  failure_rate: 0.3
  unique_failure_modes: 2
  properties_violated: ["concise_check", "tool_citation"]

failure_clusters:
  - cluster_id: abc12345
    property: concise_check
    count: 2
    minimal_example: "Response has 150 words: word word word..."

minimal_reproducers:
  - cluster_id: abc12345
    variables:
      role: customer_support
      behavior: be_concise
      task: billing
    violation: "Response under 100 words when behavior is be_concise"
```

## Design Notes

### Property Decomposition Strategy

Properties are decomposed into two categories:
- **Protocol properties**: Structural and format requirements that can be checked deterministically
- **Domain properties**: Semantic requirements that may require LLM evaluation

This separation allows for fast, reliable testing in deterministic mode while supporting rich semantic evaluation when needed.

### Shrinking Strategy

The shrinker uses a systematic approach:

1. **Enum narrowing**: Prefer canonical (first) values in enum lists
2. **String truncation**: Reduce generated string lengths
3. **Variable neutralization**: Remove optional variables or use neutral values
4. **Greedy search**: Always take the first successful shrink

Shrinking preserves violation types to ensure minimal examples still demonstrate the same failure modes.

### Failure Clustering

Failures are clustered by violation signatures combining:
- Property ID
- Severity level
- Description hash

This groups similar failures together while preserving distinct failure modes for analysis.

### MCP Simplifications

For testing purposes, MCP tools are simplified to:
- **Mock mode**: Deterministic responses based on configuration
- **Minimal interface**: `call_tool(name, args) -> result`
- **Predefined responses**: Configurable response templates

## Examples

### Example 1: Finding Conciseness Violations

```bash
python quickcheck.py run --deterministic --seed 42 --cases 5
```

Output:
```
Running 5 test cases from config/spec.yaml
Deterministic mode enabled with seed 42
Found 2 failures
Shrinking 2 failures...

┏━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Property           ┃ Failures ┃ Example                                          ┃
┡━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ concise_check      │ 2      │ Response has 150 words: word word word...       │
└────────────────────┴────────┴──────────────────────────────────────────────────┘

Report saved to results/run_20241227_143022_abc123_det_42_summary.yaml
```

### Example 2: Custom Property Testing

Create `config/custom.yaml`:
```yaml
templates:
  system: "You are a {{role}} agent"
  user: "{{action}} the {{item}}"

variables:
  role:
    type: enum
    values: [helpful, strict, creative]
  action:
    type: enum
    values: [analyze, summarize, critique]
  item:
    type: generated
    generator: stub
    template: "sample {{action}} item"

requirements:
  - id: action_completion
    type: domain
    description: "Must complete the requested action"
```

## Testing

Run the test suite:

```bash
python -m pytest tests/ -v
```

Tests cover:
- Variable generation (deterministic and random)
- Property checking (protocol and domain)
- Failure shrinking algorithms
- Report generation

## Performance

Target performance: ~200 test cases in ≤2 minutes in deterministic mode.

Actual performance depends on:
- LLM response times (deterministic mode uses stubs)
- Number of properties to check
- Complexity of shrinking operations

## Limitations

- MCP integration is simplified for testing purposes
- Domain properties in deterministic mode use heuristic rules
- Shrinking is greedy and may not find global minimum
- LLM-as-judge requires API access and costs

## Contributing

1. Add new property checkers in `src/judge.py`
2. Extend variable generators in `src/generator.py`
3. Improve shrinking strategies in `src/shrinker.py`
4. Add new MCP tool mocks in `src/mcp/mock.py`

## License

MIT License