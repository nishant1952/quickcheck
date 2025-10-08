"""
Failure clustering and report generation
Creates machine-readable outputs with failure analysis
"""
import json
import yaml
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional
import hashlib

from ..judge import PropertyViolation


class FailureCluster:
    """Represents a cluster of similar failures"""

    def __init__(self, cluster_id: str, property_id: str, description: str):
        self.cluster_id = cluster_id
        self.property_id = property_id
        self.description = description
        self.failures = []
        self.minimal_example = None
        self.frequency = 0

    def add_failure(self, failure: Dict[str, Any]):
        """Add a failure to this cluster"""
        self.failures.append(failure)
        self.frequency = len(self.failures)

        # Update minimal example (shortest evidence)
        violations = failure.get('violations', [])
        if violations:
            violation = violations[0]
            if hasattr(violation, 'evidence'):
                evidence = violation.evidence
            else:
                evidence = violation.get('evidence', '')

            if self.minimal_example is None:
                self.minimal_example = evidence
            elif len(evidence) < len(self.minimal_example):
                self.minimal_example = evidence

    def to_dict(self) -> Dict[str, Any]:
        return {
            'cluster_id': self.cluster_id,
            'property': self.property_id,
            'description': self.description,
            'count': self.frequency,
            'minimal_example': self.minimal_example,
            'failures': self.failures
        }


class FailureReporter:
    """Generates comprehensive failure reports"""

    def __init__(self, output_dir: str = 'results'):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)

    def generate_report(self, spec: Dict[str, Any], total_cases: int, passes: int,
                       failures: List[Dict[str, Any]], deterministic: bool = True,
                       seed: Optional[int] = None, all_variables: List[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Generate comprehensive test report with clustering and coverage analysis.

        Creates multiple output files (YAML summary, JSON detailed, traces, reproducers, coverage)
        and clusters similar failures together for easier analysis.

        Args:
            spec: Full test specification
            total_cases: Total number of test cases run
            passes: Number of passing test cases
            failures: List of failure dicts with shrunk results
            deterministic: Whether this was a deterministic run
            seed: Random seed used (if deterministic)
            all_variables: List of all test case variables for coverage calculation

        Returns:
            Dict containing:
                - metadata: Run information
                - summary: Pass/fail statistics
                - failure_clusters: Grouped failures by property
                - coverage: Variable and property coverage stats
                - raw_failures: Complete failure data
                - output_files: Paths to generated report files
        """

        timestamp = datetime.now().isoformat()
        run_id = self._generate_run_id(spec, deterministic, seed)

        # Cluster failures
        clusters = self._cluster_failures(failures)

        # Generate coverage stats
        coverage = self._calculate_coverage(spec, total_cases, failures, all_variables)

        # Create report structure
        report = {
            'metadata': {
                'run_id': run_id,
                'timestamp': timestamp,
                'total_cases': total_cases,
                'passes': passes,
                'failures': len(failures),
                'deterministic': deterministic,
                'seed': seed,
                'config_hash': self._hash_config(spec)
            },
            'summary': {
                'pass_rate': passes / total_cases if total_cases > 0 else 0,
                'failure_rate': len(failures) / total_cases if total_cases > 0 else 0,
                'unique_failure_modes': len(clusters),
                'properties_tested': len(spec.get('requirements', [])),
                'properties_violated': len(set(self._get_violated_properties(failures)))
            },
            'failure_clusters': [cluster.to_dict() for cluster in clusters],
            'coverage': coverage,
            'raw_failures': failures
        }

        # Save report files
        output_files = self._save_report_files(report, run_id)
        report['output_files'] = output_files

        return report

    def _cluster_failures(self, failures: List[Dict[str, Any]]) -> List[FailureCluster]:
        """Cluster failures by violation signatures and similarity"""
        clusters_map = {}

        for failure in failures:
            violations = failure.get('violations', [])

            for violation in violations:
                # Create signature for clustering
                signature = self._create_violation_signature(violation)

                if signature not in clusters_map:
                    if hasattr(violation, 'property_id'):
                        prop_id = violation.property_id
                        desc = violation.description
                    else:
                        prop_id = violation.get('property_id', 'unknown')
                        desc = violation.get('description', 'Unknown violation')

                    clusters_map[signature] = FailureCluster(
                        cluster_id=signature,
                        property_id=prop_id,
                        description=desc
                    )

                clusters_map[signature].add_failure(failure)

        return list(clusters_map.values())

    def _create_violation_signature(self, violation) -> str:
        """Create a signature for violation clustering"""
        if hasattr(violation, 'property_id'):
            property_id = violation.property_id
            severity = violation.severity
            description = violation.description
        else:
            property_id = violation.get('property_id', 'unknown')
            severity = violation.get('severity', 'medium')
            description = violation.get('description', '')

        # Create hash from key components
        sig_data = "{}:{}:{}".format(property_id, severity, description[:50])
        return hashlib.md5(sig_data.encode()).hexdigest()[:8]

    def _calculate_coverage(self, spec: Dict[str, Any], total_cases: int,
                          failures: List[Dict[str, Any]], all_variables: List[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Calculate coverage statistics"""
        variable_specs = spec.get('variables', {})
        requirements = spec.get('requirements', [])

        # Use all_variables if provided, otherwise fall back to failures only
        cases_to_analyze = all_variables if all_variables else failures

        # Variable coverage
        variable_coverage = {}
        for var_name, var_spec in variable_specs.items():
            if var_spec.get('type') == 'enum':
                values = var_spec.get('values', [])
                used_values = set()

                # Collect used values from all cases
                for case in cases_to_analyze:
                    variables = case.get('variables', case)  # Handle both case and failure formats
                    if var_name in variables:
                        used_values.add(variables[var_name])

                variable_coverage[var_name] = {
                    'total_values': len(values),
                    'covered_values': len(used_values),
                    'coverage_percent': len(used_values) / len(values) * 100 if values else 0,
                    'uncovered_values': list(set(values) - used_values)
                }

        # Property coverage
        property_coverage = {}
        violated_properties = self._get_violated_properties(failures)

        for requirement in requirements:
            prop_id = requirement.get('id', 'unknown')
            property_coverage[prop_id] = {
                'tested': True,  # All properties are tested
                'violated': prop_id in violated_properties,
                'violation_count': violated_properties.count(prop_id)
            }

        return {
            'variables': variable_coverage,
            'properties': property_coverage,
            'total_combinations_tested': total_cases
        }

    def _get_violated_properties(self, failures: List[Dict[str, Any]]) -> List[str]:
        """Get list of all violated property IDs"""
        violated = []
        for failure in failures:
            for violation in failure.get('violations', []):
                if hasattr(violation, 'property_id'):
                    violated.append(violation.property_id)
                else:
                    violated.append(violation.get('property_id', 'unknown'))
        return violated

    def _generate_run_id(self, spec: Dict[str, Any], deterministic: bool, seed: Optional[int]) -> str:
        """Generate unique run ID"""
        config_hash = self._hash_config(spec)[:8]
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

        if deterministic and seed is not None:
            return f"run_{timestamp}_{config_hash}_det_{seed}"
        else:
            return f"run_{timestamp}_{config_hash}_rand"

    def _hash_config(self, spec: Dict[str, Any]) -> str:
        """Create hash of configuration"""
        # Remove non-deterministic elements for hashing
        config_for_hash = {
            'templates': spec.get('templates', {}),
            'variables': spec.get('variables', {}),
            'requirements': spec.get('requirements', [])
        }
        config_str = json.dumps(config_for_hash, sort_keys=True)
        return hashlib.md5(config_str.encode()).hexdigest()

    def _save_report_files(self, report: Dict[str, Any], run_id: str) -> Dict[str, str]:
        """Save report to multiple file formats"""
        output_files = {}

        # Main summary report (YAML) - simplified version
        summary_file = self.output_dir / f"{run_id}_summary.yaml"

        # Create simplified failure clusters for summary (less verbose)
        simplified_clusters = self._simplify_clusters_for_summary(report['failure_clusters'], run_id)

        summary_data = {
            'metadata': report['metadata'],
            'summary': report['summary'],
            'failure_clusters': simplified_clusters
        }

        # Serialize objects to dicts before YAML dump
        serializable_summary = self._make_serializable(summary_data)

        with open(summary_file, 'w') as f:
            yaml.dump(serializable_summary, f, default_flow_style=False, indent=2)
        output_files['summary'] = str(summary_file)

        # Detailed report (JSON) - use trace references to avoid duplication
        detailed_file = self.output_dir / f"{run_id}_detailed.json"

        # Create a detailed report with trace references instead of full traces
        detailed_report = self._create_detailed_report_with_refs(report, run_id)

        with open(detailed_file, 'w') as f:
            json.dump(detailed_report, f, indent=2, default=str)
        output_files['detailed'] = str(detailed_file)

        # Minimal reproducers (YAML)
        repro_file = self.output_dir / f"{run_id}_reproducers.yaml"
        reproducers = []

        for cluster in report['failure_clusters']:
            if cluster['failures']:
                # Get the first failure as representative
                failure = cluster['failures'][0]
                repro = {
                    'cluster_id': cluster['cluster_id'],
                    'property': cluster['property'],
                    'variables': failure.get('shrunk_variables', failure.get('variables', {})),
                    'violation': cluster['description'],
                    'evidence': cluster['minimal_example']
                }

                # Include minimality proof if available
                minimality_proof = failure.get('minimality_proof', {})
                if minimality_proof:
                    passing_neighbors = minimality_proof.get('passing_neighbors', [])
                    if passing_neighbors:
                        repro['minimality_proof'] = {
                            'is_minimal': True,
                            'reason': f'Changing any of {len(passing_neighbors)} tested variables makes the test pass',
                            'passing_neighbors': passing_neighbors
                        }
                    else:
                        repro['minimality_proof'] = {
                            'is_minimal': False,
                            'reason': 'No passing neighbors found (may already be at simplest form or all neighbors still fail)'
                        }

                reproducers.append(repro)

        with open(repro_file, 'w') as f:
            yaml.dump({'minimal_reproducers': reproducers}, f, default_flow_style=False, indent=2)
        output_files['reproducers'] = str(repro_file)

        # Coverage report (JSON)
        coverage_file = self.output_dir / f"{run_id}_coverage.json"
        with open(coverage_file, 'w') as f:
            json.dump(report['coverage'], f, indent=2)
        output_files['coverage'] = str(coverage_file)

        # Traces (for failures with full execution traces)
        if report['raw_failures']:
            traces_file = self.output_dir / f"{run_id}_traces.json"
            traces_data = []

            for i, failure in enumerate(report['raw_failures']):
                # Serialize trace object
                trace = failure.get('trace')
                if hasattr(trace, 'to_dict'):
                    trace_dict = trace.to_dict()
                else:
                    trace_dict = {}

                # Serialize violation objects
                violations = failure.get('violations', [])
                violations_list = []
                for violation in violations:
                    if hasattr(violation, 'to_dict'):
                        violations_list.append(violation.to_dict())
                    else:
                        violations_list.append(violation)

                # Use case_id from failure, not loop index
                case_id = failure.get('case_id', i)
                trace_data = {
                    'failure_id': case_id,
                    'variables': failure.get('variables', {}),
                    'trace': trace_dict,
                    'violations': violations_list
                }
                traces_data.append(trace_data)

            with open(traces_file, 'w') as f:
                json.dump(traces_data, f, indent=2, default=str)
            output_files['traces'] = str(traces_file)

        return output_files

    def _simplify_clusters_for_summary(self, clusters: List[Dict[str, Any]], run_id: str) -> List[Dict[str, Any]]:
        """
        Create simplified version of clusters for summary.yaml.
        Reduces verbosity by only showing key information and references.
        """
        simplified = []

        for cluster in clusters:
            cluster_copy = {
                'cluster_id': cluster['cluster_id'],
                'property': cluster['property'],
                'description': cluster['description'],
                'count': cluster['count'],
                'minimal_example': cluster['minimal_example'][:200] + '...' if len(cluster['minimal_example']) > 200 else cluster['minimal_example'],
                'failures': []
            }

            # Only include first failure as example (not all failures)
            if cluster['failures']:
                failure = cluster['failures'][0]

                case_id = failure.get('case_id', 0)
                simplified_failure = {
                    'case_id': case_id,
                    'original_variables': failure.get('variables', {}),
                    'shrunk_variables': failure.get('shrunk_variables', failure.get('variables', {})),
                    'shrink_stats': {
                        'steps': failure.get('shrink_metadata', {}).get('shrink_steps', 0),
                        'time': round(failure.get('shrink_metadata', {}).get('shrink_time', 0), 3)
                    },
                    'trace_ref': f"{run_id}_traces.json",  # IDE-clickable
                    'trace_search': f'"failure_id": {case_id}',  # Copy this to search in traces file
                    'full_details': f"{run_id}_detailed.json"  # IDE-clickable
                }

                # Include simplified minimality proof (just the count)
                if 'minimality_proof' in failure:
                    min_proof = failure['minimality_proof']
                    passing_neighbors = min_proof.get('passing_neighbors', [])
                    simplified_failure['minimality_proof'] = {
                        'is_minimal': len(passing_neighbors) > 0,
                        'passing_neighbors_count': len(passing_neighbors),
                        'details': f"{run_id}_detailed.json"  # IDE-clickable
                    }

                cluster_copy['failures'].append(simplified_failure)

            simplified.append(cluster_copy)

        return simplified

    def _create_detailed_report_with_refs(self, report: Dict[str, Any], run_id: str) -> Dict[str, Any]:
        """
        Create detailed report with trace references instead of embedding full traces.
        This reduces file size significantly by linking to traces.json instead of duplicating data.
        """
        detailed = {
            'metadata': report['metadata'],
            'summary': report['summary'],
            'failure_clusters': []
        }

        # Create trace filename for reference
        traces_file = f"{run_id}_traces.json"

        # Process each cluster
        for cluster in report['failure_clusters']:
            cluster_copy = {
                'cluster_id': cluster['cluster_id'],
                'property': cluster['property'],
                'description': cluster['description'],
                'count': cluster['count'],
                'minimal_example': cluster['minimal_example'],
                'failures': []
            }

            # For each failure, replace full trace with reference
            for i, failure in enumerate(cluster['failures']):
                failure_id = failure.get('case_id', i)
                failure_copy = {
                    'case_id': failure_id,
                    'variables': failure.get('variables', {}),
                    'trace_ref': traces_file,  # IDE-clickable file path
                    'trace_location': f'"failure_id": {failure_id}',  # Exact grep pattern to search
                    'violations': self._make_serializable(failure.get('violations', []))
                }

                # Include shrunk variables if available
                if 'shrunk_variables' in failure:
                    failure_copy['shrunk_variables'] = failure['shrunk_variables']

                # Include shrink metadata (without full step traces)
                if 'shrink_metadata' in failure:
                    shrink_meta = failure['shrink_metadata']
                    failure_copy['shrink_metadata'] = {
                        'shrink_steps': shrink_meta.get('shrink_steps', 0),
                        'shrink_time': shrink_meta.get('shrink_time', 0)
                    }

                # Include minimality proof
                if 'minimality_proof' in failure:
                    failure_copy['minimality_proof'] = failure['minimality_proof']

                cluster_copy['failures'].append(failure_copy)

            detailed['failure_clusters'].append(cluster_copy)

        return detailed

    def _make_serializable(self, data):
        """Convert objects to serializable dictionaries"""
        if hasattr(data, 'to_dict'):
            return data.to_dict()
        elif isinstance(data, dict):
            return {k: self._make_serializable(v) for k, v in data.items()}
        elif isinstance(data, (list, tuple)):
            return [self._make_serializable(item) for item in data]
        else:
            return data