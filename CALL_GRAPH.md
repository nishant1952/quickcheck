# QuickCheck Function Call Graph

```mermaid
graph TD
    A[quickcheck.py::run] --> B[VariableGenerator::generate_cases]
    A --> C[AgentRunner::run_agent]
    A --> D[PropertyJudge::check_properties]
    A --> E[ClassicShrinker::shrink_failure]
    A --> F[FailureReporter::generate_report]

    B --> B1[VariableGenerator::_generate_single_case]
    B1 --> B2[VariableGenerator::_generate_enum_value]
    B1 --> B3[VariableGenerator::_generate_value]
    B3 --> B4[LLMAdapter::generate]

    C --> C1[AgentRunner::_render_template]
    C --> C2[AgentRunner::_run_llm_with_tools]
    C2 --> C3[LLMAdapter::chat]
    C2 --> C4[MCPAdapter::call_tool]
    C4 --> C5[MockMCPServer::call_tool]
    C5 --> C6[MockMCPServer::_generate_response]

    D --> D1[ProtocolChecker::check_property]
    D --> D2[DomainChecker::check_property]
    D1 --> D3[ProtocolChecker::_check_tool_citation]
    D1 --> D4[ProtocolChecker::_check_conciseness]
    D2 --> D5[LLMAdapter::evaluate]

    E --> E1[ClassicShrinker::_shrink_iteration]
    E1 --> E2[ClassicShrinker::_shrink_enum]
    E1 --> E3[ClassicShrinker::_shrink_string]
    E1 --> E4[ClassicShrinker::_test_candidate]
    E4 --> C
    E4 --> D
    E --> E5[ClassicShrinker::_prove_minimality]

    F --> F1[FailureReporter::_cluster_failures]
    F --> F2[FailureReporter::_calculate_coverage]
    F --> F3[FailureReporter::_write_summary]
    F --> F4[FailureReporter::_write_reproducers]
    F --> F5[FailureReporter::_write_detailed]
    F --> F6[FailureReporter::_write_coverage]
    F --> F7[FailureReporter::_write_traces]

    style A fill:#ff6b6b
    style B fill:#4ecdc4
    style C fill:#4ecdc4
    style D fill:#4ecdc4
    style E fill:#4ecdc4
    style F fill:#4ecdc4
```

## Function-by-Function Call Chain

### Entry Point
- `quickcheck.py::cli()` - Click CLI group
- `quickcheck.py::run()` - Main command handler

### Phase 1: Generation
- `VariableGenerator::__init__()` - Initialize generator with spec
- `VariableGenerator::generate_cases()` - Generate N test cases
  - `VariableGenerator::_generate_single_case()` - Generate one case
    - `VariableGenerator::_generate_enum_value()` - Sample enum values
    - `VariableGenerator::_generate_value()` - Generate dynamic values
      - `LLMAdapter::generate()` - Generate text via LLM/stub

### Phase 2: Execution
- `AgentRunner::__init__()` - Initialize runner with config
- `AgentRunner::run_agent()` - Execute agent with prompts/tools
  - `AgentRunner::_render_template()` - Render Jinja2 templates
  - `AgentRunner::_run_llm_with_tools()` - Run LLM with MCP tools
    - `LLMAdapter::chat()` - Chat completion (with/without tools)
    - `MCPAdapter::call_tool()` - Invoke MCP tool
      - `MockMCPServer::call_tool()` - Mock tool execution
        - `MockMCPServer::_generate_response()` - Deterministic response

### Phase 3: Judging
- `PropertyJudge::__init__()` - Initialize judge with requirements
- `PropertyJudge::check_properties()` - Check all properties
  - `ProtocolChecker::check_property()` - Check protocol properties
    - `ProtocolChecker::_check_tool_citation()` - Citation rule
    - `ProtocolChecker::_check_conciseness()` - Conciseness rule
    - `ProtocolChecker::_check_response_length()` - Length rule
  - `DomainChecker::check_property()` - Check domain properties
    - `LLMAdapter::evaluate()` - LLM-as-judge evaluation

### Phase 4: Shrinking
- `ClassicShrinker::__init__()` - Initialize shrinker
- `ClassicShrinker::shrink_failure()` - Shrink to minimal
  - `ClassicShrinker::_shrink_iteration()` - One shrink iteration
    - `ClassicShrinker::_shrink_enum()` - Simplify enum values
    - `ClassicShrinker::_shrink_string()` - Truncate strings
    - `ClassicShrinker::_test_candidate()` - Test if still fails
      - `AgentRunner::run_agent()` - Re-run with shrunk vars
      - `PropertyJudge::check_properties()` - Re-check properties
  - `ClassicShrinker::_prove_minimality()` - Verify minimality

### Phase 5: Reporting
- `FailureReporter::__init__()` - Initialize reporter
- `FailureReporter::generate_report()` - Generate all outputs
  - `FailureReporter::_cluster_failures()` - Cluster by signature
  - `FailureReporter::_calculate_coverage()` - Compute coverage
  - `FailureReporter::_write_summary()` - Write summary.yaml
  - `FailureReporter::_write_reproducers()` - Write reproducers.yaml
  - `FailureReporter::_write_detailed()` - Write detailed.json
  - `FailureReporter::_write_coverage()` - Write coverage.json
  - `FailureReporter::_write_traces()` - Write traces.json

## Key Adapters (Abstraction Layers)

### LLMAdapter
- `get_llm_adapter()` - Factory (returns OpenAIAdapter or StubAdapter)
- `LLMAdapter::generate()` - Variable generation
- `LLMAdapter::chat()` - Agent chat completion
- `LLMAdapter::evaluate()` - Property evaluation
- **Implementations**: `OpenAIAdapter`, `StubAdapter`

### MCPAdapter
- `MCPAdapter::call_tool()` - Tool invocation wrapper
- **Delegates to**: `MockMCPServer`

## Parallel Execution
- `quickcheck.py::run_and_judge_one_case()` - Thread-safe test execution
- `quickcheck.py::shrink_one_failure()` - Thread-safe shrinking
- **Executor**: `ThreadPoolExecutor` with configurable workers
