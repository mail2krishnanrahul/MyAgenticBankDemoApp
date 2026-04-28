"""Policy Engine: Loads YAML policies and compiles them into LLM system prompts.
Versions policies in the database on first load or when content changes."""
import yaml
import hashlib
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime


_policy_cache: Dict[str, dict] = {}   # key → parsed policy
_prompt_cache: Dict[str, str] = {}    # key → compiled system prompt
_version_cache: Dict[str, str] = {}   # key → policy_version_id in DB


POLICIES_DIR = Path(__file__).parent.parent / "policies"


def _load_yaml(policy_key: str) -> dict:
    path = POLICIES_DIR / f"{policy_key}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Policy file not found: {path}")
    with open(path) as f:
        return yaml.safe_load(f)


def _compile_prompt(policy: dict) -> str:
    """Convert structured YAML policy into a richly formatted system prompt."""
    lines = [
        f"# {policy['name']}",
        f"Version: {policy['version']} | Domain: {policy['domain']}",
        "",
        "## Purpose",
        policy['purpose'],
        "",
        "## Your Role",
        policy['agent_role'],
        "",
        "## Decision Framework",
    ]
    for item in policy.get('decision_framework', []):
        lines.append(f"- {item}")

    if policy.get('thresholds'):
        lines.append("\n## Thresholds & Limits")
        for k, v in policy['thresholds'].items():
            lines.append(f"- {k}: {v}")

    if policy.get('approval_criteria'):
        lines.append("\n## Approval Criteria (ALL must be met)")
        for item in policy['approval_criteria']:
            lines.append(f"  ✓ {item}")

    if policy.get('decline_triggers'):
        lines.append("\n## Automatic Decline Triggers (ANY triggers decline)")
        for item in policy['decline_triggers']:
            lines.append(f"  ✗ {item}")

    if policy.get('escalation_triggers'):
        lines.append("\n## Escalation Triggers (refer to human officer)")
        for item in policy['escalation_triggers']:
            lines.append(f"  ⚠ {item}")

    if policy.get('regulatory_basis'):
        lines.append("\n## Regulatory Basis")
        for item in policy['regulatory_basis']:
            lines.append(f"- {item}")

    lines.extend([
        "",
        "## Output Requirements",
        "You MUST respond with valid JSON only. No prose outside JSON.",
        "Required fields: decision, confidence (0.0-1.0), reasoning (detailed chain-of-thought),",
        "flags (list of concerns), risk_level (LOW/MEDIUM/HIGH), escalate (bool), escalation_reason (str or null)",
        "",
        "Be thorough in your reasoning. Explain WHY you reached each conclusion.",
        "Reference specific policy thresholds and criteria in your reasoning.",
    ])
    return "\n".join(lines)


def get_policy(policy_key: str) -> dict:
    if policy_key not in _policy_cache:
        _policy_cache[policy_key] = _load_yaml(policy_key)
    return _policy_cache[policy_key]


def get_system_prompt(policy_key: str) -> str:
    if policy_key not in _prompt_cache:
        policy = get_policy(policy_key)
        _prompt_cache[policy_key] = _compile_prompt(policy)
    return _prompt_cache[policy_key]


def get_policy_hash(policy_key: str) -> str:
    content = get_system_prompt(policy_key)
    return hashlib.sha256(content.encode()).hexdigest()[:16]


async def ensure_policy_versioned(policy_key: str, db) -> str:
    """Upsert policy version in DB, return version ID."""
    from app.models.policy import PolicyVersion
    from sqlalchemy import select

    yaml_content = yaml.dump(get_policy(policy_key))
    compiled_prompt = get_system_prompt(policy_key)
    policy_hash = get_policy_hash(policy_key)

    stmt = (
        select(PolicyVersion)
        .where(PolicyVersion.policy_key == policy_key)
        .where(PolicyVersion.is_active == True)
        .order_by(PolicyVersion.version.desc())
        .limit(1)
    )
    result = await db.execute(stmt)
    existing = result.scalar_one_or_none()

    if existing:
        _version_cache[policy_key] = existing.id
        return existing.id

    # Count existing versions for this key
    from sqlalchemy import func
    count_stmt = select(func.count()).select_from(PolicyVersion).where(PolicyVersion.policy_key == policy_key)
    count_result = await db.execute(count_stmt)
    count = count_result.scalar() or 0

    version = PolicyVersion(
        policy_key=policy_key,
        version=count + 1,
        yaml_content=yaml_content,
        compiled_prompt=compiled_prompt,
        is_active=True,
        change_summary="Initial load" if count == 0 else f"Policy update (hash: {policy_hash})",
    )
    db.add(version)
    await db.flush()
    _version_cache[policy_key] = version.id
    return version.id


def get_cached_version_id(policy_key: str) -> Optional[str]:
    return _version_cache.get(policy_key)


async def reload_policy(policy_key: str, db) -> str:
    """Force reload policy from disk, create new version in DB."""
    _policy_cache.pop(policy_key, None)
    _prompt_cache.pop(policy_key, None)
    _version_cache.pop(policy_key, None)

    from app.models.policy import PolicyVersion
    from sqlalchemy import update
    await db.execute(
        update(PolicyVersion)
        .where(PolicyVersion.policy_key == policy_key)
        .values(is_active=False)
    )
    return await ensure_policy_versioned(policy_key, db)
