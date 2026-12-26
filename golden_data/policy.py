"""Dataset-specific permission checks. Unknown permissions deny access."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Permissions:
    storage: bool = False
    private_research: bool = False
    commercial_training: bool = False
    commercial_publication: bool = False
    evidence: str = ""
    attribution: str = ""

def allowed(policy, operation, environment):
    if not policy.evidence.strip() or not policy.storage:
        return False
    if environment == "lab":
        return operation == "research" and policy.private_research
    if environment == "production":
        return ((operation == "publish" and policy.commercial_publication)
                or (operation == "train" and policy.commercial_training))
    return False

def require(policy, operation, environment):
    if not allowed(policy, operation, environment):
        raise PermissionError("Dataset permission not established")
