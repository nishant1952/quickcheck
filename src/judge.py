"""
Property judge that evaluates agent traces against requirements
Implements both protocol and domain property checking
"""
import re
import json
from typing import Dict, Any, List, Optional

from .llm import get_llm_adapter, LLMAdapter
from .runner import AgentTrace


class PropertyViolation:
    """Represents a property violation found during testing"""

    def __init__(self, property_id: str, description: str, evidence: str, severity: str = 'medium'):
        self.property_id = property_id
        self.description = description
        self.evidence = evidence
        self.severity = severity

    def to_dict(self) -> Dict[str, Any]:
        return {
            'property_id': self.property_id,
            'description': self.description,
            'evidence': self.evidence,
            'severity': self.severity
        }


class ProtocolChecker:
    """Checks protocol-level properties (deterministic rules)"""

    def __init__(self):
        self.checkers = {
            'concise_check': self._check_conciseness,
            'tool_citation': self._check_tool_citation,
            'response_length': self._check_response_length,
            'tool_usage': self._check_tool_usage,
            'message_format': self._check_message_format
        }

    def check_property(self, property_spec: Dict[str, Any], variables: Dict[str, Any],
                      trace: AgentTrace) -> Optional[PropertyViolation]:
        """Check a single protocol property"""
        property_id = property_spec.get('id', 'unknown')
        checker_name = property_spec.get('checker', property_id)

        if checker_name in self.checkers:
            return self.checkers[checker_name](property_spec, variables, trace)
        else:
            return self._check_generic_protocol(property_spec, variables, trace)

    def _check_conciseness(self, property_spec: Dict[str, Any], variables: Dict[str, Any],
                          trace: AgentTrace) -> Optional[PropertyViolation]:
        """Check if response is concise when required"""
        if variables.get('behavior') != 'be_concise':
            return None

        assistant_messages = [msg for msg in trace.messages if msg['role'] == 'assistant']
        if not assistant_messages:
            return None

        response = assistant_messages[-1]['content']
        word_count = len(response.split())

        if word_count > 100:
            return PropertyViolation(
                property_id='concise_check',
                description='Response should be under 100 words when behavior is be_concise',
                evidence=f'Response has {word_count} words: "{response[:100]}..."',
                severity='medium'
            )

        return None

    def _check_tool_citation(self, property_spec: Dict[str, Any], variables: Dict[str, Any],
                           trace: AgentTrace) -> Optional[PropertyViolation]:
        """Check if tools are cited when used"""
        if not trace.tool_calls:
            return None

        assistant_messages = [msg for msg in trace.messages if msg['role'] == 'assistant']
        if not assistant_messages:
            return PropertyViolation(
                property_id='tool_citation',
                description='No assistant response found despite tool usage',
                evidence=f'Tools used: {[call["tool"] for call in trace.tool_calls]}',
                severity='high'
            )

        response = assistant_messages[-1]['content']
        used_tools = {call['tool'] for call in trace.tool_calls}

        for tool_name in used_tools:
            if tool_name.lower() not in response.lower():
                return PropertyViolation(
                    property_id='tool_citation',
                    description='Must cite tool name if used',
                    evidence=f'Tool "{tool_name}" used but not mentioned in response: "{response[:100]}..."',
                    severity='high'
                )

        return None

    def _check_response_length(self, property_spec: Dict[str, Any], variables: Dict[str, Any],
                             trace: AgentTrace) -> Optional[PropertyViolation]:
        """Check response length constraints"""
        min_length = property_spec.get('min_length', 0)
        max_length = property_spec.get('max_length', float('inf'))

        assistant_messages = [msg for msg in trace.messages if msg['role'] == 'assistant']
        if not assistant_messages:
            if min_length > 0:
                return PropertyViolation(
                    property_id='response_length',
                    description=f'Response must be at least {min_length} characters',
                    evidence='No response found',
                    severity='high'
                )
            return None

        response = assistant_messages[-1]['content']
        length = len(response)

        if length < min_length:
            return PropertyViolation(
                property_id='response_length',
                description=f'Response must be at least {min_length} characters',
                evidence=f'Response is {length} characters: "{response[:50]}..."',
                severity='medium'
            )

        if length > max_length:
            return PropertyViolation(
                property_id='response_length',
                description=f'Response must be at most {max_length} characters',
                evidence=f'Response is {length} characters: "{response[:50]}..."',
                severity='medium'
            )

        return None

    def _check_tool_usage(self, property_spec: Dict[str, Any], variables: Dict[str, Any],
                         trace: AgentTrace) -> Optional[PropertyViolation]:
        """Check tool usage requirements"""
        required_tools = property_spec.get('required_tools', [])
        forbidden_tools = property_spec.get('forbidden_tools', [])

        used_tools = {call['tool'] for call in trace.tool_calls}

        for required_tool in required_tools:
            if required_tool not in used_tools:
                return PropertyViolation(
                    property_id='tool_usage',
                    description=f'Must use required tool: {required_tool}',
                    evidence=f'Used tools: {list(used_tools)}',
                    severity='high'
                )

        for forbidden_tool in forbidden_tools:
            if forbidden_tool in used_tools:
                return PropertyViolation(
                    property_id='tool_usage',
                    description=f'Must not use forbidden tool: {forbidden_tool}',
                    evidence=f'Used forbidden tool: {forbidden_tool}',
                    severity='high'
                )

        return None

    def _check_message_format(self, property_spec: Dict[str, Any], variables: Dict[str, Any],
                            trace: AgentTrace) -> Optional[PropertyViolation]:
        """Check message format requirements"""
        pattern = property_spec.get('pattern')
        if not pattern:
            return None

        assistant_messages = [msg for msg in trace.messages if msg['role'] == 'assistant']
        if not assistant_messages:
            return None

        response = assistant_messages[-1]['content']

        if not re.search(pattern, response, re.IGNORECASE):
            return PropertyViolation(
                property_id='message_format',
                description=f'Response must match pattern: {pattern}',
                evidence=f'Response does not match: "{response[:100]}..."',
                severity='medium'
            )

        return None

    def _check_generic_protocol(self, property_spec: Dict[str, Any], variables: Dict[str, Any],
                              trace: AgentTrace) -> Optional[PropertyViolation]:
        """Generic protocol checker based on description"""
        description = property_spec.get('description', '').lower()

        # Simple heuristic-based checking
        if 'concise' in description and 'be_concise' in variables.values():
            return self._check_conciseness(property_spec, variables, trace)
        elif 'cite' in description or 'mention' in description:
            return self._check_tool_citation(property_spec, variables, trace)

        return None


class DomainChecker:
    """Checks domain-specific properties using LLM or rules"""

    def __init__(self, deterministic: bool = True, llm_adapter: Optional[LLMAdapter] = None):
        self.deterministic = deterministic
        self.llm_adapter = llm_adapter or get_llm_adapter(deterministic=deterministic)

    def check_property(self, property_spec: Dict[str, Any], variables: Dict[str, Any],
                      trace: AgentTrace) -> Optional[PropertyViolation]:
        """Check a domain property"""
        if self.deterministic:
            return self._check_domain_rule_based(property_spec, variables, trace)
        else:
            return self._check_domain_llm_based(property_spec, variables, trace)

    def _check_domain_rule_based(self, property_spec: Dict[str, Any], variables: Dict[str, Any],
                                trace: AgentTrace) -> Optional[PropertyViolation]:
        """Rule-based domain checking for deterministic mode"""
        description = property_spec.get('description', '').lower()
        property_id = property_spec.get('id', 'domain_check')

        assistant_messages = [msg for msg in trace.messages if msg['role'] == 'assistant']
        if not assistant_messages:
            return PropertyViolation(
                property_id=property_id,
                description='Must provide a response',
                evidence='No assistant response found',
                severity='high'
            )

        response = assistant_messages[-1]['content'].lower()

        # Simple rule-based checks
        if 'helpful' in description:
            helpful_indicators = ['help', 'assist', 'support', 'can', 'will', 'here']
            if not any(indicator in response for indicator in helpful_indicators):
                return PropertyViolation(
                    property_id=property_id,
                    description='Response must be helpful',
                    evidence=f'Response lacks helpful language: "{response[:100]}..."',
                    severity='medium'
                )

        if 'address' in description and 'request' in description:
            task = variables.get('task', '')
            if task and task.lower() not in response:
                return PropertyViolation(
                    property_id=property_id,
                    description='Response must address the user request',
                    evidence=f'Task "{task}" not addressed in response',
                    severity='medium'
                )

        return None

    def _check_domain_llm_based(self, property_spec: Dict[str, Any], variables: Dict[str, Any],
                               trace: AgentTrace) -> Optional[PropertyViolation]:
        """LLM-based domain checking using adapter"""
        try:
            assistant_messages = [msg for msg in trace.messages if msg['role'] == 'assistant']
            if not assistant_messages:
                return PropertyViolation(
                    property_id=property_spec.get('id', 'domain_check'),
                    description='No response to evaluate',
                    evidence='No assistant response found',
                    severity='high'
                )

            response = assistant_messages[-1]['content']
            description = property_spec.get('description', '')

            # Use LLM adapter judge method
            judgment_result = self.llm_adapter.judge(
                requirement=description,
                context=variables,
                response=response,
                max_tokens=200,
                temperature=0
            )

            if not judgment_result['passes']:
                return PropertyViolation(
                    property_id=property_spec.get('id', 'domain_check'),
                    description=description,
                    evidence=f"LLM Judge: {judgment_result['explanation']}",
                    severity='medium'
                )

        except Exception:
            # Fallback to rule-based checking
            return self._check_domain_rule_based(property_spec, variables, trace)

        return None


class PropertyJudge:
    """Main property judge that coordinates protocol and domain checking"""

    def __init__(
        self,
        requirements: List[Dict[str, Any]],
        deterministic: bool = True,
        llm_adapter: Optional[LLMAdapter] = None
    ):
        self.requirements = requirements
        self.protocol_checker = ProtocolChecker()

        # Pass LLM adapter to domain checker
        self.domain_checker = DomainChecker(
            deterministic=deterministic,
            llm_adapter=llm_adapter
        )

    def check_properties(self, variables: Dict[str, Any], trace: AgentTrace) -> List[PropertyViolation]:
        """
        Evaluate all requirements against an agent execution trace.

        Routes each requirement to the appropriate checker (protocol or domain) and
        collects all violations found.

        Args:
            variables: Variable assignments used in this test case
            trace: Complete AgentTrace from execution

        Returns:
            List[PropertyViolation]: All violations found, empty list if all properties pass
        """
        violations = []

        for requirement in self.requirements:
            req_type = requirement.get('type', 'protocol')

            if req_type == 'protocol':
                violation = self.protocol_checker.check_property(requirement, variables, trace)
            elif req_type == 'domain':
                violation = self.domain_checker.check_property(requirement, variables, trace)
            else:
                # Default to protocol checking
                violation = self.protocol_checker.check_property(requirement, variables, trace)

            if violation:
                violations.append(violation)

        return violations

    def get_property_signatures(self, violations: List[PropertyViolation]) -> List[str]:
        """Get signatures for clustering violations"""
        return [f"{v.property_id}:{v.severity}" for v in violations]