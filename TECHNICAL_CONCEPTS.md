# Technical Concepts & Patterns Used in QuickCheck for LLM Agents

This document explains the key technical concepts, design patterns, algorithms, and programming techniques used in this project. It serves as both a reference guide and interview preparation material.

---

## Table of Contents

1. [Core Concepts](#1-core-concepts)
2. [Concurrency & Parallelism](#2-concurrency--parallelism)
3. [Design Patterns](#3-design-patterns)
4. [Algorithms](#4-algorithms)
5. [Data Structures](#5-data-structures)
6. [Python-Specific Techniques](#6-python-specific-techniques)
7. [Software Engineering Principles](#7-software-engineering-principles)
8. [Testing Concepts](#8-testing-concepts)
9. [System Design Concepts](#9-system-design-concepts)

---

## 1. Core Concepts

### 1.1 Property-Based Testing

**What it is:**
Instead of writing specific test cases (e.g., "input X produces output Y"), you specify **properties** that must always hold, and the framework generates many random inputs to find violations.

**Example:**
```python
# Traditional unit test
def test_sort():
    assert sort([3, 1, 2]) == [1, 2, 3]

# Property-based test
@property
def test_sort_property(xs: List[int]):
    result = sort(xs)
    # Property 1: Result is sorted
    assert all(result[i] <= result[i+1] for i in range(len(result)-1))
    # Property 2: No elements lost/gained
    assert sorted(xs) == result
```

**In our project:**
- Properties defined in YAML (`tool_citation`, `helpful_response`)
- Generator creates diverse test cases automatically
- Judge checks if properties hold
- Reporter groups violations by property

**Benefits:**
- Finds edge cases humans wouldn't think of
- Tests invariants instead of specific examples
- Better coverage with fewer test definitions

---

### 1.2 Shrinking (Test Case Minimization)

**What it is:**
When a property-based test finds a failing input, shrinking automatically reduces it to the **simplest input** that still fails.

**Example:**
```python
# Initial failure
{"role": "returns_specialist", "behavior": "be_detailed",
 "task": "order_status", "context": "I need help with my order #12345..."}

# After shrinking
{"role": "customer_support", "behavior": "be_concise",
 "task": "order_status", "context": "order 1"}
```

**Algorithm used:** Greedy Descent (see Section 4.2)

**Why it matters:**
- Makes debugging easier (minimal reproducer)
- Identifies root cause faster
- Better bug reports

**In our project:**
- `src/shrinker/classic.py` implements greedy shrinking
- Shrinks enums (prefer earlier values) and strings (prefer shorter)
- Provides minimality proofs

---

### 1.3 Test Oracles

**What it is:**
The mechanism that decides if a test passes or fails. In traditional testing, this is assertions. In property-based testing, this is property checkers.

**Types in our project:**

**A. Rule-Based Oracles (Protocol Properties)**
```python
# src/judge/judge.py
def check_tool_citation(trace, variables):
    tools_used = [call['tool'] for call in trace['tool_calls']]
    response = trace['messages'][-1]['content']

    for tool in tools_used:
        if tool not in response:
            return Violation(
                property="tool_citation",
                evidence=f"Tool '{tool}' used but not mentioned"
            )
```

**B. LLM-as-Judge Oracles (Domain Properties)**
```python
def check_helpful_response(trace, variables):
    prompt = f"""
    Evaluate if this response is helpful:
    User: {trace['messages'][1]['content']}
    Assistant: {trace['messages'][-1]['content']}

    Answer: YES or NO
    """
    verdict = llm.complete(prompt)
    if "NO" in verdict:
        return Violation(...)
```

**Trade-offs:**
- Rule-based: Fast, deterministic, but limited
- LLM-as-judge: Flexible, semantic, but slow and non-deterministic

---

### 1.4 Mocking & Test Doubles

**What it is:**
Replacing real dependencies with fake implementations for testing.

**Types used:**

**A. Stub (returns pre-defined values)**
```python
# src/llm/adapter.py
class StubLLMAdapter:
    def complete(self, messages):
        # Return deterministic response
        return "The order status is delivered."
```

**B. Mock (simulates behavior)**
```python
# src/mcp/mock.py
class MockMCPAdapter:
    def call_tool(self, name, args):
        if name == "order_lookup":
            # Simulate database lookup
            order_id = args['order_id']
            return {
                "status": "delivered",
                "order_id": order_id,
                "tracking": f"TRACK-{order_id}"
            }
```

**Why we use mocks:**
- No API costs (LLM stub)
- Deterministic (reproducible tests)
- Fast (no network calls)
- Isolated testing

---

## 2. Concurrency & Parallelism

### 2.1 Threading vs Multiprocessing

**Threading:**
- Multiple threads in one process
- Share memory
- Good for I/O-bound tasks (waiting for API responses)
- Limited by Python's GIL (Global Interpreter Lock)

**Multiprocessing:**
- Multiple processes
- Separate memory
- Good for CPU-bound tasks (computation)
- No GIL limitation

**Our choice: Threading** (`ThreadPoolExecutor`)
```python
# quickcheck.py:152
with ThreadPoolExecutor(max_workers=max_workers) as executor:
    futures = [
        executor.submit(run_and_judge_one_case, i, vars, spec, runner, judge)
        for i, vars in enumerate(all_cases)
    ]

    for future in as_completed(futures):
        result = future.result()
```

**Why threading?**
- I/O-bound workload (waiting for LLM API responses)
- Simpler than multiprocessing (shared memory for config)
- No serialization overhead
- GIL doesn't hurt us (threads mostly waiting)

---

### 2.2 Thread Pool Pattern

**What it is:**
Pre-create a pool of worker threads, submit tasks to a queue, workers process tasks from queue.

**Architecture:**
```
Main Thread
    │
    ├─ Submit Task 1 ──┐
    ├─ Submit Task 2 ──┤
    ├─ Submit Task 3 ──┤── Queue ──┬─ Worker Thread 1
    ├─ Submit Task 4 ──┤           ├─ Worker Thread 2
    └─ Submit Task 5 ──┘           ├─ Worker Thread 3
                                   └─ ...
```

**Implementation:**
```python
from concurrent.futures import ThreadPoolExecutor, as_completed

# Create pool with 8 workers
with ThreadPoolExecutor(max_workers=8) as executor:
    # Submit all tasks (non-blocking)
    futures = [executor.submit(work, task) for task in tasks]

    # Collect results as they complete
    for future in as_completed(futures):
        result = future.result()  # blocks until this specific task done
        process(result)
```

**Benefits:**
- Reuses threads (no creation overhead)
- Limits concurrency (prevents resource exhaustion)
- Simple API (futures pattern)

**Our performance gain:**
- Serial: 200 cases × 0.5s = 100s
- Parallel (8 workers): 200 cases / 8 × 0.5s = 12.5s
- **8x speedup** (in non-deterministic mode)

---

### 2.3 Futures & Promises

**What it is:**
A **Future** is a placeholder for a result that will be available later.

**Lifecycle:**
```python
# 1. Create future by submitting task
future = executor.submit(expensive_function, arg)

# 2. Do other work (non-blocking)
other_work()

# 3. Get result when needed (blocks if not ready)
result = future.result()  # Wait for completion
```

**Our usage:**
```python
# quickcheck.py:152
futures = [
    executor.submit(run_and_judge_one_case, i, vars, spec, runner, judge)
    for i, vars in enumerate(all_cases)
]

# Process results as they complete (not in submission order)
for future in as_completed(futures):
    result = future.result()
    if result['status'] == 'fail':
        failures.append(result['failure'])
```

**Key methods:**
- `future.result()` - Block until done, return result
- `future.done()` - Check if complete (non-blocking)
- `future.cancel()` - Try to cancel (works only if not started)
- `as_completed(futures)` - Iterator yielding futures as they finish

---

### 2.4 Thread Safety

**What it is:**
Code that works correctly when accessed by multiple threads simultaneously.

**Common issues:**
```python
# NOT thread-safe (race condition)
counter = 0

def increment():
    global counter
    temp = counter      # Thread 1 reads 0
                       # Thread 2 reads 0
    counter = temp + 1 # Thread 1 writes 1
                       # Thread 2 writes 1 (should be 2!)
```

**Our approach:**

**A. Immutable data (best)**
```python
# Each thread gets its own copy of variables
def run_and_judge_one_case(case_id, variables, spec, runner, judge):
    # 'variables' is passed by value (dict copy)
    # No sharing between threads
    trace = runner.run_agent(variables)
```

**B. Append to results list (thread-safe)**
```python
# Python lists are thread-safe for append
failures = []
for future in as_completed(futures):
    result = future.result()
    if result['status'] == 'fail':
        failures.append(result)  # Safe without lock
```

**C. Thread-local storage**
```python
# Each thread gets its own runner/judge instance
runner = AgentRunner(spec, deterministic, seed)
judge = PropertyJudge(spec, deterministic)
```

**Why this works:**
- Each worker processes independent test cases
- No shared mutable state
- Results collected safely via futures

---

### 2.5 Progress Tracking with Rich

**Implementation:**
```python
from rich.progress import Progress

with Progress() as progress:
    task = progress.add_task("Running tests...", total=len(all_cases))

    for future in as_completed(futures):
        result = future.result()
        progress.advance(task)  # Update progress bar
```

**Thread safety:**
- `rich.Progress` is thread-safe
- Multiple threads can call `progress.advance()` concurrently

---

## 3. Design Patterns

### 3.1 Adapter Pattern

**What it is:**
Convert the interface of a class into another interface clients expect. Allows incompatible interfaces to work together.

**Our usage: LLM Adapter**
```python
# src/llm/adapter.py
class LLMAdapter:
    """Abstract interface"""
    def complete(self, messages: List[Dict]) -> str:
        raise NotImplementedError

class OpenAIAdapter(LLMAdapter):
    def complete(self, messages):
        response = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=messages
        )
        return response.choices[0].message.content

class StubLLMAdapter(LLMAdapter):
    def complete(self, messages):
        # Deterministic stub for testing
        return self._get_canned_response(messages)
```

**Usage:**
```python
# Client code doesn't know which implementation
llm = get_llm_adapter(deterministic=True)  # Returns StubLLMAdapter
response = llm.complete(messages)  # Works with any adapter
```

**Benefits:**
- Swap implementations without changing client code
- Easy to add new LLM providers (Anthropic, Cohere, etc.)
- Testable (use stub in tests, real in production)

**UML:**
```
      ┌─────────────┐
      │ LLMAdapter  │ (abstract)
      └──────┬──────┘
             │
      ┌──────┴───────┐
      │              │
┌─────▼──────┐  ┌───▼──────┐
│ OpenAI     │  │ Stub     │
│ Adapter    │  │ Adapter  │
└────────────┘  └──────────┘
```

---

### 3.2 Factory Pattern

**What it is:**
Delegate object creation to a factory function/class instead of using constructors directly.

**Our usage: Shrinker Factory**
```python
# quickcheck.py:27
def get_shrinker() -> Shrinker:
    """Factory function for shrinker implementations"""
    from src.shrinker import ClassicShrinker
    return ClassicShrinker()

# Usage
shrinker = get_shrinker()  # Caller doesn't know which implementation
```

**Benefits:**
- Centralized creation logic
- Easy to swap implementations (change one line)
- Can add logic (caching, pooling, dependency injection)

**Extended example:**
```python
def get_shrinker(strategy: str = "classic") -> Shrinker:
    if strategy == "classic":
        return ClassicShrinker()
    elif strategy == "binary":
        return BinarySearchShrinker()
    elif strategy == "hypothesis":
        return HypothesisShrinker()
    else:
        raise ValueError(f"Unknown strategy: {strategy}")
```

---

### 3.3 Strategy Pattern

**What it is:**
Define a family of algorithms, encapsulate each one, and make them interchangeable.

**Our usage: Variable Generation Strategies**
```python
# src/generator/generator.py
class VariableGenerator:
    def generate_value(self, var_name, var_spec):
        if var_spec['type'] == 'enum':
            return self._generate_enum(var_spec)
        elif var_spec['type'] == 'generated':
            return self._generate_llm(var_spec)
        else:
            raise ValueError(f"Unknown type: {var_spec['type']}")

    def _generate_enum(self, spec):
        # Strategy 1: Random sampling from enum
        return random.choice(spec['values'])

    def _generate_llm(self, spec):
        # Strategy 2: LLM generation
        return self.llm.complete(spec['template'])
```

**Benefits:**
- Each strategy is independent
- Easy to add new strategies
- Can switch at runtime based on config

---

### 3.4 Template Method Pattern

**What it is:**
Define the skeleton of an algorithm in a base class, letting subclasses override specific steps.

**Our usage: Shrinker Base Class**
```python
# src/shrinker/base.py
class Shrinker:
    """Abstract base class defining shrinking algorithm"""

    def shrink(self, failure, spec, runner, judge):
        """Template method (fixed algorithm structure)"""
        current = failure['variables']

        while True:
            # Step 1: Generate candidates (subclass implements)
            candidates = self.generate_neighbors(current, spec)

            # Step 2: Test each candidate
            simpler = None
            for candidate in candidates:
                if self.still_fails(candidate, spec, runner, judge):
                    simpler = candidate
                    break

            # Step 3: Decide if done
            if simpler is None:
                break  # Found minimal
            current = simpler

        # Step 4: Prove minimality (fixed)
        proof = self.prove_minimality(current, spec, runner, judge)
        return current, proof

    def generate_neighbors(self, variables, spec):
        """Subclasses implement this"""
        raise NotImplementedError

# src/shrinker/classic.py
class ClassicShrinker(Shrinker):
    def generate_neighbors(self, variables, spec):
        """Concrete implementation"""
        neighbors = []
        for var_name, value in variables.items():
            if self.is_enum(var_name, spec):
                # Try earlier enum values
                neighbors.append({**variables, var_name: prev_value})
            elif self.is_string(value):
                # Try shorter strings
                neighbors.append({**variables, var_name: value[:len(value)//2]})
        return neighbors
```

**Benefits:**
- Reuses common logic (testing, proof generation)
- Enforces structure (all shrinkers follow same pattern)
- Easy to add new shrinking strategies

---

### 3.5 Facade Pattern

**What it is:**
Provide a simplified interface to a complex subsystem.

**Our usage: Main CLI**
```python
# quickcheck.py provides simple facade
@click.command()
def run(config, deterministic, seed, cases, parallel):
    """Simple interface hiding complexity"""
    # Facade orchestrates complex subsystems
    generator = VariableGenerator(...)
    runner = AgentRunner(...)
    judge = PropertyJudge(...)
    shrinker = get_shrinker()
    reporter = FailureReporter(...)

    # Hide complex workflow
    test_cases = generator.generate(cases)
    results = runner.run_all(test_cases)
    failures = judge.check_all(results)
    minimal = shrinker.shrink_all(failures)
    reporter.report(minimal)
```

**Without facade (client would need to do):**
```python
# User would need to understand all these details
spec = yaml.load(config)
llm = OpenAIAdapter() if not deterministic else StubLLMAdapter()
mcp = MockMCPAdapter(spec['mcp_tools'], seed)
# ... 50 more lines ...
```

**Benefits:**
- Hides complexity
- Easy to use (one command)
- Decouples client from subsystems

---

### 3.6 Observer Pattern (Implicit)

**What it is:**
Define a one-to-many dependency so when one object changes state, all dependents are notified.

**Our implicit usage: Progress updates**
```python
# Progress bar observes task completion
progress = Progress()
task_id = progress.add_task("Running...", total=100)

for future in as_completed(futures):
    result = future.result()
    progress.advance(task_id)  # Notify observer
```

**Conceptual structure:**
```
Subject (Test Executor)
    │
    ├─ attach(ProgressObserver)
    ├─ attach(LogObserver)
    └─ notify() ──┬─> ProgressObserver.update()
                  └─> LogObserver.update()
```

---

## 4. Algorithms

### 4.1 Test Case Generation

**Algorithm: Cartesian Product (for enums)**
```python
# Given variables:
# role: [customer_support, order_specialist]
# task: [order_status, refund_inquiry]

# Generate all combinations:
[
    {role: customer_support, task: order_status},
    {role: customer_support, task: refund_inquiry},
    {role: order_specialist, task: order_status},
    {role: order_specialist, task: refund_inquiry}
]
```

**Implementation:**
```python
import itertools

def generate_enum_combinations(var_specs):
    # Extract enum variables
    enum_vars = {
        name: spec['values']
        for name, spec in var_specs.items()
        if spec['type'] == 'enum'
    }

    # Cartesian product
    names = list(enum_vars.keys())
    values = list(enum_vars.values())

    for combo in itertools.product(*values):
        yield dict(zip(names, combo))

# Example:
# product([A, B], [1, 2]) -> [(A,1), (A,2), (B,1), (B,2)]
```

**Complexity:**
- Time: O(V₁ × V₂ × ... × Vₙ) where Vᵢ is number of values for variable i
- Space: O(n) for iterator (lazy generation)

**Random sampling (for large spaces):**
```python
def sample_combinations(var_specs, n):
    for _ in range(n):
        sample = {}
        for name, spec in var_specs.items():
            if spec['type'] == 'enum':
                sample[name] = random.choice(spec['values'])
        yield sample
```

---

### 4.2 Greedy Shrinking Algorithm

**Goal:** Find minimal failing test case

**Algorithm:**
```
function shrink(failing_case):
    current = failing_case

    while true:
        neighbors = generate_simpler_neighbors(current)

        found_simpler = false
        for neighbor in neighbors:
            if still_fails(neighbor):
                current = neighbor
                found_simpler = true
                break  # Take first simpler failure (greedy)

        if not found_simpler:
            return current  # Local minimum found
```

**Implementation:**
```python
# src/shrinker/classic.py
def shrink(self, failure, spec, runner, judge):
    current = failure['variables']
    original_violations = failure['violations']
    shrink_steps = []

    while True:
        # Generate all neighbors (one variable changed)
        neighbors = self._generate_neighbors(current, spec)

        simpler_found = None
        for neighbor in neighbors:
            # Test if still fails with same violation
            trace = runner.run_agent(neighbor)
            violations = judge.check_properties(neighbor, trace)

            if self._same_violation(violations, original_violations):
                simpler_found = neighbor
                shrink_steps.append({
                    'from': current,
                    'to': neighbor,
                    'changed': self._diff(current, neighbor)
                })
                break

        if simpler_found is None:
            # No simpler failing case exists - we're minimal
            break

        current = simpler_found

    return current, shrink_steps
```

**Simplification rules:**
1. **Enums:** Earlier in list is simpler
   - `returns_specialist` → `customer_support` (if customer_support is first)
2. **Strings:** Shorter is simpler
   - `"Hello world"` → `"Hello"` → `"H"` → `""`

**Example trace:**
```
Initial: {role: "returns_specialist", task: "order_status",
          context: "I need help with order #12345 urgently"}
Step 1:  {role: "customer_support", task: "order_status",  (enum shrink)
          context: "I need help with order #12345 urgently"}
Step 2:  {role: "customer_support", task: "order_status",  (string truncate)
          context: "I need help with order"}
Step 3:  {role: "customer_support", task: "order_status",  (string truncate)
          context: "order"}
Step 4:  Test {role: "order_specialist", ...} ← passes, so Step 3 is minimal
```

**Complexity:**
- Time: O(V × S) where V = variables, S = shrink steps
- Typically: 5-10 shrink steps, so ~50-100 test runs per failure

**Limitations:**
- Finds **local minimum**, not guaranteed global minimum
- Order of shrinking matters (greedy choice)
- Could miss better shrink path

**Why greedy works:**
- Fast and predictable
- Good enough for debugging (any minimal case helps)
- Transparent (easy to explain shrink steps)

---

### 4.3 Failure Clustering (Hashing)

**Goal:** Group similar failures to identify distinct failure modes

**Algorithm: Signature-based clustering**
```python
def cluster_failures(failures):
    clusters = {}  # signature -> list of failures

    for failure in failures:
        signature = compute_signature(failure)
        if signature not in clusters:
            clusters[signature] = []
        clusters[signature].append(failure)

    return clusters

def compute_signature(failure):
    """Create unique ID for failure type"""
    violations = failure['violations']

    # Combine property + severity + description pattern
    signature_parts = []
    for v in violations:
        part = f"{v['property_id']}:{v['severity']}:{extract_pattern(v['description'])}"
        signature_parts.append(part)

    return hashlib.md5('|'.join(sorted(signature_parts)).encode()).hexdigest()
```

**Example:**
```python
# Failure 1
violation = {
    'property_id': 'tool_citation',
    'severity': 'high',
    'description': 'Tool "order_lookup" used but not mentioned'
}
signature = md5("tool_citation:high:tool_used_not_mentioned") = "5eaeb96e"

# Failure 2
violation = {
    'property_id': 'tool_citation',
    'severity': 'high',
    'description': 'Tool "order_lookup" used but not mentioned'  # Same pattern
}
signature = md5("tool_citation:high:tool_used_not_mentioned") = "5eaeb96e"

# Both have same signature → same cluster
```

**Complexity:**
- Time: O(F) where F = number of failures (single pass)
- Space: O(C) where C = number of clusters

**Alternative: Semantic clustering**
```python
def semantic_clustering(failures, threshold=0.8):
    """Use embedding similarity instead of exact match"""
    embeddings = [embed(f['violations'][0]['description']) for f in failures]

    # Compute pairwise cosine similarity
    clusters = []
    for i, emb in enumerate(embeddings):
        found_cluster = False
        for cluster in clusters:
            if cosine_similarity(emb, cluster['centroid']) > threshold:
                cluster['members'].append(failures[i])
                found_cluster = True
                break

        if not found_cluster:
            clusters.append({'centroid': emb, 'members': [failures[i]]})

    return clusters
```

**Trade-offs:**
- Signature-based: Fast, deterministic, but may over-split
- Semantic: Better grouping, but slow and non-deterministic

---

### 4.4 Deterministic Sampling (Seeded PRNG)

**Goal:** Generate "random" values that are reproducible with same seed

**Implementation:**
```python
import random

class VariableGenerator:
    def __init__(self, seed=None):
        self.rng = random.Random(seed)  # Separate RNG instance

    def sample_enum(self, values):
        return self.rng.choice(values)  # Deterministic with seed

    def sample_n_combinations(self, var_specs, n):
        for _ in range(n):
            sample = {}
            for name, spec in var_specs.items():
                sample[name] = self.rng.choice(spec['values'])
            yield sample

# Usage
gen1 = VariableGenerator(seed=42)
samples1 = list(gen1.sample_n_combinations(spec, 10))

gen2 = VariableGenerator(seed=42)
samples2 = list(gen2.sample_n_combinations(spec, 10))

assert samples1 == samples2  # Identical with same seed
```

**Key insight:**
- Use separate `Random()` instance (not global `random`)
- Global random state is shared → threading issues
- Per-instance RNG is thread-safe

**Linear Congruential Generator (Python's `random` uses Mersenne Twister):**
```
X_{n+1} = (a * X_n + c) mod m

Where:
- X_n = current state
- a, c, m = constants (2**19937 for Mersenne Twister)
- X_0 = seed
```

**Reproducibility:**
```
Seed=42 → [X₀=42] → [X₁=...] → [X₂=...] → [...]
Same seed always produces same sequence
```

---

## 5. Data Structures

### 5.1 Dictionaries (Hash Tables)

**Usage everywhere in our project:**
```python
# Configuration
spec = {
    'templates': {...},
    'variables': {...},
    'mcp_tools': [...]
}

# Variable assignments
variables = {
    'role': 'customer_support',
    'task': 'order_status'
}

# Traces
trace = {
    'messages': [...],
    'tool_calls': [...],
    'timing': {...}
}
```

**Why dicts?**
- O(1) average lookup: `spec['variables']`
- Natural for JSON/YAML serialization
- Flexible schema (dynamic keys)

**Implementation (simplified):**
```
Hash Table:
key → hash(key) → index → [bucket] → (key, value)

Example:
'role' → hash('role')=12345 → 12345 % 100 = 45 → bucket[45] → ('role', 'customer_support')
```

**Collision handling:** Python uses open addressing (probing)

---

### 5.2 Lists (Dynamic Arrays)

**Usage:**
```python
# Failure collection
failures = []
for result in results:
    if result['status'] == 'fail':
        failures.append(result)  # O(1) amortized

# Message history
messages = [
    {'role': 'system', 'content': '...'},
    {'role': 'user', 'content': '...'},
    {'role': 'assistant', 'content': '...'}
]
```

**Why lists?**
- Ordered (important for message history)
- O(1) append (amortized)
- O(1) index access: `messages[0]`

**Amortized O(1) append:**
```
List capacity grows by ~1.125x when full:
Initial: [1, 2, 3, 4] (capacity=4)
Append 5: [1, 2, 3, 4, _, _, _, _] (capacity=8, copy old elements)
Append 6: [1, 2, 3, 4, 5, 6, _, _] (no copy, O(1))
```

---

### 5.3 Sets (Hash Sets)

**Usage: Tracking coverage**
```python
# src/reporter/reporter.py
covered_values = set()
for case in test_cases:
    covered_values.add(case['variables']['role'])

# Check if all values covered
all_values = set(['customer_support', 'order_specialist', 'returns_specialist'])
uncovered = all_values - covered_values  # Set difference
```

**Why sets?**
- O(1) membership test: `'role' in covered_values`
- Automatic deduplication
- Set operations (union, intersection, difference)

---

### 5.4 Tuples (Immutable Sequences)

**Usage: Dictionary keys, function returns**
```python
# As dict keys (must be immutable)
cache = {}
key = (var1, var2, var3)  # Tuple is hashable
cache[key] = result

# Multiple return values
def shrink(failure):
    minimal = {...}
    proof = {...}
    return minimal, proof  # Actually a tuple: (minimal, proof)

minimal, proof = shrink(failure)  # Tuple unpacking
```

---

### 5.5 Queues (Thread Communication)

**Implicit in ThreadPoolExecutor:**
```
ThreadPoolExecutor internally uses Queue:

   Main Thread                    Queue              Workers
      │                             │                  │
      ├─ submit(task1) ─────────>  │ [t1]             │
      ├─ submit(task2) ─────────>  │ [t1,t2]          │
      ├─ submit(task3) ─────────>  │ [t1,t2,t3]       │
                                    │                  │
                                    │ <───── take() ── Worker 1 (processes t1)
                                    │ [t2,t3]          │
                                    │ <───── take() ── Worker 2 (processes t2)
```

**Thread-safe queue operations:**
- `put(item)` - Add to queue (blocks if full)
- `get()` - Remove from queue (blocks if empty)
- Both are atomic (no race conditions)

---

### 5.6 OrderedDict (Insertion Order)

**Python 3.7+ dicts are ordered by default:**
```python
# Order is preserved
variables = {
    'role': 'customer_support',
    'task': 'order_status',
    'context': 'Help me'
}

# Iteration is in insertion order
for key in variables:
    print(key)  # role, task, context (in order)
```

**Used in:** YAML output (keeps fields in readable order)

---

## 6. Python-Specific Techniques

### 6.1 List Comprehensions

**Basic:**
```python
# Instead of
squares = []
for x in range(10):
    squares.append(x**2)

# Use
squares = [x**2 for x in range(10)]
```

**In our code:**
```python
# Extract tool names
tools_used = [call['tool'] for call in trace['tool_calls']]

# Generate neighbors
neighbors = [
    {**variables, var_name: new_value}
    for var_name, new_value in simplifications
]
```

**With conditions:**
```python
# Get failed cases
failures = [r for r in results if r['status'] == 'fail']

# Get violations above threshold
critical = [v for v in violations if v['severity'] == 'high']
```

---

### 6.2 Dictionary Comprehensions

**Example:**
```python
# Create dict from pairs
values = [('a', 1), ('b', 2), ('c', 3)]
d = {k: v for k, v in values}

# Filter dict
high_violations = {
    prop: count
    for prop, count in violation_counts.items()
    if count > 10
}

# Transform values
upper = {k: v.upper() for k, v in variables.items()}
```

---

### 6.3 Generators & Yield

**What it is:** Functions that produce values lazily (one at a time)

**Example:**
```python
# Regular function (builds full list in memory)
def generate_all_cases(spec, n):
    cases = []
    for i in range(n):
        case = generate_one_case(spec)
        cases.append(case)
    return cases  # Returns all at once

# Generator (yields one at a time)
def generate_all_cases(spec, n):
    for i in range(n):
        case = generate_one_case(spec)
        yield case  # Returns one, remembers position

# Usage
for case in generate_all_cases(spec, 1000):
    process(case)  # Only one case in memory at a time
```

**Memory savings:**
- Regular: 1000 cases × 5KB = 5MB in memory
- Generator: 1 case × 5KB = 5KB in memory

**In our code:**
```python
# src/generator/generator.py
def generate(self, n):
    """Generate n test cases lazily"""
    for _ in range(n):
        # Yield one case at a time
        yield self._generate_one_case()
```

---

### 6.4 Context Managers (`with` statement)

**What it is:** Automatic resource management (setup/cleanup)

**Example:**
```python
# Without context manager
executor = ThreadPoolExecutor(max_workers=8)
try:
    futures = [executor.submit(work, x) for x in tasks]
    results = [f.result() for f in futures]
finally:
    executor.shutdown()  # Must remember to cleanup

# With context manager
with ThreadPoolExecutor(max_workers=8) as executor:
    futures = [executor.submit(work, x) for x in tasks]
    results = [f.result() for f in futures]
    # Automatic shutdown when exiting 'with' block
```

**How it works:**
```python
class ThreadPoolExecutor:
    def __enter__(self):
        # Setup code
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        # Cleanup code (always runs)
        self.shutdown()
```

**In our code:**
```python
# File I/O
with open('output.json', 'w') as f:
    json.dump(data, f)  # File auto-closes even if exception

# Progress bars
with Progress() as progress:
    task = progress.add_task("Running...", total=100)
    # ...
    # Progress bar auto-closes
```

---

### 6.5 Decorators

**What it is:** Modify or enhance functions

**Example:**
```python
# Timer decorator
def timer(func):
    def wrapper(*args, **kwargs):
        start = time.time()
        result = func(*args, **kwargs)
        elapsed = time.time() - start
        print(f"{func.__name__} took {elapsed:.2f}s")
        return result
    return wrapper

@timer
def slow_function():
    time.sleep(2)

slow_function()  # Prints: slow_function took 2.00s
```

**CLI decorators (Click):**
```python
# quickcheck.py
@click.command()
@click.option('--config', required=True, help='Path to config')
@click.option('--seed', default=None, type=int)
def run(config, seed):
    """Run QuickCheck tests"""
    pass

# Click decorator converts function to CLI command
# Handles argument parsing, validation, help text
```

---

### 6.6 Unpacking & Spreading

**List unpacking:**
```python
first, *rest = [1, 2, 3, 4]
# first = 1, rest = [2, 3, 4]

*head, last = [1, 2, 3, 4]
# head = [1, 2, 3], last = 4
```

**Dict spreading:**
```python
# Copy dict with one change
original = {'a': 1, 'b': 2, 'c': 3}
modified = {**original, 'b': 99}
# modified = {'a': 1, 'b': 99, 'c': 3}

# Merge dicts
d1 = {'a': 1, 'b': 2}
d2 = {'c': 3, 'd': 4}
merged = {**d1, **d2}
# merged = {'a': 1, 'b': 2, 'c': 3, 'd': 4}
```

**In our code (shrinking):**
```python
# Generate neighbor with one variable changed
neighbor = {**variables, var_name: new_value}
# Copies all variables except var_name gets new_value
```

---

### 6.7 Type Hints

**Usage:**
```python
from typing import Dict, List, Any, Optional

def run_agent(
    templates: Dict[str, str],
    variables: Dict[str, Any],
    mcp_tools: List[Dict]
) -> Dict[str, Any]:
    """Run agent and return trace"""
    pass

def shrink(
    failure: Dict[str, Any],
    spec: Dict[str, Any]
) -> tuple[Dict[str, Any], List[Dict]]:
    """Returns (minimal_case, proof)"""
    pass
```

**Benefits:**
- IDE autocomplete
- Static type checking (mypy)
- Self-documentation
- Catch bugs before runtime

---

### 6.8 F-strings

**Formatted string literals:**
```python
# Old way
message = "Tool '%s' used but not mentioned in: %s" % (tool, response)

# F-string
message = f"Tool '{tool}' used but not mentioned in: {response}"

# Expressions in f-strings
message = f"Found {len(failures)} failures ({len(failures)/total*100:.1f}%)"
```

**In our code:**
```python
# Trace references
trace_ref = f"run_{timestamp}_{config_hash}_{mode}_{seed}_traces.json"
trace_location = f'"failure_id": {failure_id}'
```

---

## 7. Software Engineering Principles

### 7.1 SOLID Principles

#### S - Single Responsibility Principle
**Each class has one reason to change**

✅ **Good (our code):**
```python
# src/generator/generator.py
class VariableGenerator:
    """Only responsible for generating test case variables"""
    def generate(self, n): pass

# src/runner/runner.py
class AgentRunner:
    """Only responsible for executing agents"""
    def run_agent(self, variables): pass

# src/judge/judge.py
class PropertyJudge:
    """Only responsible for checking properties"""
    def check_properties(self, trace): pass
```

❌ **Bad:**
```python
class TestRunner:
    """Does everything - violates SRP"""
    def generate_cases(self): pass
    def run_agent(self): pass
    def check_properties(self): pass
    def shrink_failures(self): pass
    def report_results(self): pass
```

---

#### O - Open/Closed Principle
**Open for extension, closed for modification**

✅ **Good:**
```python
# src/shrinker/base.py
class Shrinker:
    """Abstract base - defines interface"""
    def shrink(self, failure): raise NotImplementedError

# Add new shrinker WITHOUT modifying base
class BinarySearchShrinker(Shrinker):
    def shrink(self, failure):
        # New implementation
        pass
```

---

#### L - Liskov Substitution Principle
**Subtypes must be substitutable for base types**

✅ **Good:**
```python
def process_failures(failures, shrinker: Shrinker):
    """Works with ANY Shrinker subclass"""
    for failure in failures:
        minimal = shrinker.shrink(failure)  # Polymorphic call

# Can use any implementation
process_failures(failures, ClassicShrinker())
process_failures(failures, BinarySearchShrinker())
```

---

#### I - Interface Segregation Principle
**Clients shouldn't depend on interfaces they don't use**

✅ **Good:**
```python
class LLMAdapter:
    """Minimal interface"""
    def complete(self, messages): pass
    # Only one method - clients only get what they need

class OpenAIAdapter(LLMAdapter):
    def complete(self, messages):
        return self._call_openai(messages)

    # Private helpers don't pollute interface
    def _call_openai(self, messages): pass
    def _handle_rate_limit(self): pass
```

---

#### D - Dependency Inversion Principle
**Depend on abstractions, not concretions**

✅ **Good:**
```python
class AgentRunner:
    def __init__(self, llm_adapter: LLMAdapter):  # Abstract interface
        self.llm = llm_adapter

    def run_agent(self, variables):
        response = self.llm.complete(messages)  # Don't care which implementation

# Inject dependency
runner = AgentRunner(OpenAIAdapter())  # Real
runner = AgentRunner(StubLLMAdapter())  # Test
```

❌ **Bad:**
```python
class AgentRunner:
    def __init__(self):
        self.llm = OpenAIAdapter()  # Hardcoded concrete class!

    def run_agent(self, variables):
        response = self.llm.complete(messages)  # Can't swap implementation
```

---

### 7.2 DRY (Don't Repeat Yourself)

**Avoid duplication**

❌ **Bad:**
```python
# Checking tool citation in multiple places
if 'order_lookup' in response:
    pass
else:
    violations.append(...)

# Later...
if 'order_lookup' in response:
    pass
else:
    violations.append(...)
```

✅ **Good:**
```python
def check_tool_citation(tools_used, response):
    """Single source of truth"""
    for tool in tools_used:
        if tool not in response:
            return Violation(...)
    return None

# Use everywhere
violation = check_tool_citation(tools, response)
```

---

### 7.3 KISS (Keep It Simple, Stupid)

**Simple solutions are better**

✅ **Good (our shrinker):**
```python
# Simple greedy algorithm
while True:
    neighbors = generate_neighbors(current)
    for neighbor in neighbors:
        if still_fails(neighbor):
            current = neighbor
            break
    else:
        break  # No simpler case found
```

❌ **Over-engineered:**
```python
# Complex hypothesis-style shrinking with multiple strategies,
# caching, multi-phase shrinking, genetic algorithms, etc.
# (Might be better, but harder to understand and debug)
```

---

### 7.4 YAGNI (You Aren't Gonna Need It)

**Don't build features you don't need yet**

✅ **Good:**
- We built mock MCP (sufficient for task)
- Simple signature-based clustering (works well)

❌ **Over-engineering we avoided:**
- Real MCP integration (not needed for testing)
- Web dashboard (CLI is enough)
- Semantic clustering with embeddings (simple hash works)
- Complex shrinking strategies (greedy is sufficient)

---

### 7.5 Separation of Concerns

**Different concerns in different modules**

**Our separation:**
```
Generator   → Concern: Create test inputs
Runner      → Concern: Execute agents
Judge       → Concern: Evaluate correctness
Shrinker    → Concern: Minimize failures
Reporter    → Concern: Present results
```

**Benefits:**
- Easy to test (each module independently)
- Easy to modify (change one without affecting others)
- Easy to understand (focus on one concern at a time)

---

### 7.6 Dependency Injection

**Pass dependencies as parameters instead of creating them internally**

✅ **Good:**
```python
class AgentRunner:
    def __init__(self, llm_adapter, mcp_adapter):
        """Dependencies injected"""
        self.llm = llm_adapter
        self.mcp = mcp_adapter

# Caller controls dependencies
runner = AgentRunner(
    llm_adapter=StubLLMAdapter(),
    mcp_adapter=MockMCPAdapter()
)
```

❌ **Bad:**
```python
class AgentRunner:
    def __init__(self):
        """Creates dependencies internally"""
        self.llm = OpenAIAdapter()  # Hardcoded!
        self.mcp = RealMCPClient()  # Can't swap!
```

**Benefits:**
- Easy to test (inject mocks)
- Easy to configure (inject different implementations)
- Loose coupling

---

## 8. Testing Concepts

### 8.1 Property-Based Testing vs Unit Testing

**Unit Testing (example-based):**
```python
def test_sort():
    assert sort([3, 1, 2]) == [1, 2, 3]
    assert sort([5, 4]) == [4, 5]
    assert sort([1]) == [1]
```

**Property-Based Testing:**
```python
@given(lists(integers()))
def test_sort_properties(xs):
    result = sort(xs)
    # Property 1: Sorted
    assert all(result[i] <= result[i+1] for i in range(len(result)-1))
    # Property 2: Same elements
    assert sorted(xs) == result
    # Property 3: Same length
    assert len(xs) == len(result)
```

**Comparison:**
| Aspect | Unit Testing | Property-Based Testing |
|--------|-------------|----------------------|
| Input | Manually chosen | Automatically generated |
| Coverage | Limited examples | Many random cases |
| Edge cases | Must think of them | Often found automatically |
| Debugging | Easy (known input) | Harder (random input, needs shrinking) |
| Speed | Fast | Slower (many cases) |

---

### 8.2 Test Oracles (continued)

**Types:**

**1. Expected Value Oracle**
```python
assert sort([3, 1, 2]) == [1, 2, 3]  # We know the answer
```

**2. Property Oracle**
```python
result = sort(xs)
assert is_sorted(result)  # Check property, not specific value
```

**3. Differential Oracle**
```python
# Compare against trusted implementation
assert my_sort(xs) == sorted(xs)  # Python's sorted is oracle
```

**4. LLM Oracle (our innovation)**
```python
verdict = llm.evaluate(f"Is this response helpful? {response}")
assert "yes" in verdict.lower()
```

---

### 8.3 Shrinking (detailed)

**Why shrinking matters:**

**Without shrinking:**
```
Failure found:
{
    "role": "returns_specialist",
    "behavior": "be_detailed",
    "task": "order_status",
    "context": "Hi, I placed an order last week for a blue t-shirt size M order #12345 and I want to know the status because it's a gift for my friend's birthday next Tuesday and I'm worried it won't arrive on time. Can you help?"
}
```
→ Hard to debug (many variables, long context)

**With shrinking:**
```
Minimal failure:
{
    "role": "customer_support",
    "behavior": "be_concise",
    "task": "order_status",
    "context": "order 1"
}
```
→ Easy to debug (minimal inputs)

---

### 8.4 Deterministic Testing

**Goal:** Same test run produces same results

**Techniques:**

**1. Seed random number generators**
```python
random.seed(42)
# Every run with seed=42 produces same sequence
```

**2. Stub non-deterministic dependencies**
```python
# Real LLM
response = openai.complete(prompt)  # Non-deterministic

# Stubbed LLM
response = stub.complete(prompt)  # Always returns same response
```

**3. Control time**
```python
# Instead of
timestamp = time.time()  # Different every run

# Use
timestamp = fixed_timestamp  # Same every run
```

**Benefits:**
- Reproducible debugging
- Reliable CI/CD
- Fast (no API calls)

---

## 9. System Design Concepts

### 9.1 Latency vs Throughput

**Latency:** Time to complete one task
**Throughput:** Tasks completed per unit time

**Example:**
- Latency: 500ms to run one test case
- Throughput: 200 test cases in 5 seconds = 40 cases/second

**Our optimization:**
- Serial: Latency=500ms, Throughput=2 cases/sec
- Parallel (8 workers): Latency=500ms, Throughput=16 cases/sec
  - **Throughput improved 8x, latency unchanged**

---

### 9.2 Scalability

**Horizontal scaling:** Add more machines
**Vertical scaling:** Make machine more powerful

**Our approach: Horizontal (parallel workers)**
```python
# 1 worker → 2 cases/sec
# 8 workers → 16 cases/sec
# 16 workers → 32 cases/sec
```

**Amdahl's Law:**
```
Speedup = 1 / ((1 - P) + P/N)

Where:
- P = parallelizable fraction
- N = number of processors

If 90% parallelizable (P=0.9), N=8:
Speedup = 1 / (0.1 + 0.9/8) = 1 / 0.2125 = 4.7x
```

**Bottlenecks:**
- Test generation: Parallelizable ✅
- Test execution: Parallelizable ✅
- Shrinking: Partially parallelizable (each failure independently)
- Reporting: Sequential (writing files)

---

### 9.3 Caching

**What to cache:**
- LLM responses (same prompt → same response)
- Shrinking attempts (tested this neighbor before?)
- Variable generation (seen this combination?)

**Example cache:**
```python
class CachedLLMAdapter:
    def __init__(self, base_adapter):
        self.base = base_adapter
        self.cache = {}

    def complete(self, messages):
        key = hash(str(messages))
        if key not in self.cache:
            self.cache[key] = self.base.complete(messages)
        return self.cache[key]

# Avoid redundant API calls
llm = CachedLLMAdapter(OpenAIAdapter())
```

**Trade-offs:**
- Memory vs speed
- Staleness (cache invalidation)

---

### 9.4 Idempotency

**What it is:** Operation can be repeated without changing result

**Example:**
```python
# Idempotent
def get_order_status(order_id):
    return database.lookup(order_id)
# Call 10 times → same result

# NOT idempotent
def cancel_order(order_id):
    database.delete(order_id)
# Call 10 times → error after first (order already deleted)
```

**In testing:**
- Deterministic mode is idempotent (same seed → same results)
- Running tests doesn't modify system state
- Shrinking is idempotent (shrink again → same minimal case)

---

### 9.5 Error Handling Strategies

**1. Fail Fast**
```python
def generate(self, spec):
    if 'templates' not in spec:
        raise ValueError("Missing 'templates' in spec")
    # Continue only if valid
```

**2. Retry with Backoff**
```python
def call_llm_with_retry(prompt, max_retries=3):
    for i in range(max_retries):
        try:
            return llm.complete(prompt)
        except RateLimitError:
            wait = 2 ** i  # Exponential backoff: 1s, 2s, 4s
            time.sleep(wait)
    raise Exception("Failed after retries")
```

**3. Graceful Degradation**
```python
def check_domain_property(trace):
    try:
        return llm_judge.evaluate(trace)
    except LLMError:
        # Fallback to heuristic
        return heuristic_judge.evaluate(trace)
```

---

### 9.6 Observability

**Three pillars:**

**1. Logging**
```python
logger.info("test_case_started", case_id=123, variables=vars)
logger.error("test_case_failed", case_id=123, error=str(e))
```

**2. Metrics**
```python
metrics.timing("test_execution", duration_ms)
metrics.counter("failures", count=1, property="tool_citation")
```

**3. Tracing**
```python
trace = {
    'trace_id': uuid.uuid4(),
    'messages': [...],
    'tool_calls': [...],
    'timing': {...}
}
```

---

### 9.7 Configuration Management

**Our approach: YAML config files**

**Benefits:**
- Human-readable
- Version-controllable (git)
- Environment-specific (dev.yaml, prod.yaml)
- No code changes to modify behavior

**Example:**
```yaml
# config/spec.yaml
templates:
  system: "You are a {{role}}..."
  user: "Help with {{task}}"

variables:
  role:
    type: enum
    values: [support, specialist]

execution:
  model: gpt-3.5-turbo
  temperature: 0
```

**Alternative approaches:**
- Environment variables (12-factor app)
- Feature flags (LaunchDarkly, etc.)
- Hardcoded constants (bad for flexibility)

---

## 10. Summary Table: Concepts Used

| Category | Concepts Used | Where |
|----------|--------------|-------|
| **Concurrency** | Threading, Thread Pools, Futures, Thread Safety | `quickcheck.py:152` |
| **Design Patterns** | Adapter, Factory, Strategy, Template Method, Facade | `src/llm/adapter.py`, `quickcheck.py:27` |
| **Algorithms** | Cartesian Product, Greedy Shrinking, Hash-based Clustering, Seeded PRNG | `src/generator/`, `src/shrinker/`, `src/reporter/` |
| **Data Structures** | Hash Tables (dict), Dynamic Arrays (list), Hash Sets (set), Tuples, Queues | Throughout codebase |
| **Python Techniques** | Comprehensions, Generators, Context Managers, Decorators, Type Hints | Throughout codebase |
| **SOLID** | All 5 principles applied | Module structure |
| **Other Principles** | DRY, KISS, YAGNI, Separation of Concerns, Dependency Injection | Architecture |
| **Testing** | Property-Based Testing, Test Oracles, Shrinking, Determinism | Core functionality |
| **System Design** | Latency/Throughput, Scalability, Caching, Idempotency, Error Handling | Architecture |

---

## 11. Interview Preparation Checklist

### Before Interview:

- [ ] Review concurrency section (explain ThreadPoolExecutor)
- [ ] Understand all design patterns (be ready to draw UML)
- [ ] Explain greedy shrinking algorithm on whiteboard
- [ ] Know trade-offs (mocks vs real, signature vs semantic clustering)
- [ ] Prepare examples of SOLID principles from codebase
- [ ] Review performance optimization techniques
- [ ] Understand how determinism is achieved
- [ ] Be ready to discuss missing automated tests honestly
- [ ] Know which concepts you'd add with more time
- [ ] Practice explaining property-based testing to non-experts

### Questions You Should Be Able to Answer:

1. "Explain how threading improves performance in your project"
2. "Walk me through the shrinking algorithm"
3. "What design patterns did you use and why?"
4. "How do you ensure thread safety?"
5. "Explain the difference between protocol and domain properties"
6. "How would you scale this to 10,000 test cases?"
7. "What's the time complexity of your clustering algorithm?"
8. "Why did you choose threading over multiprocessing?"
9. "How does the Adapter pattern help with testability?"
10. "What would you do differently with more time?"

---

**Document Version:** 1.0
**Last Updated:** October 13, 2025
**Companion to:** README.md, ANALYSIS.md
