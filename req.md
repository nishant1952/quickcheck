## Setup Commands

### Python & Environment
```bash
# Python 3.10+ required
python --version  # Verify 3.10+

# Create project
mkdir llm-quickcheck && cd llm-quickcheck
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### Install Dependencies
```bash
pip install pyyaml==6.0.1
pip install pydantic==2.5.0
pip install jinja2==3.1.3
pip install click==8.1.7
pip install litellm==1.48.0
pip install httpx==0.26.0
pip install tenacity==8.2.3
pip install rich==13.7.0

# For local LLM (optional)
pip install ollama==0.1.7

# Development
pip install pytest==7.4.4
pip install black==23.12.1
```

### Repository Structure
```
llm-quickcheck/
├── quickcheck.py          # Main CLI entry point
├── config/
│   ├── spec.yaml         # Test configuration
│   └── examples/         # Example configs
├── src/
│   ├── __init__.py
│   ├── generator.py      # Variable generation
│   ├── runner.py         # Agent execution
│   ├── judge.py          # Property checking
│   ├── shrinker.py       # Failure minimization
│   ├── reporter.py       # Output formatting
│   └── mcp/
│       ├── __init__.py
│       └── mock.py       # MCP mock server
├── tests/
│   ├── test_generator.py
│   ├── test_judge.py
│   └── test_shrinker.py
├── results/              # Output directory
├── cache/                # LLM response cache
├── requirements.txt
└── README.md
```

### Create Initial Files

```bash
# Create structure
mkdir -p src/mcp config/examples tests results cache
touch src/__init__.py src/mcp/__init__.py

# Create requirements.txt
cat > requirements.txt << EOF
pyyaml==6.0.1
pydantic==2.5.0
jinja2==3.1.3
click==8.1.7
litellm==1.48.0
httpx==0.26.0
tenacity==8.2.3
rich==13.7.0
ollama==0.1.7
pytest==7.4.4
EOF
```

### Minimal spec.yaml
```yaml
# config/spec.yaml
templates:
  system: "You are a {{role}} assistant. Always {{behavior}}."
  user: "Help me with {{task}}: {{context}}"

variables:
  role:
    type: enum
    values: [customer_support, technical, general]
  behavior:
    type: enum  
    values: [be_concise, be_detailed]
  task:
    type: enum
    values: [billing, account, technical_issue]
  context:
    type: generated
    generator: stub
    template: "simple context about {{task}}"

mcp_tools:
  - name: database
    mock: true

requirements:
  - id: concise_check
    type: protocol
    description: "Response under 100 words when behavior is be_concise"
  - id: tool_citation
    type: protocol  
    description: "Must cite tool name if used"

sampling:
  strategy: random
  count: 10

execution:
  model: gpt-3.5-turbo
  temperature: 0
  deterministic: true
  seed: 42
```

### Quick Start Script
```bash
# Create main CLI
cat > quickcheck.py << 'EOF'
import click
import yaml
from pathlib import Path

@click.group()
def cli():
    """QuickCheck for LLM Agents"""
    pass

@cli.command()
@click.option('--config', default='config/spec.yaml')
@click.option('--cases', default=10)
@click.option('--deterministic', is_flag=True)
@click.option('--seed', default=42)
def run(config, cases, deterministic, seed):
    """Run test cases"""
    with open(config) as f:
        spec = yaml.safe_load(f)
    click.echo(f"Running {cases} cases from {config}")
    # Implementation here

if __name__ == '__main__':
    cli()
EOF

chmod +x quickcheck.py
```

### Test Setup
```bash
# Verify installation
python quickcheck.py run --help

# Run with mock/deterministic mode (no API costs)
python quickcheck.py run --deterministic --seed 42 --cases 5

# Install Ollama for local LLM (optional)
curl -fsSL https://ollama.com/install.sh | sh
ollama pull llama3.2:3b
```

### Git Repository
```bash
git init
echo "venv/
*.pyc
__pycache__/
results/
cache/
.env" > .gitignore

git add .
git commit -m "Initial QuickCheck setup"
```

## Next Steps
1. Implement `src/generator.py` for variable generation
2. Create `src/mcp/mock.py` for deterministic MCP responses  
3. Build `src/runner.py` to execute agents
4. Add `src/judge.py` for requirement checking
5. Implement `src/shrinker.py` for minimization

Start with deterministic stubs, add real LLM calls later.