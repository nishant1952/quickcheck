#!/usr/bin/env python3
"""
QuickCheck for LLM Agents - Property-based testing harness
"""
import os
import click
import yaml
import json
from pathlib import Path
from typing import Dict, Any
from rich.console import Console
from rich.table import Table

from src.generator import VariableGenerator
from src.runner import AgentRunner
from src.judge import PropertyJudge
from src.shrinker.base import Shrinker
from src.reporter import FailureReporter

console = Console()


def get_shrinker(shrinker_type: str = None) -> Shrinker:
    """
    Factory function to get the appropriate shrinker implementation

    Args:
        shrinker_type: Type of shrinker ('classic' or 'hypothesis')
                      If None, uses QUICKCHECK_SHRINKER env var or defaults to 'hypothesis'

    Returns:
        Shrinker instance
    """
    impl = shrinker_type or os.getenv('QUICKCHECK_SHRINKER', 'hypothesis')

    if impl == 'classic':
        from src.shrinker_old import TestShrinker
        return TestShrinker()
    elif impl == 'hypothesis':
        from src.shrinker import HypothesisShrinker
        return HypothesisShrinker()
    else:
        raise ValueError(f"Unknown shrinker implementation: {impl}. Use 'classic' or 'hypothesis'.")

@click.group()
def cli():
    """QuickCheck for LLM Agents - Property-based testing harness"""
    pass

@cli.command()
@click.option('--config', '-c', default='config/spec.yaml', help='Configuration file path')
@click.option('--cases', '-n', default=10, help='Number of test cases to generate')
@click.option('--deterministic', '-d', is_flag=True, help='Use deterministic mode with seeded generation')
@click.option('--seed', '-s', default=42, help='Random seed for deterministic mode')
@click.option('--output', '-o', default='results', help='Output directory for results')
@click.option('--verbose', '-v', is_flag=True, help='Verbose output')
@click.option('--shrinker', type=click.Choice(['classic', 'hypothesis']), default='hypothesis', help='Shrinker implementation to use')
def run(config, cases, deterministic, seed, output, verbose, shrinker):
    """Run property-based tests on LLM agent"""

    # Load configuration
    config_path = Path(config)
    if not config_path.exists():
        console.print(f"[red]Error: Config file {config} not found[/red]")
        return

    with open(config_path) as f:
        spec = yaml.safe_load(f)

    # Initialize components
    generator = VariableGenerator(spec.get('variables', {}), deterministic=deterministic, seed=seed)
    runner = AgentRunner(spec.get('execution', {}), deterministic=deterministic)
    judge = PropertyJudge(spec.get('requirements', []), deterministic=deterministic)
    shrinker_impl = get_shrinker(shrinker)
    reporter = FailureReporter(output_dir=output)

    console.print(f"[green]Running {cases} test cases from {config}[/green]")
    console.print(f"[blue]Using {shrinker} shrinker[/blue]")
    if deterministic:
        console.print(f"[blue]Deterministic mode enabled with seed {seed}[/blue]")

    # Generate test cases
    test_cases = generator.generate_cases(cases)

    failures = []
    passes = 0
    all_test_variables = []

    with console.status("[bold green]Running test cases...") as status:
        for i, variables in enumerate(test_cases):
            status.update(f"[bold green]Running test case {i+1}/{cases}")

            # Track all variables for coverage calculation
            all_test_variables.append({'variables': variables})

            # Run agent
            trace = runner.run_agent(
                templates=spec.get('templates', {}),
                variables=variables,
                mcp_tools=spec.get('mcp_tools', [])
            )

            # Judge properties
            violations = judge.check_properties(variables, trace)

            if violations:
                failures.append({
                    'case_id': i,
                    'variables': variables,
                    'trace': trace,
                    'violations': violations
                })
                if verbose:
                    console.print(f"[red]Case {i+1}: FAILED ({len(violations)} violations)[/red]")
            else:
                passes += 1
                if verbose:
                    console.print(f"[green]Case {i+1}: PASSED[/green]")

    # Shrink failures with timeout
    if failures:
        console.print(f"[yellow]Shrinking {len(failures)} failures...[/yellow]")
        shrunk_failures = []

        for i, failure in enumerate(failures):
            console.print(f"[yellow]Shrinking failure {i+1}/{len(failures)}...[/yellow]")
            try:
                shrunk = shrinker_impl.shrink_failure(
                    failure['variables'],
                    failure['trace'],
                    failure['violations'],
                    spec,
                    runner,
                    judge
                )
                shrunk_failures.append({
                    **failure,
                    'shrunk_variables': shrunk.variables,
                    'shrunk_trace': shrunk.trace,
                    'shrink_steps': shrunk.shrink_steps
                })
            except TimeoutError as e:
                console.print(f"[red]Shrinking timeout: {str(e)}[/red]")
                shrunk_failures.append({
                    **failure,
                    'shrunk_variables': failure['variables'],
                    'shrunk_trace': failure['trace'],
                    'shrink_steps': []
                })

        # Cluster and report failures
        report = reporter.generate_report(
            spec=spec,
            total_cases=cases,
            passes=passes,
            failures=shrunk_failures,
            deterministic=deterministic,
            seed=seed if deterministic else None,
            all_variables=all_test_variables
        )

        console.print(f"[red]Found {len(failures)} failures[/red]")
        console.print(f"[blue]Report saved to {report['output_files']}[/blue]")

        # Show summary table
        table = Table(title="Failure Summary")
        table.add_column("Property", style="cyan")
        table.add_column("Failures", justify="right", style="red")
        table.add_column("Example", style="yellow")

        for cluster in report['failure_clusters']:
            table.add_row(
                cluster['property'],
                str(cluster['count']),
                cluster['minimal_example'][:50] + "..." if len(cluster['minimal_example']) > 50 else cluster['minimal_example']
            )

        console.print(table)

    else:
        console.print(f"[green]All {cases} test cases passed![/green]")
        # Still generate a report for successful runs
        report = reporter.generate_report(
            spec=spec,
            total_cases=cases,
            passes=passes,
            failures=[],
            deterministic=deterministic,
            seed=seed if deterministic else None,
            all_variables=all_test_variables
        )
        console.print(f"[blue]Report saved to {report['output_files']}[/blue]")

@cli.command()
@click.argument('config_path')
def validate(config_path: str):
    """Validate a configuration file"""
    try:
        with open(config_path) as f:
            spec = yaml.safe_load(f)

        # Basic validation
        required_sections = ['templates', 'variables', 'requirements']
        missing = [section for section in required_sections if section not in spec]

        if missing:
            console.print(f"[red]Missing required sections: {', '.join(missing)}[/red]")
            return

        console.print(f"[green]Configuration {config_path} is valid[/green]")

        # Show summary
        table = Table(title="Configuration Summary")
        table.add_column("Section", style="cyan")
        table.add_column("Count", justify="right", style="green")

        table.add_row("Variables", str(len(spec.get('variables', {}))))
        table.add_row("Requirements", str(len(spec.get('requirements', []))))
        table.add_row("MCP Tools", str(len(spec.get('mcp_tools', []))))

        console.print(table)

    except Exception as e:
        console.print(f"[red]Invalid configuration: {e}[/red]")

@cli.command()
@click.option('--name', default='example', help='Example configuration name')
def init(name: str):
    """Initialize a new configuration file"""
    config_dir = Path('config')
    config_dir.mkdir(exist_ok=True)

    config_path = config_dir / f'{name}.yaml'

    example_config = {
        'templates': {
            'system': 'You are a {{role}} assistant. Always {{behavior}}.',
            'user': 'Help me with {{task}}: {{context}}'
        },
        'variables': {
            'role': {
                'type': 'enum',
                'values': ['customer_support', 'technical', 'general']
            },
            'behavior': {
                'type': 'enum',
                'values': ['be_concise', 'be_detailed']
            },
            'task': {
                'type': 'enum',
                'values': ['billing', 'account', 'technical_issue']
            },
            'context': {
                'type': 'generated',
                'generator': 'stub',
                'template': 'simple context about {{task}}'
            }
        },
        'mcp_tools': [
            {
                'name': 'database',
                'mock': True
            }
        ],
        'requirements': [
            {
                'id': 'concise_check',
                'type': 'protocol',
                'description': 'Response under 100 words when behavior is be_concise'
            },
            {
                'id': 'tool_citation',
                'type': 'protocol',
                'description': 'Must cite tool name if used'
            }
        ],
        'sampling': {
            'strategy': 'random',
            'count': 10
        },
        'execution': {
            'model': 'claude-3-haiku-20240307',
            'temperature': 0,
            'deterministic': True,
            'seed': 42,
            'max_tokens': 1024
        }
    }

    with open(config_path, 'w') as f:
        yaml.dump(example_config, f, default_flow_style=False, indent=2)

    console.print(f"[green]Created example configuration at {config_path}[/green]")

if __name__ == '__main__':
    cli()