from typing import List, Optional, Tuple

from recallledger.domain import ClaimModality, ClaimStatus, ClaimType, Fact, FactStatus
from recallledger.operations import MemoryOperation, OperationResult, OperationType
from recallledger.ports import FactResolverPort, MemoryRepository


class FactResolver(FactResolverPort):
    """
    Resolves contradictions and updates facts in the memory repository.
    Enforces temporal validity intervals, denials/retractions, and explicit operation lifecycles.
    """

    def __init__(self, repository: MemoryRepository):
        self.repository = repository

    SINGLE_VALUED_PREDICATES = {
        "lives in",
        "residence",
        "born in",
        "marital status",
        "current role",
        "employer",
        "name is",
    }

    def _intervals_overlap(self, f1: Fact, f2: Fact) -> bool:
        """Determines if two facts share an overlapping valid time window."""
        if not f1.valid_time or not f2.valid_time:
            return True
        v1, v2 = f1.valid_time, f2.valid_time
        if v1.valid_to and v2.valid_from and v1.valid_to < v2.valid_from:
            return False
        if v2.valid_to and v1.valid_from and v2.valid_to < v1.valid_from:
            return False
        return True

    def resolve_and_store(
        self, new_facts: List[Fact]
    ) -> List[Tuple[Fact, List[str]]]:
        """
        Stores new facts, detecting contradictions with existing ACTIVE facts in the same scope.
        Considers property cardinality, modality, and temporal validity intervals.
        """
        results: List[Tuple[Fact, List[str]]] = []

        for new_fact in new_facts:
            superseded_ids: List[str] = []
            active_facts = self.repository.get_all_by_status(
                FactStatus.ACTIVE, scope=new_fact.scope
            )

            is_new_plan_or_hypo = new_fact.modality in (
                ClaimModality.PLAN,
                ClaimModality.HYPOTHETICAL,
                ClaimModality.QUOTATION,
            )

            is_single_valued = (
                new_fact.predicate.lower() in self.SINGLE_VALUED_PREDICATES
                or new_fact.predicate.lower().startswith("favorite")
            )

            for active_fact in list(active_facts):
                if (
                    active_fact.subject.lower() == new_fact.subject.lower()
                    and active_fact.predicate.lower() == new_fact.predicate.lower()
                ):
                    if active_fact.object_.lower() != new_fact.object_.lower():
                        if not is_single_valued:
                            continue

                        if is_new_plan_or_hypo:
                            continue

                        if not self._intervals_overlap(active_fact, new_fact):
                            continue

                        superseded = active_fact.supersede(new_fact.id)
                        self.repository.update(superseded)
                        superseded_ids.append(active_fact.id)

            self.repository.save(new_fact)
            results.append((new_fact, superseded_ids))

        return results

    def execute_operation(self, op: MemoryOperation) -> OperationResult:
        """Executes an explicit lifecycle mutation on memory claims."""
        if op.op_type == OperationType.ADD and op.target_claim:
            res = self.resolve_and_store([op.target_claim])
            stored_fact, superseded_ids = res[0]
            return OperationResult(
                success=True,
                operation=OperationType.ADD,
                claim=stored_fact,
                affected_claim_ids=superseded_ids,
                message=f"Added claim with {len(superseded_ids)} superseded.",
            )

        elif op.op_type == OperationType.RETRACT and op.existing_claim_id:
            fact = self.repository.get_by_id(op.existing_claim_id)
            if not fact:
                return OperationResult(
                    success=False,
                    operation=OperationType.RETRACT,
                    message=f"Claim {op.existing_claim_id} not found.",
                )
            retracted = fact.retract()
            self.repository.update(retracted)
            return OperationResult(
                success=True,
                operation=OperationType.RETRACT,
                claim=retracted,
                affected_claim_ids=[fact.id],
                message=f"Claim {fact.id} retracted.",
            )

        elif op.op_type == OperationType.DISPUTE and op.existing_claim_id:
            fact = self.repository.get_by_id(op.existing_claim_id)
            if not fact:
                return OperationResult(
                    success=False,
                    operation=OperationType.DISPUTE,
                    message=f"Claim {op.existing_claim_id} not found.",
                )
            disputed = fact.dispute()
            self.repository.update(disputed)
            return OperationResult(
                success=True,
                operation=OperationType.DISPUTE,
                claim=disputed,
                affected_claim_ids=[fact.id],
                message=f"Claim {fact.id} marked disputed.",
            )

        elif op.op_type == OperationType.FORGET and op.existing_claim_id:
            fact = self.repository.get_by_id(op.existing_claim_id)
            if not fact:
                return OperationResult(
                    success=False,
                    operation=OperationType.FORGET,
                    message=f"Claim {op.existing_claim_id} not found.",
                )
            forgotten = fact.forget()
            self.repository.update(forgotten)
            return OperationResult(
                success=True,
                operation=OperationType.FORGET,
                claim=forgotten,
                affected_claim_ids=[fact.id],
                message=f"Claim {fact.id} marked forgotten.",
            )

        return OperationResult(
            success=False,
            operation=op.op_type,
            message="Unsupported or invalid operation parameters.",
        )
