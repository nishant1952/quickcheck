"""
Variable generation for QuickCheck LLM testing
Handles enum sampling, LLM generation, and deterministic stubs
"""
import random
import itertools
import hashlib
from typing import Dict, List, Any, Union, Optional
from jinja2 import Template

from .llm import get_llm_adapter, LLMAdapter

try:
    from hypothesis import strategies as st
    from .shrinker.hypothesis_impl import create_test_case_strategy
    HYPOTHESIS_AVAILABLE = True
except ImportError:
    HYPOTHESIS_AVAILABLE = False


class VariableGenerator:
    """Generates test case variables from specifications"""

    def __init__(
        self,
        variable_spec: Dict[str, Any],
        deterministic: bool = False,
        seed: int = 42,
        use_hypothesis: bool = False,
        llm_adapter: Optional[LLMAdapter] = None
    ):
        """
        Initialize the variable generator.

        Args:
            variable_spec: Dictionary mapping variable names to their specifications
            deterministic: Whether to use deterministic generation (stubs instead of LLM)
            seed: Random seed for reproducible generation
            use_hypothesis: Whether to use Hypothesis library for generation
            llm_adapter: Optional LLM adapter instance (creates one if not provided)
        """
        self.variable_spec = variable_spec
        self.deterministic = deterministic
        self.seed = seed
        self.use_hypothesis = use_hypothesis and HYPOTHESIS_AVAILABLE

        # Use provided adapter or create one
        self.llm_adapter = llm_adapter or get_llm_adapter(
            deterministic=deterministic,
            seed=seed
        )

        if deterministic:
            random.seed(seed)

    def generate_cases(self, count: int) -> List[Dict[str, Any]]:
        """Generate test cases based on variable specifications"""
        if self.use_hypothesis:
            return self._generate_cases_with_hypothesis(count)

        cases = []

        for i in range(count):
            if self.deterministic:
                random.seed(self.seed + i)

            case = self._generate_single_case(case_index=i)
            cases.append(case)

        return cases

    def _generate_single_case(self, case_index: int = 0) -> Dict[str, Any]:
        """Generate a single test case with all variables"""
        case = {}
        # Store case index for deterministic stub generation
        self._current_case_index = case_index

        # First pass: generate enum variables
        for var_name, var_spec in self.variable_spec.items():
            if var_spec.get('type') == 'enum':
                case[var_name] = self._generate_enum_value(var_spec)

        # Second pass: generate dependent/generated variables
        for var_name, var_spec in self.variable_spec.items():
            if var_spec.get('type') == 'generated':
                case[var_name] = self._generate_value(var_spec, case)

        return case

    def _generate_enum_value(self, var_spec: Dict[str, Any]) -> str:
        """Generate value for enum variable"""
        values = var_spec.get('values', [])
        if not values:
            return ''

        return random.choice(values)

    def _generate_value(self, var_spec: Dict[str, Any], context: Dict[str, Any]) -> str:
        """Generate value for generated variable"""
        generator = var_spec.get('generator', 'stub')
        template_str = var_spec.get('template', '')

        # In deterministic mode, always use stubs
        if self.deterministic:
            return self._generate_stub_value(template_str, context)

        # In non-deterministic mode, use LLM if generator is 'llm', otherwise use stub
        if generator == 'llm':
            return self._generate_llm_value(template_str, context)
        else:
            return self._generate_stub_value(template_str, context)

    def _generate_stub_value(self, template_str: str, context: Dict[str, Any]) -> str:
        """Generate deterministic stub value"""
        if not template_str:
            return 'stub_value'

        try:
            template = Template(template_str)
            rendered = template.render(**context)

            # Add deterministic variation based on seed, context, AND case index
            # Use hashlib for determinism across processes (Python's hash() is randomized)
            # Include case_index to ensure each test case gets unique hash even with same context
            case_index = getattr(self, '_current_case_index', 0)
            content = f"{str(sorted(context.items()))}_{self.seed}_{case_index}"
            hash_val = int(hashlib.md5(content.encode()).hexdigest()[:8], 16) % 1000
            return f"{rendered}_{hash_val}"
        except Exception:
            return 'stub_value'

    def _generate_llm_value(self, template_str: str, context: Dict[str, Any]) -> str:
        """Generate value using LLM adapter with bounded prompts"""
        try:
            template = Template(template_str)
            prompt = template.render(**context)

            # Use LLM adapter for generation
            result = self.llm_adapter.generate(
                prompt=prompt,
                max_tokens=30,  # Bounded: limit output length
                temperature=0.7
            )

            return result

        except Exception as e:
            # Fallback to stub if LLM fails
            return self._generate_stub_value(template_str, context)

    def get_variable_domains(self) -> Dict[str, List[Any]]:
        """Get all possible values for each variable (for shrinking)"""
        domains = {}

        for var_name, var_spec in self.variable_spec.items():
            if var_spec.get('type') == 'enum':
                domains[var_name] = var_spec.get('values', [])
            else:
                # For generated variables, we'll use a simplified domain
                domains[var_name] = ['minimal', 'simple', 'basic']

        return domains

    def generate_cartesian_cases(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Generate cartesian product of enum variables (for exhaustive testing)"""
        enum_vars = {}
        generated_vars = {}

        for var_name, var_spec in self.variable_spec.items():
            if var_spec.get('type') == 'enum':
                enum_vars[var_name] = var_spec.get('values', [])
            else:
                generated_vars[var_name] = var_spec

        if not enum_vars:
            return [{}]

        # Generate cartesian product of enum variables
        var_names = list(enum_vars.keys())
        value_lists = [enum_vars[name] for name in var_names]

        cases = []
        for i, combination in enumerate(itertools.product(*value_lists)):
            if i >= limit:
                break

            case = dict(zip(var_names, combination))

            # Add generated variables
            for var_name, var_spec in generated_vars.items():
                case[var_name] = self._generate_value(var_spec, case)

            cases.append(case)

        return cases

    def mutate_case(self, original_case: Dict[str, Any], mutation_rate: float = 0.3) -> Dict[str, Any]:
        """Create a mutated version of a test case"""
        case = original_case.copy()

        for var_name, var_spec in self.variable_spec.items():
            if random.random() < mutation_rate:
                if var_spec.get('type') == 'enum':
                    case[var_name] = self._generate_enum_value(var_spec)
                else:
                    case[var_name] = self._generate_value(var_spec, case)

        return case

    def _generate_cases_with_hypothesis(self, count: int) -> List[Dict[str, Any]]:
        """Generate test cases using Hypothesis strategies"""
        if not HYPOTHESIS_AVAILABLE:
            # Fallback to regular generation
            return [self._generate_single_case() for _ in range(count)]

        # Create the strategy for this spec
        spec = {'variables': self.variable_spec}
        strategy = create_test_case_strategy(spec)

        cases = []
        # Generate examples using Hypothesis
        for i in range(count):
            # Use Hypothesis to generate an example
            example = strategy.example()
            cases.append(example)

        return cases