#!/usr/bin/env python3
"""
QuickCheck for LLM Agents - Property-based testing harness
"""
import os
import click
import yaml
import json
from pathlib import Path
from typing import Dict, Any, List, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, TaskID

from src.generator import VariableGenerator
from src.runner import AgentRunner, AgentTrace
from src.judge import PropertyJudge, PropertyViolation
from src.shrinker.base import Shrinker
from src.reporter import FailureReporter

console = Console()


def get_shrinker(shrinker_type=None):
    """
    Factory function to get the appropriate shrinker implementation.

    Selects between Classic (greedy, strategy-based) or Hypothesis (automated, sophisticated)
    shrinking algorithms based on configuration.

    Args:
        shrinker_type: Type of shrinker ('classic' or 'hypothesis')
                      If None, uses QUICKCHECK_SHRINKER env var or defaults to 'hypothesis'

    Returns:
        Shrinker: Instance of either TestShrinker (classic) or HypothesisShrinker

    Raises:
        ValueError: If unknown shrinker type is specified
    """
    impl = shrinker_type or os.getenv('QUICKCHECK_SHRINKER', 'hypothesis')

    if impl == 'classic':
        from src.shrinker import ClassicShrinker
        return ClassicShrinker()
    elif impl == 'hypothesis':
        from src.shrinker import HypothesisShrinker
        return HypothesisShrinker()
    else:
        raise ValueError(f"Unknown shrinker implementation: {impl}. Use 'classic' or 'hypothesis'.")


def run_and_judge_one_case(
    case_id: int,
    variables: Dict[str, Any],
    spec: Dict[str, Any],
    runner: AgentRunner,
    judge: PropertyJudge
) -> Dict[str, Any]:
    """
    Execute and evaluate a single test case (used for parallel execution).

    Runs the agent with given variables, captures the trace, and checks for property
    violations. This function is designed to be thread-safe for parallel execution.

    Args:
        case_id: Unique identifier for this test case
        variables: Variable assignments for this test case
        spec: Full test specification including templates and MCP tools
        runner: AgentRunner instance for executing the agent
        judge: PropertyJudge instance for checking properties

    Returns:
        Dict containing:
            - status: 'pass' or 'fail'
            - case_id: Test case identifier
            - variables: Variable assignments used
            - failure: Failure details (if status='fail') including trace and violations
    """
    # Run agent (existing runner.run_agent handles single case)
    trace = runner.run_agent(
        templates=spec.get('templates', {}),
        variables=variables,
        mcp_tools=spec.get('mcp_tools', [])
    )

    # Judge properties (existing judge.check_properties handles single case)
    violations = judge.check_properties(variables, trace)

    if violations:
        return {
            'status': 'fail',
            'failure': {
                'case_id': case_id,
                'variables': variables,
                'trace': trace,
                'violations': violations
            }
        }
    else:
        return {
            'status': 'pass',
            'case_id': case_id,
            'variables': variables
        }


def shrink_one_failure(
    failure: Dict[str, Any],
    spec: Dict[str, Any],
    runner: AgentRunner,
    judge: PropertyJudge,
    shrinker: Shrinker
) -> Dict[str, Any]:
    """
    Minimize a single failing test case to simplest reproducer (parallel-safe).

    Takes a failure and attempts to reduce it to the minimal variable assignment
    that still reproduces the same violations. Handles timeouts and errors gracefully.

    Args:
        failure: Failure dict containing variables, trace, and violations
        spec: Full test specification
        runner: AgentRunner for re-executing shrunk candidates
        judge: PropertyJudge for checking if violations still occur
        shrinker: Shrinker implementation (Classic or Hypothesis)

    Returns:
        Dict containing original failure plus:
            - shrunk_variables: Minimal variable assignment
            - shrunk_trace: Trace from minimal case
            - shrink_steps: List of shrinking steps taken
            - shrink_error: Error message if shrinking failed (optional)
    """
    try:
        # Existing shrinker.shrink_failure handles single failure
        shrunk = shrinker.shrink_failure(
            failure['variables'],
            failure['trace'],
            failure['violations'],
            spec,
            runner,
            judge
        )
        return {
            **failure,
            'shrunk_variables': shrunk.variables,
            'shrunk_trace': shrunk.trace,
            'shrink_steps': shrunk.steps,  # Use detailed steps list instead of count
            'minimality_proof': shrunk.minimality_proof  # Add minimality proof
        }
    except TimeoutError as e:
        return {
            **failure,
            'shrunk_variables': failure['variables'],
            'shrunk_trace': failure['trace'],
            'shrink_steps': [],
            'shrink_error': f"Timeout: {str(e)}"
        }
    except Exception as e:
        return {
            **failure,
            'shrunk_variables': failure['variables'],
            'shrunk_trace': failure['trace'],
            'shrink_steps': [],
            'shrink_error': f"Error: {str(e)}"
        }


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
@click.option('--parallel', '-p', is_flag=True, help='Enable parallel execution')
def run(config, cases, deterministic, seed, output, verbose, shrinker, parallel):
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

    # Get max_workers from config
    max_workers = spec.get('execution', {}).get('max_workers', 1)

    console.print(f"[green]Running {cases} test cases from {config}[/green]")
    console.print(f"[blue]Using {shrinker} shrinker[/blue]")
    if parallel:
        console.print(f"[blue]Parallel execution enabled with {max_workers} workers[/blue]")
    if deterministic:
        console.print(f"[blue]Deterministic mode enabled with seed {seed}[/blue]")

    # Phase 1: Generate test cases (sequential)
    test_cases = generator.generate_cases(cases)

    failures = []
    passes = 0
    all_test_variables = []

    # Phase 2: Run tests (parallel or sequential)
    if parallel and max_workers > 1:
        # Parallel execution
        console.print(f"[cyan]Executing tests in parallel with {max_workers} workers...[/cyan]")

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all test cases
            future_to_case = {
                executor.submit(
                    run_and_judge_one_case,
                    i, variables, spec, runner, judge
                ): i for i, variables in enumerate(test_cases)
            }

            # Collect results as they complete
            with Progress() as progress:
                task = progress.add_task("[green]Running tests...", total=cases)

                for future in as_completed(future_to_case):
                    result = future.result()

                    # Track variables for coverage
                    all_test_variables.append({'variables': result.get('variables',
                                                                       result.get('failure', {}).get('variables'))})

                    if result['status'] == 'fail':
                        failures.append(result['failure'])
                        if verbose:
                            console.print(f"[red]Case {result['failure']['case_id']+1}: FAILED[/red]")
                    else:
                        passes += 1
                        if verbose:
                            console.print(f"[green]Case {result['case_id']+1}: PASSED[/green]")

                    progress.update(task, advance=1)
    else:
        # Sequential execution (original code)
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

    # Phase 3: Shrink failures (parallel or sequential)
    if failures:
        console.print(f"[yellow]Shrinking {len(failures)} failures...[/yellow]")
        shrunk_failures = []

        if parallel and max_workers > 1:
            # Parallel shrinking
            console.print(f"[cyan]Shrinking in parallel with {max_workers} workers...[/cyan]")

            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                # Submit all shrinking tasks
                future_to_failure = {
                    executor.submit(
                        shrink_one_failure,
                        failure, spec, runner, judge, shrinker_impl
                    ): i for i, failure in enumerate(failures)
                }

                # Collect results as they complete
                with Progress() as progress:
                    task = progress.add_task("[yellow]Shrinking...", total=len(failures))

                    for future in as_completed(future_to_failure):
                        result = future.result()
                        shrunk_failures.append(result)

                        if 'shrink_error' in result and verbose:
                            console.print(f"[red]Shrinking error: {result['shrink_error']}[/red]")

                        progress.update(task, advance=1)
        else:
            # Sequential shrinking (original code)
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
                        'shrink_steps': shrunk.steps,  # Use detailed steps list instead of count
                        'minimality_proof': shrunk.minimality_proof  # Add minimality proof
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