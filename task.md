# What is QuickCheck

**QuickCheck** is a property-based testing library (from Haskell) where engineers specify **properties** that code must satisfy. The library **generates inputs**, finds **counterexamples** when properties fail, and **shrinks** those counterexamples to the **simplest failing case**. It’s widely used for parsers, compilers, distributed systems, and anywhere invariants matter more than hand-picked examples.

# Task

Build a **QuickCheck-like harness for LLM agents** that:

- Takes a **system prompt template** and **user prompt template** with variables.
- Uses **MCP tools** that the agent can call during execution.
- Accepts a **variable spec** where variables are either:
    - **Enums** (e.g., demographics, categories), or
    - **Generated** by a small LLM / stubbed generator.
- Accepts **functional requirements** in natural language.
- **Discovers failure modes** where the agent violates requirements.
- **Shrinks** each failure to a **minimal reproducer** (smallest/simple assignment that still fails).
- **Reports** distinct failure modes with evidence.
- You are encouraged to use LLMs and standard libraries wherever possible

## Constraints & clarifications

1. **MCP definition must be simple.** You may use any **off-the-shelf MCP server** (or implement a tiny shim). Keep the surface minimal and deterministic for tests.
2. **You design the I/O.** Define your own list of **services** and author the **YAML schemas** for:
    - **Input config** (templates, variables, MCP catalog, requirements, sampling, etc.)
    - **Response artefacts** (summary, failure clusters, minimal repro cases, traces).

        Explain your schema choices in a short design note.

3. **No UX.** **CLI only** is required. Clear stdout/stderr logs and file outputs are enough.

# What to Build

## Generators

- Instantiate variables from your YAML spec:
    - Enums: cartesian or sampling.
    - Generated fields: bounded prompt to a small LLM (behind an adapter) or a seeded stub in deterministic mode.
- Support **`-deterministic --seed <n>`** to make runs reproducible.

## Runner

- Render templates with assignments; run the agent; capture:
    - **Messages** (system/user/assistant),
    - **MCP tool calls** (name, args, results), and timing.

## Judge

- Translate English requirements into executable **predicates** over `(input, trace, output)`.
- Include at least:
    - One **protocol property** (e.g., “if any MCP tool is used, the final answer must cite it by name”) implemented **deterministically**.
    - One **domain property** (rule-based or LLM-as-judge with an explainable rationale).
- Keep LLM judging behind an interface and provide a stub for deterministic runs.

## Shrinker

- Given a failing assignment, systematically **shrink** until minimal:
    - Enum narrowing (prefer canonical representatives),
    - String truncation / token reduction,
    - Neutralize optional variables,
    - Simplify generator prompts/outputs.
- Prove minimality by showing the last step that would have made it pass.

## Failure Clustering

- De-duplicate failures into **modes** via violation signatures and simple output similarity (your choice).

## Reporter (file outputs)

- Emit **machine-readable** (JSON/YAML)  files based on **your response schema**:
    - Failure mode summary,
    - Minimal reproducer (variable assignment + rendered prompts),
    - Violated properties + evidence snippet,
    - Links to full trace,
    - Shrinking steps,
    - Frequency / coverage stats.

## Your YAMLs (you own the schema)

You must define and document:

1. **Input schema** (YAML): templates, variables, generators, sampling, MCP catalog (services, endpoints/schemas), requirements, limits.
2. **Response schema** (YAML/JSON): run metadata, properties evaluated, failure clusters, minimal cases, traces, and shrink history.

## Determinism & Performance

- Provide a **deterministic mode** (seeded PRNG for enum generation; stubbed LLM; deterministic MCP responses).
- Reasonable performance target: ~**200 cases in ≤2 minutes** in deterministic mode on a laptop.

# Deliverables

1. **Source code** in python with clear module boundaries (generator / runner / judge / shrinker / reporter / mcp adapter).
2. **README**:
    - How to run (deterministic and non-deterministic),
    - Your YAML **input and response schemas** (with examples),
    - Design note (≤1 page) explaining:
        - Property decomposition strategy,
        - Shrink lattice/partial orders,
        - Failure clustering approach,
        - MCP simplifications and any off-the-shelf server used.
3. **Sample config** (`spec.yaml`) and a **sample report** from a deterministic run.
4. **Tests** (3–5) that:
    - Demonstrate a property violation found and **shrunk** to minimal,
    - Prove reproducibility via `-seed`,
    - Cover at least one deterministic property.

# Concluding Analogy to QuickCheck

Like **QuickCheck**, you’ll (1) express **properties** from English requirements, (2) **generate** diverse inputs, (3) find **counterexamples** (failures), and (4) **shrink** them to **minimal** reproducers. The twist is the agent context: prompts + MCP calls + traces. Your harness is **property-based testing for agents**, adapted to the realities of LLM tooling.